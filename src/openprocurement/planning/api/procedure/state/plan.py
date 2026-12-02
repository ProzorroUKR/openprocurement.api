from copy import deepcopy
from itertools import chain

from dateorro import calc_working_datetime

from openprocurement.api.auth import AccreditationLevel
from openprocurement.api.constants import (
    KATOTTG_SCHEME,
    KPK_SCHEME,
    KPKV_UK_SCHEME,
    TKPKMB_SCHEME,
    ProcurementMethodType,
)
from openprocurement.api.constants_env import (
    BUDGET_BREAKDOWN_REQUIRED_FROM,
    PLAN_ADDRESS_KIND_REQUIRED_FROM,
    PLAN_BUYERS_REQUIRED_FROM,
    RELEASE_SIMPLE_DEFENSE_FROM,
    TENDER_ITEMS_DIFFERENT_CPV_FROM,
    UKRAINE_FACILITY_CLASSIFICATIONS_REQUIRED_FROM,
)
from openprocurement.api.context import get_request, get_request_now
from openprocurement.api.dictionaries import get_kpk
from openprocurement.api.procedure.errors import REQUIRED_MESSAGE
from openprocurement.api.procedure.kind_details import (
    get_kind_details_errors,
    is_kind_details_required,
)
from openprocurement.api.procedure.models.organization import ProcuringEntityKind
from openprocurement.api.procedure.state.base import BaseState
from openprocurement.api.procedure.utils import (
    is_obj_const_active,
    to_decimal,
    validate_funders_match_plan_programs,
)
from openprocurement.api.procedure.validation import (
    validate_items_classifications_prefixes,
)
from openprocurement.api.utils import error_handler, raise_operation_error
from openprocurement.planning.api.constants import (
    CENTRAL_PROCUREMENT_IDENTIFIER_ID,
    MILESTONE_ACTIVE_STATUSES,
    MULTI_YEAR_BUDGET_MAX_YEARS,
    MULTI_YEAR_BUDGET_PROCEDURES,
    PROCEDURES,
    PROCURING_ENTITY_STANDSTILL,
    MilestoneStatus,
)
from openprocurement.planning.api.procedure.models.plan import PatchPlan, Plan, PostPlan
from openprocurement.planning.api.procedure.models.tender import PreValidationTender
from openprocurement.tender.core.constants import FIRST_STAGE_PROCUREMENT_TYPES
from openprocurement.tender.core.procedure.models.tender_base import MainProcurementCategory
from openprocurement.tender.core.procedure.utils import dt_from_iso, tender_created_after
from openprocurement.tender.core.procedure.validation import (
    validate_procurement_method_type_allowed_by_law_4888,
)


class PlanState(BaseState):
    post_data_model = PostPlan
    patch_data_model = PatchPlan
    data_model = Plan

    plan_create_accreditations: tuple = (
        AccreditationLevel.ACCR_1,
        AccreditationLevel.ACCR_3,
        AccreditationLevel.ACCR_5,
    )

    # roles that may update a plan without being its owner
    plan_patch_owner_exempt_roles: tuple = ("Administrator",)

    # --- request validation (called from the views) ---

    def validate_plan_post_request(self):
        self.validate_input_data(self.get_post_data_model())
        self.validate_accreditation_level(
            levels=self.plan_create_accreditations,
            item="plan",
            operation="creation",
            source="data",
        )
        self.validate_data_documents(route_key="plan_id")

    def validate_plan_patch_request(self):
        if self.request.authenticated_role not in self.plan_patch_owner_exempt_roles:
            self.validate_item_owner("plan")
        self.validate_patch_input_data(self.get_patch_data_model())
        self.validate_patch_data_simple(self.get_data_model(), item_name="plan")

    def validate_plan_tender_post_request(self):
        # only the fields the plan rules need, the tender itself is validated by the tender view
        self.validate_input_data(PreValidationTender)

    # --- hooks ---

    def status_up(self, before, after, data):
        super().status_up(before, after, data)

    def always(self, data):
        super().always(data)

    def on_post(self, data):
        self.validate_plan_status(data)
        self.validate_plan_procuring_entity(data)
        self.validate_plan_tender(data)
        self.validate_plan_budget(data)
        self.validate_plan_buyers(data)
        self.validate_on_post(data)
        self._switch_status({}, data)
        self._update_rationale_date(data)
        data["datePublished"] = get_request_now().isoformat()
        super().on_post(data)

    def on_patch(self, before, after):
        # a plan change through the milestones / tenders endpoints that doesn't touch the fields isn't rechecked
        if before.get("status") != after.get("status") or before.get("cancellation") != after.get("cancellation"):
            self.validate_plan_status(after)
        if before.get("procuringEntity") != after.get("procuringEntity"):
            self.validate_plan_procuring_entity(after, before)
        if before.get("tender") != after.get("tender"):
            self.validate_plan_tender(after)
        if before.get("budget") != after.get("budget") or before.get("tender") != after.get("tender"):
            self.validate_plan_budget(after)
        if before.get("buyers") != after.get("buyers"):
            self.validate_plan_buyers(after, before)
        self.validate_on_patch(before, after)
        self._check_field_change_events(before, after)
        self._switch_status(before, after)
        self._update_rationale_date(after, before)
        super().on_patch(before, after)

    def validate_plan_status(self, plan):
        status = plan.get("status")
        if status == "cancelled":
            cancellation = plan.get("cancellation")
            if not cancellation or cancellation.get("status") != "active":
                raise_operation_error(
                    self.request, ["An active cancellation object is required"], status=422, name="status"
                )
        elif status == "complete" and not plan.get("tender_id"):
            method = plan["tender"].get("procurementMethodType")
            if method not in (
                ProcurementMethodType.BELOW_THRESHOLD,
                ProcurementMethodType.REQUEST_FOR_PROPOSAL,
                ProcurementMethodType.REPORTING,
                "",
            ):
                raise_operation_error(
                    self.request,
                    ["Can't complete plan with '{}' tender.procurementMethodType".format(method)],
                    status=422,
                    name="status",
                )

    def validate_plan_procuring_entity(self, plan, before=None):
        procuring_entity = plan.get("procuringEntity")
        errors = {
            **self.organization_kind_details_errors(plan, procuring_entity, (before or {}).get("procuringEntity")),
            **self.organization_required_fields_errors(plan, procuring_entity),
        }
        if errors:
            raise_operation_error(self.request, errors, status=422, name="procuringEntity")

    def validate_plan_buyers(self, plan, before=None):
        buyers = plan.get("buyers")
        if not buyers:
            if is_obj_const_active(plan, PLAN_BUYERS_REQUIRED_FROM):
                raise_operation_error(self.request, ["This field is required."], status=422, name="buyers")
            return
        before_buyers = {buyer.get("id"): buyer for buyer in (before or {}).get("buyers") or []}
        errors = [
            {
                **self.organization_kind_details_errors(plan, buyer, before_buyers.get(buyer.get("id"))),
                **self.organization_required_fields_errors(plan, buyer),
            }
            for buyer in buyers
        ]
        if any(errors):
            raise_operation_error(self.request, errors, status=422, name="buyers")

    @staticmethod
    def organization_kind_details_errors(plan, organization, before_organization=None) -> dict:
        """kindDetails of the procuring entity / buyers (see openprocurement.api.procedure.kind_details)"""
        return get_kind_details_errors(
            organization,
            before=before_organization,
            required=is_kind_details_required(plan),
        )

    @staticmethod
    def organization_required_fields_errors(plan, organization) -> dict:
        """address and kind of the procuring entity / buyers are required for the plans created after the constant"""
        if not organization or not is_obj_const_active(plan, PLAN_ADDRESS_KIND_REQUIRED_FROM):
            return {}
        return {field: [REQUIRED_MESSAGE] for field in ("address", "kind") if not organization.get(field)}

    def validate_plan_tender(self, plan):
        tender = plan.get("tender") or {}
        method = tender.get("procurementMethod")
        if is_obj_const_active(plan, PLAN_ADDRESS_KIND_REQUIRED_FROM) and method == "":
            procurement_method_types = ("centralizedProcurement",)
        else:
            procurement_method_types = PROCEDURES[method]
        if tender.get("procurementMethodType") not in procurement_method_types:
            raise_operation_error(
                self.request,
                {"procurementMethodType": ["Value must be one of {!r}.".format(procurement_method_types)]},
                status=422,
                name="tender",
            )

    def validate_plan_budget(self, plan):
        budget = plan.get("budget")
        method_type = plan["tender"]["procurementMethodType"]

        def error(message):
            raise_operation_error(self.request, [message], status=422, name="budget")

        if not budget:
            error("This field is required.")
        if is_obj_const_active(plan, BUDGET_BREAKDOWN_REQUIRED_FROM) and not budget.get("breakdown"):
            error("Breakdown field is required.")
        if period := budget.get("period"):
            start_date, end_date = dt_from_iso(period["startDate"]), dt_from_iso(period["endDate"])
            if method_type in MULTI_YEAR_BUDGET_PROCEDURES:
                if end_date.year - start_date.year > MULTI_YEAR_BUDGET_MAX_YEARS:
                    error(
                        "Period startDate and endDate must be within {} budget years for {}.".format(
                            MULTI_YEAR_BUDGET_MAX_YEARS + 1, method_type
                        )
                    )
            elif end_date.year != start_date.year:
                error("Period startDate and endDate must be within one year for {}.".format(method_type))
        if method_type != ProcurementMethodType.ESCO and (breakdown := budget.get("breakdown")):
            amounts = [to_decimal(i["value"]["amount"]) for i in breakdown]
            if sum(amounts) > to_decimal(budget["amount"]):
                error("Sum of the breakdown values amounts can't be greater than budget amount")

    def _update_rationale_date(self, after, before=None):
        before = before or {}
        if "rationale" in after:
            if after["rationale"].get("description") != before.get("rationale", {}).get("description"):
                after["rationale"]["date"] = get_request_now().isoformat()
            else:
                after["rationale"]["date"] = before.get("rationale", {}).get("date", get_request_now().isoformat())

    def plan_tender_on_post(self, plan, tender):
        self.plan_tender_validate_on_post(plan, tender)

    def tender_plan_on_post(self, plan, tender):
        self.tender_plan_validate_on_post(plan, tender)
        plan["tender_id"] = tender["_id"]
        plan["status"] = "complete"

    def validate_on_post(self, data):
        self._validate_plan_availability(data)
        self._validate_tender_procurement_method_type(data)
        self.validate_required_breakdown_classifications(data)

    def validate_on_patch(self, before, after):
        self._validate_plan_changes_in_terminated(before, after)
        self._validate_plan_procurement_method_type_update(before, after)
        self._validate_plan_status_update(before, after)
        self._validate_plan_with_tender(before, after)
        self._validate_tender_procurement_method_type(after)

        # It requests КПК of Dictionaries API, so it's rechecked only with the budget it's about:
        # POST /plans/{id}/tenders gets here when the tender is already created,
        # a failure of the API (502) would leave the tender without its plan
        if before.get("budget") != after.get("budget"):
            self.validate_required_breakdown_classifications(after)

    def plan_tender_validate_on_post(self, plan, tender):
        self._validate_plan_scheduled(plan)
        self._validate_plan_has_not_tender(plan)
        self._validate_tender_data(tender)
        self._validate_tender_plan_procurement_method_type(tender, plan)
        self._validate_tender_matches_plan(tender, plan)
        self._validate_plan_budget_breakdown(plan)
        self._validate_tender_funder_matches_plan_program(plan, tender)

    def tender_plan_validate_on_post(self, plan, tender):
        self._validate_procurement_kind_is_central(plan, tender)
        self._validate_tender_in_draft(plan, tender)
        self._validate_plan_not_terminated(plan)
        self._validate_plan_has_not_tender(plan)
        self._validate_plan_budget_breakdown(plan)
        self._validate_tender_data(tender)
        self._validate_tender_matches_plan(tender, plan)
        self._validate_tender_funder_matches_plan_program(plan, tender)

    def _check_field_change_events(self, before, after):
        src_identifier = before["procuringEntity"]["identifier"]
        identifier = after["procuringEntity"]["identifier"]
        if src_identifier["scheme"] != identifier["scheme"] or src_identifier["id"] != identifier["id"]:
            if any(m["status"] in MILESTONE_ACTIVE_STATUSES for m in before.get("milestones", "")):
                standstill_end = calc_working_datetime(get_request_now(), PROCURING_ENTITY_STANDSTILL)
                if standstill_end.isoformat() > after["tender"]["tenderPeriod"]["startDate"]:
                    raise_operation_error(
                        self.request,
                        "Can't update procuringEntity later than {} business days before tenderPeriod.StartDate".format(
                            PROCURING_ENTITY_STANDSTILL.days
                        ),
                    )
                # invalidate active milestones and update milestone.dateModified
                for m in after["milestones"]:
                    if m["status"] in MILESTONE_ACTIVE_STATUSES:
                        m["status"] = MilestoneStatus.INVALID
                        m["dateModified"] = get_request_now().isoformat()

    def _switch_status(self, before, after):
        if after.get("cancellation") and after["cancellation"]["status"] == "active":
            self.set_object_status(after, "cancelled", update_date=False)
        elif after.get("tender_id") is not None:
            self.set_object_status(after, "complete", update_date=False)

    def _validate_plan_availability(self, data):
        procurement_method_type = data.get("tender", {}).get("procurementMethodType", "")
        now = get_request_now()
        if (
            now >= RELEASE_SIMPLE_DEFENSE_FROM
            and procurement_method_type == ProcurementMethodType.ABOVE_THRESHOLD_UA_DEFENSE
        ) or (now < RELEASE_SIMPLE_DEFENSE_FROM and procurement_method_type == ProcurementMethodType.SIMPLE_DEFENSE):
            raise_operation_error(
                get_request(),
                "procedure with procurementMethodType = {} is not available".format(
                    procurement_method_type,
                ),
            )
        validate_procurement_method_type_allowed_by_law_4888(procurement_method_type, item="plan")

    def _validate_tender_procurement_method_type(self, data):
        procedures = deepcopy(PROCEDURES)
        if get_request_now() >= PLAN_ADDRESS_KIND_REQUIRED_FROM:
            procedures[""] = ("centralizedProcurement",)
        procurement_method_types = list(chain(*procedures.values()))
        procurement_method_types_without_above_threshold_ua_defense = list(
            x
            for x in procurement_method_types
            if x not in (ProcurementMethodType.ABOVE_THRESHOLD_UA_DEFENSE, ProcurementMethodType.SIMPLE_DEFENSE)
        )
        kind_allows_procurement_method_type_mapping = {
            ProcuringEntityKind.DEFENSE: procurement_method_types,
            ProcuringEntityKind.GENERAL: procurement_method_types_without_above_threshold_ua_defense,
            ProcuringEntityKind.SPECIAL: procurement_method_types_without_above_threshold_ua_defense,
            ProcuringEntityKind.CENTRAL: procurement_method_types_without_above_threshold_ua_defense,
            ProcuringEntityKind.AUTHORITY: procurement_method_types_without_above_threshold_ua_defense,
            ProcuringEntityKind.SOCIAL: procurement_method_types_without_above_threshold_ua_defense,
            ProcuringEntityKind.OTHER: [
                ProcurementMethodType.BELOW_THRESHOLD,
                ProcurementMethodType.REPORTING,
                ProcurementMethodType.PRICE_QUOTATION,
                ProcurementMethodType.REQUEST_FOR_PROPOSAL,
                ProcurementMethodType.ESCO,
            ],
        }

        kind = data.get("procuringEntity", {}).get("kind", "")
        tender_procurement_method_type = data.get("tender", {}).get("procurementMethodType", "")
        allowed_procurement_method_types = kind_allows_procurement_method_type_mapping.get(kind)
        if allowed_procurement_method_types and get_request_now() >= PLAN_ADDRESS_KIND_REQUIRED_FROM:
            if tender_procurement_method_type not in allowed_procurement_method_types:
                request = get_request()
                request.errors.add(
                    "body",
                    "kind",
                    "procuringEntity with {kind} kind cannot publish this type of procedure. "
                    "Procurement method types allowed for this kind: {methods}.".format(
                        kind=kind, methods=", ".join(allowed_procurement_method_types)
                    ),
                )
                request.errors.status = 403

    def _validate_plan_not_terminated(self, before):
        status = before.get("status")
        if status in ("cancelled", "complete"):
            request = get_request()
            request.errors.add("body", "status", "Can't update plan in '{}' status".format(status))
            request.errors.status = 422
            raise error_handler(request)

    def _validate_plan_changes_in_terminated(self, before, after):
        status = before.get("status")
        allowed_keys = ("rationale",)
        if status in ("cancelled", "complete"):
            all_keys = set(before.keys()) | set(after.keys())
            keys_to_compare = all_keys - set(allowed_keys)

            for key in keys_to_compare:
                if before.get(key) != after.get(key):
                    raise_operation_error(
                        get_request(),
                        "Can't update {} in {} status".format(key, status),
                    )

    def _validate_plan_procurement_method_type_update(self, before, after):
        new_pmt = after.get("tender", {}).get("procurementMethodType", "")
        current_pmt = before["tender"]["procurementMethodType"]
        now = get_request_now()

        if current_pmt != new_pmt:
            validate_procurement_method_type_allowed_by_law_4888(new_pmt, item="plan")

        if current_pmt != new_pmt and (
            now < RELEASE_SIMPLE_DEFENSE_FROM
            and new_pmt == ProcurementMethodType.SIMPLE_DEFENSE
            or now > RELEASE_SIMPLE_DEFENSE_FROM
            and new_pmt == ProcurementMethodType.ABOVE_THRESHOLD_UA_DEFENSE
        ):
            request = get_request()
            request.errors.add(
                "body",
                "tender",
                "Plan tender.procurementMethodType can not be changed from '{}' to '{}'".format(current_pmt, new_pmt),
            )
            request.errors.status = 422
            raise error_handler(request)

    def _validate_plan_status_update(self, before, after):
        status = before.get("status")
        if after.get("status") == "draft" and status != after.get("status"):
            request = get_request()
            request.errors.add("body", "status", "Plan status can not be changed back to 'draft'")
            request.errors.status = 422
            raise error_handler(request)

    def _validate_plan_with_tender(self, before, after):
        # we need this because of the plans created before the statuses release
        if before.get("tender_id") and not before.get("status"):
            names = []
            if before.get("procuringEntity") != after.get("procuringEntity"):
                names.append("procuringEntity")
            before_breakdown = before.get("budget", {}).get("breakdown")
            after_breakdown = after.get("budget", {}).get("breakdown")
            if before_breakdown != after_breakdown:
                names.append("budget.breakdown")
            request = get_request()
            for name in names:
                request.errors.add(
                    "body",
                    name,
                    "Changing this field is not allowed after tender creation",
                )
            if request.errors:
                request.errors.status = 422
                raise error_handler(request)

    def _validate_tender_funder_matches_plan_program(self, plan, tender):
        validate_funders_match_plan_programs(self.request, tender, [plan])

    def _validate_plan_scheduled(self, plan):
        status = plan.get("status")
        if status and status != "scheduled":
            request = get_request()
            request.errors.add(
                "body",
                "status",
                "Can't create tender in '{}' plan status".format(status),
            )
            request.errors.status = 422
            raise error_handler(request)

    def _validate_plan_has_not_tender(self, plan):
        if plan.get("tender_id"):
            request = get_request()
            request.errors.add("body", "tender_id", "This plan has already got a tender")
            request.errors.status = 422
            raise error_handler(request)

    def _validate_tender_data(self, tender):
        tender_type = tender.get("procurementMethodType")
        if tender_type not in FIRST_STAGE_PROCUREMENT_TYPES:
            request = get_request()
            request.errors.add(
                "body",
                "procurementMethodType",
                "Should be one of the first stage values: {}".format(
                    FIRST_STAGE_PROCUREMENT_TYPES,
                ),
            )
            request.errors.status = 403
            raise error_handler(request)

    def _validate_tender_plan_procurement_method_type(self, tender, plan):
        tender_type = tender.get("procurementMethodType")
        plan_type = plan["tender"]["procurementMethodType"]
        if plan_type not in (tender_type, "centralizedProcurement"):
            if (
                tender_type == ProcurementMethodType.PRICE_QUOTATION
                and plan_type == ProcurementMethodType.BELOW_THRESHOLD
            ):
                return
            request = get_request()
            request.errors.add(
                "body",
                "procurementMethodType",
                "procurementMethodType doesn't match: {} != {}".format(plan_type, tender_type),
            )
            request.errors.status = 422
            raise error_handler(request)

    def _validate_tender_matches_plan(self, tender, plan):
        request = get_request()
        plan_identifier = plan["procuringEntity"]["identifier"]
        tender_identifier = tender["procuringEntity"]["identifier"]

        if (
            plan["tender"]["procurementMethodType"] == "centralizedProcurement"
            and plan_identifier["id"] == CENTRAL_PROCUREMENT_IDENTIFIER_ID
        ):
            plan_identifier = plan["buyers"][0]["identifier"]

        if plan_identifier["id"] != tender_identifier["id"] or plan_identifier["scheme"] != tender_identifier["scheme"]:
            request.errors.add(
                "body",
                "procuringEntity",
                "procuringEntity.identifier doesn't match: {} {} != {} {}".format(
                    plan_identifier["scheme"],
                    plan_identifier["id"],
                    tender_identifier["scheme"],
                    tender_identifier["id"],
                ),
            )

        if request.errors:
            request.errors.status = 422
            raise error_handler(request)

        classifications = [
            item["classification"]
            for item in tender.get("items", "")
            if item.get("classification")  # item.classification may be empty in pricequotation
        ]
        if classifications:
            # for works and services it is allowed to post tender items that don't match plan classification
            skip_prefix_validation = tender_created_after(TENDER_ITEMS_DIFFERENT_CPV_FROM, tender) and tender.get(
                "mainProcurementCategory"
            ) in (
                MainProcurementCategory.SERVICES,
                MainProcurementCategory.WORKS,
            )
            if not skip_prefix_validation:
                validate_items_classifications_prefixes(
                    classifications,
                    root_classification=plan["classification"],
                    root_name="plan",
                )

    def _validate_plan_budget_breakdown(self, plan):
        budget = plan.get("budget")
        if not budget or not budget.get("breakdown"):
            request = get_request()
            request.errors.add("body", "budget.breakdown", "Plan should contain budget breakdown")
            request.errors.status = 422
            raise error_handler(request)

    def _validate_procurement_kind_is_central(self, plan, tender):
        if tender["procuringEntity"]["kind"] != ProcuringEntityKind.CENTRAL:
            raise raise_operation_error(
                self.request,
                "Only allowed for procurementEntity.kind = '{}'".format(ProcuringEntityKind.CENTRAL),
            )

    def _validate_tender_in_draft(self, plan, tender):
        if tender["status"] != "draft":
            raise raise_operation_error(self.request, "Only allowed in draft tender status")

    def validate_required_breakdown_classifications(self, plan):
        if not is_obj_const_active(plan, UKRAINE_FACILITY_CLASSIFICATIONS_REQUIRED_FROM):
            return
        if plan.get("budget") and plan["budget"].get("breakdown"):
            for breakdown in plan["budget"]["breakdown"]:
                classification = breakdown.get("classification", {})
                scheme = classification.get("scheme")
                if breakdown.get("title") == "state" and not (scheme and scheme in get_kpk()):
                    raise_operation_error(
                        self.request,
                        f"{KPK_SCHEME} is required for {breakdown['title']} budget.",
                        status=422,
                        name="budget.breakdown.classification",
                    )
                elif breakdown.get("title") in ("local", "crimea"):
                    if classification.get("scheme") != TKPKMB_SCHEME:
                        raise_operation_error(
                            self.request,
                            f"{TKPKMB_SCHEME} is required for {breakdown['title']} budget.",
                            status=422,
                            name="budget.breakdown.classification",
                        )
                    elif not breakdown.get("address", {}):
                        raise_operation_error(
                            self.request,
                            f"Address is required for {breakdown['title']} budget.",
                            status=422,
                            name="budget.breakdown.address",
                        )
                    elif breakdown.get("address", {}).get("countryName") == "Україна" and not any(
                        detail.get("scheme") == KATOTTG_SCHEME
                        for detail in breakdown.get("address", {}).get("addressDetails", [])
                    ):
                        raise_operation_error(
                            self.request,
                            f"{KATOTTG_SCHEME} is required for {breakdown['title']} budget.",
                            status=422,
                            name="budget.breakdown.address.addressDetails",
                        )
        if any(
            classification["scheme"] == KPKV_UK_SCHEME for classification in plan.get("additionalClassifications", [])
        ):
            raise_operation_error(
                self.request,
                f"Forbidden to add {KPKV_UK_SCHEME}. Should be added in budget.breakdown.classification.",
                status=422,
                name="additionalClassifications",
            )
