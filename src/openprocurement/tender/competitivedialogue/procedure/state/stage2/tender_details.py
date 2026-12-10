from openprocurement.api.auth import AccreditationLevel, AccreditationPermission
from openprocurement.api.constants_env import (
    REQUIRED_DELIVERY_AND_FINANCING_MILESTONES_VALIDATION_FROM,
)
from openprocurement.api.utils import raise_operation_error
from openprocurement.tender.competitivedialogue.constants import (
    CD_FEATURES_MAX_SUM,
    CD_STAGE_2_EU_DEFAULT_CONFIG,
    CD_STAGE_2_UA_DEFAULT_CONFIG,
    CD_TENDERING_EXTRA_PERIOD,
)
from openprocurement.tender.competitivedialogue.procedure.models.tender import (
    CDStage2EUPatchTender,
    CDStage2EUPostTender,
    CDStage2EUTender,
    CDStage2UAPatchTender,
    CDStage2UAPostTender,
    CDStage2UATender,
)
from openprocurement.tender.core.constants import EU_REQUIRED_MULTILINGUAL_FIELDS
from openprocurement.tender.core.procedure.models.auction import DecimalAuctionLotResults, DecimalAuctionResults
from openprocurement.tender.core.procedure.models.award import Award
from openprocurement.tender.core.procedure.state.tender import TenderState
from openprocurement.tender.core.procedure.state.tender_details import TenderDetailsMixin
from openprocurement.tender.core.procedure.utils import tender_created_after


class CDStage2EUTenderDetailsState(TenderDetailsMixin, TenderState):
    auction_results_model = DecimalAuctionResults
    auction_lot_results_model = DecimalAuctionLotResults
    award_class = Award
    post_data_model = CDStage2EUPostTender
    patch_data_model = CDStage2EUPatchTender
    data_model = CDStage2EUTender

    tender_create_accreditation_check = False
    tender_create_accreditations = (AccreditationPermission.ACCR_COMPETITIVE,)
    tender_central_accreditations = (AccreditationPermission.ACCR_COMPETITIVE, AccreditationLevel.ACCR_5)
    tender_transfer_accreditations = (AccreditationLevel.ACCR_3, AccreditationLevel.ACCR_5)

    required_multilingual_fields = EU_REQUIRED_MULTILINGUAL_FIELDS
    procuring_entity_available_language_default = "uk"
    # stage2 is created by the bot with kindDetails of stage1 (absent for stage1 created before the release)
    kind_details_inherited = True
    tender_period_extra = CD_TENDERING_EXTRA_PERIOD
    tender_config_default = CD_STAGE_2_EU_DEFAULT_CONFIG
    tender_patch_owner_check_exempt_roles = ("Administrator", "admins")
    tender_patch_allowed_statuses = (
        "draft.stage2",
        "active.tendering",
        "active.pre-qualification",  # state class only allows status change (pre-qualification.stand-still)
        "active.pre-qualification.stand-still",
    )
    items_zero_quantity_check = False
    guarantee_criterion_check_skipped_for_administrator = True
    features_max_weight = CD_FEATURES_MAX_SUM
    items_unit_required = False
    items_quantity_required = False
    milestones_required = False
    milestones_delivery_financing_required_on_post = False
    items_classification_id_check = False
    main_procurement_category_choices = ("services", "works")
    main_procurement_category_required = False
    award_criteria_lcc_features_check = False
    notice_doc_required_check = False
    related_lot_in_items_check = False
    # lots are copied from the stage 1 tender and can't be changed
    lot_operations_forbidden = True
    contract_template_name_patch_statuses = ("draft",)
    watch_value_meta_changes_enabled = False
    item_profile_category_check_on_post = False
    # the stage 2 tender is validated while the stage 1 tender (hasAuction=False) is the request context
    minimal_step_regardless_of_auction = True
    criterion_owner_exempt_roles = ("Administrator", "admins")

    def validate_tender_patch_request(self):
        role = self.request.authenticated_role
        if role not in self.tender_patch_owner_check_exempt_roles:
            self.validate_item_owner("tender")
        if role != "Administrator":
            self.validate_tender_patch_allowed()
        self.validate_patch_input_data(self.get_tender_patch_data_model())
        if role != "Administrator":
            self.validate_patch_fields_allowed()
        self.validate_patch_data_simple(self.get_data_model(), "tender")

    def validate_patch_fields_allowed(self):
        changes = self.request.validated["data"]
        tender = self.request.validated["tender"]

        status = tender["status"]
        patchable_fields_by_status = {
            "draft.stage2": {"tenderPeriod", "complaintPeriod", "items", "mainProcurementCategory", "status"},
            "active.tendering": {"tenderPeriod", "complaintPeriod", "items"},
        }
        if tender_created_after(REQUIRED_DELIVERY_AND_FINANCING_MILESTONES_VALIDATION_FROM):
            patchable_fields_by_status["draft.stage2"].add("milestones")

        if status in patchable_fields_by_status:
            for f in changes:
                if f not in patchable_fields_by_status[status] and tender.get(f) != changes[f]:
                    raise_operation_error(
                        self.request,
                        "Field change's not allowed",
                        location="body",
                        name=f,
                        status=422,
                    )

            items = changes.get("items")
            if items:
                before_items = tender["items"]
                if len(items) != len(before_items):
                    raise_operation_error(
                        self.request,
                        "List size change's not allowed",
                        location="body",
                        name="items",
                    )

                item_public_fields = {"deliveryDate", "profile", "category"}
                for a, b in zip(items, before_items):
                    for f in a:
                        if f not in item_public_fields and a[f] != b.get(f):
                            raise_operation_error(
                                self.request,
                                "Field change's not allowed",
                                location="body",
                                name=f"items.{f}",
                                status=422,
                            )


class CDStage2UATenderDetailsState(CDStage2EUTenderDetailsState):
    post_data_model = CDStage2UAPostTender
    patch_data_model = CDStage2UAPatchTender
    data_model = CDStage2UATender

    tender_config_default = CD_STAGE_2_UA_DEFAULT_CONFIG
    required_multilingual_fields = {}
    procuring_entity_available_language_default = None
