from cornice.resource import resource

from openprocurement.api.constants import FrameworkType
from openprocurement.api.database import atomic_transaction
from openprocurement.api.utils import json_view
from openprocurement.framework.core.procedure.views.qualification import (
    QualificationsResource,
)
from openprocurement.framework.core.utils import request_create_or_update_object
from openprocurement.framework.dynamicpurchasingsystem.procedure.state.framework import DPSFrameworkState


@resource(
    name=f"{FrameworkType.DYNAMIC_PURCHASING_SYSTEM}:Qualifications",
    collection_path="/qualifications",
    path="/qualifications/{qualification_id}",
    description=f"{FrameworkType.DYNAMIC_PURCHASING_SYSTEM} qualifications",
    qualificationType=FrameworkType.DYNAMIC_PURCHASING_SYSTEM,
    accept="application/json",
)
class DPSQualificationResource(QualificationsResource):
    state_class = DPSFrameworkState

    @json_view(
        content_type="application/json",
        permission="edit_qualification",
    )
    def patch(self):
        return super().patch()

    def save_all_objects(self):
        with atomic_transaction():
            self.state.qualification.requalify_submission(
                self.request.validated["qualification_src"],
                self.request.validated["qualification"],
            )
            for object_name in ("framework", "qualification", "submission", "agreement"):
                request_create_or_update_object(self.request, object_name)
