from openprocurement.api.procedure.utils import get_items, set_item
from openprocurement.api.utils import context_unpack, json_view, update_logging_context
from openprocurement.framework.core.procedure.serializers.cancellation import (
    CancellationSerializer,
)
from openprocurement.framework.core.procedure.serializers.framework import (
    FrameworkSerializer,
)
from openprocurement.framework.core.procedure.views.base import FrameworkBaseResource
from openprocurement.tender.core.utils import context_view


def resolve_cancellation(request):
    match_dict = request.matchdict
    if match_dict.get("cancellation_id"):
        cancellation_id = match_dict["cancellation_id"]
        cancellations = get_items(request, request.validated["framework"], "cancellations", cancellation_id)
        request.validated["cancellation"] = cancellations[0]


class CoreCancellationResource(FrameworkBaseResource):
    serializer_class = CancellationSerializer

    def __init__(self, request, context=None):
        super().__init__(request, context)
        if context and request.matchdict:
            resolve_cancellation(request)

    @json_view(permission="view_framework")
    def collection_get(self):
        framework = self.request.validated["framework"]
        data = tuple(
            self.serializer_class(cancellation, framework=framework).data
            for cancellation in framework.get("cancellations", "")
        )
        return {"data": data}

    @json_view(permission="view_framework")
    @context_view(
        objs={
            "framework": (FrameworkSerializer, None),
        }
    )
    def get(self):
        framework = self.request.validated["framework"]
        cancellation = self.request.validated["cancellation"]
        return {"data": self.serializer_class(cancellation, framework=framework).data}

    @json_view(
        content_type="application/json",
        permission="edit_framework",
    )
    def collection_post(self):
        self.state.validate_cancellation_post_request()
        update_logging_context(self.request, {"cancellation_id": "__new__"})

        framework = self.request.validated["framework"]
        cancellation = self.request.validated["data"]
        self.state.on_cancellation_post(cancellation, framework)

        self.save_all_objects()
        self.LOGGER.info(
            f"Created framework cancellation {cancellation['id']}",
            extra=context_unpack(
                self.request,
                {"MESSAGE_ID": "framework_cancellation_create"},
                {"framework_id": framework["_id"], "cancellation_id": cancellation["id"]},
            ),
        )
        self.request.response.status = 201
        self.request.response.headers["Location"] = self.request.route_url(
            f"{framework['frameworkType']}:Framework Cancellation",
            framework_id=framework["_id"],
            cancellation_id=cancellation["id"],
        )
        return {"data": self.serializer_class(cancellation).data}

    @json_view(
        content_type="application/json",
        permission="edit_framework",
    )
    def patch(self):
        self.state.validate_cancellation_patch_request()
        updated = self.request.validated["data"]
        if updated:
            framework = self.request.validated["framework"]
            cancellation = self.request.validated["cancellation"]
            set_item(framework, "cancellations", cancellation["id"], updated)
            self.state.on_cancellation_patch(cancellation, updated, framework)
            self.save_all_objects()
            self.LOGGER.info(
                f"Updated framework cancellation {cancellation['id']}",
                extra=context_unpack(
                    self.request,
                    {"MESSAGE_ID": "framework_cancellation_patch"},
                ),
            )
            return {"data": self.serializer_class(updated, framework=framework).data}
