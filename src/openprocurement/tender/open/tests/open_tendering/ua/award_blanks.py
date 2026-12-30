from datetime import timedelta
from unittest import mock

from openprocurement.api.constants import (
    REJECTION_REASONS_DICTIONARIES,
    REJECTION_REASONS_RULES,
)
from openprocurement.api.utils import get_now
from openprocurement.tender.core.constants import QUALIFICATION_ACTIVATION_BLOCKING_CRITERIA
from openprocurement.tender.core.procedure.models.rejection_reason import (
    RejectionReason,
)
from openprocurement.tender.core.tests.rejection_reasons import (
    LAW_4888_TENDERS_FROM_PATH,
    get_rejection_reason_codes,
    get_rejection_reasons_dictionary,
)
from openprocurement.tender.core.tests.utils import change_auth

TENDERER_REASON_CODE = "REJECTION.OTHER.BID_EXPIRED"
WINNER_REASON_CODE = "REJECTION.OTHER.REFUSAL_TO_SIGN_CONTRACT"
PRICE_QUOTATION_REASON_CODE = "REJECTION.OTHER.MULTIPLE_PROPOSALS_PQ"

# the rejection reasons dictionary of openTendering (Law 4888)
REJECTION_REASONS = get_rejection_reasons_dictionary("openTendering")

LAW_4888_LEGISLATION_IDENTIFIER = {
    "id": "4888-IX",
    "legalName": 'Закон України "Про публічні закупівлі"',
    "legalName_en": 'Law of Ukraine "On Public Procurement"',
}

# the rejection reasons with the details set by the system
TENDERER_REASON = {
    "code": TENDERER_REASON_CODE,
    "title": "Закінчення строку дії тендерної пропозиції/варіанта",
    "title_en": "Expiration of the bid/variant validity period",
    "description": "Тендерна пропозиція / варіант є такою/таким, строк дії якої/якого закінчився.",
    "description_en": "The bid/variant has expired.",
    "relatesTo": "tenderer",
    "scheme": "LAW4888",
    "legislation": [
        {
            "version": "2026-05-27",
            "identifier": {
                **LAW_4888_LEGISLATION_IDENTIFIER,
                "uri": "https://zakon.rada.gov.ua/laws/show/en/4888-20?lang=uk#n1080",
            },
            "type": "NATIONAL_LEGISLATION",
            "article": "Абзац 4 пункту 2 частини 1 статті 34",
            "article_en": "Paragraph 4 of clause 2 of part 1 of article 34",
        }
    ],
}
WINNER_REASON = {
    "code": WINNER_REASON_CODE,
    "title": "Відмова від підписання або непідписання договору",
    "title_en": "Refusal or failure to sign the contract",
    "description": REJECTION_REASONS[WINNER_REASON_CODE]["description"],
    "description_en": REJECTION_REASONS[WINNER_REASON_CODE]["description_en"],
    "relatesTo": "winner",
    "scheme": "LAW4888",
    "legislation": [
        {
            "version": "2026-05-27",
            "identifier": {
                **LAW_4888_LEGISLATION_IDENTIFIER,
                "uri": "https://zakon.rada.gov.ua/laws/show/en/4888-20?lang=uk#n1085",
            },
            "type": "NATIONAL_LEGISLATION",
            "article": "Абзац 2 пункту 3 частини 1 статті 34",
            "article_en": "Paragraph 2 of clause 3 of part 1 of article 34",
        }
    ],
}


def get_open_tendering_reason_codes(*relates_to):
    """the codes of the rules dictionary of openTendering with the `relatesTo` values"""
    return get_rejection_reason_codes("openTendering", *relates_to)


def rejection_reasons_dictionaries(self):
    """the dictionary entries are valid rejection reasons, the rules refer to the codes of their dictionary"""
    for dictionary, reasons in REJECTION_REASONS_DICTIONARIES.items():
        for code, entry in reasons.items():
            reason = {"code": code, **entry}
            # the reason is kept as it is in the dictionary (the empty legislation as well)
            self.assertEqual(RejectionReason.validate_data(reason), reason, (dictionary, code))

    for procedure, rules in REJECTION_REASONS_RULES.items():
        stages_rules = [rules] if "codes" in rules else [rules[stage] for stage in ("stage1", "stage2")]
        if rules["dictionary"] is None:
            # the procedure is rejected without the rejection reasons
            self.assertEqual([stage_rules["codes"] for stage_rules in stages_rules], [[]], procedure)
            continue
        reasons = REJECTION_REASONS_DICTIONARIES[rules["dictionary"]]
        for stage_rules in stages_rules:
            for code in stage_rules["codes"]:
                self.assertIn(code, reasons, procedure)

    # the dictionaries have the same codes with the different details
    code = "REJECTION.OTHER.REFUSAL_TO_SIGN_CONTRACT"
    self.assertEqual(get_rejection_reasons_dictionary("openTendering")[code]["scheme"], "LAW4888")
    self.assertEqual(get_rejection_reasons_dictionary("requestForProposal")[code]["scheme"], "ORGANIZER_RULES")
    self.assertEqual(get_rejection_reasons_dictionary("requestForProposal")[code]["legislation"], [])

    # openTendering: the bidder and the winner reasons
    self.assertEqual(len(get_open_tendering_reason_codes("tenderer")), 21)
    self.assertEqual(len(get_open_tendering_reason_codes("tenderer", "winner")), 25)


# TenderAwardRejectionReasonsTest


def patch_award(self, data, status=200):
    return self.app.patch_json(
        "/tenders/{}/awards/{}?acc_token={}".format(self.tender_id, self.award_id, self.tender_token),
        {"data": data},
        status=status,
    )


def patch_tender_award_rejection_reasons_required(self):
    self.add_sign_doc(self.tender_id, self.tender_token, docs_url=f"/awards/{self.award_id}/documents")
    unsuccessful_data = {"status": "unsuccessful", "qualified": False, "eligible": False}

    response = patch_award(self, unsuccessful_data, status=422)
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "rejectionReasons", "description": ["This field is required."]}],
    )

    response = patch_award(self, {**unsuccessful_data, "rejectionReasons": []}, status=422)
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "rejectionReasons", "description": ["Please provide at least 1 item."]}],
    )

    response = patch_award(self, {**unsuccessful_data, "rejectionReasons": [{}]}, status=422)
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "rejectionReasons", "description": [{"code": ["This field is required."]}]}],
    )

    # the award is not changed
    response = self.app.get("/tenders/{}/awards/{}".format(self.tender_id, self.award_id))
    self.assertEqual(response.json["data"]["status"], "pending")
    self.assertNotIn("rejectionReasons", response.json["data"])


def patch_tender_award_rejection_reasons_law_4888_procedure(self):
    """openTendering is a procedure of Law 4888: its tenders have the rejection reasons regardless of the date"""
    self.add_sign_doc(self.tender_id, self.tender_token, docs_url=f"/awards/{self.award_id}/documents")
    unsuccessful_data = {"status": "unsuccessful", "qualified": False, "eligible": False}

    with mock.patch(LAW_4888_TENDERS_FROM_PATH, get_now() + timedelta(days=1)):
        response = patch_award(self, unsuccessful_data, status=422)
        self.assertEqual(
            response.json["errors"],
            [{"location": "body", "name": "rejectionReasons", "description": ["This field is required."]}],
        )

        response = patch_award(self, {**unsuccessful_data, "rejectionReasons": [{"code": TENDERER_REASON_CODE}]})
        self.assertEqual(response.json["data"]["status"], "unsuccessful")
        self.assertEqual(response.json["data"]["rejectionReasons"], [TENDERER_REASON])


def patch_tender_award_rejection_reasons_rogue_fields(self):
    # title/description of the award are still allowed
    for field_name in ("title", "title_en", "description", "description_en"):
        response = patch_award(self, {field_name: "Відхилено"})
        self.assertEqual(response.json["data"][field_name], "Відхилено")

    # the details of a rejection reason are set by the system
    for field_name, value in (
        ("title", "Відхилено"),
        ("description", "Відхилено"),
        ("relatesTo", "tenderer"),
        ("scheme", "LAW4888"),
        ("legislation", []),
    ):
        response = patch_award(
            self,
            {"rejectionReasons": [{"code": TENDERER_REASON_CODE, field_name: value}]},
            status=422,
        )
        self.assertEqual(
            response.json["errors"],
            [{"location": "body", "name": "rejectionReasons", "description": {field_name: "Rogue field"}}],
        )


def patch_tender_award_rejection_reasons_invalid_code(self):
    choices = get_open_tendering_reason_codes("tenderer", "winner")
    for code in ("REJECTION.UNKNOWN", PRICE_QUOTATION_REASON_CODE):
        response = patch_award(self, {"rejectionReasons": [{"code": code}]}, status=422)
        self.assertEqual(
            response.json["errors"],
            [
                {
                    "location": "body",
                    "name": "rejectionReasons",
                    "description": [{"code": [f"Value must be one of {choices}."]}],
                }
            ],
        )

    # only the invalid items are reported
    response = patch_award(
        self,
        {"rejectionReasons": [{"code": TENDERER_REASON_CODE}, {"code": PRICE_QUOTATION_REASON_CODE}]},
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "rejectionReasons",
                "description": [{"code": [f"Value must be one of {choices}."]}],
            }
        ],
    )

    response = patch_award(
        self,
        {"rejectionReasons": [{"code": TENDERER_REASON_CODE}, {"code": TENDERER_REASON_CODE, "rationale": "1"}]},
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "rejectionReasons", "description": ["Items should be unique by fields: code"]}],
    )


def patch_tender_award_rejection_reasons(self):
    # the reasons can be set to a pending award (before the decision)
    response = patch_award(
        self,
        {"rejectionReasons": [{"code": TENDERER_REASON_CODE, "rationale": "Строк дії пропозиції закінчився"}]},
    )
    self.assertEqual(response.json["data"]["status"], "pending")
    self.assertEqual(
        response.json["data"]["rejectionReasons"],
        [{**TENDERER_REASON, "rationale": "Строк дії пропозиції закінчився"}],
    )

    # the reasons are replaced with the passed ones (the previous rationale is not kept)
    response = patch_award(self, {"rejectionReasons": [{"code": WINNER_REASON_CODE}]})
    self.assertEqual(response.json["data"]["rejectionReasons"], [WINNER_REASON])

    # an award with the rejection reasons can't be activated
    self.add_sign_doc(self.tender_id, self.tender_token, docs_url=f"/awards/{self.award_id}/documents")
    response = patch_award(self, {"status": "active", "qualified": True, "eligible": True}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "rejectionReasons",
                "description": ["Can't update award to active status with rejectionReasons"],
            }
        ],
    )

    # the reasons can be removed
    response = patch_award(self, {"rejectionReasons": None})
    self.assertNotIn("rejectionReasons", response.json["data"])

    # the award is rejected for the bidder and the winner reasons
    response = patch_award(
        self,
        {
            "status": "unsuccessful",
            "qualified": False,
            "eligible": False,
            "rejectionReasons": [
                {"code": TENDERER_REASON_CODE, "rationale": "Строк дії пропозиції закінчився"},
                {"code": WINNER_REASON_CODE},
            ],
        },
    )
    expected_reasons = [{**TENDERER_REASON, "rationale": "Строк дії пропозиції закінчився"}, WINNER_REASON]
    award = response.json["data"]
    self.assertEqual(award["status"], "unsuccessful")
    self.assertEqual(award["rejectionReasons"], expected_reasons)
    self.assertNotIn("title", award)
    self.assertNotIn("description", award)

    response = self.app.get("/tenders/{}/awards/{}".format(self.tender_id, self.award_id))
    self.assertEqual(response.json["data"]["rejectionReasons"], expected_reasons)
    response = self.app.get("/tenders/{}".format(self.tender_id))
    award = [a for a in response.json["data"]["awards"] if a["id"] == self.award_id][0]
    self.assertEqual(award["rejectionReasons"], expected_reasons)

    # the reasons of the decision can't be changed
    response = patch_award(self, {"rejectionReasons": [{"code": TENDERER_REASON_CODE}]}, status=403)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "data",
                "description": "Can't update rejectionReasons in current (unsuccessful) status",
            }
        ],
    )


def patch_tender_award_rejection_reasons_cancelled(self):
    self.add_sign_doc(self.tender_id, self.tender_token, docs_url=f"/awards/{self.award_id}/documents")
    response = patch_award(
        self,
        {
            "status": "unsuccessful",
            "qualified": False,
            "eligible": False,
            "rejectionReasons": [{"code": TENDERER_REASON_CODE}],
        },
    )
    self.assertEqual(response.json["data"]["rejectionReasons"], [TENDERER_REASON])

    # the decision is cancelled: the reasons stay with the cancelled award
    response = patch_award(self, {"status": "cancelled"})
    self.assertEqual(response.json["data"]["status"], "cancelled")
    self.assertEqual(response.json["data"]["rejectionReasons"], [TENDERER_REASON])

    # the reasons of the cancelled decision can't be changed
    response = patch_award(self, {"rejectionReasons": None}, status=403)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "data",
                "description": "Can't update rejectionReasons in current (cancelled) status",
            }
        ],
    )

    # the awards generated instead of the cancelled one have no reasons
    response = self.app.get("/tenders/{}/awards".format(self.tender_id))
    awards = [award for award in response.json["data"] if award["id"] != self.award_id]
    self.assertIn("pending", [award["status"] for award in awards])
    for award in awards:
        self.assertNotIn("rejectionReasons", award)


def award_activation_blocked_by_exclusion_criteria(self):
    response = self.app.get("/tenders/{}/criteria".format(self.tender_id))
    requirement_ids = {
        criterion["classification"]["id"]: criterion["requirementGroups"][0]["requirements"][0]["id"]
        for criterion in response.json["data"]
        if criterion["classification"]["id"] in QUALIFICATION_ACTIVATION_BLOCKING_CRITERIA
    }
    self.assertEqual(set(requirement_ids), set(QUALIFICATION_ACTIVATION_BLOCKING_CRITERIA))

    award_path = "/tenders/{}/awards/{}".format(self.tender_id, self.award_id)
    response = self.app.post_json(
        "{}/requirement_responses?acc_token={}".format(award_path, self.tender_token),
        {"data": [{"requirement": {"id": req_id}, "value": True} for req_id in requirement_ids.values()]},
    )
    self.assertEqual(response.status, "201 Created")
    response_ids = {rr["requirement"]["id"]: rr["id"] for rr in response.json["data"]}

    self.add_sign_doc(self.tender_id, self.tender_token, docs_url=f"/awards/{self.award_id}/documents")

    def activate(status=None):
        with change_auth(self.app, ("Basic", ("broker", ""))):
            return self.app.patch_json(
                f"{award_path}?acc_token={self.tender_token}",
                {"data": {"status": "active", "qualified": True, "eligible": True}},
                status=status,
            )

    still_blocking = set(QUALIFICATION_ACTIVATION_BLOCKING_CRITERIA)
    for classification_id in sorted(QUALIFICATION_ACTIVATION_BLOCKING_CRITERIA):
        response = activate(status=422)
        self.assertEqual(
            response.json["errors"],
            [
                {
                    "location": "body",
                    "name": "requirementResponses",
                    "description": "Can't update award to active status with positive response to criteria: {}".format(
                        ", ".join(sorted(still_blocking))
                    ),
                }
            ],
        )
        self.app.patch_json(
            "{}/requirement_responses/{}?acc_token={}".format(
                award_path, response_ids[requirement_ids[classification_id]], self.tender_token
            ),
            {"data": {"value": False}},
        )
        still_blocking.remove(classification_id)

    response = activate()
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["status"], "active")
