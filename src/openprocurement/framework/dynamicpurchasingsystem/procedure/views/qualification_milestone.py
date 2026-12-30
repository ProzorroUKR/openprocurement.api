from cornice.resource import resource

from openprocurement.api.constants import FrameworkType
from openprocurement.api.utils import json_view
from openprocurement.framework.core.procedure.views.qualification_milestone import (
    CoreQualificationMilestoneResource,
)
from openprocurement.framework.dynamicpurchasingsystem.procedure.state.qualification_milestone import (
    DPSQualificationMilestoneState,
)


@resource(
    name=f"{FrameworkType.DYNAMIC_PURCHASING_SYSTEM}:Qualification Milestones",
    collection_path="/qualifications/{qualification_id}/milestones",
    path="/qualifications/{qualification_id}/milestones/{milestone_id}",
    description=f"{FrameworkType.DYNAMIC_PURCHASING_SYSTEM} qualification milestones",
    qualificationType=FrameworkType.DYNAMIC_PURCHASING_SYSTEM,
    accept="application/json",
)
class DPSQualificationMilestoneResource(CoreQualificationMilestoneResource):
    state_class = DPSQualificationMilestoneState

    @json_view(
        content_type="application/json",
        permission="edit_qualification",
    )
    def collection_post(self):
        return super().collection_post()
