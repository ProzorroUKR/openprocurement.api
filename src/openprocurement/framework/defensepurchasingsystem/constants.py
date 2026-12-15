from typing import Literal

from openprocurement.api.constants import AgreementType, FrameworkType

DefenseFrameworkType = Literal[FrameworkType.DEFENSE_PURCHASING_SYSTEM]  # type: ignore[valid-type]


DefenseAgreementType = Literal[AgreementType.DEFENSE_PURCHASING_SYSTEM]  # type: ignore[valid-type]
