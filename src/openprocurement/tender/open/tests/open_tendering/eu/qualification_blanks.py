from openprocurement.api.constants import REJECTION_REASONS
from openprocurement.tender.core.constants import QUALIFICATION_ACTIVATION_BLOCKING_CRITERIA
from openprocurement.tender.open.tests.open_tendering.ua.award_blanks import (
    TENDERER_REASON,
    TENDERER_REASON_CODE,
    WINNER_REASON_CODE,
    get_open_tendering_reason_codes,
)

OTHER_TENDERER_REASON_CODE = "REJECTION.EXCLUSION.REQUIREMENTS_MISMATCH"

# TenderQualificationRejectionReasonsResourceTest


def patch_qualification(self, data, status=200, qualification_id=None):
    return self.app.patch_json(
        "/tenders/{}/qualifications/{}?acc_token={}".format(
            self.tender_id, qualification_id or self.qualification_id, self.tender_token
        ),
        {"data": data},
        status=status,
    )


def patch_tender_qualification_rejection_reasons_required(self):
    response = patch_qualification(self, {"status": "unsuccessful"}, status=422)
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "rejectionReasons", "description": ["This field is required."]}],
    )

    # title/description of the qualification are still allowed
    for field_name in ("title", "title_en", "description", "description_en"):
        response = patch_qualification(self, {field_name: "Відхилено"})
        self.assertEqual(response.json["data"][field_name], "Відхилено")

    response = patch_qualification(
        self,
        {"rejectionReasons": [{"code": TENDERER_REASON_CODE, "title": "Відхилено"}]},
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "rejectionReasons", "description": {"title": "Rogue field"}}],
    )


def patch_tender_qualification_rejection_reasons_invalid_code(self):
    # the winner reasons can't be used on the prequalification
    choices = get_open_tendering_reason_codes("tenderer")
    self.assertNotIn(WINNER_REASON_CODE, choices)
    response = patch_qualification(
        self,
        {"status": "unsuccessful", "rejectionReasons": [{"code": WINNER_REASON_CODE}]},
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

    response = patch_qualification(
        self,
        {"rejectionReasons": [{"code": TENDERER_REASON_CODE}, {"code": TENDERER_REASON_CODE}]},
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "rejectionReasons", "description": ["Items should be unique by fields: code"]}],
    )


def patch_tender_qualification_rejection_reasons(self):
    rationale = "Строк дії пропозиції закінчився"

    # the reasons can be set to a pending qualification (before the decision)
    response = patch_qualification(self, {"rejectionReasons": [{"code": TENDERER_REASON_CODE, "rationale": rationale}]})
    self.assertEqual(response.json["data"]["status"], "pending")
    self.assertEqual(response.json["data"]["rejectionReasons"], [{**TENDERER_REASON, "rationale": rationale}])

    # the reasons are replaced with the passed ones
    # (the fields of the previous reason are not kept, though qualifications are patched recursively)
    response = patch_qualification(self, {"rejectionReasons": [{"code": OTHER_TENDERER_REASON_CODE}]})
    self.assertEqual(
        response.json["data"]["rejectionReasons"],
        [{"code": OTHER_TENDERER_REASON_CODE, **REJECTION_REASONS[OTHER_TENDERER_REASON_CODE]}],
    )

    # a qualification with the rejection reasons can't be activated
    response = patch_qualification(self, {"status": "active", "qualified": True, "eligible": True}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "rejectionReasons",
                "description": ["Can't update qualification to active status with rejectionReasons"],
            }
        ],
    )

    # the reasons can be removed
    response = patch_qualification(self, {"rejectionReasons": None})
    self.assertNotIn("rejectionReasons", response.json["data"])

    # the qualification is rejected
    response = patch_qualification(
        self,
        {
            "status": "unsuccessful",
            "rejectionReasons": [
                {"code": TENDERER_REASON_CODE, "rationale": rationale},
                {"code": OTHER_TENDERER_REASON_CODE},
            ],
        },
    )
    expected_reasons = [
        {**TENDERER_REASON, "rationale": rationale},
        {"code": OTHER_TENDERER_REASON_CODE, **REJECTION_REASONS[OTHER_TENDERER_REASON_CODE]},
    ]
    qualification = response.json["data"]
    self.assertEqual(qualification["status"], "unsuccessful")
    self.assertEqual(qualification["rejectionReasons"], expected_reasons)
    self.assertNotIn("title", qualification)
    self.assertNotIn("description", qualification)

    response = self.app.get("/tenders/{}/qualifications/{}".format(self.tender_id, self.qualification_id))
    self.assertEqual(response.json["data"]["rejectionReasons"], expected_reasons)
    response = self.app.get(
        "/tenders/{}/bids/{}?acc_token={}".format(self.tender_id, qualification["bidID"], self.tender_token)
    )
    self.assertEqual(response.json["data"]["status"], "unsuccessful")

    # the reasons of the decision can't be changed
    response = patch_qualification(self, {"rejectionReasons": [{"code": TENDERER_REASON_CODE}]}, status=403)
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
    # a forbidden status change keeps its error
    response = patch_qualification(self, {"status": "active", "qualified": True, "eligible": True}, status=403)
    self.assertEqual(response.json["errors"][0]["description"], "Can't update qualification status")

    # the decision is cancelled: the reasons stay with the cancelled qualification
    response = patch_qualification(self, {"status": "cancelled"})
    self.assertEqual(response.json["data"]["status"], "cancelled")
    self.assertEqual(response.json["data"]["rejectionReasons"], expected_reasons)

    # the new qualification of the bid has no reasons
    new_qualification_id = response.headers["Location"].split("/")[-1]
    response = self.app.get("/tenders/{}/qualifications/{}".format(self.tender_id, new_qualification_id))
    self.assertEqual(response.json["data"]["status"], "pending")
    self.assertNotIn("rejectionReasons", response.json["data"])


def qualification_activation_blocked_by_exclusion_criteria(self):
    response = self.app.get("/tenders/{}/criteria".format(self.tender_id))
    requirement_ids = {
        criterion["classification"]["id"]: criterion["requirementGroups"][0]["requirements"][0]["id"]
        for criterion in response.json["data"]
        if criterion["classification"]["id"] in QUALIFICATION_ACTIVATION_BLOCKING_CRITERIA
    }
    self.assertEqual(set(requirement_ids), set(QUALIFICATION_ACTIVATION_BLOCKING_CRITERIA))

    qualification_path = "/tenders/{}/qualifications/{}".format(self.tender_id, self.qualification_id)
    response = self.app.post_json(
        "{}/requirement_responses?acc_token={}".format(qualification_path, self.tender_token),
        {"data": [{"requirement": {"id": req_id}, "value": True} for req_id in requirement_ids.values()]},
    )
    self.assertEqual(response.status, "201 Created")
    response_ids = {rr["requirement"]["id"]: rr["id"] for rr in response.json["data"]}

    def activate(status=None):
        return self.app.patch_json(
            "{}?acc_token={}".format(qualification_path, self.tender_token),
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
                    "description": (
                        "Can't update qualification to active status with positive response to criteria: {}".format(
                            ", ".join(sorted(still_blocking))
                        )
                    ),
                }
            ],
        )
        self.app.patch_json(
            "{}/requirement_responses/{}?acc_token={}".format(
                qualification_path, response_ids[requirement_ids[classification_id]], self.tender_token
            ),
            {"data": {"value": False}},
        )
        still_blocking.remove(classification_id)

    response = activate()
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["status"], "active")
