from openprocurement.framework.core.procedure.state.cancellation import (
    TenderingCancellationStateMixin,
)
from openprocurement.framework.dynamicpurchasingsystem.procedure.state.framework import (
    DPSFrameworkState,
)


class DPSCancellationState(TenderingCancellationStateMixin, DPSFrameworkState):
    pass
