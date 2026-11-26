from collections.abc import Callable
from datetime import datetime, timedelta
from logging import getLogger

from openprocurement.api.constants import ProcurementMethodType
from openprocurement.api.constants_env import (
    NEW_DEFENSE_COMPLAINTS_FROM,
    NEW_DEFENSE_COMPLAINTS_TO,
)
from openprocurement.api.context import get_request_now
from openprocurement.api.procedure.context import get_object, get_tender
from openprocurement.api.procedure.state.base import BaseState
from openprocurement.api.procedure.utils import to_decimal
from openprocurement.api.utils import context_unpack, raise_operation_error
from openprocurement.tender.core.constants import COMPLAINT_STAND_STILL_TIME
from openprocurement.tender.core.procedure.context import get_request
from openprocurement.tender.core.procedure.contracting import (
    add_contracts,
    append_contracts_added,
    append_contracts_cancelled,
)
from openprocurement.tender.core.procedure.models.chronograph import TenderChronographData
from openprocurement.tender.core.procedure.models.qualification import Qualification
from openprocurement.tender.core.procedure.state.utils import awarding_is_unsuccessful
from openprocurement.tender.core.procedure.utils import (
    activate_bids,
    calc_auction_replan_time,
    check_is_tender_waiting_for_inspector_approve,
    dt_from_iso,
    get_lot_value_status,
    get_supplier_contract,
    tender_created_after_2020_rules,
    tender_created_in,
)
from openprocurement.tender.core.utils import (
    calculate_tender_date,
    calculate_tender_full_date,
    get_tender_time_offset,
)

LOGGER = getLogger(__name__)


class IgnoredClaimMixin(BaseState):
    """bt/rfp (and their contracts): claims of completed lots/tenders are ignored"""

    def check_ignored_claim(self, tender):
        statuses = ("complete", "cancelled", "unsuccessful")
        complete_lot_ids = [None] if tender["status"] in statuses else []
        complete_lot_ids.extend([i["id"] for i in tender.get("lots", "") if i["status"] in statuses])
        for complaint in tender.get("complaints", ""):
            if complaint["status"] == "claim" and complaint.get("relatedLot") in complete_lot_ids:
                self.set_object_status(complaint, "ignored")
        for award in tender.get("awards", ""):
            for complaint in award.get("complaints", ""):
                if complaint["status"] == "claim" and complaint.get("relatedLot") in complete_lot_ids:
                    self.set_object_status(complaint, "ignored")


class ChronographEventsMixin:
    chronograph_patch_data_model = TenderChronographData

    # provided by TenderStateAwardingMixin in the composed TenderState (declared for mypy)
    calc_weighted_value: Callable
    # bt/rfp: complaints are claims — answered/pending claims are resolved by the chronograph,
    # claims of completed lots/tenders are ignored, and the tendering end doesn't wait for unanswered complaints/questions
    tender_claims_events = False
    tendering_end_waits_for_unanswered = True
    # openuadefense: tenders created in NEW_DEFENSE_COMPLAINTS_FROM..TO ignore complaint periods of cancelled awards;
    # lot awarding events are produced only when there is an award complaint period
    tender_new_defense_complaints_rules = False
    tender_lots_awarding_event_requires_stand_still = False
    # cfaselectionua: lot awarding produces no chronograph events; tender.value is summed from lots without tender.value
    tender_lots_awarding_events = True
    tender_value_from_lots_without_tender_value = False
    # cfaua: no contracts (agreements instead)
    tender_contract_events = True
    # competitiveDialogue stage 1: the pre-qualification stand-still ends with this tender status instead of auction/qualification
    pre_qualification_stand_still_next_status: str | None = None
    # Pre-calculate weighted values for bids in the end of tendering period
    tender_weighted_value_pre_calculation: bool = True

    def validate_chronograph_patch_request(self):
        self.validate_patch_input_data(self.chronograph_patch_data_model)
        self.validate_chronograph_auction_period(self.request.validated["data"])

    def validate_chronograph_auction_period(self, data):
        """the auction period of a multilot tender is set on its lots"""
        if data.get("auctionPeriod") and get_tender().get("lots"):
            raise_operation_error(
                self.request, ["Auction url at tender lvl forbidden"], status=422, name="auctionPeriod"
            )

    def new_defense_complaints_rules_apply(self):
        return self.tender_new_defense_complaints_rules and tender_created_in(
            NEW_DEFENSE_COMPLAINTS_FROM, NEW_DEFENSE_COMPLAINTS_TO
        )

    def get_award_stand_still_ends(self, awards):
        """complaint period ends of the awards (cancelled awards are ignored under the new defense complaints rules)"""
        exclude_cancelled = self.new_defense_complaints_rules_apply()
        return [
            a["complaintPeriod"]["endDate"]
            for a in awards
            if a.get("complaintPeriod", {}).get("endDate") and (a["status"] != "cancelled" or not exclude_cancelled)
        ]

    def check_ignored_claim(self, tender):
        if self.tender_claims_events:
            IgnoredClaimMixin.check_ignored_claim(self, tender)

    # CHRONOGRAPH
    # events that happen in tenders on a schedule basis

    def update_next_check(self, data):
        # next_check is field that shows tender's expectation to be triggered at a certain time
        next_check = self.get_next_check(data)
        if next_check is not None:
            # sandbox: the events are in the tender clock (time_offset), next_check is in real time,
            # so the chronograph service comes when the event is due by the tender clock
            if time_offset := get_tender_time_offset(data):
                next_check = (datetime.fromisoformat(next_check) - time_offset).isoformat()
            data["next_check"] = next_check
        elif "next_check" in data:
            del data["next_check"]

    def move_next_check(self, data, time_offset_before: timedelta | None):
        """
        sandbox: the tender clock (time_offset) is moved forward, the tender events are the same,
        so next_check (real time) comes earlier by the same delta (the procedure events aren't recalculated)
        """
        if data.get("next_check"):
            delta = (get_tender_time_offset(data) or timedelta()) - (time_offset_before or timedelta())
            data["next_check"] = (datetime.fromisoformat(data["next_check"]) - delta).isoformat()

    def run_time_events(self, data):
        now = get_request_now()
        for date, handler in self.get_events(data):
            if datetime.fromisoformat(date) <= now:
                LOGGER.info(
                    f"Applying tender auction chronograph event: {handler}",
                    extra=context_unpack(get_request(), {"MESSAGE_ID": "auction_chronograph_event_apply"}),
                )
                handler(data)

    def get_next_check(self, data):
        events = list(self.get_events(data))
        if events:
            closes_event_time, _ = min(
                events,
                key=lambda e: e[0],  # compare only time
            )
            return closes_event_time

    def get_events(self, tender):
        yield from self.complaint_events(tender)
        yield from self.cancellation_events(tender)

        if check_is_tender_waiting_for_inspector_approve(tender):
            return

        if not self.cancellation_blocks_tender(tender):
            status = tender["status"]
            lots = tender.get("lots")
            if status == "active.enquiries":
                if tender.get("tenderPeriod", {}).get("startDate"):
                    yield (
                        tender["tenderPeriod"]["startDate"],
                        self.get_change_tender_status_handler("active.tendering"),
                    )

                elif tender.get("enquiryPeriod", {}).get("endDate"):
                    yield (
                        tender["enquiryPeriod"]["endDate"],
                        self.get_change_tender_status_handler("active.tendering"),
                    )

            elif status == "active.tendering":
                if (
                    tender.get("tenderPeriod", {}).get("endDate")
                    and not self.has_unanswered_tender_complaints(tender)
                    and not self.has_unanswered_tender_questions(tender)
                ):
                    yield tender["tenderPeriod"]["endDate"], self.tendering_end_handler

            elif status == "active.pre-qualification.stand-still":
                yield from self.pre_qualification_stand_still_events(tender)

            elif status == "active.auction":
                if lots:
                    yield from self.lots_auction_events(tender)
                else:
                    yield from self.auction_events(tender)

            elif status == "active.qualification":
                if lots:
                    yield from self.lots_qualification_events(tender)

            elif tender["status"] == "active.qualification.stand-still":  # cfaua, for ex
                yield from self.qualification_stand_still_events(tender)

            elif status == "active.awarded":
                if lots:
                    yield from self.lots_awarded_events(tender)
                else:
                    yield from self.awarded_events(tender)

            yield from self.contract_events(tender)

    # CHILD ITEMS EVENTS --
    def cancellation_events(self, tender):
        if tender_created_after_2020_rules():
            # no need to check procedures that don't have cancellation complaints  #
            # if tender["procurementMethodType"] not in ("belowThreshold", "closeFrameworkAgreementSelectionUA"):
            for cancellation in tender.get("cancellations", ""):
                if cancellation["status"] == "pending":
                    complaint_period = cancellation.get("complaintPeriod")
                    if complaint_period and complaint_period.get("endDate"):
                        complaint_statuses = (
                            "invalid",
                            "declined",
                            "stopped",
                            "mistaken",
                            "draft",
                        )
                        if all(i["status"] in complaint_statuses for i in cancellation.get("complaints", "")):
                            # this check can switch complaint statuses to mistaken + switch cancellation to active
                            yield (
                                complaint_period["endDate"],
                                self.cancellation_compl_period_end_handler(cancellation),
                            )

    def complaint_events(self, tender):
        if self.tender_claims_events:
            yield from self.claim_events(tender)
            return
        if tender_created_after_2020_rules():
            # all the checks below only supposed to trigger complaint draft->mistaken switches
            # if any object contains a draft complaint, it's complaint end period is added to the checks
            # periods can be in the past, then the check expected to run once and immediately fix the complaint
            complaint_period = tender.get("complaintPeriod")
            if complaint_period and complaint_period.get("endDate"):
                for complaint in tender.get("complaints", ""):
                    if complaint["status"] == "draft" and complaint.get("type", "complaint") == "complaint":
                        yield (
                            complaint_period["endDate"],
                            self.draft_complaint_handler(complaint),
                        )

            for cancellation in tender.get("cancellations", ""):
                period_end = cancellation.get("complaintPeriod", {}).get("endDate")
                if period_end:
                    for complaint in cancellation.get("complaints", ""):
                        if complaint["status"] == "draft" and complaint.get("type", "complaint") == "complaint":
                            yield period_end, self.draft_complaint_handler(complaint)

            qualification_period = tender.get("qualificationPeriod")
            if qualification_period and qualification_period.get("endDate"):
                for q in tender.get("qualifications", ""):
                    for complaint in q.get("complaints", ""):
                        if complaint["status"] == "draft" and complaint.get("type", "complaint") == "complaint":
                            yield (
                                qualification_period["endDate"],
                                self.draft_complaint_handler(complaint),
                            )

            for award in tender.get("awards", ""):
                complaint_period = award.get("complaintPeriod")
                if complaint_period and complaint_period.get("endDate"):
                    for complaint in award.get("complaints", ""):
                        if complaint["status"] == "draft" and complaint.get("type", "complaint") == "complaint":
                            yield (
                                complaint_period["endDate"],
                                self.draft_complaint_handler(complaint),
                            )

    def claim_events(self, tender):
        """bt/rfp: answered claims are resolved after the stand-still, pending claims are resolved or ignored"""
        tender_status = tender.get("status")
        if tender_status.startswith("active"):
            for complaint in tender.get("complaints", ""):
                if complaint["status"] == "answered" and complaint.get("dateAnswered"):
                    check = calculate_tender_date(
                        datetime.fromisoformat(complaint["dateAnswered"]),
                        COMPLAINT_STAND_STILL_TIME,
                        tender=tender,
                    )
                    yield check.isoformat(), self.handle_answered_complaint(complaint)
                elif complaint["status"] == "pending":
                    yield (
                        tender["dateModified"],
                        self.handle_pending_complaint(complaint),
                    )
            for award in tender.get("awards", ""):
                for complaint in award.get("complaints", ""):
                    if complaint["status"] == "answered" and complaint.get("dateAnswered"):
                        check = calculate_tender_date(
                            datetime.fromisoformat(complaint["dateAnswered"]),
                            COMPLAINT_STAND_STILL_TIME,
                            tender=tender,
                        )
                        yield (
                            check.isoformat(),
                            self.handle_answered_complaint(complaint),
                        )
                    elif complaint["status"] == "pending":
                        yield (
                            tender["dateModified"],
                            self.handle_pending_complaint(complaint),
                        )

    def handle_answered_complaint(self, complaint):
        def handler(*_):
            self.set_object_status(complaint, complaint["resolutionType"])

        return handler

    def handle_pending_complaint(self, complaint):
        def handler(*_):
            if complaint.get("resolutionType") and complaint.get("dateEscalated"):
                self.set_object_status(complaint, complaint["resolutionType"])
            else:
                self.set_object_status(complaint, "ignored")

        return handler

    def contract_events(self, tender):
        if not self.tender_contract_events:
            return
        tender_status = tender.get("status")
        if tender_status.startswith("active"):
            contract_award_ids = {i["awardID"] for i in tender.get("contracts", "")}
            for award in tender.get("awards", ""):
                if award["status"] == "active" and award["id"] not in contract_award_ids:
                    yield award["date"], self.add_next_contract_handler(award)

    #  -- CHILD ITEMS EVENTS

    # TENDER STATUS EVENTS --
    def pre_qualification_stand_still_events(self, tender):
        qualification_period = tender.get("qualificationPeriod")
        if qualification_period and qualification_period.get("endDate"):
            active_lots = (
                [lot["id"] for lot in tender["lots"] if lot["status"] == "active"] if tender.get("lots") else [None]
            )
            if not any(
                self.is_blocking_complaint(complaint)
                for q in tender.get("qualifications", "")
                for complaint in q.get("complaints", "")
                if q.get("lotID") in active_lots
            ):
                yield (
                    qualification_period["endDate"],
                    self.pre_qualification_stand_still_ends_handler,
                )

    def auction_events(self, tender):
        auction_period = tender.get("auctionPeriod")
        if auction_period and auction_period.get("startDate") and not auction_period.get("endDate"):
            start_date = auction_period.get("startDate")
            now = get_request_now().isoformat()
            if now < start_date:
                yield start_date, self.auction_handler
            else:
                number_of_bids = self.count_bids_number(tender)
                auction_end_time = calc_auction_replan_time(number_of_bids, dt_from_iso(start_date)).isoformat()
                yield auction_end_time, self.auction_handler

    def awarded_events(self, tender):  # TODO: move to complaint events ?
        awards = tender.get("awards", [])
        if (
            awarding_is_unsuccessful(awards)
            and not any(self.is_blocking_complaint(c) for c in tender.get("complaints", ""))
            and not any(self.is_blocking_complaint(c) for a in awards for c in a.get("complaints", ""))
        ):
            stand_still_ends = self.get_award_stand_still_ends(awards)
            if stand_still_ends:
                yield max(stand_still_ends), self.awarded_complaint_handler

    def qualification_stand_still_events(self, tender):
        yield from ()

    # lots
    def lots_auction_events(self, tender):
        lots = tender["lots"]
        now = get_request_now().isoformat()
        for lot in lots:
            if lot["status"] == "active":
                auction_period = lot.get("auctionPeriod", {})
                if auction_period.get("startDate") and not auction_period.get("endDate"):
                    start_date = auction_period.get("startDate")
                    if now < start_date:
                        yield start_date, self.auction_handler
                    else:
                        number_of_bids = self.count_lot_bids_number(tender, lot["id"])
                        auction_end_time = calc_auction_replan_time(number_of_bids, dt_from_iso(start_date)).isoformat()
                        yield auction_end_time, self.auction_handler

    def lots_qualification_events(self, tender):
        if not self.tender_lots_awarding_events:
            return
        lots = tender.get("lots")
        non_lot_complaints = (i for i in tender.get("complaints", "") if i.get("relatedLot") is None)
        if not any(self.is_blocking_complaint(i) for i in non_lot_complaints):
            for lot in lots:
                if lot["status"] == "active":
                    lot_awards = [i for i in tender.get("awards", "") if i["lotID"] == lot["id"]]
                    if awarding_is_unsuccessful(lot_awards):
                        pending_complaints = any(
                            self.is_blocking_complaint(i)
                            for i in tender.get("complaints", "")
                            if i.get("relatedLot") == lot["id"]
                        )
                        pending_award_complaints = any(
                            self.is_blocking_complaint(i) for a in lot_awards for i in a.get("complaints", "")
                        )
                        if not pending_complaints and not pending_award_complaints:
                            now = get_request_now().isoformat()
                            stand_still_ends = self.get_award_stand_still_ends(lot_awards)
                            if not stand_still_ends and self.tender_lots_awarding_event_requires_stand_still:
                                continue
                            stand_still_end = max(stand_still_ends) if stand_still_ends else now
                            yield (
                                stand_still_end,
                                self.awarded_complaint_handler,
                            )

            # This is not expected to happen in normal flow
            # Fixes bug when tender status switch to complete was missed
            # by allowing to manually trigger chronograph view to complete the tender
            # TODO: Probably can be deleted later
            lot_statuses = [lot["status"] for lot in lots]
            tender_terminated_statuses = ("cancelled", "unsuccessful", "complete")
            if "active" not in lot_statuses and tender.get("status") not in tender_terminated_statuses:
                yield (
                    get_request_now().isoformat(),
                    self.awarded_complaint_handler,
                )

    def lots_awarded_events(self, tender):
        yield from self.lots_qualification_events(tender)

    # -- TENDER STATUS EVENTS

    # HANDLERS
    def draft_complaint_handler(self, complaint):
        def handler(*_):
            self.set_complaint_status(complaint, "mistaken", "complaintPeriodEnded")

        return handler

    def add_next_contract_handler(self, award):
        def handler(*_):
            request = get_request()
            contracts = add_contracts(request, award)
            self.add_next_award()
            append_contracts_added(request, contracts)

        return handler

    def get_change_tender_status_handler(self, status):
        def handler(tender):
            before = tender["status"]
            self.set_object_status(tender, status)
            if before != status:
                self.status_up(before, status, tender)
            LOGGER.info(
                f"Switched tender {tender['_id']} to {status}",
                extra=context_unpack(get_request(), {"MESSAGE_ID": f"switched_tender_{status}"}),
            )

        return handler

    def tendering_end_handler(self, tender):
        for complaint in tender.get("complaints", ""):
            if complaint.get("status") == "answered" and complaint.get("resolutionType"):
                self.set_object_status(complaint, complaint["resolutionType"])

        if tender["config"]["hasPrequalification"]:
            handler = self.get_change_tender_status_handler("active.pre-qualification")
            handler(tender)

            self.calc_qualification_period(tender, start_date=get_request_now())
            self.remove_draft_bids(tender)
            self.check_bids_number(tender)
            self.prepare_qualifications(tender)
            self.calc_bids_values(tender)
        else:
            self.remove_draft_bids(tender)
            self.invalidate_not_agreement_members_bids(tender)
            self.activate_bids(tender)
            self.check_bids_number(tender)
            self.calc_bids_values(tender)
            self.switch_to_auction_or_qualification(tender)

    @staticmethod
    def prepare_qualifications(tender, bids: list = None, lot_id: str = None):
        """creates Qualification for each Bid"""
        if "qualifications" not in tender:
            tender["qualifications"] = []
        new_qualifications = []
        if not bids:
            bids = tender.get("bids", "")
        lots = tender.get("lots")
        if lots:
            active_lots = [lot["id"] for lot in lots if lot.get("status") == "active"]
            for bid in bids:
                if bid.get("status") not in ["invalid", "deleted"]:
                    for lotValue in bid.get("lotValues", ""):
                        if lotValue.get("status", "pending") == "pending" and lotValue["relatedLot"] in active_lots:
                            if lot_id and lotValue["relatedLot"] != lot_id:
                                continue
                            qualification = Qualification.validate_data(
                                {
                                    "bidID": bid["id"],
                                    "status": "pending",
                                    "lotID": lotValue["relatedLot"],
                                    "date": get_request_now().isoformat(),
                                }
                            )
                            tender["qualifications"].append(qualification)
                            new_qualifications.append(qualification["id"])
        else:
            for bid in bids:
                if bid["status"] == "pending":
                    qualification = Qualification.validate_data(
                        {
                            "bidID": bid["id"],
                            "status": "pending",
                            "date": get_request_now().isoformat(),
                        }
                    )
                    tender["qualifications"].append(qualification)
                    new_qualifications.append(qualification["id"])
        return new_qualifications

    def pre_qualification_stand_still_ends_handler(self, tender):
        if self.pre_qualification_stand_still_next_status:  # competitiveDialogue stage 1
            self.get_change_tender_status_handler(self.pre_qualification_stand_still_next_status)(tender)
            self.check_bids_number(tender)
            return
        self.check_bids_number(tender)
        self.switch_to_auction_or_qualification(tender)

    def switch_to_auction_or_qualification(self, tender):
        if tender.get("status") not in (
            "unsuccessful",
            "active.qualification",
            "active.awarded",
        ):
            if tender["config"]["hasAuction"]:
                handler = self.get_change_tender_status_handler("active.auction")
                handler(tender)
            else:
                self.add_next_award()

    def awarded_complaint_handler(self, tender):
        if tender.get("lots"):
            self.check_tender_lot_status(tender)

            statuses = {lot["status"] for lot in tender["lots"]}
            if statuses == {"cancelled"}:
                handler = self.get_change_tender_status_handler("cancelled")
                handler(tender)
            elif not statuses.difference({"unsuccessful", "cancelled"}):
                handler = self.get_change_tender_status_handler("unsuccessful")
                handler(tender)
            elif not statuses.difference({"complete", "unsuccessful", "cancelled"}):
                handler = self.get_change_tender_status_handler("complete")
                handler(tender)
        else:
            now = get_request_now().isoformat()
            pending_complaints = any(self.is_blocking_complaint(i) for i in tender.get("complaints", ""))
            pending_awards_complaints = any(
                self.is_blocking_complaint(i) for a in tender.get("awards", "") for i in a.get("complaints", "")
            )
            stand_still_ends = self.get_award_stand_still_ends(tender.get("awards", ""))
            stand_still_end = max(stand_still_ends) if stand_still_ends else now
            stand_still_time_expired = stand_still_end < now
            awards = tender.get("awards", [])
            if (
                awarding_is_unsuccessful(awards)
                and not pending_complaints
                and not pending_awards_complaints
                and stand_still_time_expired
            ):
                handler = self.get_change_tender_status_handler("unsuccessful")
                handler(tender)

            contracts = (
                tender["agreements"][-1].get("contracts", [])
                if tender.get("agreements")
                else tender.get("contracts", [])
            )
            if (
                contracts
                and any(contract["status"] == "active" for contract in contracts)
                and not any(contract["status"] == "pending" for contract in contracts)
            ):
                handler = self.get_change_tender_status_handler("complete")
                handler(tender)
        self.check_ignored_claim(tender)

    def auction_handler(self, _):
        LOGGER.info(
            "Tender auction chronograph event",
            extra=context_unpack(get_request(), {"MESSAGE_ID": "auction_chronograph_event"}),
        )

    def cancellation_compl_period_end_handler(self, cancellation):
        def handler(tender):
            self.set_object_status(cancellation, "active")
            self.cancel(cancellation)

        return handler

    def set_complaint_status(self, complaint, status, reject_reason):
        self.set_object_status(complaint, status)
        complaint["rejectReason"] = reject_reason

    def cancel(self, cancellation):
        tender = get_tender()
        if cancellation["cancellationOf"] == "lot":
            self.cancel_lot(tender, cancellation)
        else:
            self.cancel_tender(tender)

    def cancel_tender(self, tender):
        if tender["config"]["hasPrequalification"]:
            remove_bid_statuses = ("active.tendering",)
        else:
            remove_bid_statuses = ("active.tendering", "active.auction")

        invalidate_bid_statuses = (
            "active.pre-qualification",
            "active.pre-qualification.stand-still",
            "active.auction",
        )

        if tender["status"] in remove_bid_statuses:
            tender.pop("bids", None)
        elif tender["status"] in invalidate_bid_statuses:
            for bid in tender.get("bids", ""):
                if bid["status"] in ("pending", "active"):
                    bid["status"] = "invalid.pre-qualification"
                    # which doesn't delete data, but they are hidden by serialization functionality
        self.get_change_tender_status_handler("cancelled")(tender)

        # set cancelled agreement status (cfaua)
        for agreement in tender.get("agreements", ""):
            if "status" in agreement and agreement["status"] in ("pending", "active"):
                self.set_object_status(agreement, "cancelled")

        self.set_contracts_cancelled(tender)

    def cancel_lot(self, tender, cancellation):
        # set cancelled lot status
        for lot in tender.get("lots", ""):
            if lot["id"] == cancellation["relatedLot"]:
                self.set_object_status(lot, "cancelled")

        # find cancelled lot objects
        cancelled_lots_ids = {i["id"] for i in tender.get("lots", "") if i["status"] == "cancelled"}
        cancelled_items_ids = {i["id"] for i in tender.get("items", "") if i.get("relatedLot") in cancelled_lots_ids}
        cancelled_lots_codes = {
            i["code"]
            for i in tender.get("features", "")
            if i.get("featureOf") == "lot"
            and i.get("relatedItem") in cancelled_lots_ids
            or i.get("featureOf") == "item"
            and i.get("relatedItem") in cancelled_items_ids
        }

        # set cancelled agreement status (cfaua)
        if tender["status"] == "active.awarded" and tender.get("agreements"):
            for agreement in tender.get("agreements", ""):
                if "items" not in agreement:
                    continue
                if agreement["items"][0]["relatedLot"] in cancelled_lots_ids:
                    self.set_object_status(agreement, "cancelled")

        # invalidate lot bids in active.tendering
        if tender["status"] in ("active.tendering",):
            for bid in tender.get("bids", ""):
                parameters = bid.get("parameters", "")
                lot_values = bid.get("lotValues", "")

                # filter out parameters related to cancelled lots
                bid["parameters"] = [param for param in parameters if param["code"] not in cancelled_lots_codes]
                if not bid["parameters"]:
                    del bid["parameters"]

                # filter out lotValues related to cancelled lots
                lot_values_filtered = []
                for lot_value in lot_values:
                    if lot_value["relatedLot"] not in cancelled_lots_ids:
                        lot_values_filtered.append(lot_value)
                bid["lotValues"] = lot_values_filtered

                # invalidate bid if it has no lotValues
                if not bid["lotValues"]:
                    del bid["lotValues"]
                    if bid["status"] in ("pending", "active"):
                        bid["status"] = "invalid"

        # invalidate lot bids after pre-qualification started
        if tender["status"] in (
            "active.pre-qualification",
            "active.pre-qualification.stand-still",
            "active.auction",
        ):
            for bid in tender.get("bids", ""):
                lot_values = bid.get("lotValues", "")

                # update status of lotValues related to cancelled lots
                for lot_value in lot_values:
                    if lot_value["relatedLot"] in cancelled_lots_ids:
                        lot_value["status"] = "unsuccessful"

                # check if all lotValues are inactive
                all_lot_values_inactive = all(
                    lot_value["status"] not in ("pending", "active") for lot_value in lot_values
                )

                # invalidate bid if all lots are inactive and bid was previously active
                if all_lot_values_inactive and bid["status"] in ("pending", "active"):
                    bid["status"] = "invalid.pre-qualification"

        # need to switch tender status ?
        lot_statuses = {lot["status"] for lot in tender["lots"]}
        if lot_statuses == {"cancelled"}:
            self.get_change_tender_status_handler("cancelled")(tender)
        elif not lot_statuses.difference({"unsuccessful", "cancelled"}):
            self.get_change_tender_status_handler("unsuccessful")(tender)
        elif not lot_statuses.difference({"complete", "unsuccessful", "cancelled"}):
            self.get_change_tender_status_handler("complete")(tender)

        # need to add next award ?
        if tender["status"] == "active.qualification" or (
            tender["status"] == "active.auction"
            and all(
                i.get("auctionPeriod", {}).get("endDate")
                for i in tender.get("lots", "")
                if self.count_lot_bids_number(tender, cancellation["relatedLot"]) > tender["config"]["minBidsNumber"]
                and i["status"] == "active"
            )
        ):
            self.add_next_award()

        self.set_contracts_cancelled(tender, lot_id=cancellation["relatedLot"])

    @staticmethod
    def remove_draft_bids(tender):
        if any(bid.get("status", "pending") == "draft" for bid in tender.get("bids", "")):
            LOGGER.info(
                "Remove draft bids",
                extra=context_unpack(get_request(), {"MESSAGE_ID": "remove_draft_bids"}),
            )
            tender["bids"] = [bid for bid in tender["bids"] if bid.get("status", "pending") != "draft"]

    @staticmethod
    def invalidate_not_agreement_members_bids(tender):
        if (
            not tender["config"]["hasPreSelectionAgreement"]
            or tender["procurementMethodType"] == ProcurementMethodType.CLOSE_FRAMEWORK_AGREEMENT_SELECTION_UA
        ):
            return

        agreement = get_object("agreement")
        for bid in tender.get("bids", []):
            supplier_contract = get_supplier_contract(
                agreement["contracts"],
                bid["tenderers"],
            )
            if not supplier_contract:
                bid["status"] = "invalid"

    @staticmethod
    def activate_bids(tender):
        activate_bids(tender.get("bids", ""))

    @staticmethod
    def allowed_switch_to_awarding(tender):
        if tender["config"]["hasPrequalification"] is False:
            allowed_status = "active.tendering"
        else:
            allowed_status = "active.pre-qualification.stand-still"
        return tender["status"] == allowed_status

    def check_bids_number(self, tender):
        min_bids_number = tender["config"]["minBidsNumber"]
        if tender.get("lots"):
            max_bid_number = 0
            for lot in tender["lots"]:
                bid_number = self.count_lot_bids_number(tender, lot["id"])

                # set lot unsuccessful if not enough bids
                if bid_number < min_bids_number:
                    self.remove_auction_period(lot)
                    if lot.get("status") == "active":  # defense procedures doesn't have lot status, for ex
                        self.set_object_status(lot, "unsuccessful")
                        self.set_lot_values_unsuccessful(tender.get("bids"), lot["id"])

                # skip auction for lot
                if min_bids_number == 1 and bid_number == 1:
                    self.remove_auction_period(lot)

                max_bid_number = max(max_bid_number, bid_number)

            # bypass auction stage if only one bid in each lot
            if min_bids_number == 1 and max_bid_number == 1 and self.allowed_switch_to_awarding(tender):
                self.remove_all_auction_periods(tender)
                self.add_next_award()

            # set bids unsuccessful
            active_lots = {lot["id"] for lot in tender["lots"] if lot["status"] == "active"}
            for bid in tender.get("bids", ""):
                if not any(lv["relatedLot"] in active_lots for lv in bid.get("lotValues", "")):
                    if bid.get("status", "active") in self.active_bid_statuses:
                        bid["status"] = "unsuccessful"

            # should be moved to tender_status_check ?
            if not {i["status"] for i in tender["lots"]}.difference({"unsuccessful", "cancelled"}):
                self.get_change_tender_status_handler("unsuccessful")(tender)
        else:
            bid_number = self.count_bids_number(tender)

            # set tender unsuccessful if not enough bids
            if bid_number < min_bids_number:
                self.remove_auction_period(tender)

                # set bids unsuccessful
                for bid in tender.get("bids", ""):
                    if bid.get("status", "active") in self.active_bid_statuses:
                        bid["status"] = "unsuccessful"

                self.get_change_tender_status_handler("unsuccessful")(tender)

            # skip auction if only one bid
            if min_bids_number == 1 and bid_number == 1 and self.allowed_switch_to_awarding(tender):
                self.remove_auction_period(tender)
                self.add_next_award()
        self.check_ignored_claim(tender)

    def set_lot_values_unsuccessful(self, bids, lot_id):
        for bid in bids or "":
            for lot_value in bid.get("lotValues", ""):
                if lot_value["relatedLot"] == lot_id:
                    self.set_object_status(lot_value, "unsuccessful")

    @classmethod
    def count_bids_number(cls, tender):
        count = 0
        for bid in tender.get("bids", ""):
            if bid.get("status", "active") in cls.active_bid_statuses:
                count += 1
        return count

    @classmethod
    def count_lot_bids_number(cls, tender, lot_id):
        count = 0
        for bid in tender.get("bids", ""):
            if bid.get("status", "active") in cls.active_bid_statuses:
                for lot_value in bid.get("lotValues", ""):
                    if (
                        get_lot_value_status(lot_value, bid) in cls.active_bid_statuses
                        and lot_value["relatedLot"] == lot_id
                    ):
                        count += 1
                        break  # proceed to the next bid check
        return count

    @staticmethod
    def check_skip_award_complaint_period():
        tender = get_tender()
        return tender.get("config", {}).get("hasAwardComplaints") is False

    # awarded
    def check_tender_lot_status(self, tender):
        if any(self.is_blocking_complaint(i) and i.get("relatedLot") is None for i in tender.get("complaints", "")):
            return

        awarding_order_enabled = tender["config"]["hasAwardingOrder"]
        now = get_request_now().isoformat()
        for lot in tender["lots"]:
            if lot["status"] != "active":
                continue

            lot_awards = [i for i in tender.get("awards", "") if i["lotID"] == lot["id"]]
            if not lot_awards:
                continue

            last_award = lot_awards[-1]
            awards_statuses = {award["status"] for award in lot_awards}
            pending_complaints = any(
                self.is_blocking_complaint(i) and i.get("relatedLot") == lot["id"] for i in tender.get("complaints", "")
            )
            pending_awards_complaints = any(
                [self.is_blocking_complaint(i) for a in lot_awards for i in a.get("complaints", "")]
            )
            stand_still_ends = self.get_award_stand_still_ends(lot_awards)
            stand_still_end = max(stand_still_ends) if stand_still_ends else now
            in_stand_still = now < stand_still_end
            skip_award_complaint_period = self.check_skip_award_complaint_period()
            if pending_complaints or pending_awards_complaints or (in_stand_still and not skip_award_complaint_period):
                continue

            elif awarding_is_unsuccessful(lot_awards):
                LOGGER.info(
                    f"Switched lot {lot['id']} of tender {tender['_id']} to unsuccessful",
                    extra=context_unpack(
                        get_request(),
                        {"MESSAGE_ID": "switched_lot_unsuccessful"},
                        {"LOT_ID": lot["id"]},
                    ),
                )
                self.set_object_status(lot, "unsuccessful")
                continue

            elif any(
                [
                    (awarding_order_enabled and last_award["status"] == "active"),
                    (awarding_order_enabled is False and awards_statuses.intersection({"active"})),
                ]
            ):
                if "agreements" in tender and "status" in tender["agreements"][0]:
                    # tender produces agreements (cfaua)
                    active_contracts = [agreement["status"] == "active" for agreement in tender["agreements"]]
                else:
                    # tender produces contracts (other)
                    if awarding_order_enabled is False:
                        award_ids = {award["id"] for award in lot_awards if award["status"] == "active"}
                    else:
                        award_ids = {last_award["id"]}
                    active_contracts = [
                        contract["status"] == "active" and contract["awardID"] in award_ids
                        for contract in tender.get("contracts", "")
                    ]

                if any(active_contracts):
                    LOGGER.info(
                        f"Switched lot {lot['id']} of tender {tender['_id']} to complete",
                        extra=context_unpack(
                            get_request(),
                            {"MESSAGE_ID": "switched_lot_complete"},
                            {"LOT_ID": lot["id"]},
                        ),
                    )
                    self.set_object_status(lot, "complete")

    def has_unanswered_tender_complaints(self, tender):
        if not self.tendering_end_waits_for_unanswered:
            return False
        lots = tender.get("lots")
        if lots:
            active_lots = tuple(lot["id"] for lot in lots if lot["status"] == "active")
            result = any(
                self.is_blocking_tender_complaint(i)
                for i in tender.get("complaints", "")
                if not i.get("relatedLot") or i["relatedLot"] in active_lots
            )
        else:
            result = any(self.is_blocking_tender_complaint(i) for i in tender.get("complaints", ""))
        return result

    def has_unanswered_tender_questions(self, tender):
        if not self.tendering_end_waits_for_unanswered:
            return False
        lots = tender.get("lots")
        if lots:
            active_lots = tuple(lot["id"] for lot in lots if lot["status"] == "active")
            active_items = tuple(
                i["id"] for i in tender.get("items", "") if not i.get("relatedLot") or i["relatedLot"] in active_lots
            )
            result = any(
                not i.get("answer")
                for i in tender.get("questions", "")
                if i["questionOf"] == "tender"
                or i["questionOf"] == "lot"
                and i["relatedItem"] in active_lots
                or i["questionOf"] == "item"
                and i["relatedItem"] in active_items
            )
        else:
            result = any(not i.get("answer") for i in tender.get("questions", ""))
        return result

    def remove_all_auction_periods(self, tender):
        self.remove_auction_period(tender)
        for lot in tender.get("lots", ""):
            self.remove_auction_period(lot)

    def set_contracts_cancelled(self, tender, lot_id=None):
        contracts = tender.get("contracts", tuple())
        if lot_id:
            awards_ids = [i["id"] for i in tender.get("awards", "") if i["lotID"] == lot_id]
            contracts = [i for i in contracts if i["awardID"] in awards_ids]

        contracts_cancelled = []
        for contract in contracts:
            if contract["status"] not in ("active", "cancelled"):
                contracts_cancelled.append(contract)
                self.set_object_status(contract, "cancelled")
        if contracts_cancelled:
            append_contracts_cancelled(get_request(), contracts_cancelled)

    @staticmethod
    def remove_auction_period(obj):
        auction_period = obj.get("auctionPeriod")
        if auction_period and "endDate" not in auction_period:
            del obj["auctionPeriod"]

    def calc_tender_values(self, tender: dict) -> None:
        self.calc_tender_guarantee(tender)
        if tender.get("procurementMethodType") == ProcurementMethodType.ESCO:
            self.calc_tender_min_value(tender)
        else:
            self.calc_tender_value(tender)

    def calc_tender_value(self, tender: dict) -> None:
        if self.tender_value_from_lots_without_tender_value:  # cfaselectionua
            if not all(i.get("value") for i in tender.get("lots", "")):
                return
            tender["value"] = {
                "amount": float(sum(to_decimal(i["value"]["amount"]) for i in tender["lots"])),
                "currency": tender["lots"][0]["value"]["currency"],
                "valueAddedTaxIncluded": tender["lots"][0]["value"]["valueAddedTaxIncluded"],
            }
            return
        if not tender.get("lots") or not tender.get("value"):
            return

        tender["value"] = {
            "currency": tender["value"]["currency"],
            "valueAddedTaxIncluded": tender["value"]["valueAddedTaxIncluded"],
        }

        lot_values = [
            i["value"]["amount"]
            for i in tender.get("lots", "")
            if i.get("value") and i["value"].get("amount") is not None
        ]

        # If hasValueEstimation is False, lot values could not be passed at all, so we don't need to add them.
        # 0 is legit for lot value amount if hasValueEstimation is False, so if user passed 0 as lot value amount - it
        # should be displayed.
        if lot_values:
            tender["value"]["amount"] = float(sum(to_decimal(i) for i in lot_values))

    @staticmethod
    def calc_tender_guarantee(tender: dict) -> None:
        if not tender.get("lots"):
            return
        amounts = [i["guarantee"]["amount"] for i in tender.get("lots", "") if i.get("guarantee")]
        if not amounts:
            return
        guarantee = {"amount": float(sum(to_decimal(i) for i in amounts))}
        lots_currency = [i["guarantee"]["currency"] for i in tender["lots"] if i.get("guarantee")]
        guarantee["currency"] = lots_currency[0] if lots_currency else None
        if tender.get("guarantee"):
            guarantee["currency"] = tender["guarantee"]["currency"]
        tender["guarantee"] = guarantee

    @staticmethod
    def calc_tender_min_value(tender: dict) -> None:
        has_value_estimation = tender["config"]["hasValueEstimation"]

        if not tender.get("lots") or not tender.get("minValue"):
            return

        tender["minValue"] = {
            "currency": tender["minValue"]["currency"],
            "valueAddedTaxIncluded": tender["minValue"]["valueAddedTaxIncluded"],
        }
        lot_values = [
            i["minValue"]["amount"]
            for i in tender.get("lots", "")
            if i.get("minValue") and i["minValue"].get("amount") is not None
        ]

        if not has_value_estimation:
            if lot_values:
                tender["minValue"]["amount"] = float(sum(to_decimal(i) for i in lot_values))
        else:
            tender["minValue"]["amount"] = float(sum(to_decimal(i) for i in lot_values))

    def calc_bids_values(self, tender):
        bids = tender.get("bids", "")

        for bid in bids:
            bid_status = bid.get("status", "active")
            if bid_status not in ["active", "pending"]:
                # do not fill values for bid that has never passed active.tendering
                # we use the fact of missing initialValue as marker for bid that should not be billed in billing
                continue
            if bid.get("lotValues", ""):
                for lot_value in bid["lotValues"]:
                    lot_value_status = get_lot_value_status(lot_value, bid)
                    if lot_value_status not in ["active", "pending"]:
                        # do not fill values for lot value that has never passed active.tendering
                        # we use the fact of missing initialValue as marker for bid that should not be billed in billing
                        continue
                    lot_id = lot_value["relatedLot"]
                    self.calc_bid_values(tender, bid, lot_value, lot_id)
            else:
                self.calc_bid_values(tender, bid, bid)

    def calc_bid_values(self, tender: dict, bid: dict, value_container: dict, lot_id: str = None) -> dict | None:
        initial_value = value_container.get("value", {})
        if initial_value:
            value_container["initialValue"] = initial_value

        if self.tender_weighted_value_pre_calculation:
            weighted_value = self.calc_weighted_value(tender, bid, value_container, lot_id)
            if weighted_value:
                value_container["weightedValue"] = weighted_value

    @staticmethod
    def calc_qualification_period(tender, start_date):
        if tender["config"]["hasPrequalification"] is False:
            return
        qualification_duration = tender["config"]["qualificationDuration"]
        if qualification_duration > 0:
            end_date = calculate_tender_full_date(
                start_date,
                timedelta(days=qualification_duration),
                tender=tender,
                working_days=True,
            )
            if "qualificationPeriod" not in tender:
                tender["qualificationPeriod"] = {}
            tender["qualificationPeriod"].update(
                {
                    "startDate": start_date.isoformat(),
                    "endDate": end_date.isoformat(),
                }
            )
