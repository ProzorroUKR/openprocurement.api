from openprocurement.api.context import get_request_now
from openprocurement.framework.core.procedure.state.submission import SubmissionState
from openprocurement.framework.dynamicpurchasingsystem.procedure.models.submission import (
    PatchSubmission,
    PostSubmission,
    Submission,
)
from openprocurement.tender.core.procedure.utils import dt_from_iso


class DPSSubmissionState(SubmissionState):
    post_data_model = PostSubmission
    patch_data_model = PatchSubmission
    data_model = Submission

    submission_framework_statuses: tuple = ("active.tendering", "active.qualification", "active")

    initial_submission_status_changes: dict = {
        "draft": ("draft", "pending"),
        "pending": ("pending", "deleted"),
        "invalid": ("invalid", "pending"),
    }
    late_submission_status_changes: dict = {
        "draft": ("draft", "active"),
    }
    closed_submission_status_changes: dict = {
        "draft": ("draft",),
    }

    @property
    def tendering_in_progress(self) -> bool:
        return self.request.validated["framework"]["status"] == self.framework.publication_status

    @property
    def initial_submission(self) -> bool:
        framework = self.request.validated["framework"]
        return get_request_now() < dt_from_iso(framework["initialTenderPeriod"]["endDate"])

    @property
    def submission_status_changes(self) -> dict:
        if not self.tendering_in_progress:
            return self.late_submission_status_changes
        if self.initial_submission:
            return self.initial_submission_status_changes
        # the initialTenderPeriod has ended, the chronograph has not come yet: nothing is activated
        return self.closed_submission_status_changes

    @property
    def activation_status(self) -> str:
        return "pending" if self.tendering_in_progress else "active"

    def on_post(self, data):
        super().on_post(data)
        data["config"]["initialSubmission"] = self.initial_submission
