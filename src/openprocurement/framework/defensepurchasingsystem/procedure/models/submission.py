from openprocurement.api.constants import FrameworkType
from openprocurement.framework.core.procedure.models.submission import (
    PostSubmission as BasePostSubmission,
)
from openprocurement.framework.core.procedure.models.submission import (
    Submission as BaseSubmission,
)
from openprocurement.framework.defensepurchasingsystem.constants import DefenseFrameworkType


class PostSubmission(BasePostSubmission):
    submissionType: DefenseFrameworkType = FrameworkType.DEFENSE_PURCHASING_SYSTEM


class Submission(BaseSubmission):
    submissionType: DefenseFrameworkType = FrameworkType.DEFENSE_PURCHASING_SYSTEM
