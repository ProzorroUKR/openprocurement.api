from openprocurement.framework.core.procedure.state.agreement import AgreementState
from openprocurement.framework.dynamicpurchasingsystem.procedure.models.agreement import Agreement


class DPSAgreementState(AgreementState):
    data_model = Agreement
