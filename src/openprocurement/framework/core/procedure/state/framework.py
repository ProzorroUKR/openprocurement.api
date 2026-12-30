from copy import deepcopy
from datetime import timedelta
from logging import getLogger

from openprocurement.api.auth import AccreditationLevel
from openprocurement.api.constants import (
    FRAMEWORK_CONFIG_JSONSCHEMAS,
    KIND_FRAMEWORK_TYPE_MAPPING,
)
from openprocurement.api.constants_env import PROCUREMENT_ENTITY_KIND_VALIDATION_FROM
from openprocurement.api.context import get_request, get_request_now
from openprocurement.api.procedure.kind_details import (
    is_kind_details_required,
    validate_kind_details,
)
from openprocurement.api.procedure.state.base import BaseState, ConfigMixin
from openprocurement.api.procedure.state.time_offset import TimeOffsetStateMixin
from openprocurement.api.procedure.utils import append_revision, get_revision_changes
from openprocurement.api.procedure.validation import (
    validate_items_classifications_prefixes,
    validate_patch_input_data_from_resolved_model,
)
from openprocurement.api.time_offset import set_details_time_offset
from openprocurement.api.utils import (
    context_unpack,
    generate_id,
    raise_operation_error,
    request_fetch_agreement,
)
from openprocurement.api.validation import validate_json_data
from openprocurement.framework.core.constants import (
    AGREEMENT_TERMINATION_DETAILS_FRAMEWORK_CANCELLED,
    AUTO_CANCELLATION_REASON_TYPE,
    CANCELLATION_REASONS,
    ENQUIRY_PERIOD_DURATION,
    ENQUIRY_PERIOD_REGULATION,
    MARKET_ADMINISTRATOR_IDS,
    MAX_QUALIFICATION_DURATION,
    MIN_QUALIFICATION_DURATION,
    MIN_TENDERING_DURATION,
    MIN_TENDERING_DURATION_AFTER_CHANGES,
    SUBMISSION_STAND_STILL_DURATION,
    TENDER_COMPLAIN_REGULATION,
)
from openprocurement.framework.core.procedure.state.agreement import AgreementState
from openprocurement.framework.core.procedure.state.chronograph import (
    FrameworkChronographEventsMixing,
)
from openprocurement.framework.core.procedure.state.qualification import (
    QualificationState,
)
from openprocurement.framework.core.procedure.state.submission import SubmissionState
from openprocurement.framework.core.procedure.utils import has_blocking_complaints
from openprocurement.framework.core.procedure.validation import (
    validate_framework_type_allowed_by_law_4888,
)
from openprocurement.framework.core.utils import (
    calculate_framework_full_date,
    framework_created_after,
    set_framework_time_offset,
    validate_framework_time_offset,
)
from openprocurement.tender.core.procedure.utils import dt_from_iso

AGREEMENT_DEPENDENT_FIELDS = (
    "qualificationPeriod",
    "procuringEntity",
)
LOGGER = getLogger(__name__)


class FrameworkConfigMixin(ConfigMixin):
    def get_config_schema(self, data):
        framework_type = data.get("frameworkType")
        config_schema = FRAMEWORK_CONFIG_JSONSCHEMAS.get(framework_type)

        if not config_schema:
            # frameworkType not found in FRAMEWORK_CONFIG_JSONSCHEMAS
            raise NotImplementedError

        config_schema = deepcopy(config_schema)

        return config_schema

    def on_post(self, data):
        self.validate_config(data)
        super().on_post(data)

    def validate_config(self, data):
        # load schema from standards
        config_schema = self.get_config_schema(data)

        # do not validate required fields
        config_schema.pop("required", None)

        # common validation
        super().validate_config(data)


class FrameworkState(FrameworkConfigMixin, FrameworkChronographEventsMixing, TimeOffsetStateMixin, BaseState):
    # post_data_model / data_model: the framework models of the procedure

    # sandbox: the framework virtual clock
    time_offset_object_name = "framework"
    time_offset_details_field = "frameworkDetails"

    framework_create_accreditations: tuple = (
        AccreditationLevel.ACCR_1,
        AccreditationLevel.ACCR_3,
        AccreditationLevel.ACCR_5,
    )
    framework_create_kind_central_accreditations: tuple = (AccreditationLevel.ACCR_5,)

    agreement_class = AgreementState
    qualification_class = QualificationState
    submission_class = SubmissionState
    min_qualification_duration = MIN_QUALIFICATION_DURATION
    max_qualification_duration = MAX_QUALIFICATION_DURATION
    enquiry_period_duration = ENQUIRY_PERIOD_DURATION
    submission_stand_still_duration = SUBMISSION_STAND_STILL_DURATION
    enquiry_period_lasts_until_qualification = False
    publication_status: str = "active"
    patch_status_choices: tuple = ("draft", "active")
    editable_statuses: tuple = ("draft", "active")
    # the framework statuses a change and its documents can be created in
    change_framework_statuses: tuple = ("active",)

    def __init__(self, request):
        super().__init__(request)
        self.agreement = self.agreement_class(request, framework=self)
        self.qualification = self.qualification_class(request, framework=self)
        self.submission = self.submission_class(request, framework=self)

    # --- request validation (called from the views) ---

    def validate_framework_post_request(self):
        json_data = validate_json_data(self.request)
        validate_framework_time_offset(json_data)
        # the framework is created in its virtual clock (sandbox time_offset), the input data is validated in it too
        set_framework_time_offset(json_data)
        self.validate_input_data(self.get_post_data_model())
        validate_framework_type_allowed_by_law_4888(self.request.validated["data"].get("frameworkType"))
        self.validate_config_data()
        self.validate_accreditation_level(
            levels=self.framework_create_accreditations,
            kind_central_levels=self.framework_create_kind_central_accreditations,
            item="framework",
            operation="creation",
            source="data",
        )
        self.validate_data_documents(route_key="framework_id")

    def validate_framework_patch_request(self):
        if self.request.authenticated_role not in ("chronograph", "Administrator"):
            self.validate_item_owner("framework")
        validate_patch_input_data_from_resolved_model()(self.request)
        self.validate_patch_data(self.get_data_model(), item_name="framework")

    def on_time_offset_change(self, data, delta: timedelta):
        super().on_time_offset_change(data, delta)
        # the agreement of the framework lives in the framework clock as well
        # (it has a copy of frameworkDetails and its own next_check)
        if delta and data.get("agreementID"):
            request_fetch_agreement(self.request, data["agreementID"])
            agreement = self.request.validated["agreement"]
            agreement["frameworkDetails"] = set_details_time_offset(
                agreement.get("frameworkDetails"),
                int(self.get_time_offset(data).total_seconds()),
            )
            self.shift_next_check(agreement, delta)

    def status_up(self, before, after, data):
        super().status_up(before, after, data)

    def always(self, data):
        self.update_next_check(data)

    def on_post(self, data):
        data["date"] = get_request_now().isoformat()
        self._validate_procurement_entity_kind(data)
        self.validate_kind_details(data)
        self.validate_marketplace(data)
        self.validate_items_presence(data)
        self.validate_items_classification_prefix(data)
        super().on_post(data)

    def on_patch(self, before, after):
        if before.get("procuringEntity") != after.get("procuringEntity"):
            self._validate_procurement_entity_kind(after)
            self.validate_kind_details(after, before)
        self.validate_on_patch(before, after)
        self.validate_marketplace(after)
        self.validate_items_presence(after)
        self.validate_items_classification_prefix(after)
        self.validate_framework_patch_status(before)
        self.update_agreement(after)
        super().on_patch(before, after)

    def get_next_check(self, data):
        checks = []
        if data["status"] == "active":
            if not data.get("successful"):
                unsuccessful_status_check = self.get_unsuccessful_status_check_date(data)
                if unsuccessful_status_check:
                    checks.append(unsuccessful_status_check)
            checks.append(dt_from_iso(data["qualificationPeriod"]["endDate"]))
        return min(checks).isoformat() if checks else None

    def validate_on_patch(self, before, after):
        status = after.get("status")
        if status not in self.patch_status_choices:
            raise_operation_error(
                get_request(),
                f"Can't switch to {status} status",
            )
        if status == self.publication_status:
            self.calculate_framework_periods(after)
            self.validate_qualification_period_duration(
                before,
                after,
                self.min_qualification_duration,
                self.max_qualification_duration,
            )

    def _validate_procurement_entity_kind(self, data):
        if framework_created_after(PROCUREMENT_ENTITY_KIND_VALIDATION_FROM):
            framework_type = data.get("frameworkType")
            proc_entity_kind = data.get("procuringEntity", {}).get("kind")
            if proc_entity_kind not in KIND_FRAMEWORK_TYPE_MAPPING.get(framework_type, []):
                raise_operation_error(
                    get_request(),
                    f"Framework publishing with type {framework_type} is not allowed for procuringEntity.kind {proc_entity_kind}",
                    status=422,
                    name="procuringEntity",
                )

    def validate_kind_details(self, data, before=None):
        """procuringEntity.kindDetails (see openprocurement.api.procedure.kind_details), agreements inherit it"""
        validate_kind_details(
            get_request(),
            data.get("procuringEntity"),
            before=(before or {}).get("procuringEntity"),
            required=is_kind_details_required(data),
        )

    def validate_items_presence(self, data):
        # Items are not allowed for framework with hasItems set to false
        if data["config"]["hasItems"] is False and data.get("items"):
            raise_operation_error(
                get_request(),
                "Items are not allowed for framework with hasItems set to false",
                status=422,
                name="items",
            )
        # Items are required for framework with hasItems set to true
        # Validate only on publication or after it to allow items manipulation in draft status
        if data["config"]["hasItems"] is True and not data.get("items") and data["status"] == self.publication_status:
            raise_operation_error(
                get_request(),
                "Items are required for framework with hasItems set to true",
                status=422,
                name="items",
            )

    def validate_marketplace(self, data):
        if data["config"]["hasMarketplace"] is not True:
            return
        if data.get("procuringEntity", {}).get("identifier", {}).get("id") not in MARKET_ADMINISTRATOR_IDS:
            raise_operation_error(
                get_request(),
                "Framework can be created only by active market administrator",
                status=422,
                name="procuringEntity",
            )
        items = data.get("items") or []
        for item in items:
            if not item.get("category"):
                raise_operation_error(
                    get_request(),
                    "Each item should have category",
                    status=422,
                    name="items",
                )
        if items and data["status"] == self.publication_status and not self.has_profiled_item(items):
            raise_operation_error(
                get_request(),
                "At least one active item should have both category and profile",
                status=422,
                name="items",
            )

    @staticmethod
    def has_profiled_item(items):
        return any(item.get("category") and item.get("profile") and item.get("active") for item in items)

    def validate_framework_patch_status(self, data):
        framework_status = data.get("status")
        if get_request().authenticated_role != "Administrator" and framework_status not in self.editable_statuses:
            raise_operation_error(
                get_request(),
                f"Can't update framework in current ({framework_status}) status",
            )

    def update_agreement(self, data):
        if (
            any(field in data for field in AGREEMENT_DEPENDENT_FIELDS)
            and data.get("agreementID")
            and get_request().validated["agreement_src"]["status"] == "active"
        ):
            agreement_data = get_request().validated["agreement"]

            end_date = data["qualificationPeriod"]["endDate"]

            agreement_data.update(
                {
                    "period": {
                        "startDate": agreement_data["period"]["startDate"],
                        "endDate": end_date,
                    },
                    "procuringEntity": data["procuringEntity"],
                    "contracts": agreement_data["contracts"],
                }
            )
            for contract in agreement_data["contracts"]:
                contract["dateModified"] = get_request_now().isoformat()
                for milestone in contract["milestones"]:
                    if milestone["type"] == "activation":
                        milestone["dueDate"] = end_date

    def validate_qualification_period_duration(self, before, after, min_duration, max_duration):
        if before["status"] == "active":
            # for active frameworks it is forbidden to modify qualificationPeriod directly.
            # There is /modify-period endpoint
            return

        start_date = dt_from_iso(after["qualificationPeriod"]["startDate"])
        end_date = dt_from_iso(after["qualificationPeriod"]["endDate"])

        end_date_min = calculate_framework_full_date(
            start_date,
            timedelta(days=min_duration),
            framework=after,
            ceil=True,
        )
        if end_date_min > end_date:
            raise_operation_error(
                get_request(),
                f"qualificationPeriod couldn't be less than {min_duration} full calendar days long",
            )

        end_date_max = calculate_framework_full_date(
            start_date,
            timedelta(days=max_duration),
            framework=after,
            ceil=True,
        )
        if end_date_max < end_date:
            raise_operation_error(
                get_request(),
                f"qualificationPeriod couldn't be more than {max_duration} full calendar days long",
            )

    def calculate_framework_periods(self, data):
        clarification_until_duration = data["config"]["clarificationUntilDuration"]
        now = get_request_now()
        if enquiry_start := data.get("enquiryPeriod", {}).get("startDate"):
            enquiry_period_start_date = dt_from_iso(enquiry_start)
        else:
            enquiry_period_start_date = now

        qualification_end_date = dt_from_iso(data["qualificationPeriod"]["endDate"])
        if period_start := data.get("period", {}).get("startDate"):
            period_start_date = dt_from_iso(period_start)
        else:
            period_start_date = now
        period_end_date = calculate_framework_full_date(
            qualification_end_date,
            timedelta(days=-self.submission_stand_still_duration),
            framework=data,
            working_days=self.working_days_config["submissionStandStillDuration"],
        )

        if self.enquiry_period_lasts_until_qualification:
            enquiry_period_end_date = period_end_date
        elif enquiry_end := data.get("enquiryPeriod", {}).get("endDate"):
            enquiry_period_end_date = dt_from_iso(enquiry_end)
        else:
            enquiry_period_end_date = calculate_framework_full_date(
                enquiry_period_start_date,
                timedelta(days=self.enquiry_period_duration),
                framework=data,
                working_days=self.working_days_config["enquiryPeriodDuration"],
                ceil=True,
            )

        clarifications_until = calculate_framework_full_date(
            enquiry_period_end_date,
            timedelta(days=clarification_until_duration),
            framework=data,
            working_days=self.working_days_config["clarificationUntilDuration"],
        )

        data["enquiryPeriod"] = {
            "startDate": enquiry_period_start_date.isoformat(),
            "endDate": enquiry_period_end_date.isoformat(),
            "clarificationsUntil": clarifications_until.isoformat(),
        }

        data["period"] = {
            "startDate": period_start_date.isoformat(),
            "endDate": period_end_date.isoformat(),
        }

        data["qualificationPeriod"] = {
            "startDate": enquiry_period_start_date.isoformat(),
            "endDate": data["qualificationPeriod"]["endDate"],
        }

    def validate_items_classification_prefix(self, framework):
        classifications = [item["classification"] for item in framework.get("items", "")]
        if not classifications:
            return
        validate_items_classifications_prefixes(classifications)
        validate_items_classifications_prefixes(
            classifications,
            root_classification=framework["classification"],
            root_name="framework",
        )


class TenderingFrameworkStateMixin:
    publication_status: str = "active.tendering"
    patch_status_choices: tuple = ("draft", "active.tendering")
    editable_statuses: tuple = ("draft", "active.tendering")
    # the framework statuses a change can be created and applied in
    change_framework_statuses: tuple = ("active.qualification", "active")
    # the framework statuses a cancellation can be created and applied in
    cancellation_framework_statuses: tuple = ("active.tendering", "active.qualification")
    min_tendering_duration = MIN_TENDERING_DURATION
    min_tendering_duration_after_changes = MIN_TENDERING_DURATION_AFTER_CHANGES
    enquiry_period_regulation = ENQUIRY_PERIOD_REGULATION
    tender_complain_regulation = TENDER_COMPLAIN_REGULATION

    def get_next_check(self, data):
        if data["status"] in self.cancellation_framework_statuses:
            cancellation_checks = [
                cancellation["complaintPeriod"]["endDate"]
                for cancellation in data.get("cancellations") or []
                if cancellation["status"] == "pending"
            ]
            if cancellation_checks:
                # nothing else moves until the cancellation is resolved (check_status)
                return min(cancellation_checks, key=dt_from_iso)
        checks = []
        if data["status"] == self.publication_status:
            checks.append(data["initialTenderPeriod"]["endDate"])
        if data["status"] in self.change_framework_statuses:
            checks.extend(
                change["complaintPeriod"]["endDate"]
                for change in data.get("changes") or []
                if change["status"] == "pending"
            )
        if data["status"] == "active":
            checks.append(data["qualificationPeriod"]["endDate"])
        return min(checks, key=dt_from_iso) if checks else None

    def check_status(self, framework):
        if self.activate_due_cancellations(framework):
            return
        if framework["status"] in self.cancellation_framework_statuses and self.has_pending_cancellation(framework):
            # the framework waits for the end of the complaint period of the cancellation, nothing else moves
            return
        self.activate_due_changes(framework)
        if framework["status"] == self.publication_status:
            if dt_from_iso(framework["initialTenderPeriod"]["endDate"]) < get_request_now() and not (
                has_blocking_complaints(framework)
            ):
                framework["status"] = "active.qualification"
                LOGGER.info(
                    f"Switched framework {framework['_id']} to active.qualification",
                    extra=context_unpack(
                        get_request(),
                        {"MESSAGE_ID": "switched_framework_active_qualification"},
                    ),
                )
        elif framework["status"] == "active":
            if dt_from_iso(framework["qualificationPeriod"]["endDate"]) < get_request_now():
                framework["status"] = "complete"
                self.cancel_pending_changes(framework)
                LOGGER.info(
                    f"Switched framework {framework['_id']} to complete",
                    extra=context_unpack(
                        get_request(),
                        {"MESSAGE_ID": "switched_framework_complete"},
                    ),
                )

    def activate_due_changes(self, framework):
        """
        The change is applied not on its post, but when it can no longer be complained about:
        the framework carries next_check of the nearest pending change (get_next_check)
        """
        if framework["status"] not in self.change_framework_statuses:
            return
        now = get_request_now()
        for change in framework.get("changes") or []:
            if change["status"] != "pending" or dt_from_iso(change["complaintPeriod"]["endDate"]) > now:
                continue
            if has_blocking_complaints(change):
                continue
            self.apply_change(framework, change)
            LOGGER.info(
                f"Activated change {change['id']} of framework {framework['_id']}",
                extra=context_unpack(get_request(), {"MESSAGE_ID": "framework_change_activate"}),
            )

    def apply_change(self, framework, change):
        modifications = change["modifications"]
        previous = {}
        if qualification_period := modifications.get("qualificationPeriod"):
            previous["qualificationPeriod"] = deepcopy(framework["qualificationPeriod"])
            framework["qualificationPeriod"]["endDate"] = qualification_period["endDate"]
        if items := modifications.get("items"):
            previous["items"] = self.merge_items(framework, items)
        change["previous"] = previous
        self.set_object_status(change, "active")
        change["dateModified"] = change["date"]
        self.calculate_framework_periods(framework)
        self.update_agreement(framework)
        if agreement := self.request.validated.get("agreement"):
            self.agreement.update_next_check(agreement)

    @staticmethod
    def merge_items(framework, items):
        """the modified items carry the whole body, so they replace their previous versions by id"""
        framework_items = framework.get("items") or []
        positions = {item["id"]: position for position, item in enumerate(framework_items)}
        previous = []
        for item in items:
            position = positions.get(item["id"])
            if position is None:
                framework_items.append(item)
            else:
                previous.append(deepcopy(framework_items[position]))
                framework_items[position] = item
        framework["items"] = framework_items
        return previous

    def cancel_pending_changes(self, framework):
        for change in framework.get("changes") or []:
            if change["status"] != "pending":
                continue
            self.set_object_status(change, "cancelled")
            change["dateModified"] = change["date"]
            self.end_change_complaint_period(change)

    @staticmethod
    def end_change_complaint_period(change):
        now = get_request_now().isoformat()
        complaint_period = change.get("complaintPeriod")
        if complaint_period and complaint_period["endDate"] > now:
            complaint_period["endDate"] = now

    @staticmethod
    def has_pending_cancellation(framework):
        return any(cancellation["status"] == "pending" for cancellation in framework.get("cancellations") or [])

    def validate_pending_cancellation_absent(self):
        if self.has_pending_cancellation(self.request.validated["framework"]):
            raise_operation_error(self.request, "Forbidden because of a pending cancellation")

    def activate_due_cancellations(self, framework):
        """
        The cancellation takes effect when it can no longer be complained about:
        the framework carries next_check of the nearest pending cancellation (get_next_check)
        """
        if framework["status"] not in self.cancellation_framework_statuses:
            return False
        now = get_request_now()
        for cancellation in framework.get("cancellations") or []:
            if cancellation["status"] != "pending" or dt_from_iso(cancellation["complaintPeriod"]["endDate"]) > now:
                continue
            if has_blocking_complaints(cancellation):
                continue
            self.set_object_status(cancellation, "active")
            cancellation["dateModified"] = cancellation["date"]
            LOGGER.info(
                f"Activated cancellation {cancellation['id']} of framework {framework['_id']}",
                extra=context_unpack(get_request(), {"MESSAGE_ID": "framework_cancellation_activate"}),
            )
            self.cancel_framework(framework)
            return True
        return False

    def cancel_framework(self, framework, reason_type=None):
        """
        The cancellation of the framework owner is already in the document; the system one
        (not enough submissions) is built here, so that the reason of the cancellation is always readable
        """
        if reason_type:
            framework.setdefault("cancellations", []).append(self.build_system_cancellation(reason_type))
        framework["status"] = "cancelled"
        self.cancel_pending_changes(framework)
        self.terminate_agreement()
        LOGGER.info(
            f"Switched framework {framework['_id']} to cancelled",
            extra=context_unpack(get_request(), {"MESSAGE_ID": "switched_framework_cancelled"}),
        )

    @staticmethod
    def build_system_cancellation(reason_type):
        now = get_request_now().isoformat()
        return {
            "id": generate_id(),
            "status": "active",
            "reason": CANCELLATION_REASONS[reason_type],
            "reasonType": reason_type,
            "dateCreated": now,
            "date": now,
            "dateModified": now,
        }

    def terminate_agreement(self):
        agreement = self.request.validated.get("agreement")
        if agreement and agreement["status"] == "active":
            agreement["status"] = "terminated"
            agreement["terminationDetails"] = AGREEMENT_TERMINATION_DETAILS_FRAMEWORK_CANCELLED
            self.agreement.update_next_check(agreement)

    def cancel_pending_qualifications(self, before, after):
        """
        Runs in the transaction of the framework save: the qualifications of the cancelled framework
        are cancelled all at once or not at all
        """
        if after["status"] != "cancelled" or before.get("status") == "cancelled":
            return
        cancelled = get_request().registry.mongodb.qualifications.cancel_pending_qualifications(
            after["_id"],
            get_request_now().isoformat(),
        )
        LOGGER.info(
            f"Cancelled {cancelled} qualifications of framework {after['_id']}",
            extra=context_unpack(get_request(), {"MESSAGE_ID": "framework_qualifications_cancelled"}),
        )

    def on_qualification_decided(self, qualification):
        framework = self.request.validated["framework"]
        if framework["status"] != "active.qualification" or self.has_pending_cancellation(framework):
            # a pending cancellation keeps the framework where it can still be cancelled
            return
        mongodb = self.request.registry.mongodb
        if mongodb.qualifications.has_pending_initial_qualifications(framework["_id"], qualification["_id"]):
            return
        framework["status"] = "active"
        self.update_next_check(framework)
        LOGGER.info(
            f"Switched framework {framework['_id']} to active",
            extra=context_unpack(get_request(), {"MESSAGE_ID": "switched_framework_active"}),
        )

    def on_end_tendering_period(self, before, after):
        """
        Runs in the transaction of the framework save, before the framework itself is saved:
        the number of the submissions decides between the cancellation and the disclosure,
        and the framework is saved with the status that decision gives
        """
        if after["status"] != "active.qualification" or before.get("status") == after["status"]:
            return
        submissions = get_request().registry.mongodb.submissions.list_pending_submissions(after["_id"])
        if len(submissions) < self.min_submissions_number:
            LOGGER.info(
                f"Framework {after['_id']} got {len(submissions)} submissions "
                f"of {self.min_submissions_number} required",
                extra=context_unpack(
                    get_request(),
                    {"MESSAGE_ID": "framework_insufficient_submissions"},
                ),
            )
            self.cancel_framework(after, reason_type=AUTO_CANCELLATION_REASON_TYPE)
            return
        self.disclose_submissions(after, submissions)

    def disclose_submissions(self, framework, submissions):
        """
        The early submissions are disclosed all at once or not at all

        The submissions are neither read nor written one by one: the documents of the framework
        take a single round trip per collection, so the transaction stays within the feed watermark
        """
        # the date of the event, not of the write: for the clients all the submissions are disclosed at once
        date_published = framework["initialTenderPeriod"]["endDate"]
        qualifications = []
        for submission in submissions:
            qualification = self.qualification.build_from_submission(submission, date=date_published)
            append_revision(self.request, qualification, get_revision_changes(qualification, {}))
            qualifications.append(qualification)
        qualification_ids = {qualification["submissionID"]: qualification["_id"] for qualification in qualifications}
        mongodb = get_request().registry.mongodb
        mongodb.qualifications.insert_qualifications(qualifications)
        disclosed = mongodb.submissions.disclose_submissions(qualification_ids, date_published)
        LOGGER.info(
            f"Disclosed {disclosed} submissions of framework {framework['_id']}",
            extra=context_unpack(get_request(), {"MESSAGE_ID": "framework_submissions_disclosed"}),
        )

    def on_patch(self, before, after):
        super().on_patch(before, after)
        if before["status"] == self.publication_status and after["status"] == self.publication_status:
            self.set_submissions_invalidation_date(after)

    def validate_on_patch(self, before, after):
        if self.has_pending_cancellation(before):
            raise_operation_error(get_request(), "Can't update framework while cancellation is pending")
        super().validate_on_patch(before, after)
        if after.get("status") == self.publication_status:
            self.validate_initial_tender_period(after)
            if before["status"] == self.publication_status:
                self.validate_initial_tender_period_extension(after)

    def set_submissions_invalidation_date(self, data):
        data["enquiryPeriod"]["invalidationDate"] = get_request_now().isoformat()

    def invalidate_submissions(self, data):
        """
        Runs in the transaction of the framework save: the submissions of the changed framework
        are invalidated all at once or not at all
        """
        if data["status"] != self.publication_status:
            return
        invalidation_date = data.get("enquiryPeriod", {}).get("invalidationDate")
        if not invalidation_date:
            return
        get_request().registry.mongodb.submissions.invalidate_submissions(data["_id"], invalidation_date)

    def validate_initial_tender_period_extension(self, data):
        end_date_min = calculate_framework_full_date(
            get_request_now(),
            timedelta(days=self.min_tendering_duration_after_changes),
            framework=data,
            working_days=self.working_days_config["minTenderingDurationAfterChanges"],
        )
        if dt_from_iso(data["initialTenderPeriod"]["endDate"]) < end_date_min:
            raise_operation_error(
                get_request(),
                f"initialTenderPeriod should be extended by {self.min_tendering_duration_after_changes} days",
                status=422,
                name="initialTenderPeriod",
            )

    def calculate_framework_periods(self, data):
        start_date = data.get("initialTenderPeriod", {}).get("startDate") or get_request_now().isoformat()
        initial_tender_end_date = dt_from_iso(data["initialTenderPeriod"]["endDate"])

        data["initialTenderPeriod"] = {
            "startDate": start_date,
            "endDate": data["initialTenderPeriod"]["endDate"],
        }
        data["qualificationPeriod"] = {
            "startDate": start_date,
            "endDate": data["qualificationPeriod"]["endDate"],
        }
        data["period"] = {
            "startDate": start_date,
            "endDate": data["qualificationPeriod"]["endDate"],
        }
        enquiry_period = {
            "startDate": start_date,
            "endDate": calculate_framework_full_date(
                initial_tender_end_date,
                -timedelta(days=self.enquiry_period_regulation),
                framework=data,
                working_days=self.working_days_config["enquiryPeriodRegulation"],
            ).isoformat(),
        }
        if invalidation_date := data.get("enquiryPeriod", {}).get("invalidationDate"):
            enquiry_period["invalidationDate"] = invalidation_date
        data["enquiryPeriod"] = enquiry_period
        data["complaintPeriod"] = {
            "startDate": start_date,
            "endDate": calculate_framework_full_date(
                initial_tender_end_date,
                -timedelta(days=self.tender_complain_regulation),
                framework=data,
                working_days=self.working_days_config["tenderComplainRegulation"],
            ).isoformat(),
        }

    def validate_initial_tender_period(self, data):
        end_date_min = calculate_framework_full_date(
            dt_from_iso(data["initialTenderPeriod"]["startDate"]),
            timedelta(days=self.min_tendering_duration),
            framework=data,
            ceil=True,
        )
        if dt_from_iso(data["initialTenderPeriod"]["endDate"]) < end_date_min:
            raise_operation_error(
                get_request(),
                f"initialTenderPeriod couldn't be less than {self.min_tendering_duration} full calendar days long",
                status=422,
                name="initialTenderPeriod",
            )
