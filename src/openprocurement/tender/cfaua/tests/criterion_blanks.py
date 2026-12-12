from copy import deepcopy
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from openprocurement.api.utils import get_now
from openprocurement.tender.core.constants import CRITERION_SUBCONTRACTING_PROPORTION
from openprocurement.tender.core.tests.base import (
    get_criteria_by_ids,
    test_criteria_all,
    test_exclusion_criteria,
)
from openprocurement.tender.core.tests.utils import set_tender_criteria

LAW_4888_TENDERS_FROM_PATH = "openprocurement.tender.core.procedure.utils.LAW_4888_TENDERS_FROM"


def build_criteria(self):
    response = self.app.get("/tenders/{}".format(self.tender_id))
    tender = response.json["data"]
    criteria = deepcopy(test_exclusion_criteria[:1])
    set_tender_criteria(criteria, tender.get("lots", []), tender.get("items", []))
    criteria[0]["requirementGroups"][0]["requirements"][0]["id"] = uuid4().hex
    return criteria


def post_criteria(self, criteria, status=None):
    return self.app.post_json(
        "/tenders/{}/criteria?acc_token={}".format(self.tender_id, self.tender_token),
        {"data": criteria},
        status=status,
    )


def evidence_required_error(field, requirement_id):
    return [
        {
            "location": "body",
            "name": "requirementGroups",
            "description": [
                {
                    "requirements": [
                        {"eligibleEvidences": [{field: [f"This field is required (requirement {requirement_id})"]}]}
                    ]
                }
            ],
        }
    ]


def criteria_evidence_rules_before_law_4888(self):
    criteria = build_criteria(self)
    with patch(LAW_4888_TENDERS_FROM_PATH, get_now() + timedelta(days=1)):
        response = post_criteria(self, criteria)
    self.assertEqual(response.status, "201 Created")
    evidence = response.json["data"][0]["requirementGroups"][0]["requirements"][0]["eligibleEvidences"][0]
    self.assertNotIn("relatedDocument", evidence)


def criteria_evidence_rules_after_law_4888(self):
    criteria = build_criteria(self)
    requirement = criteria[0]["requirementGroups"][0]["requirements"][0]
    evidence = requirement["eligibleEvidences"][0]

    with patch(LAW_4888_TENDERS_FROM_PATH, get_now() - timedelta(days=1)):
        evidence["title"] = ""
        response = post_criteria(self, criteria, status=422)
        self.assertEqual(response.json["errors"], evidence_required_error("title", requirement["id"]))

        evidence["title"] = "Документальне підтвердження"
        response = post_criteria(self, criteria, status=422)
        self.assertEqual(response.json["errors"], evidence_required_error("relatedDocument", requirement["id"]))

        self.set_criteria_evidences_doc(criteria)
        response = post_criteria(self, criteria)
        self.assertEqual(response.status, "201 Created")
        posted_evidence = response.json["data"][0]["requirementGroups"][0]["requirements"][0]["eligibleEvidences"][0]
        self.assertEqual(posted_evidence["relatedDocument"]["id"], evidence["relatedDocument"]["id"])


def activate_tender_with_invalid_requirement_groups_after_law_4888(self):
    response = self.app.get("/tenders/{}".format(self.tender_id))
    tender = response.json["data"]

    criteria = deepcopy(get_criteria_by_ids(test_criteria_all, self.required_criteria))
    set_tender_criteria(criteria, tender.get("lots", []), tender.get("items", []))
    self.set_criteria_evidences_doc(criteria)
    subcontracting_criterion = next(
        criterion for criterion in criteria if criterion["classification"]["id"] == CRITERION_SUBCONTRACTING_PROPORTION
    )
    missing_requirement_group = subcontracting_criterion["requirementGroups"].pop()

    response = post_criteria(self, criteria)
    self.assertEqual(response.status, "201 Created")
    criterion_id = next(
        criterion["id"]
        for criterion in response.json["data"]
        if criterion["classification"]["id"] == CRITERION_SUBCONTRACTING_PROPORTION
    )

    self.add_sign_doc(self.tender_id, self.tender_token)
    request_path = "/tenders/{}?acc_token={}".format(self.tender_id, self.tender_token)

    with patch(LAW_4888_TENDERS_FROM_PATH, get_now() - timedelta(days=1)):
        response = self.app.patch_json(request_path, {"data": {"status": "active.tendering"}}, status=403)
        self.assertEqual(
            response.json["errors"],
            [
                {
                    "location": "body",
                    "name": "data",
                    "description": (
                        f"Criterion {CRITERION_SUBCONTRACTING_PROPORTION} must contain "
                        f"2 requirement groups from standards"
                    ),
                }
            ],
        )

        response = self.app.post_json(
            "/tenders/{}/criteria/{}/requirement_groups?acc_token={}".format(
                self.tender_id, criterion_id, self.tender_token
            ),
            {"data": missing_requirement_group},
        )
        self.assertEqual(response.status, "201 Created")

        response = self.app.patch_json(request_path, {"data": {"status": "active.tendering"}})
        self.assertEqual(response.json["data"]["status"], "active.tendering")
