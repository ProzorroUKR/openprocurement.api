from cornice.resource import resource

from openprocurement.api.constants import FrameworkType
from openprocurement.api.utils import json_view
from openprocurement.framework.core.procedure.views.qualification import (
    QualificationsResource,
)
from openprocurement.framework.defensepurchasingsystem.procedure.state.framework import DefenseFrameworkState


@resource(
    name=f"{FrameworkType.DEFENSE_PURCHASING_SYSTEM}:Qualifications",
    collection_path="/qualifications",
    path="/qualifications/{qualification_id}",
    description=f"{FrameworkType.DEFENSE_PURCHASING_SYSTEM} qualifications",
    qualificationType=FrameworkType.DEFENSE_PURCHASING_SYSTEM,
    accept="application/json",
)
class DefenseQualificationResource(QualificationsResource):
    state_class = DefenseFrameworkState

    @json_view(
        content_type="application/json",
        permission="edit_qualification",
    )
    def patch(self):
        return super().patch()
