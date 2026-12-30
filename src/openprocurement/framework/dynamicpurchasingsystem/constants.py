from typing import Literal

from openprocurement.api.constants import AgreementType, FrameworkType

DPSFrameworkType = Literal[FrameworkType.DYNAMIC_PURCHASING_SYSTEM]  # type: ignore[valid-type]


DPSAgreementType = Literal[AgreementType.DYNAMIC_PURCHASING_SYSTEM]  # type: ignore[valid-type]

QUALIFICATION_DURATION = 20
QUALIFICATION_EXTENDED_DURATION = 30
