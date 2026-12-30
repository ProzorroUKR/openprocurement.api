from typing import Literal

from openprocurement.api.constants import FrameworkType
from openprocurement.framework.core.procedure.models.submission import (
    PatchSubmission as BasePatchSubmission,
)
from openprocurement.framework.core.procedure.models.submission import (
    PostSubmission as BasePostSubmission,
)
from openprocurement.framework.core.procedure.models.submission import (
    Submission as BaseSubmission,
)
from openprocurement.framework.dynamicpurchasingsystem.constants import DPSFrameworkType


class PostSubmission(BasePostSubmission):
    submissionType: DPSFrameworkType = FrameworkType.DYNAMIC_PURCHASING_SYSTEM


class PatchSubmission(BasePatchSubmission):
    status: Literal["draft", "pending", "active", "deleted"] | None = None


class Submission(BaseSubmission):
    submissionType: DPSFrameworkType = FrameworkType.DYNAMIC_PURCHASING_SYSTEM
    status: Literal["draft", "pending", "active", "invalid", "deleted", "complete"] = "draft"
