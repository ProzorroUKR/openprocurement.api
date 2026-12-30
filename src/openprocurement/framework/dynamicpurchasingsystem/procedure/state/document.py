from openprocurement.framework.core.procedure.state.document import (
    FrameworkCancellationDocumentState,
    FrameworkChangeDocumentState,
)
from openprocurement.framework.core.procedure.state.framework import (
    TenderingFrameworkStateMixin,
)


class DPSFrameworkChangeDocumentState(TenderingFrameworkStateMixin, FrameworkChangeDocumentState):
    pass


class DPSFrameworkCancellationDocumentState(TenderingFrameworkStateMixin, FrameworkCancellationDocumentState):
    pass
