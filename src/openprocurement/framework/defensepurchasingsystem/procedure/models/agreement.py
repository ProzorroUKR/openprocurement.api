from openprocurement.api.constants import AgreementType
from openprocurement.framework.core.procedure.models.agreement import (
    Agreement as BaseAgreement,
)
from openprocurement.framework.core.procedure.models.organization import ProcuringEntity
from openprocurement.framework.defensepurchasingsystem.constants import DefenseAgreementType


class Agreement(BaseAgreement):
    agreementType: DefenseAgreementType = AgreementType.DEFENSE_PURCHASING_SYSTEM
    procuringEntity: ProcuringEntity
