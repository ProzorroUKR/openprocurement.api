from openprocurement.api.auth import AccreditationLevel
from openprocurement.api.context import get_request_now
from openprocurement.api.procedure.context import get_agreement, get_tender
from openprocurement.api.procedure.validation import validate_accreditation_level
from openprocurement.api.utils import get_root_tender, raise_operation_error, request_fetch_agreement
from openprocurement.tender.core.procedure.context import get_request
from openprocurement.tender.core.procedure.models.question import PatchQuestion, PostQuestion, Question
from openprocurement.tender.core.procedure.state.tender import TenderState
from openprocurement.tender.core.procedure.utils import get_supplier_contract
from openprocurement.tender.core.procedure.validation import validate_shortlisted_firms_author


class TenderQuestionStateMixin:
    post_data_model = PostQuestion
    patch_data_model = PatchQuestion
    data_model = Question

    question_create_accreditations: set = (AccreditationLevel.ACCR_4,)  # formerly tender.edit_accreditations

    # open family: questions can be added/updated only in these tender statuses (None = no extra check)
    question_operation_allowed_tender_statuses: tuple | None = ("active.tendering",)
    # tenders with shortlistedFirms (e.g. competitiveDialogue stage 2): only shortlisted firms may ask
    question_shortlisted_firms_author_check = False

    def validate_question_post_request(self):
        self.validate_input_data(self.get_post_data_model())

    def validate_question_related_item(self, question):
        """a question of an item / lot is related to one of the tender items / lots"""
        question_of = question.get("questionOf")
        related_item = question.get("relatedItem")
        if not related_item:
            return
        tender = get_tender()
        for obj_name in ("lot", "item"):
            if question_of == obj_name and related_item not in [i["id"] for i in tender.get(f"{obj_name}s", []) if i]:
                raise_operation_error(
                    self.request,
                    [f"relatedItem should be one of {obj_name}s"],
                    status=422,
                    name="relatedItem",
                )

    def validate_question_patch_request(self):
        self.validate_item_owner("tender")
        self.validate_patch_input_data(self.get_patch_data_model())
        self.validate_patch_data_simple(
            self.get_data_model(), "question", context={"root": get_root_tender(self.request)}
        )

    def question_on_post(self, question):
        self.validate_question_related_item(question)
        self.validate_question_accreditation_level()
        self.validate_question_on_post(question)

        self.always(get_tender())

    def question_on_patch(self, before, question):
        self.validate_question_on_patch(before, question)
        question["dateAnswered"] = get_request_now().isoformat()

        self.always(get_tender())

    def validate_question_on_post(self, question):
        tender = get_tender()
        self.validate_question_add(tender)
        self.validate_question_operation(tender, question)
        self.validate_question_author(question)

    def validate_question_on_patch(self, before, question):
        tender = get_tender()
        self.validate_question_update(tender)
        self.validate_question_operation(tender, question)
        self.validate_question_author(question)

    def validate_question_accreditation_level(self):
        if not self.question_create_accreditations:
            raise AttributeError("Question create accreditations are not configured")
        validate_accreditation_level(
            levels=self.question_create_accreditations,
            item="question",
            operation="creation",
        )(get_request())

    def validate_question_operation(self, tender, question):
        items_dict = {item["id"]: item.get("relatedLot") for item in tender.get("items", [])}
        if any(
            lot["status"] != "active"
            for lot in tender.get("lots", [])
            if question["questionOf"] == "lot"
            and lot["id"] == question["relatedItem"]
            or question["questionOf"] == "item"
            and lot["id"] == items_dict[question["relatedItem"]]
        ):
            raise_operation_error(
                get_request(),
                "Can add/update question only in active lot status",
            )
        statuses = self.question_operation_allowed_tender_statuses
        if statuses is not None and tender["status"] not in statuses:
            raise_operation_error(
                get_request(),
                "Can't update question in current ({}) tender status".format(tender["status"]),
            )

    def validate_question_add(self, tender):
        now = get_request_now().isoformat()
        enquiry_period = tender.get("enquiryPeriod")

        if not enquiry_period or not enquiry_period["startDate"] <= now <= enquiry_period["endDate"]:
            raise_operation_error(
                get_request(),
                "Can add question only in enquiryPeriod",
            )

    def validate_question_update(self, tender):
        now = get_request_now().isoformat()
        enquiry_period = tender["enquiryPeriod"]

        if tender["status"] not in ("active.enquiries", "active.tendering"):
            raise_operation_error(
                get_request(),
                "Can't update question in current ({}) tender status".format(tender["status"]),
            )

        if "clarificationsUntil" in enquiry_period and now > enquiry_period["clarificationsUntil"]:
            raise_operation_error(
                get_request(),
                "Can update question only before enquiryPeriod.clarificationsUntil",
            )

    def validate_question_author(self, question):
        tender = get_tender()

        if self.question_shortlisted_firms_author_check:
            validate_shortlisted_firms_author(get_request(), tender, question, "question")

        if not tender["config"]["hasPreSelectionAgreement"]:
            return

        request_fetch_agreement(get_request(), tender["agreements"][0]["id"])
        agreement = get_agreement()

        supplier_contract = get_supplier_contract(
            agreement["contracts"],
            [question["author"]],
        )
        if not supplier_contract:
            raise_operation_error(get_request(), "Forbidden to add question for non-qualified suppliers")


class TenderQuestionState(TenderQuestionStateMixin, TenderState):
    pass
