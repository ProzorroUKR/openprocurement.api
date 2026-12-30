from cornice.resource import resource

from openprocurement.api.constants import FrameworkType
from openprocurement.framework.core.procedure.views.cancellation import (
    CoreCancellationResource,
)
from openprocurement.framework.dynamicpurchasingsystem.procedure.state.cancellation import (
    DPSCancellationState,
)


@resource(
    name=f"{FrameworkType.DYNAMIC_PURCHASING_SYSTEM}:Framework Cancellation",
    collection_path="/frameworks/{framework_id}/cancellations",
    path="/frameworks/{framework_id}/cancellations/{cancellation_id}",
    frameworkType=FrameworkType.DYNAMIC_PURCHASING_SYSTEM,
    description="Framework related cancellations",
)
class FrameworkCancellationResource(CoreCancellationResource):
    state_class = DPSCancellationState
