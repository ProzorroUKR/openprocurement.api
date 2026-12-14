import logging
from collections import defaultdict
from decimal import Decimal

from openprocurement.api.auth import AccreditationLevel
from openprocurement.api.constants import ProcurementMethodType
from openprocurement.api.constants_env import (
    BID_ITEMS_PRODUCT_REQUIRED_FROM,
    BID_UNIT_VALIDATION_FROM,
    ITEM_QUANTITY_REQUIRED_FROM,
    ITEMS_UNIT_VALUE_AMOUNT_VALIDATION_FROM,
    RELEASE_ECRITERIA_ARTICLE_17,
)
from openprocurement.api.context import get_request_now
from openprocurement.api.procedure.context import get_object, get_tender
from openprocurement.api.procedure.errors import REQUIRED_MESSAGE, ValidationError
from openprocurement.api.procedure.state.base import BaseState
from openprocurement.api.procedure.utils import to_decimal
from openprocurement.api.procedure.validation import validate_field_change
from openprocurement.api.procedure.value_types import TYPEMAP
from openprocurement.api.utils import (
    error_handler,
    get_root_tender,
    get_tender_product,
    raise_operation_error,
)
from openprocurement.tender.core.constants import BID_LOTVALUES_VALIDATION_FROM
from openprocurement.tender.core.procedure.context import get_request
from openprocurement.tender.core.procedure.models.bid import (
    AdministratorPatchBid,
    Bid,
    PatchBid,
    PatchQualificationBid,
    PostBid,
)
from openprocurement.tender.core.procedure.state.req_response import (
    BidRequirementResponsesRulesMixin,
)
from openprocurement.tender.core.procedure.state.utils import DocumentsRelatedItemRulesMixin
from openprocurement.tender.core.procedure.utils import (
    equals_decimal_and_corrupted,
    get_supplier_contract,
    is_bid_items_required,
    prepare_shortlisted_firms_bid_keys,
    prepare_shortlisted_firms_keys,
    tender_created_after,
    tender_created_before,
    validate_allowed_field_change_in_list,
)
from openprocurement.tender.core.procedure.validation import (
    validate_doc_type_quantity,
    validate_doc_type_required,
    validate_econtract_fields_bid,
    validate_items_required_fields,
    validate_items_unit_amount,
    validate_lotvalue_value,
    validate_related_lot,
    validate_required_fields,
)

logger = logging.getLogger(__name__)


class BidState(BidRequirementResponsesRulesMixin, DocumentsRelatedItemRulesMixin, BaseState):
    post_data_model = PostBid
    patch_data_model = PatchBid
    patch_qualification_data_model = PatchQualificationBid
    patch_administrator_data_model = AdministratorPatchBid
    data_model = Bid

    bid_create_accreditations: tuple = (AccreditationLevel.ACCR_4,)

    # bids can't be viewed in these tender statuses (None = active.tendering, and active.auction for
    # procedures without pre-qualification); cfaselectionua: active.tendering only
    bid_view_forbidden_tender_statuses: tuple | None = None
    # a bid in the legacy "deleted" status can't be updated (belowThreshold / requestForProposal: not checked)
    bid_patch_deleted_check = True
    # competitiveDialogue stage 2: only shortlisted firms may create bids
    bid_post_shortlisted_firms_check = False
    items_unit_value_required_for_funders = False
    items_product_required = False
    bid_patch_qualification_tender_statuses = ("active.qualification", "active.pre-qualification")
    item_patch_fields_during_qualification = {
        "items": ("unit.value.amount",),
        "requirementResponses": None,
        "subcontractingDetails": None,
        "tenderers": ("signerInfo",),
        "lotValues": ("subcontractingDetails",),
    }
    item_unit_amount_check = True
    # selfEligible: required before RELEASE_ECRITERIA_ARTICLE_17 and rogue after it (default),
    # defense procedures: always required, never rogue
    self_eligible_required = True
    self_eligible_rogue_after_ecriteria = True
    # openuadefense bids have no requirementResponses
    requirement_responses_allowed = True
    # competitiveDialogue stage 1 bids have no value / parameters
    bid_value_allowed = True
    bid_parameters_allowed = True
    # open-family procedures don't validate the value of a draft bid on patch
    draft_bid_value_check = True
    # bid items quantity (former BaseItem.validate_quantity, UNIT_PRICE_REQUIRED_FROM)
    bid_items_quantity_required = True
    # cfaselectionua: the agreement is a full copy inside the tender (tender.agreements[0]) and is checked on patch too
    bid_agreement_from_tender = False
    bid_agreement_check_on_patch = False
    # default: amount, arma: amountPercentage
    bid_value_amount_field = "amount"

    @property
    def check_all_exist_tender_items(self):
        return is_bid_items_required()

    def status_up(self, before, after, data):
        if before in ("draft", "invalid") and after == "pending":
            self.validate_proposal_doc_required(data)
            self.validate_rrs_to_product_rrs(data)

        super().status_up(before, after, data)

    def on_post(self, data):
        self.validate_bid_value_fields(data)
        self.validate_bid_lot_values_fields(data)
        self.validate_bid_parameters_fields(data)
        for name in ("documents", "financialDocuments", "eligibilityDocuments", "qualificationDocuments"):
            self.validate_documents_related_item(data.get(name), name=name)
        now = get_request_now().isoformat()
        data["date"] = now
        self.validate_bid_data(data, on_post=True)
        if self.bid_post_shortlisted_firms_check:
            self.validate_shortlisted_firms_bid(data)
        self.validate_self_eligible(data)
        self.validate_requirement_responses_allowed(data)
        self.validate_requirement_responses_change({}, data)
        self.validate_bid_fields_allowed(data)
        self.validate_bid_items_quantity_required(data)
        self.validate_items_required_field(data)
        self.validate_bid_econtract_fields(data)
        self.validate_bid_unit_value(data)
        self.validate_status(data)
        self.validate_bid_vs_agreement(data)
        self.validate_items_id(data)
        self.validate_items_unit(data)
        self.validate_items_quantity(data)
        self.validate_items_quantity_against_tender({}, data)
        self.validate_items_related_product(data, {})
        self.validate_proposal_docs(data)

        lot_values = data.get("lotValues")
        if lot_values:  # TODO: move to post model as serializible
            for lot_value in lot_values:
                lot_value["date"] = now

        super().on_post(data)

    def on_patch(self, before, after):
        self.validate_bid_value_fields(after)
        self.validate_bid_lot_values_fields(after)
        self.validate_bid_parameters_fields(after)
        if self.bid_agreement_check_on_patch:
            self.validate_bid_vs_agreement(after)
        self.validate_bid_data(after)
        self.validate_self_eligible(after)
        self.validate_requirement_responses_allowed(after)
        self.validate_requirement_responses_change(before, after)
        self.validate_bid_fields_allowed(after)
        self.validate_bid_items_quantity_required(after)
        self.validate_items_required_field(after)
        self.validate_bid_econtract_fields(after)
        self.lot_values_patch_keep_unchange(after, before)
        self.validate_patch_bid_fields_during_qualification(before, after)
        self.validate_bid_unit_value(after, before)
        self.validate_status_change(before, after)
        self.update_date_for_new_lot_values(after, before)
        self.validate_items_id(after)
        self.validate_items_unit(after)
        self.validate_items_quantity(after)
        self.validate_items_quantity_against_tender(before, after)
        self.validate_items_related_product(after, before)
        self.validate_proposal_docs(after, before)
        self.invalidate_pending_bid_after_patch(after, before)
        super().on_patch(before, after)

    # bid prefixed: the bid state is combined with the states of its nested objects (requirement responses,
    # evidences), the generic get_*_data_model methods must return their models there
    def get_bid_post_data_model(self):
        return self.post_data_model

    def get_bid_patch_data_model(self):
        if self.request.authenticated_role == "Administrator":
            return self.patch_administrator_data_model
        if get_tender().get("status", "") in self.bid_patch_qualification_tender_statuses:
            return self.patch_qualification_data_model
        return self.patch_data_model

    def get_bid_data_model(self):
        return self.data_model

    def validate_bid_get_request(self):
        if "bid" in self.request.validated and self.is_item_owner("bid"):
            return
        self.validate_bid_view_allowed()

    def validate_bid_post_request(self):
        self.validate_accreditation_level(levels=self.bid_create_accreditations, item="bid", operation="creation")
        self.validate_bid_operation_allowed()
        self.validate_input_data(self.get_bid_post_data_model())
        self.validate_data_documents(route_key="bid_id", uid_key="id")

    def validate_bid_patch_request(self):
        if self.request.authenticated_role != "Administrator":
            self.validate_item_owner("bid")
        if self.bid_patch_deleted_check:
            self.validate_bid_not_deleted()
        if not self.bid_allowed_by_qualification_milestone_24():
            self.validate_bid_operation_allowed()
        self.validate_patch_input_data(self.get_bid_patch_data_model())
        self.validate_patch_data_simple(
            self.get_bid_data_model(), "bid", context={"root": get_root_tender(self.request)}
        )

    def validate_bid_delete_request(self):
        if self.request.authenticated_role != "Administrator":
            self.validate_item_owner("bid")
        self.validate_bid_operation_allowed()

    def validate_bid_view_allowed(self):
        tender = get_tender()
        forbidden_tender_statuses = self.bid_view_forbidden_tender_statuses
        if forbidden_tender_statuses is None:
            if tender["config"].get("hasPrequalification"):
                forbidden_tender_statuses = ("active.tendering",)
            else:
                forbidden_tender_statuses = ("active.tendering", "active.auction")
        if tender["status"] in forbidden_tender_statuses:
            raise_operation_error(
                self.request,
                "Can't view {} in current ({}) tender status".format(
                    "bid" if self.request.matchdict.get("bid_id") else "bids", tender["status"]
                ),
            )

    def validate_bid_operation_allowed(self):
        """The bid can be added / updated / deleted only in active.tendering and during the tenderPeriod"""
        request = self.request
        tender = get_tender()
        if request.method in ("PUT", "PATCH"):
            operation, operation_done = "update", "updated"
        elif request.method == "POST":
            operation, operation_done = "add", "added"
        else:
            operation, operation_done = "delete", "deleted"
        if tender["status"] != "active.tendering":
            raise_operation_error(request, f"Can't {operation} bid in current ({tender['status']}) tender status")
        tender_period = tender.get("tenderPeriod", {})
        now = get_request_now().isoformat()
        if (
            tender_period.get("startDate")
            and now < tender_period.get("startDate")
            or now > tender_period.get("endDate", "")  # TODO: may "endDate" be missed ?
        ):
            raise_operation_error(
                request,
                "Bid can be {} only during the tendering period: from ({}) to ({}).".format(
                    operation_done,
                    tender_period.get("startDate"),
                    tender_period.get("endDate"),
                ),
            )

    def validate_bid_not_deleted(self):
        if self.request.validated["bid"]["status"] == "deleted":
            raise_operation_error(self.request, "Can't update bid in (deleted) status")

    def bid_allowed_by_qualification_milestone_24(self):
        """An active 24 hours milestone of the pending award / qualification of the bid allows to update the bid"""
        now = get_request_now().isoformat()
        tender = get_tender()
        bid_id = self.request.validated["bid"]["id"]
        if "qualifications" in tender:  # for procedures with pre-qualification
            qualifications = [q for q in tender["qualifications"] if q["status"] == "pending" and q["bidID"] == bid_id]
        else:
            qualifications = [q for q in tender.get("awards", "") if q["status"] == "pending" and q["bid_id"] == bid_id]
        for q in qualifications:
            for milestone in q.get("milestones", ""):
                if milestone["code"] == "24h" and milestone["date"] <= now <= milestone["dueDate"]:
                    return True
        return False

    def validate_shortlisted_firms_bid(self, bid):
        tender = get_tender()
        firm_keys = prepare_shortlisted_firms_keys(tender.get("shortlistedFirms") or "")
        bid_keys = prepare_shortlisted_firms_bid_keys(bid)
        if not (bid_keys <= firm_keys):
            raise_operation_error(self.request, "Firm can't create bid")

    def validate_bid_data(self, data, on_post=False):
        """
        former model validators of CommonBid (value, lotValues, parameters): the rules depend on the tender,
        their errors are reported together as the model did
        """
        errors = []
        for name, messages in (
            ("value", self.validate_bid_value(data, on_post)),
            ("lotValues", self.validate_bid_lot_values(data)),
            ("parameters", self.validate_bid_parameters(data)),
        ):
            if messages:
                errors.append((name, messages))
        if errors:
            for name, messages in errors:
                self.request.errors.add("body", name, messages)
            self.request.errors.status = 422
            raise error_handler(self.request)

    # former validators of the bid nested models (value, lotValues, parameters): the rules depend on the tender;
    # a list error holds the failed items only, as the models reported it

    def validate_bid_value_fields(self, data):
        if errors := self.get_bid_value_errors(get_tender(), data.get("value")):
            raise_operation_error(self.request, errors, status=422, name="value")

    def validate_bid_lot_values_fields(self, data):
        tender = get_tender()
        errors = [e for e in (self.get_bid_lot_value_errors(tender, i) for i in data.get("lotValues") or "") if e]
        if errors:
            raise_operation_error(self.request, errors, status=422, name="lotValues")

    def validate_bid_parameters_fields(self, data):
        tender = get_tender()
        errors = [e for e in (self.get_bid_parameter_errors(tender, i) for i in data.get("parameters") or "") if e]
        if errors:
            raise_operation_error(self.request, errors, status=422, name="parameters")

    def get_bid_value_errors(self, tender, value) -> dict:
        """errors of the value fields (esco: yearlyPaymentsPercentage)"""
        return {}

    def get_bid_lot_value_errors(self, tender, lot_value) -> dict:
        errors = {}
        if "relatedLot" in lot_value:
            try:
                validate_related_lot(tender, lot_value["relatedLot"])
            except ValidationError as e:
                errors["relatedLot"] = e.messages
        for name in ("value", "initialValue"):
            if name in lot_value and (value_errors := self.get_bid_value_errors(tender, lot_value[name])):
                errors[name] = value_errors
        if "value" in lot_value and "value" not in errors:
            try:
                self.validate_bid_lot_value_against_lot(tender, lot_value)
            except ValidationError as e:
                errors["value"] = e.messages
        return errors

    def validate_bid_lot_value_against_lot(self, tender, lot_value):
        """the value of a lot proposal is checked against the lot value"""
        validate_lotvalue_value(tender, lot_value.get("relatedLot"), lot_value["value"])

    def get_bid_parameter_errors(self, tender, parameter) -> dict:
        errors = {}
        features = tender.get("features", "")
        code = parameter.get("code")
        if code is not None and not any(i["code"] == code for i in features):
            errors["code"] = ["code should be one of feature code."]
        value = parameter.get("value")
        if value is not None:
            for feature in features:
                if feature["code"] == code and not any(
                    self.is_bid_parameter_value_allowed(value, e["value"]) for e in feature["enum"]
                ):
                    errors["value"] = ["value should be one of feature value."]
        return errors

    def is_bid_parameter_value_allowed(self, value, feature_value):
        return float(feature_value) == value

    def validate_bid_value(self, data, on_post=False) -> list:
        """former CommonBid.validate_value: the value of a bid is checked against the tender value"""
        if not self.bid_value_allowed:
            return []  # the field is rogue (validate_bid_fields_allowed)
        if not on_post and not self.draft_bid_value_check and data.get("status") == "draft":
            return []
        try:
            self.validate_bid_value_against_tender(get_tender(), data.get("value"))
        except ValidationError as e:
            return e.messages
        return []

    def validate_bid_value_against_tender(self, tender, value):
        if tender.get("lots"):
            if value:
                raise ValidationError("value should be posted for each lot of bid")
        else:
            tender_value = tender.get("value")
            if not value:
                raise ValidationError("This field is required.")
            config = tender["config"]
            if config.get("valueCurrencyEquality"):
                if tender_value["currency"] != value["currency"]:
                    raise ValidationError("currency of bid should be identical to currency of value of tender")
                if config.get("hasValueRestriction") and to_decimal(tender_value["amount"]) < to_decimal(
                    value["amount"]
                ):
                    raise ValidationError("value of bid should be less than value of tender")
            if tender_value["valueAddedTaxIncluded"] != value["valueAddedTaxIncluded"]:
                raise ValidationError(
                    "valueAddedTaxIncluded of bid should be identical to valueAddedTaxIncluded of value of tender"
                )

    def validate_bid_lot_values(self, data) -> list:
        """former CommonBid.validate_lotValues: a proposal for every lot of the bid, one per lot"""
        lot_values = data.get("lotValues")
        tender = get_tender()
        if tender.get("lots") and not lot_values:
            return ["This field is required."]
        if tender_created_after(BID_LOTVALUES_VALIDATION_FROM) and lot_values:
            lots = [i["relatedLot"] for i in lot_values]
            if len(lots) != len(set(lots)):
                return ["bids don't allow duplicated proposals"]
        return []

    def validate_bid_parameters(self, data) -> list:
        """former CommonBid.validate_parameters: a parameter for every feature of the bid lots"""
        if not self.bid_parameters_allowed:
            return []  # the field is rogue (validate_bid_fields_allowed)
        lot_values = data.get("lotValues") or ""
        tender = get_tender()
        parameters = data.get("parameters") or []
        if tender.get("lots"):
            lots = [i["relatedLot"] for i in lot_values]
            items = [i["id"] for i in tender.get("items", "") if i.get("relatedLot") in lots]
            codes = {
                i["code"]: [x["value"] for x in i["enum"]]
                for i in tender.get("features", "")
                if i["featureOf"] == "tenderer"
                or i["featureOf"] == "lot"
                and i["relatedItem"] in lots
                or i["featureOf"] == "item"
                and i["relatedItem"] in items
            }
            if {i["code"] for i in parameters} != set(codes):
                return ["All features parameters is required."]
        elif not parameters and tender.get("features"):
            return ["This field is required."]
        elif {i["code"] for i in parameters} != {i["code"] for i in tender.get("features", "")}:
            return ["All features parameters is required."]
        return []

    def validate_bid_items_quantity_required(self, data):
        if self.bid_items_quantity_required:
            validate_items_required_fields(self.request, data.get("items"), unit=False, quantity=True)

    def validate_self_eligible(self, data):
        value = data.get("selfEligible")
        if self.self_eligible_rogue_after_ecriteria and tender_created_after(RELEASE_ECRITERIA_ARTICLE_17):
            if value is not None:
                raise_operation_error(self.request, ["Rogue field."], status=422, name="selfEligible")
        elif self.self_eligible_required and value is None:
            raise_operation_error(self.request, ["This field is required."], status=422, name="selfEligible")

    def validate_bid_fields_allowed(self, data):
        for field, allowed in (("value", self.bid_value_allowed), ("parameters", self.bid_parameters_allowed)):
            if not allowed and data.get(field) is not None:
                raise_operation_error(self.request, "Rogue field", status=422, name=field)

    def validate_requirement_responses_allowed(self, data):
        if not self.requirement_responses_allowed and data.get("requirementResponses") is not None:
            raise_operation_error(self.request, ["Rogue field."], status=422, name="requirementResponses")

    def raise_items_error(self, message):
        raise_operation_error(
            self.request,
            message,
            status=422,
            location="body",
            name="items",
        )

    def validate_bid_unit_value(self, data, before=None):
        before = before or {}
        tender = get_tender()
        tender_items_id = {}
        tender_lot_id = {}

        tender_items = tender.get("items", [])
        bid_items = data.get("items", [])
        bid_value = data.get("value")
        lot_values = data.get("lotValues")

        # Build helper dictionaries for multi-lot validation
        if lot_values:
            # Mlti-lot
            tender_lot_id = {}
            for tender_item in tender_items:
                related_lot = tender_item.get("relatedLot")
                if related_lot:
                    tender_lot_id[tender_item["id"]] = related_lot

            items_unit_value_amount = defaultdict(lambda: [])
            lot_values_by_id = {}
            for lot_value in lot_values:
                related_lot_id = lot_value["relatedLot"]
                item_ids_for_lot = set()
                for tender_item in tender_items:
                    if tender_item.get("relatedLot") == related_lot_id:
                        item_ids_for_lot.add(tender_item["id"])
                tender_items_id[related_lot_id] = item_ids_for_lot
                lot_values_by_id[related_lot_id] = lot_value
        else:
            # No-lot
            items_unit_value_amount = []

        # Check bid items presence
        items_unit_value_required = self.items_unit_value_required_for_funders and tender.get("funders")
        if not bid_items:
            # Validate required
            if items_unit_value_required:
                self.raise_items_error("items is required for tender with funders")
            # Or skip
            return

        # Validate items unit value
        for item in bid_items:
            value = item.get("unit", {}).get("value")

            # Check if item unit value is present
            if not value:
                # Validate required
                if items_unit_value_required:
                    self.raise_items_error("items.unit.value is required for tender with funders")
                # Or skip
                continue

            # Validate vat included
            if tender_created_after(ITEMS_UNIT_VALUE_AMOUNT_VALIDATION_FROM):
                # New behavior, vat included is required to be False
                if value.get("valueAddedTaxIncluded"):
                    self.raise_items_error(
                        "valueAddedTaxIncluded of bid unit should be False",
                    )
            else:
                # Old behavior
                if lot_values:
                    # Mlti-lot
                    lot_id = tender_lot_id.get(item["id"])
                    lot_value = lot_values_by_id.get(lot_id)
                    if lot_value and lot_value.get("value"):
                        lot_value_vat_included = lot_value["value"].get("valueAddedTaxIncluded")
                        if lot_value_vat_included is not None and lot_value_vat_included != value.get(
                            "valueAddedTaxIncluded"
                        ):
                            self.raise_items_error(
                                "valueAddedTaxIncluded of bid unit should be identical "
                                "to valueAddedTaxIncluded of bid lotValues",
                            )
                elif bid_value:
                    # No-lot
                    bid_value_vat_included = bid_value.get("valueAddedTaxIncluded")
                    if bid_value_vat_included is not None and bid_value_vat_included != value.get(
                        "valueAddedTaxIncluded"
                    ):
                        self.raise_items_error(
                            "valueAddedTaxIncluded of bid unit should be identical "
                            "to valueAddedTaxIncluded of bid value",
                        )

            # Validate currency
            if lot_values:
                # Mlti-lot
                lot_id = tender_lot_id.get(item["id"])
                lot_value = lot_values_by_id.get(lot_id)
                if lot_value and lot_value.get("value"):
                    lot_value_currency = lot_value.get("value", {}).get("currency")
                    if lot_value_currency is not None and value.get("currency") != lot_value_currency:
                        self.raise_items_error(
                            "currency of bid unit should be identical to currency of bid lotValues",
                        )
            elif bid_value:
                # No-lot
                bid_value_currency = bid_value.get("currency")
                if bid_value_currency is not None and value.get("currency") != bid_value_currency:
                    self.raise_items_error(
                        "currency of bid unit should be identical to currency of bid value",
                    )

            # Validate quantity
            if item.get("quantity") is not None:
                if item["quantity"] == 0 and item["unit"]["value"]["amount"] != 0:
                    self.raise_items_error("Item.unit.value.amount should be updated to 0 if item.quantity equal to 0")

                # Calculate items unit value amount
                if lot_values:
                    # Mlti-lot
                    for lot_id, items_ids in tender_items_id.items():
                        if item["id"] in items_ids:
                            unit_value_amount = to_decimal(item["quantity"]) * to_decimal(
                                item["unit"]["value"]["amount"]
                            )
                            items_unit_value_amount[lot_id].append(unit_value_amount)
                            break
                else:
                    # No-lot
                    unit_value_amount = to_decimal(item["quantity"]) * to_decimal(item["unit"]["value"]["amount"])
                    items_unit_value_amount.append(unit_value_amount)

        # Validate items unit value amount only when the bid is transitioning into pending
        # (covers both activation on patch and a bid posted directly as pending); other patches
        # (e.g. 24h qualification corrections) may leave the amount temporarily inconsistent
        is_activation = data.get("status") == "pending" and before.get("status") != "pending"
        if self.item_unit_amount_check and is_activation:
            if lot_values:
                for lot_id, amounts in items_unit_value_amount.items():
                    validate_items_unit_amount(amounts, lot_values_by_id[lot_id], obj_name="bid.lotValues")
            else:
                validate_items_unit_amount(items_unit_value_amount, data, obj_name="bid")

    def validate_items_quantity(self, data):
        if tender_created_before(ITEM_QUANTITY_REQUIRED_FROM):
            return

        tender = get_tender()
        tender_items_id = {}

        tender_items = tender.get("items", [])
        bid_items = data.get("items", [])
        lot_values = data.get("lotValues")

        # Build helper dictionaries for multi-lot validation
        if lot_values:
            # Mlti-lot
            items_with_quantity = defaultdict(lambda: [])
            for lot_value in lot_values:
                related_lot_id = lot_value["relatedLot"]
                item_ids_for_lot = set()
                for tender_item in tender_items:
                    if tender_item.get("relatedLot") == related_lot_id:
                        item_ids_for_lot.add(tender_item["id"])
                tender_items_id[related_lot_id] = item_ids_for_lot
        else:
            # No-lot
            items_with_quantity = []

        if not bid_items:
            return

        # Validate items quantity
        for item in bid_items:
            if lot_values:
                # Mlti-lot
                for lot_id, items_ids in tender_items_id.items():
                    if item["id"] in items_ids:
                        items_with_quantity.setdefault(lot_id, [])
                        if item.get("quantity") not in (None, 0):
                            items_with_quantity[lot_id].append(item)
            else:
                # No-lot
                if item.get("quantity") not in (None, 0):
                    items_with_quantity.append(item)

        if not items_with_quantity:
            self.raise_items_error("At least one item should be with not empty quantity")

        if lot_values:
            for lot_id, items_ids in items_with_quantity.items():
                if not items_ids:
                    self.raise_items_error(f"At least one item should be with not empty quantity for lot {lot_id}")

    def validate_items_unit(self, after):
        if not tender_created_after(BID_UNIT_VALIDATION_FROM):
            return

        tender_items_by_id = {i["id"]: i for i in get_tender().get("items", []) if i.get("unit")}

        for bid_item in after.get("items", []):
            tender_item = tender_items_by_id.get(bid_item.get("id"))
            if tender_item is None:
                continue

            bid_unit = bid_item.get("unit")
            if not bid_unit:
                self.raise_items_error(f"bid item.unit is required for item {bid_item['id']}")

            bid_code = bid_unit.get("code")
            tender_code = tender_item["unit"].get("code")
            if bid_code != tender_code:
                self.raise_items_error(
                    f"bid item.unit.code ({bid_code}) should be equal to "
                    f"tender item.unit.code ({tender_code}) for item {bid_item['id']}"
                )

    def validate_items_quantity_against_tender(self, before, after):
        if after.get("status") != "pending":
            return
        if "status" in before and before.get("status") not in ("draft", "invalid"):
            return

        tender_items_by_id = {i["id"]: i for i in get_tender().get("items", []) if i.get("id")}
        tender_src = get_object("tender_src") or {}
        has_multi_sourcing = tender_src.get("config", {}).get("hasMultiSourcing")

        for bid_item in after.get("items", []):
            tender_item = tender_items_by_id.get(bid_item.get("id"))
            if tender_item is None:
                continue

            bid_qty = bid_item.get("quantity")
            tender_qty = tender_item.get("quantity")
            if bid_qty is not None and tender_qty is not None:
                if has_multi_sourcing:
                    if bid_qty > tender_qty:
                        self.raise_items_error(
                            f"bid item.quantity ({bid_qty}) should be less than or equal to "
                            f"tender item.quantity ({tender_qty}) for item {bid_item['id']}"
                        )
                else:
                    if bid_qty != tender_qty:
                        self.raise_items_error(
                            f"bid item.quantity ({bid_qty}) should be equal to "
                            f"tender item.quantity ({tender_qty}) for item {bid_item['id']}"
                        )

            bid_unit_code = (bid_item.get("unit") or {}).get("code")
            tender_unit_code = (tender_item.get("unit") or {}).get("code")
            if bid_unit_code and tender_unit_code and bid_unit_code != tender_unit_code:
                self.raise_items_error(
                    f"bid item.unit.code ({bid_unit_code!r}) should be equal to "
                    f"tender item.unit.code ({tender_unit_code!r}) for item {bid_item['id']}"
                )

    def validate_proposal_doc_required(self, bid):
        if bid["tenderers"][0].get("identifier", {}).get("scheme") == "UA-EDR":
            validate_doc_type_required(
                bid.get("documents", []),
                document_type="proposal",
                document_of="tender",
                after_date=bid.get("submissionDate"),
            )
        now = get_request_now().isoformat()
        bid["submissionDate"] = bid["date"] = now
        for lot_value in bid.get("lotValues", []):
            lot_value["date"] = now

    def validate_proposal_docs(self, data, before=None):
        for key in (
            "documents",
            "financialDocuments",
            "eligibilityDocuments",
            "qualificationDocuments",
        ):
            documents = data.get(key, [])
            if before is None or before and len(before.get(key, [])) != len(documents):
                validate_doc_type_quantity(documents, document_type="proposal", obj_name="bid")

    def invalidate_pending_bid_after_patch(self, after, before):
        if (
            self.request.authenticated_role == "Administrator"
            or get_tender().get("status") in self.bid_patch_qualification_tender_statuses
        ):
            return
        if before.get("status") == after.get("status") == "pending" and before != after:
            after["status"] = "invalid"

    def update_date_for_new_lot_values(self, after, before):
        now = get_request_now().isoformat()
        for after_lot in after.get("lotValues") or []:
            for before_lot in before.get("lotValues") or []:
                if before_lot["relatedLot"] == after_lot["relatedLot"]:
                    after_lot["date"] = before_lot.get("date", now)
                    break
            else:  # lotValue has been just added
                after_lot["date"] = get_request_now().isoformat()

    def validate_status_change(self, before, after):
        if self.request.authenticated_role == "Administrator":
            return

        allowed_status = "pending"
        status_before = before.get("status")
        status_after = after.get("status")
        if status_before != status_after and status_after != allowed_status:
            self.request.errors.add(
                "body",
                "bid",
                "Can't update bid to ({}) status".format(status_after),
            )
            self.request.errors.status = 403
            raise error_handler(self.request)

    def validate_status(self, data):
        allowed_statuses = ("draft", "pending")
        status = data.get("status")
        if status not in allowed_statuses:
            self.request.errors.add(
                "body",
                "bid",
                "Bid can be added only with status: {}".format(allowed_statuses),
            )
            self.request.errors.status = 403
            raise error_handler(self.request)
        if status == "pending":
            self.validate_proposal_doc_required(data)
            self.validate_rrs_to_product_rrs(data)

    def validate_bid_vs_agreement(self, data):
        tender = get_tender()

        if self.bid_agreement_from_tender:
            # cfaselectionua has agreements full copy in tender.agreements
            self.validate_bid_with_contract(data, tender["agreements"][0])
            return

        if not tender["config"]["hasPreSelectionAgreement"]:
            return

        agreement = get_object("agreement")

        self.validate_bid_with_contract(data, agreement)

    def validate_bid_with_contract(self, data, agreement):
        supplier_contract = get_supplier_contract(
            agreement["contracts"],
            data["tenderers"],
        )

        if not supplier_contract:
            raise_operation_error(self.request, "Bid is not a member of agreement")

        field = self.bid_value_amount_field
        if (
            data.get("lotValues")
            and supplier_contract.get("value")
            and Decimal(data["lotValues"][0]["value"][field]) > Decimal(supplier_contract["value"][field])
        ):
            raise_operation_error(
                self.request,
                f"Bid value.{field} can't be greater than contract value.{field}.",
            )

        if data.get("parameters") and agreement.get("frameworkID") is None:  # validate only for CFASelection
            contract_parameters = {p["code"]: p["value"] for p in supplier_contract.get("parameters", "")}
            for p in data["parameters"]:
                code = p["code"]
                if code not in contract_parameters or not equals_decimal_and_corrupted(
                    Decimal(p["value"]), contract_parameters[code]
                ):
                    raise_operation_error(self.request, "Can't post inconsistent bid")

    def validate_items_id(self, after: dict) -> None:
        tender_items = self.request.validated["tender"].get("items", [])
        lot_values = after.get("lotValues")
        bid_items = after.get("items", [])

        if lot_values:
            # Mlti-lot
            lot_ids = {lot_value["relatedLot"] for lot_value in lot_values}
            tender_items_id = {item["id"] for item in tender_items if item.get("relatedLot") in lot_ids}
        else:
            # No-lot
            tender_items_id = {i["id"] for i in tender_items}

        bid_items_id = {i["id"] for i in bid_items}

        if bid_items_id - tender_items_id:
            raise_operation_error(
                self.request,
                f"Bid items ids should be on tender items ids{' for current lot' if lot_values else ''}",
                status=422,
            )

        check_all_tender_items = self.check_all_exist_tender_items or (
            self.items_unit_value_required_for_funders and self.request.validated["tender"].get("funders")
        )

        if check_all_tender_items and tender_items_id - bid_items_id:
            raise_operation_error(
                self.request,
                f"Bid items ids should include all tender items ids{' for current lot' if lot_values else ''}",
                status=422,
            )

    def validate_items_required_field(self, after: dict):
        tender = self.request.validated["tender"]
        tender_items = {item["id"]: item for item in tender.get("items", [])}
        bid_items = {item["id"]: item for item in after.get("items", [])}

        if not is_bid_items_required() or not tender_items:
            return

        if tender_items and not bid_items:
            self.raise_items_error(REQUIRED_MESSAGE)

        item_required_fields = {
            "description": True,
            "unit": {
                "name": True,
                "code": True,
            },
            "quantity": True,
        }
        if tender["procurementMethodType"] == ProcurementMethodType.ESCO:
            item_required_fields = {
                "description": True,
                "unit": {
                    "__required__": False,
                    "name": True,
                    "code": True,
                },
            }

        for item_id, item in bid_items.items():
            # product is required for tender item with category
            if (
                tender_created_after(BID_ITEMS_PRODUCT_REQUIRED_FROM)
                and self.items_product_required
                and (tender_item := tender_items.get(item_id))
            ):
                item_required_fields["product"] = bool(tender_item.get("category"))
            validate_required_fields(self.request, item, item_required_fields, name="items")

    def validate_items_related_product(self, after: dict, before: dict) -> None:
        after_items_rps = {item["id"]: item.get("product", "") for item in after.get("items", "")}
        before_items_rps = {item["id"]: item.get("product", "") for item in before.get("items", "")}

        for item_id, after_rp in after_items_rps.items():
            if after_rp:
                if not (before_rp := before_items_rps.get(item_id)) or before_rp != after_rp:
                    item_category = None
                    for item in self.request.validated["tender"].get("items", []):
                        if item["id"] == item_id:
                            item_category = item.get("category")
                    get_tender_product(get_request(), after_rp, ("active",), item_category)

    def lot_values_patch_keep_unchange(self, after: dict, before: dict):
        fields_keep_unchanged = ("weightedValue", "date", "status")

        after_lot_values = after.get("lotValues", [])
        before_lot_values = before.get("lotValues", [])

        for lot_values in zip(after_lot_values, before_lot_values):
            for field in fields_keep_unchanged:
                if lot_values[0].get(field) != lot_values[1].get(field):
                    if not lot_values[1].get(field):
                        lot_values[0].pop(field, None)
                    else:
                        lot_values[0][field] = lot_values[1][field]

    def validate_bid_econtract_fields(self, bid):
        tender = self.request.validated["tender"]
        validate_econtract_fields_bid(self.request, tender, bid)

    def validate_patch_bid_fields_during_qualification(self, before, after):
        if get_tender().get("status") not in self.bid_patch_qualification_tender_statuses:
            return

        for field_name in after.keys():
            validate_field_change(before, after, field_name, self.item_patch_fields_during_qualification.keys(), "bid")
            if allowed_nested_fields := self.item_patch_fields_during_qualification.get(field_name):
                validate_allowed_field_change_in_list(
                    before,
                    after,
                    field_name=field_name,
                    nested_field_names=allowed_nested_fields,
                )

    def validate_rrs_to_product_rrs(self, data: dict) -> None:
        """
        Every product-related response must correspond - by requirement title - to a response
        declared on the product the bid item references, with values matching exactly.
        """
        bid_item_products = {item["id"]: item["product"] for item in data.get("items") or [] if item.get("product")}
        if not bid_item_products:
            return

        tender = get_tender()
        requirement_index = {
            req["id"]: (criterion.get("relatedItem"), req["title"], req["dataType"])
            for criterion in tender.get("criteria") or []
            for group in criterion.get("requirementGroups") or []
            for req in group.get("requirements") or []
        }

        for response in data.get("requirementResponses") or []:
            requirement_id = (response.get("requirement") or {}).get("id")
            item_id, title, data_type = requirement_index.get(requirement_id, (None, None, None))
            product_id = bid_item_products.get(item_id)
            if not product_id:
                continue

            product = get_tender_product(get_request(), product_id)

            datatype = TYPEMAP[data_type]
            product_rr = next(
                (rr for rr in product.get("requirementResponses") or [] if rr.get("requirement") == title),
                None,
            )
            if product_rr is None:
                self._raise_rr_to_product_error(f'Requirement "{title}" response not found in related product')
            elif self._rr_response_values(response, datatype) != self._rr_response_values(product_rr, datatype):
                self._raise_rr_to_product_error(
                    f'Requirement "{title}" response does not match related product response'
                )

    def _rr_response_values(self, rr: dict, datatype) -> set:
        value = rr.get("value")
        raw = [value] if value is not None else (rr.get("values") or [])
        return {datatype(v) for v in raw}

    def _raise_rr_to_product_error(self, message: str) -> None:
        raise_operation_error(
            self.request,
            message,
            status=422,
            location="body",
            name="requirementResponses",
        )
