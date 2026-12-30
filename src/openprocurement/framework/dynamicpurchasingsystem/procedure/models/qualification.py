from typing import Any, Literal

from openprocurement.api.constants import FrameworkType
from openprocurement.api.procedure.models.period import Period
from openprocurement.framework.core.procedure.models.qualification import (
    PatchQualification as BasePatchQualification,
)
from openprocurement.framework.core.procedure.models.qualification import (
    Qualification as BaseQualification,
)
from openprocurement.framework.core.procedure.models.qualification_milestone import (
    QualificationMilestoneListMixin,
)
from openprocurement.framework.core.procedure.models.question import Question
from openprocurement.framework.dynamicpurchasingsystem.constants import DPSFrameworkType


class PatchQualification(BasePatchQualification):
    status: Literal["pending", "active", "unsuccessful", "cancelled"] | None = None


class Qualification(QualificationMilestoneListMixin, BaseQualification):
    qualificationType: DPSFrameworkType = FrameworkType.DYNAMIC_PURCHASING_SYSTEM
    status: Literal["pending", "active", "unsuccessful", "cancelled"] = "pending"
    period: Period | None = None
    questions: list[Question] | None = None
    complaints: list[Any] | None = None
