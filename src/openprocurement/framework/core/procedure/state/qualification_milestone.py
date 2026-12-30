from datetime import timedelta
from logging import getLogger

from openprocurement.api.procedure.context import get_framework
from openprocurement.api.utils import raise_operation_error
from openprocurement.framework.core.procedure.models.qualification_milestone import (
    PostQualificationMilestone,
    QualificationMilestoneCode,
)
from openprocurement.framework.core.procedure.state.qualification import (
    QualificationState,
)
from openprocurement.framework.core.utils import calculate_framework_full_date
from openprocurement.tender.core.procedure.utils import dt_from_iso

LOGGER = getLogger(__name__)


class QualificationMilestoneState(QualificationState):
    post_data_model = PostQualificationMilestone

    milestone_post_allowed_framework_statuses: tuple = ("active",)
    qualification_extended_duration: int | None = None

    def validate_milestone_post_request(self):
        self.validate_qualification_framework_owner()
        self.validate_input_data(self.get_post_data_model())
        self.validate_post_allowed()

    def validate_post_allowed(self):
        framework_status = self.request.validated["framework"]["status"]
        if framework_status not in self.milestone_post_allowed_framework_statuses:
            raise_operation_error(
                self.request,
                f"Can't add milestone in current ({framework_status}) framework status",
            )

        qualification = self.request.validated["qualification"]
        qualification_status = qualification["status"]
        if qualification_status != "pending":
            raise_operation_error(
                self.request,
                f"Not allowed in current '{qualification_status}' qualification status",
            )

        if qualification.get("milestones"):
            raise_operation_error(
                self.request,
                [
                    {
                        "milestones": [
                            f"There can be only one '{QualificationMilestoneCode.CODE_EXTENSION_PERIOD}' milestone"
                        ]
                    }
                ],
                status=422,
                name="milestones",
            )

    def on_post(self, data):
        qualification = self.request.validated["qualification"]
        if not qualification.get("period"):
            raise_operation_error(self.request, "Can't extend qualification without period")

        qualification["period"]["endDate"] = data["dueDate"] = calculate_framework_full_date(
            dt_from_iso(qualification["period"]["startDate"]),
            timedelta(days=self.qualification_extended_duration),
            framework=get_framework(),
            working_days=True,
            ceil=True,
        ).isoformat()
        self.update_next_check(qualification)
        super().on_post(data)
