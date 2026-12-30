from openprocurement.framework.core.procedure.state.qualification_milestone import (
    QualificationMilestoneState,
)
from openprocurement.framework.dynamicpurchasingsystem.constants import (
    QUALIFICATION_EXTENDED_DURATION,
)


class DPSQualificationMilestoneState(QualificationMilestoneState):
    milestone_post_allowed_framework_statuses: tuple = ("active.qualification", "active")
    qualification_extended_duration = QUALIFICATION_EXTENDED_DURATION
