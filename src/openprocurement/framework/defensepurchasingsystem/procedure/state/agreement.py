from openprocurement.framework.core.procedure.state.agreement import AgreementState
from openprocurement.framework.defensepurchasingsystem.procedure.models.agreement import Agreement


class DefenseAgreementState(AgreementState):
    data_model = Agreement
