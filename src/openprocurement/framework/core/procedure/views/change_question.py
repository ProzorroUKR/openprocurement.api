from logging import getLogger

from openprocurement.api.procedure.utils import set_item
from openprocurement.api.utils import context_unpack, json_view, update_logging_context
from openprocurement.framework.core.procedure.serializers.question import (
    QuestionSerializer,
)
from openprocurement.framework.core.procedure.state.question import ChangeQuestionState
from openprocurement.framework.core.procedure.utils import save_object
from openprocurement.framework.core.procedure.views.base import FrameworkBaseResource
from openprocurement.framework.core.procedure.views.change import resolve_change
from openprocurement.framework.core.procedure.views.question import resolve_question

LOGGER = getLogger(__name__)


class CoreChangeQuestionResource(FrameworkBaseResource):
    serializer_class = QuestionSerializer
    state_class = ChangeQuestionState
    route_name = "Framework Change Questions"

    def __init__(self, request, context=None):
        super().__init__(request, context)
        if context and request.matchdict:
            resolve_change(request)
            resolve_question(request, request.validated["change"])

    @json_view(permission="view_framework")
    def collection_get(self):
        framework = self.request.validated["framework"]
        change = self.request.validated["change"]
        data = tuple(
            self.serializer_class(question, framework=framework).data for question in change.get("questions", "")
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
        change = self.request.validated["change"]
        question = self.request.validated["data"]
        change.setdefault("questions", []).append(question)

        if save_object(self.request, "framework"):
            LOGGER.info(
                f"Created framework change question {question['id']}",
                extra=context_unpack(
                    self.request,
                    {"MESSAGE_ID": "framework_change_question_create"},
                    {"framework_id": framework["_id"], "change_id": change["id"], "question_id": question["id"]},
                ),
            )
            self.request.response.status = 201
            self.request.response.headers["Location"] = self.request.route_url(
                f"{framework['frameworkType']}:{self.route_name}",
                framework_id=framework["_id"],
                change_id=change["id"],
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
            change = self.request.validated["change"]
            question = self.request.validated["question"]
            set_item(change, "questions", question["id"], updated)
            self.state.on_patch(question, updated)
            if save_object(self.request, "framework"):
                LOGGER.info(
                    f"Updated framework change question {question['id']}",
                    extra=context_unpack(
                        self.request,
                        {"MESSAGE_ID": "framework_change_question_patch"},
                    ),
                )
                return {"data": self.serializer_class(updated, framework=framework).data}
