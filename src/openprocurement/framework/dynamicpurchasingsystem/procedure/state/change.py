from openprocurement.framework.core.procedure.state.change import (
    ChangeState,
    TenderingChangeStateMixin,
)
from openprocurement.framework.dynamicpurchasingsystem.procedure.state.framework import (
    DPSFrameworkState,
)


class DPSChangeState(TenderingChangeStateMixin, DPSFrameworkState, ChangeState):
    pass
