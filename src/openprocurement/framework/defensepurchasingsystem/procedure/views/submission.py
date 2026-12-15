from cornice.resource import resource

from openprocurement.api.constants import FrameworkType
from openprocurement.api.utils import json_view
from openprocurement.framework.core.procedure.views.submission import (
    SubmissionsResource,
)
from openprocurement.framework.defensepurchasingsystem.procedure.state.framework import DefenseFrameworkState


@resource(
    name=f"{FrameworkType.DEFENSE_PURCHASING_SYSTEM}:Submissions",
    collection_path="/submissions",
    path="/submissions/{submission_id}",
    description=f"{FrameworkType.DEFENSE_PURCHASING_SYSTEM} submissions",
    submissionType=FrameworkType.DEFENSE_PURCHASING_SYSTEM,
    accept="application/json",
)
class DefenseSubmissionResource(SubmissionsResource):
    state_class = DefenseFrameworkState

    @json_view(
        content_type="application/json",
        permission="create_submission",
    )
    def collection_post(self):
        return super().collection_post()

    @json_view(
        content_type="application/json",
        permission="edit_submission",
    )
    def patch(self):
        return super().patch()
