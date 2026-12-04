from logging import getLogger

from openprocurement.api.constants import ProcurementMethodType
from openprocurement.api.context import get_request_now
from openprocurement.api.procedure.context import get_tender
from openprocurement.api.utils import raise_operation_error
from openprocurement.tender.core.constants import (
    PROCURING_ENTITY_EVIDENCE_DOCUMENT_RULES,
    QUALIFICATION_ACTIVATION_BLOCKING_CRITERIA,
)
from openprocurement.tender.core.procedure.models.qualification import PatchQualification, Qualification
from openprocurement.tender.core.procedure.state.rejection_reason import (
    RejectionReasonsMixin,
)
from openprocurement.tender.core.procedure.state.req_response import (
    QualificationRequirementResponsesRulesMixin,
)
from openprocurement.tender.core.procedure.state.tender import TenderState

LOGGER = getLogger(__name__)


class QualificationState(RejectionReasonsMixin, QualificationRequirementResponsesRulesMixin, TenderState):
    patch_data_model = PatchQualification
    data_model = Qualification

    # the qualification is rejected with the rejection reasons (rejectionReasons) if the procedure has them:
    # for the reasons on the bidder (tenderer) only
    rejection_reasons_obj_name = "qualification"
    rejection_reason_types = ("tenderer",)
    # the state is shared by all the procedures with qualifications,
    # so the procedures with the rejection reasons are listed here
    rejection_reasons_procurement_method_types: tuple = (ProcurementMethodType.OPEN_TENDERING,)

    @property
    def rejection_reasons_enabled(self):
        return get_tender()["procurementMethodType"] in self.rejection_reasons_procurement_method_types

    def validate_qualification_patch_request(self):
        if self.request.authenticated_role != "admins":
            self.validate_item_owner("tender")
        self.validate_patch_input_data(self.get_patch_data_model())
        self.validate_rejection_reasons_allowed()
        self.validate_patch_data(self.get_data_model(), "qualification")
        self.set_rejection_reasons_details()

    def validate_qualification_lot_id(self, qualification):
        """a qualification of a multilot tender is related to one of its lots (checked when lotID is passed, as the model did)"""
        lots = get_tender().get("lots")
        if not lots or "lotID" not in qualification:
            return
        lot_id = qualification.get("lotID")
        if not lot_id:
            raise_operation_error(self.request, ["This field is required."], status=422, name="lotID")
        if lot_id not in {lot["id"] for lot in lots if lot}:
            raise_operation_error(self.request, ["lotID should be one of lots"], status=422, name="lotID")

    def set_bid_status(self, bid_id, status, lot_id=None):
        tender = get_tender()
        if lot_id:
            for bid in tender["bids"]:
                if bid["id"] == bid_id:
                    for lotValue in bid["lotValues"]:
                        if lotValue["relatedLot"] == lot_id:
                            self.set_object_status(lotValue, status)
                            if status in ["active", "pending"]:
                                bid["status"] = status
                            self.pull_up_bid_status(tender, bid)
                            return bid
        for bid in tender["bids"]:
            if bid["id"] == bid_id:
                bid["status"] = status
                return bid

    @staticmethod
    def pull_up_bid_status(tender, bid):
        lots = tender.get("lots", "")
        if lots:
            lot_values = bid.get("lotValues")
            if not lot_values:
                bid["status"] = "invalid"

            active_lots = {lot["id"] for lot in lots if lot["status"] in ("active", "complete")}
            lot_values_statuses = {lv["status"] for lv in lot_values if lv["relatedLot"] in active_lots}
            if "pending" in lot_values_statuses:
                bid["status"] = "pending"

            elif "active" in lot_values_statuses:
                bid["status"] = "active"
            else:
                bid["status"] = "unsuccessful"

    def validate_qualification_patch_allowed(self, before):
        tender_status = get_tender()["status"]
        if tender_status != "active.pre-qualification":
            raise_operation_error(
                self.request, f"Can't update qualification in current ({tender_status}) tender status"
            )
        if before["status"] == "cancelled":
            raise_operation_error(self.request, "Can't update qualification in current cancelled qualification status")

    def qualification_on_patch(self, before, qualification):
        self.validate_rejection_reasons(before, qualification)
        self.validate_qualification_lot_id(qualification)
        self.validate_requirement_responses_change(before, qualification)
        self.validate_status_change_before_milestone_due_date(before, qualification)
        tender = get_tender()
        self.validate_cancellation_blocks(self.request, tender, lot_id=qualification.get("lotID"))
        if before["status"] != qualification["status"]:
            self.validate_activation_blocking_responses(qualification)
            self.qualification_status_up(before["status"], qualification["status"], qualification)
        elif before["status"] != "pending":
            raise_operation_error(self.request, "Can't update qualification status")

    def qualification_status_up(self, before, after, qualification):
        qualification["date"] = get_request_now().isoformat()
        bid_id = qualification["bidID"]
        lot_id = qualification.get("lotID")
        if before != "pending" and after != "cancelled":
            raise_operation_error(self.request, "Can't update qualification status")
        if after == "active":
            # approve related bid
            self.set_bid_status(bid_id, "active", lot_id)
        elif after == "unsuccessful":
            # cancel related bid
            self.set_bid_status(bid_id, "unsuccessful", lot_id)
        elif after == "cancelled":
            tender = get_tender()
            # return bid to initial status
            bid = self.set_bid_status(bid_id, "pending", lot_id)
            # generate new qualification for related bid
            ids = self.prepare_qualifications(tender, bids=[bid], lot_id=lot_id)
            self.request.response.headers["Location"] = self.request.route_url(
                "Tender Qualification",
                tender_id=tender["_id"],
                qualification_id=ids[0],
            )


class Law4888QualificationState(QualificationState):
    evidence_document_rules = PROCURING_ENTITY_EVIDENCE_DOCUMENT_RULES
    activation_blocking_criteria = QUALIFICATION_ACTIVATION_BLOCKING_CRITERIA
