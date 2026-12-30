from logging import getLogger

from openprocurement.api.procedure.utils import set_item
from openprocurement.api.utils import context_unpack, json_view, update_logging_context
from openprocurement.framework.core.procedure.serializers.question import (
    QuestionSerializer,
)
from openprocurement.framework.core.procedure.state.question import (
    QualificationQuestionState,
)
from openprocurement.framework.core.procedure.utils import save_object
from openprocurement.framework.core.procedure.views.base import FrameworkBaseResource
from openprocurement.framework.core.procedure.views.question import resolve_question

LOGGER = getLogger(__name__)


class CoreQualificationQuestionResource(FrameworkBaseResource):
    serializer_class = QuestionSerializer
    state_class = QualificationQuestionState
    route_name = "Qualification Questions"

    def __init__(self, request, context=None):
        super().__init__(request, context)
        if context and request.matchdict:
            resolve_question(request, request.validated["qualification"])

    @json_view(permission="view_qualification")
    def collection_get(self):
        qualification = self.request.validated["qualification"]
        data = tuple(
            self.serialize_question(question, qualification) for question in qualification.get("questions", "")
        )
        return {"data": data}

    @json_view(permission="view_qualification")
    def get(self):
        qualification = self.request.validated["qualification"]
        return {"data": self.serialize_question(self.request.validated["question"], qualification)}

    def serialize_question(self, question, qualification):
        return self.serializer_class(question, owner_token=qualification["framework_token"]).data

    @json_view(
        content_type="application/json",
        permission="create_question",
    )
    def collection_post(self):
        self.state.validate_question_post_request()
        update_logging_context(self.request, {"question_id": "__new__"})

        qualification = self.request.validated["qualification"]
        question = self.request.validated["data"]
        qualification.setdefault("questions", []).append(question)
        self.state.on_post(question)

        if save_object(self.request, "qualification"):
            LOGGER.info(
                f"Created qualification question {question['id']}",
                extra=context_unpack(
                    self.request,
                    {"MESSAGE_ID": "qualification_question_create"},
                    {"qualification_id": qualification["_id"], "question_id": question["id"]},
                ),
            )
            self.request.response.status = 201
            self.request.response.headers["Location"] = self.request.route_url(
                f"{qualification['qualificationType']}:{self.route_name}",
                qualification_id=qualification["_id"],
                question_id=question["id"],
            )
            return {"data": self.serialize_question(question, qualification)}

    @json_view(
        content_type="application/json",
        permission="edit_question",
    )
    def patch(self):
        self.state.validate_question_patch_request()
        updated = self.request.validated["data"]
        if updated:
            qualification = self.request.validated["qualification"]
            question = self.request.validated["question"]
            set_item(qualification, "questions", question["id"], updated)
            self.state.on_patch(question, updated)
            if save_object(self.request, "qualification"):
                LOGGER.info(
                    f"Updated qualification question {question['id']}",
                    extra=context_unpack(
                        self.request,
                        {"MESSAGE_ID": "qualification_question_patch"},
                    ),
                )
                return {"data": self.serialize_question(updated, qualification)}
