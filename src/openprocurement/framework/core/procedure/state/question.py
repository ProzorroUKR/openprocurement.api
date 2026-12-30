from logging import getLogger

from openprocurement.api.context import get_request, get_request_now
from openprocurement.api.procedure.state.base import BaseState
from openprocurement.api.utils import raise_operation_error
from openprocurement.api.validation import OPERATIONS
from openprocurement.framework.core.procedure.models.question import PatchQuestion, PostQuestion, Question
from openprocurement.framework.core.procedure.state.qualification import (
    QualificationState,
)
from openprocurement.framework.core.procedure.utils import is_submission_owner
from openprocurement.tender.core.procedure.utils import dt_from_iso

LOGGER = getLogger(__name__)


class QuestionState(BaseState):
    post_data_model = PostQuestion
    patch_data_model = PatchQuestion
    data_model = Question

    # --- request validation (called from the views) ---

    def validate_question_post_request(self):
        self.validate_input_data(self.get_post_data_model())

    def validate_question_patch_request(self):
        self.validate_item_owner("framework")
        self.validate_patch_input_data(self.get_patch_data_model())
        self.validate_patch_data_simple(self.get_data_model(), item_name="question")

    def validate_question_on_post(self):
        self.validate_framework_question_operation_not_in_allowed_status()
        self.validate_framework_question_operation_not_in_enquiry_period()

    def on_patch(self, before, after):
        self.validate_question_clarifications_until()
        self.validate_framework_question_operation_not_in_allowed_status()
        after["dateAnswered"] = get_request_now().isoformat()
        super().on_patch(before, after)

    def validate_framework_question_operation_not_in_allowed_status(self):
        if get_request().validated["framework"].get("status") != "active":
            raise_operation_error(
                get_request(),
                f"Can't {OPERATIONS.get(get_request().method)} question in current "
                f"({get_request().validated['framework']['status']}) framework status",
            )

    def validate_framework_question_operation_not_in_enquiry_period(self):
        framework = get_request().validated["framework"]
        enquiry_period = framework.get("enquiryPeriod")
        now = get_request_now()

        if (
            not enquiry_period
            or "startDate" not in enquiry_period
            or "endDate" not in enquiry_period
            or now < dt_from_iso(enquiry_period["startDate"])
            or now > dt_from_iso(enquiry_period["endDate"])
        ):
            raise_operation_error(
                get_request(),
                f"Question can be add only during the enquiry period: "
                f"from ({enquiry_period['startDate']}) to ({enquiry_period['endDate']}).",
            )

    def validate_question_clarifications_until(self):
        now = get_request_now()
        framework = get_request().validated["framework"]
        if clarifications_until := framework.get("enquiryPeriod", {}).get("clarificationsUntil"):
            if now > dt_from_iso(clarifications_until):
                raise_operation_error(
                    get_request(),
                    "Allowed to update question only before enquiryPeriod.clarificationsUntil",
                )


class NestedQuestionState(BaseState):
    post_data_model = PostQuestion
    patch_data_model = PatchQuestion
    data_model = Question

    object_name: str = ""
    # the statuses of the object its questions can be asked in
    post_statuses: tuple = ("pending",)
    # the statuses of the object its questions can be answered in
    patch_statuses: tuple = ("pending",)

    def validate_question_post_request(self):
        self.validate_input_data(self.get_post_data_model())
        self.validate_question_object_status(self.post_statuses)

    def validate_question_patch_request(self):
        self.validate_item_owner("framework")
        self.validate_patch_input_data(self.get_patch_data_model())
        self.validate_patch_data_simple(self.get_data_model(), item_name="question")
        self.validate_question_object_status(self.patch_statuses)

    def validate_question_object_status(self, statuses):
        status = self.request.validated[self.object_name]["status"]
        if status not in statuses:
            raise_operation_error(
                self.request,
                f"Can't {OPERATIONS.get(self.request.method)} question in current ({status}) {self.object_name} status",
            )

    def on_patch(self, before, after):
        after["dateAnswered"] = get_request_now().isoformat()
        super().on_patch(before, after)


class ChangeQuestionState(NestedQuestionState):
    object_name = "change"


class CancellationQuestionState(NestedQuestionState):
    object_name = "cancellation"


class QualificationQuestionState(NestedQuestionState):
    object_name = "qualification"
    # the decision does not close the questions: the submission completes only when they are answered
    post_statuses: tuple = ("pending", "active", "unsuccessful")
    patch_statuses: tuple = ("pending", "active", "unsuccessful")
    qualification_class = QualificationState

    def validate_question_post_request(self):
        self.validate_input_data(self.get_post_data_model())
        self.validate_question_object_status(self.post_statuses)
        self.validate_question_author()

    def validate_question_author(self):
        """
        unsuccessful and pending after period.endDate: the submission owner only
        active: everybody but the submission owner
        """
        qualification = self.request.validated["qualification"]
        status = qualification["status"]
        if status == "active":
            if is_submission_owner(self.request, qualification):
                raise_operation_error(
                    self.request,
                    "Submission owner can't add question to own active qualification",
                )
        elif status == "unsuccessful" or (status == "pending" and self.is_qualification_period_over(qualification)):
            if not is_submission_owner(self.request, qualification):
                raise_operation_error(self.request, "Forbidden", location="url", name="permission")
        else:
            raise_operation_error(
                self.request,
                "Can't add question before the end of qualification period",
            )

    @staticmethod
    def is_qualification_period_over(qualification):
        period_end_date = qualification.get("period", {}).get("endDate")
        return bool(period_end_date) and dt_from_iso(period_end_date) < get_request_now()

    def on_post(self, data):
        super().on_post(data)
        self.update_qualification_next_check()

    def on_patch(self, before, after):
        super().on_patch(before, after)
        self.update_qualification_next_check()

    def update_qualification_next_check(self):
        # the completion of the submission waits for the answer, not for a date
        qualification = self.request.validated["qualification"]
        self.qualification_class(self.request).update_next_check(qualification)
