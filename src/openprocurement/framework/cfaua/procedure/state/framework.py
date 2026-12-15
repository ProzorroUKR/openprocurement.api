from openprocurement.framework.cfaua.procedure.state.agreement import AgreementState
from openprocurement.framework.core.procedure.state.framework import FrameworkState


class CFAUAFrameworkState(FrameworkState):
    agreement_class = AgreementState
