from openprocurement.api.procedure.utils import get_items, set_item
from openprocurement.api.utils import context_unpack, json_view, update_logging_context
from openprocurement.framework.core.procedure.serializers.change import ChangeSerializer
from openprocurement.framework.core.procedure.serializers.framework import (
    FrameworkSerializer,
)
from openprocurement.framework.core.procedure.state.change import ChangeState
from openprocurement.framework.core.procedure.views.base import FrameworkBaseResource
from openprocurement.tender.core.utils import context_view


def resolve_change(request):
    match_dict = request.matchdict
    if match_dict.get("change_id"):
        change_id = match_dict["change_id"]
        changes = get_items(request, request.validated["framework"], "changes", change_id)
        request.validated["change"] = changes[0]


class CoreChangeResource(FrameworkBaseResource):
    serializer_class = ChangeSerializer
    state_class = ChangeState

    def __init__(self, request, context=None):
        super().__init__(request, context)
        if context and request.matchdict:
            resolve_change(request)

    @json_view(permission="view_framework")
    def collection_get(self):
        """
        List changes
        """
        framework = self.request.validated["framework"]
        data = tuple(self.serializer_class(change, framework=framework).data for change in framework.get("changes", []))
        return {"data": data}

    @json_view(permission="view_framework")
    @context_view(
        objs={
            "framework": (FrameworkSerializer, None),
        }
    )
    def get(self):
        """
        Retrieving the question
        """
        framework = self.request.validated["framework"]
        change = self.request.validated["change"]
        data = self.serializer_class(change, framework=framework).data
        return {"data": data}

    @json_view(
        content_type="application/json",
        permission="edit_framework",
    )
    def collection_post(self):
        self.state.validate_change_post_request()
        update_logging_context(self.request, {"change_id": "__new__"})

        framework = self.request.validated["framework"]
        change = self.request.validated["data"]
        self.state.validate_change_on_post(change, framework)
        self.state.on_post(change, framework)

        self.save_all_objects()
        self.LOGGER.info(
            f"Created framework change {change['id']}",
            extra=context_unpack(
                self.request,
                {"MESSAGE_ID": "framework_change_create"},
                {"framework_id": framework["_id"], "change_id": change["id"]},
            ),
        )
        self.request.response.status = 201
        self.request.response.headers["Location"] = self.request.route_url(
            f"{framework['frameworkType']}:Framework Change",
            framework_id=framework["_id"],
            change_id=change["id"],
        )
        return {"data": self.serializer_class(change).data}


class CoreTenderingChangeResource(CoreChangeResource):
    @json_view(
        content_type="application/json",
        permission="edit_framework",
    )
    def patch(self):
        self.state.validate_change_patch_request()
        updated = self.request.validated["data"]
        if updated:
            framework = self.request.validated["framework"]
            change = self.request.validated["change"]
            set_item(framework, "changes", change["id"], updated)
            self.state.on_change_patch(change, updated, framework)
            self.save_all_objects()
            self.LOGGER.info(
                f"Updated framework change {change['id']}",
                extra=context_unpack(
                    self.request,
                    {"MESSAGE_ID": "framework_change_patch"},
                ),
            )
            return {"data": self.serializer_class(updated, framework=framework).data}
