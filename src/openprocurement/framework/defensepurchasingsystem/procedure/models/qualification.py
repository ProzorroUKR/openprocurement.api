from openprocurement.api.constants import FrameworkType
from openprocurement.framework.core.procedure.models.qualification import (
    Qualification as BaseQualification,
)
from openprocurement.framework.defensepurchasingsystem.constants import DefenseFrameworkType


class Qualification(BaseQualification):
    qualificationType: DefenseFrameworkType = FrameworkType.DEFENSE_PURCHASING_SYSTEM
