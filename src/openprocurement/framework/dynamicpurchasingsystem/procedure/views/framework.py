from cornice.resource import resource

from openprocurement.api.constants import FrameworkType
from openprocurement.api.database import atomic_transaction
from openprocurement.api.utils import json_view
from openprocurement.framework.core.procedure.views.framework import FrameworksResource
from openprocurement.framework.core.utils import request_create_or_update_object
from openprocurement.framework.dynamicpurchasingsystem.procedure.state.framework import DPSFrameworkState


@resource(
    name=f"{FrameworkType.DYNAMIC_PURCHASING_SYSTEM}:Frameworks",
    collection_path="/frameworks",
    path="/frameworks/{framework_id}",
    description=f"{FrameworkType.DYNAMIC_PURCHASING_SYSTEM} frameworks",
    frameworkType=FrameworkType.DYNAMIC_PURCHASING_SYSTEM,
    accept="application/json",
)
class DPSFrameworkResource(FrameworksResource):
    state_class = DPSFrameworkState

    @json_view(
        content_type="application/json",
        permission="create_framework",
    )
    def collection_post(self):
        return super().collection_post()

    @json_view(
        content_type="application/json",
        permission="edit_framework",
    )
    def patch(self):
        return super().patch()

    def save_all_objects(self):
        with atomic_transaction():
            framework = self.request.validated["framework"]
            framework_src = self.request.validated["framework_src"]
            self.state.on_end_tendering_period(framework_src, framework)
            for object_name in ("framework", "qualification", "submission", "agreement"):
                request_create_or_update_object(self.request, object_name)
            self.state.invalidate_submissions(framework)
            self.state.cancel_pending_qualifications(framework_src, framework)
