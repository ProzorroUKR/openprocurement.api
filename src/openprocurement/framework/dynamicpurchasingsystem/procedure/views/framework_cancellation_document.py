from cornice.resource import resource

from openprocurement.api.constants import FrameworkType
from openprocurement.api.utils import json_view
from openprocurement.framework.core.procedure.views.document import (
    CoreFrameworkCancellationDocumentResource,
)
from openprocurement.framework.dynamicpurchasingsystem.procedure.state.document import (
    DPSFrameworkCancellationDocumentState,
)


@resource(
    name=f"{FrameworkType.DYNAMIC_PURCHASING_SYSTEM}:Framework Cancellation Documents",
    collection_path="/frameworks/{framework_id}/cancellations/{cancellation_id}/documents",
    path="/frameworks/{framework_id}/cancellations/{cancellation_id}/documents/{document_id}",
    frameworkType=FrameworkType.DYNAMIC_PURCHASING_SYSTEM,
    description="Framework cancellation related binary files (PDFs, etc.)",
)
class FrameworkCancellationDocumentResource(CoreFrameworkCancellationDocumentResource):
    state_class = DPSFrameworkCancellationDocumentState

    @json_view(permission="view_framework")
    def collection_get(self):
        return super().collection_get()

    @json_view(permission="view_framework")
    def get(self):
        return super().get()

    @json_view(
        permission="edit_framework",
    )
    def collection_post(self):
        return super().collection_post()

    @json_view(
        permission="edit_framework",
    )
    def put(self):
        return super().put()

    @json_view(
        content_type="application/json",
        permission="edit_framework",
    )
    def patch(self):
        return super().patch()
