from datetime import timedelta
from logging import getLogger

from openprocurement.api.context import get_request_now
from openprocurement.api.procedure.context import get_framework
from openprocurement.api.procedure.state.base import BaseState
from openprocurement.api.utils import (
    calculate_full_date,
    generate_id,
    raise_operation_error,
    request_init_qualification,
)
from openprocurement.api.validation import OPERATIONS
from openprocurement.framework.core.procedure.models.qualification import (
    PatchQualification,
    QualificationChronographData,
)
from openprocurement.framework.core.procedure.state.chronograph import (
    FrameworkChronographEventsMixing,
)
from openprocurement.framework.core.procedure.utils import (
    has_blocking_complaints,
    is_framework_owner,
)
from openprocurement.tender.core.procedure.utils import dt_from_iso
from openprocurement.tender.core.procedure.validation import (
    validate_doc_type_quantity,
    validate_doc_type_required,
)

LOGGER = getLogger(__name__)


class QualificationState(FrameworkChronographEventsMixing, BaseState):
    # data_model: the qualification model of the procedure
    patch_data_model = PatchQualification

    evaluation_reports_doc_required = True
    # the framework statuses a qualification can be updated in
    qualification_framework_statuses: tuple = ("active",)
    # the statuses a qualification can be updated in
    editable_statuses: tuple = ("pending",)
    # the statuses of the decision the submission waits for
    decision_statuses: tuple = ("active", "unsuccessful")
    create_contract_on_submission_complete: bool = False
    # the status transitions allowed on patch
    qualification_status_changes: dict = {
        "pending": ("pending", "active", "unsuccessful"),
        "active": ("active",),
        "unsuccessful": ("unsuccessful",),
    }

    def __init__(self, request, framework=None):
        super().__init__(request)
        self.framework = framework

    @property
    def framework_cancelled(self) -> bool:
        return (self.request.validated.get("framework") or {}).get("status") == "cancelled"

    # --- request validation (called from the views) ---

    def get_patch_data_model(self):
        if self.request.authenticated_role == "chronograph":
            return QualificationChronographData
        return self.patch_data_model

    def validate_qualification_patch_request(self):
        if self.request.authenticated_role not in ("chronograph", "Administrator"):
            self.validate_qualification_framework_owner()
        self.validate_patch_input_data(self.get_patch_data_model())
        self.validate_qualification_update_allowed()
        self.validate_qualification_framework_status()
        self.validate_patch_data(self.get_data_model(), item_name="qualification", context={"root": get_framework()})
        self.validate_qualification_status_change()

    def validate_qualification_status_change(self):
        curr_status = self.request.validated["qualification_src"]["status"]
        new_status = self.request.validated["data"].get("status", curr_status)
        if new_status not in self.qualification_status_changes.get(curr_status, ()):
            raise_operation_error(
                self.request,
                f"Can't update qualification from current ({curr_status}) to new ({new_status}) status",
            )

    def validate_qualification_framework_owner(self):
        if not is_framework_owner(self.request, self.request.validated["qualification"]):
            raise_operation_error(self.request, "Forbidden", location="url", name="permission")

    def validate_qualification_update_allowed(self):
        if self.request.authenticated_role == "chronograph":
            return
        status = self.request.validated["qualification_src"]["status"]
        if status not in self.editable_statuses:
            raise_operation_error(self.request, f"Can't update qualification in current ({status}) status")

    def validate_qualification_framework_status(self):
        if self.request.authenticated_role == "chronograph":
            # the chronograph is let in even to a cancelled framework, to take its own next_check off
            return
        framework_status = self.request.validated["framework"].get("status", "")
        if framework_status not in self.qualification_framework_statuses:
            raise_operation_error(
                self.request,
                f"Can't {OPERATIONS.get(self.request.method)} qualification in current ({framework_status}) framework status",
            )

    def status_up(self, before, after, data):
        super().status_up(before, after, data)

    def on_patch(self, before, after):
        if self.status_changed(before, after):
            after["date"] = get_request_now().isoformat()
        super().on_patch(before, after)

        if len(before.get("documents", [])) != len(after.get("documents", [])):
            validate_doc_type_quantity(
                after.get("documents", []),
                document_type="evaluationReports",
                obj_name="qualification",
            )

        if before.get("status") != after.get("status"):
            if self.evaluation_reports_doc_required:
                validate_doc_type_required(after.get("documents", []), document_type="evaluationReports")
            if after["status"] in self.decision_statuses:
                self.set_complain_period(after)
                self.complete_submission(after)
            else:
                self.end_complain_period(after)
            self.update_next_check(after)

        if before["status"] == "pending" and after.get("status") == "active":
            self.on_set_active()

    def complete_submission(self, qualification):
        """
        The decision of the framework owner completes the submission, but not while it can be complained about:
        the submission of such a qualification waits for the end of its complaintPeriod (on_chronograph_patch)
        """
        if qualification.get("complaintPeriod"):
            return
        self.set_submission_complete(qualification)

    def set_submission_complete(self, qualification):
        if self.framework_cancelled:
            return
        if self.has_unanswered_questions(qualification) or has_blocking_complaints(qualification):
            return
        self.framework.submission.set_complete_status()
        if self.create_contract_on_submission_complete and qualification["status"] == "active":
            agreement_state = self.framework.agreement
            agreement_state.create_agreement_contract()
            agreement_state.update_next_check(self.request.validated.get("agreement"))

    def get_next_check(self, data):
        # the cancelled framework has a terminated agreement: its submissions wait for nothing
        if self.framework_cancelled:
            return None
        if self.request.validated.get("submission", {}).get("status") == "complete":
            return None
        if data["status"] == "pending":
            if data.get("complaintPeriod") or not data.get("period"):
                return None
            return data["period"]["endDate"]
        if data["status"] not in self.decision_statuses or not data.get("complaintPeriod"):
            return None
        if self.has_unanswered_questions(data) or has_blocking_complaints(data):
            # the submission completes only when the framework owner answers, not on a date
            return None
        return data["complaintPeriod"]["endDate"]

    def on_chronograph_patch(self, data):
        now = get_request_now()
        if data["status"] == "pending":
            period_end_date = dt_from_iso(data["period"]["endDate"])
            if not data.get("complaintPeriod") and period_end_date < now:
                self.set_complain_period(data, start_date=period_end_date)
        elif (
            data["status"] in self.decision_statuses
            and data.get("complaintPeriod")
            and dt_from_iso(data["complaintPeriod"]["endDate"]) < now
        ):
            self.set_submission_complete(data)
        self.update_next_check(data)

    def set_active_status(self):
        """
        POST submission in FAST_CATALOGUE_FLOW_FRAMEWORK_IDS
        """
        self.request.validated["qualification"]["status"] = "active"
        self.on_set_active()

    def on_set_active(self):
        """
        This method is called when qualification changes its status to "active"
        it can be done by PATCH qualification or POST submission in FAST_CATALOGUE_FLOW_FRAMEWORK_IDS
        """
        agreement_state = self.framework.agreement
        agreement_state.create_agreement_if_not_exist()
        if not self.create_contract_on_submission_complete:
            agreement_state.create_agreement_contract()
        agreement_state.update_next_check(self.request.validated.get("agreement"))

    def set_complain_period(self, qualification, start_date=None):
        qualification_complain_duration = qualification["config"]["qualificationComplainDuration"]

        if qualification_complain_duration > 0:
            start_date = start_date or get_request_now()
            end_date = calculate_full_date(
                start_date,
                timedelta(days=qualification_complain_duration),
                working_days=self.framework.working_days_config["qualificationComplainDuration"],
                ceil=True,
            )

            qualification["complaintPeriod"] = {
                "startDate": start_date.isoformat(),
                "endDate": end_date.isoformat(),
            }

    @staticmethod
    def end_complain_period(qualification):
        now = get_request_now().isoformat()
        complaint_period = qualification.get("complaintPeriod")
        if complaint_period and complaint_period["endDate"] > now:
            complaint_period["endDate"] = now

    @staticmethod
    def has_unanswered_questions(qualification):
        return any(not question.get("answer") for question in qualification.get("questions") or [])

    def status_changed(self, before, after):
        old_status = before["status"]
        new_status = after.get("status", old_status)
        return new_status != old_status

    def build_from_submission(self, data, date=None):
        """
        The qualification of a submission, without the request context:
        a bulk disclosure builds thousands of them and saves them by itself
        """
        framework = get_framework()

        return {
            "_id": generate_id(),
            "frameworkID": framework["_id"],
            "submissionID": data["_id"],
            "framework_owner": framework["owner"],
            "framework_token": framework["owner_token"],
            "submission_owner": data["owner"],
            "submission_token": data["owner_token"],
            "qualificationType": framework["frameworkType"],
            "mode": framework.get("mode"),
            "status": "pending",
            "date": date or get_request_now().isoformat(),
            "config": {
                "restricted": framework["config"]["restrictedDerivatives"],
                "qualificationComplainDuration": framework["config"]["qualificationComplainDuration"],
            },
        }

    def create_from_submission(self, data):
        """
        This method creates qualification
        when submission is activated
        """
        qualification = self.build_from_submission(data)

        request_init_qualification(self.request, qualification, qualification_src={})

        return qualification
