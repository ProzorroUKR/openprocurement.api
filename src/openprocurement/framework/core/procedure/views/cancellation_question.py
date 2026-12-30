from logging import getLogger

from openprocurement.api.procedure.utils import set_item
from openprocurement.api.utils import context_unpack, json_view, update_logging_context
from openprocurement.framework.core.procedure.serializers.question import (
    QuestionSerializer,
)
from openprocurement.framework.core.procedure.state.question import (
    CancellationQuestionState,
)
from openprocurement.framework.core.procedure.utils import save_object
from openprocurement.framework.core.procedure.views.base import FrameworkBaseResource
from openprocurement.framework.core.procedure.views.cancellation import (
    resolve_cancellation,
)
from openprocurement.framework.core.procedure.views.question import resolve_question

LOGGER = getLogger(__name__)


class CoreCancellationQuestionResource(FrameworkBaseResource):
    serializer_class = QuestionSerializer
    state_class = CancellationQuestionState
    route_name = "Framework Cancellation Questions"

    def __init__(self, request, context=None):
        super().__init__(request, context)
        if context and request.matchdict:
            resolve_cancellation(request)
            resolve_question(request, request.validated["cancellation"])

    @json_view(permission="view_framework")
    def collection_get(self):
        framework = self.request.validated["framework"]
        cancellation = self.request.validated["cancellation"]
        data = tuple(
            self.serializer_class(question, framework=framework).data for question in cancellation.get("questions", "")
        )
        return {"data": data}

    @json_view(permission="view_framework")
    def get(self):
        framework = self.request.validated["framework"]
        question = self.request.validated["question"]
        return {"data": self.serializer_class(question, framework=framework).data}

    @json_view(
        content_type="application/json",
        permission="create_question",
    )
    def collection_post(self):
        self.state.validate_question_post_request()
        update_logging_context(self.request, {"question_id": "__new__"})

        framework = self.request.validated["framework"]
        cancellation = self.request.validated["cancellation"]
        question = self.request.validated["data"]
        cancellation.setdefault("questions", []).append(question)

        if save_object(self.request, "framework"):
            LOGGER.info(
                f"Created framework cancellation question {question['id']}",
                extra=context_unpack(
                    self.request,
                    {"MESSAGE_ID": "framework_cancellation_question_create"},
                    {
                        "framework_id": framework["_id"],
                        "cancellation_id": cancellation["id"],
                        "question_id": question["id"],
                    },
                ),
            )
            self.request.response.status = 201
            self.request.response.headers["Location"] = self.request.route_url(
                f"{framework['frameworkType']}:{self.route_name}",
                framework_id=framework["_id"],
                cancellation_id=cancellation["id"],
                question_id=question["id"],
            )
            return {"data": self.serializer_class(question, framework=framework).data}

    @json_view(
        content_type="application/json",
        permission="edit_question",
    )
    def patch(self):
        self.state.validate_question_patch_request()
        updated = self.request.validated["data"]
        if updated:
            framework = self.request.validated["framework"]
            cancellation = self.request.validated["cancellation"]
            question = self.request.validated["question"]
            set_item(cancellation, "questions", question["id"], updated)
            self.state.on_patch(question, updated)
            if save_object(self.request, "framework"):
                LOGGER.info(
                    f"Updated framework cancellation question {question['id']}",
                    extra=context_unpack(
                        self.request,
                        {"MESSAGE_ID": "framework_cancellation_question_patch"},
                    ),
                )
                return {"data": self.serializer_class(updated, framework=framework).data}
