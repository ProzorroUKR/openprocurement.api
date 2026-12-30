from datetime import timedelta
from logging import getLogger

from openprocurement.api.procedure.context import get_framework
from openprocurement.api.procedure.utils import append_revision, get_revision_changes
from openprocurement.api.utils import context_unpack, raise_operation_error
from openprocurement.framework.core.procedure.state.qualification import (
    QualificationState,
)
from openprocurement.framework.core.utils import calculate_framework_full_date
from openprocurement.framework.dynamicpurchasingsystem.constants import (
    QUALIFICATION_DURATION,
)
from openprocurement.framework.dynamicpurchasingsystem.procedure.models.qualification import (
    PatchQualification,
    Qualification,
)
from openprocurement.tender.core.procedure.utils import dt_from_iso

LOGGER = getLogger(__name__)


class DPSQualificationState(QualificationState):
    data_model = Qualification
    patch_data_model = PatchQualification

    qualification_framework_statuses: tuple = ("active.qualification", "active")
    editable_statuses: tuple = ("pending", "active", "unsuccessful")
    create_contract_on_submission_complete = True
    qualification_duration = QUALIFICATION_DURATION

    qualification_status_changes: dict = {
        "pending": ("pending", "active", "unsuccessful"),
        "active": ("active", "cancelled"),
        "unsuccessful": ("unsuccessful", "cancelled"),
    }

    def on_patch(self, before, after):
        if before["status"] in self.decision_statuses and after["status"] == "cancelled":
            self.validate_submission_not_complete()
        super().on_patch(before, after)
        if before["status"] == "pending" and after["status"] != "pending":
            self.framework.on_qualification_decided(after)

    def validate_submission_not_complete(self):
        submission_status = self.request.validated["submission"]["status"]
        if submission_status != "active":
            raise_operation_error(
                self.request,
                f"Can't cancel qualification of submission in current ({submission_status}) status",
            )

    def requalify_submission(self, before, after):
        """
        Runs in the transaction of the qualification save: the cancelled decision is replaced
        by a new qualification of the same submission
        """
        if not (before["status"] in self.decision_statuses and after["status"] == "cancelled"):
            return
        submission = self.request.validated["submission"]
        qualification = self.build_from_submission(submission)
        append_revision(self.request, qualification, get_revision_changes(qualification, {}))
        self.request.registry.mongodb.qualifications.insert_qualifications([qualification])
        submission["qualificationID"] = qualification["_id"]
        LOGGER.info(
            f"Created qualification {qualification['_id']} instead of cancelled {after['_id']}",
            extra=context_unpack(self.request, {"MESSAGE_ID": "qualification_create"}),
        )

    def build_from_submission(self, data, date=None):
        qualification = super().build_from_submission(data, date=date)
        qualification["config"]["initialSubmission"] = data["config"]["initialSubmission"]
        start_date = qualification["date"]
        qualification["period"] = {
            "startDate": start_date,
            "endDate": calculate_framework_full_date(
                dt_from_iso(start_date),
                timedelta(days=self.qualification_duration),
                framework=get_framework(),
                working_days=True,
                ceil=True,
            ).isoformat(),
        }
        self.update_next_check(qualification)
        return qualification
