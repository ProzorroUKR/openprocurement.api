from cornice.resource import resource

from openprocurement.api.constants import FrameworkType
from openprocurement.api.utils import json_view
from openprocurement.framework.core.procedure.views.framework import FrameworksResource
from openprocurement.framework.defensepurchasingsystem.procedure.state.framework import DefenseFrameworkState


@resource(
    name=f"{FrameworkType.DEFENSE_PURCHASING_SYSTEM}:Frameworks",
    collection_path="/frameworks",
    path="/frameworks/{framework_id}",
    description=f"{FrameworkType.DEFENSE_PURCHASING_SYSTEM} frameworks",
    frameworkType=FrameworkType.DEFENSE_PURCHASING_SYSTEM,
    accept="application/json",
)
class DefenseFrameworkResource(FrameworksResource):
    state_class = DefenseFrameworkState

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
