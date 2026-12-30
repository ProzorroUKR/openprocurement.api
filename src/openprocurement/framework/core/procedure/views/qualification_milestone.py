from logging import getLogger

from openprocurement.api.procedure.context import get_object
from openprocurement.api.procedure.utils import get_items
from openprocurement.api.utils import context_unpack, json_view, update_logging_context
from openprocurement.framework.core.procedure.serializers.milestone import (
    MilestoneSerializer,
)
from openprocurement.framework.core.procedure.state.qualification_milestone import (
    QualificationMilestoneState,
)
from openprocurement.framework.core.procedure.utils import save_object
from openprocurement.framework.core.procedure.views.base import FrameworkBaseResource

LOGGER = getLogger(__name__)


def resolve_qualification_milestone(request):
    milestone_id = request.matchdict.get("milestone_id")
    if milestone_id:
        milestones = get_items(request, request.validated["qualification"], "milestones", milestone_id)
        request.validated["milestone"] = milestones[0]


class CoreQualificationMilestoneResource(FrameworkBaseResource):
    serializer_class = MilestoneSerializer
    state_class = QualificationMilestoneState

    def __init__(self, request, context=None):
        super().__init__(request, context)
        if context and request.matchdict:
            resolve_qualification_milestone(request)

    @json_view(permission="view_qualification")
    def collection_get(self):
        qualification = self.request.validated["qualification"]
        data = tuple(self.serializer_class(milestone).data for milestone in qualification.get("milestones", ""))
        return {"data": data}

    @json_view(permission="view_qualification")
    def get(self):
        return {"data": self.serializer_class(get_object("milestone")).data}

    def collection_post(self):
        self.state.validate_milestone_post_request()
        update_logging_context(self.request, {"milestone_id": "__new__"})

        milestone = self.request.validated["data"]
        qualification = self.request.validated["qualification"]
        if "milestones" not in qualification:
            qualification["milestones"] = []
        qualification["milestones"].append(milestone)

        self.state.on_post(milestone)

        if save_object(self.request, "qualification"):
            LOGGER.info(
                f"Created qualification milestone {milestone['id']}",
                extra=context_unpack(
                    self.request,
                    {"MESSAGE_ID": "qualification_milestone_create"},
                    {"milestone_id": milestone["id"]},
                ),
            )
            self.request.response.status = 201
            return {"data": self.serializer_class(milestone).data}
