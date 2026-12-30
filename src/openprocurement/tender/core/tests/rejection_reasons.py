from datetime import timedelta
from unittest import mock

from openprocurement.api.constants import (
    REJECTION_REASONS_DICTIONARIES,
    REJECTION_REASONS_RULES,
)
from openprocurement.api.utils import get_now

# the date is_law_4888_tender compares the tender creation date with
LAW_4888_TENDERS_FROM_PATH = "openprocurement.tender.core.procedure.utils.LAW_4888_TENDERS_FROM"


def get_rejection_reasons_dictionary(procedure):
    """the rejection reasons dictionary of the procedure {code: rejection reason} (`dictionary` of the rules)"""
    return REJECTION_REASONS_DICTIONARIES[REJECTION_REASONS_RULES[procedure]["dictionary"]]


def get_rejection_reason_codes(procedure, *relates_to):
    """the codes of the rules dictionary of the procedure with the `relatesTo` values"""
    reasons = get_rejection_reasons_dictionary(procedure)
    return [code for code in REJECTION_REASONS_RULES[procedure]["codes"] if reasons[code]["relatesTo"] in relates_to]


def get_other_procedure_rejection_reason_code(procedure):
    """a code of the rejection reasons dictionaries that is not in the rules of the procedure"""
    codes = REJECTION_REASONS_RULES[procedure]["codes"]
    return next(code for reasons in REJECTION_REASONS_DICTIONARIES.values() for code in reasons if code not in codes)


# the blanks for the procedures which awards are rejected with the rejection reasons (rejectionReasons),
# the test case defines rejection_reason_code - a tenderer reason of the procedure


def patch_tender_award_procedure_rejection_reasons(self):
    """a pending award of the procedure is rejected with the rejection reasons of the procedure only"""
    procedure = self.initial_data["procurementMethodType"]
    reasons = get_rejection_reasons_dictionary(procedure)
    codes = get_rejection_reason_codes(procedure, "tenderer", "winner")
    self.assertIn(self.rejection_reason_code, codes)
    winner_code = next(code for code in codes if reasons[code]["relatesTo"] == "winner")
    other_procedure_code = get_other_procedure_rejection_reason_code(procedure)

    response = self.app.get("/tenders/{}/awards".format(self.tender_id))
    award_id = [award["id"] for award in response.json["data"] if award["status"] == "pending"][0]
    award_path = "/tenders/{}/awards/{}?acc_token={}".format(self.tender_id, award_id, self.tender_token)
    self.add_sign_doc(self.tender_id, self.tender_token, docs_url=f"/awards/{award_id}/documents")
    unsuccessful_data = {"status": "unsuccessful", "qualified": False}

    response = self.app.patch_json(award_path, {"data": unsuccessful_data}, status=422)
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "rejectionReasons", "description": ["This field is required."]}],
    )

    # the reasons of the other procedures can't be used
    response = self.app.patch_json(
        award_path,
        {"data": {**unsuccessful_data, "rejectionReasons": [{"code": other_procedure_code}]}},
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "rejectionReasons",
                "description": [{"code": [f"Value must be one of {codes}."]}],
            }
        ],
    )

    # the award is rejected for the bidder and the winner reasons
    response = self.app.patch_json(
        award_path,
        {
            "data": {
                **unsuccessful_data,
                "rejectionReasons": [
                    {"code": self.rejection_reason_code, "rationale": "Пояснення замовника"},
                    {"code": winner_code},
                ],
            }
        },
    )
    self.assertEqual(response.json["data"]["status"], "unsuccessful")
    self.assertEqual(
        response.json["data"]["rejectionReasons"],
        [
            {
                "code": self.rejection_reason_code,
                **reasons[self.rejection_reason_code],
                "rationale": "Пояснення замовника",
            },
            {"code": winner_code, **reasons[winner_code]},
        ],
    )

    # the reasons of the decision can't be changed
    response = self.app.patch_json(award_path, {"data": {"rejectionReasons": None}}, status=403)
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


def patch_tender_award_rejection_reasons_before_law_4888(self):
    """the awards of a tender created before Law 4888 are rejected by the previous rules (without rejectionReasons)"""
    response = self.app.get("/tenders/{}/awards".format(self.tender_id))
    award_id = [award["id"] for award in response.json["data"] if award["status"] == "pending"][0]
    award_path = "/tenders/{}/awards/{}?acc_token={}".format(self.tender_id, award_id, self.tender_token)
    self.add_sign_doc(self.tender_id, self.tender_token, docs_url=f"/awards/{award_id}/documents")

    with mock.patch(LAW_4888_TENDERS_FROM_PATH, get_now() + timedelta(days=1)):
        for rejection_reasons in ([{"code": self.rejection_reason_code}], None):
            response = self.app.patch_json(award_path, {"data": {"rejectionReasons": rejection_reasons}}, status=422)
            self.assertEqual(
                response.json["errors"],
                [{"location": "body", "name": "rejectionReasons", "description": "Rogue field"}],
            )

        response = self.app.patch_json(
            award_path,
            {"data": {"status": "unsuccessful", "qualified": False, "title": "title", "description": "description"}},
        )
        award = response.json["data"]
        self.assertEqual(award["status"], "unsuccessful")
        self.assertEqual(award["title"], "title")
        self.assertNotIn("rejectionReasons", award)


# the blanks for the procedures which qualifications are rejected with the rejection reasons (rejectionReasons),
# the test case defines qualification_id (a pending qualification)
# and rejection_reason_code - a tenderer reason of the procedure


def patch_tender_qualification_procedure_rejection_reasons(self):
    """a pending qualification of the procedure is rejected with the tenderer rejection reasons of the procedure only"""
    procedure = self.initial_data["procurementMethodType"]
    reasons = get_rejection_reasons_dictionary(procedure)
    codes = get_rejection_reason_codes(procedure, "tenderer")
    self.assertIn(self.rejection_reason_code, codes)
    winner_code = get_rejection_reason_codes(procedure, "winner")[0]
    other_procedure_code = get_other_procedure_rejection_reason_code(procedure)
    qualification_path = "/tenders/{}/qualifications/{}?acc_token={}".format(
        self.tender_id, self.qualification_id, self.tender_token
    )

    response = self.app.patch_json(qualification_path, {"data": {"status": "unsuccessful"}}, status=422)
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "rejectionReasons", "description": ["This field is required."]}],
    )

    # the reasons on the winner and the reasons of the other procedures can't be used
    for code in (winner_code, other_procedure_code):
        response = self.app.patch_json(
            qualification_path,
            {"data": {"status": "unsuccessful", "rejectionReasons": [{"code": code}]}},
            status=422,
        )
        self.assertEqual(
            response.json["errors"],
            [
                {
                    "location": "body",
                    "name": "rejectionReasons",
                    "description": [{"code": [f"Value must be one of {codes}."]}],
                }
            ],
        )

    # the reasons can be set to a pending qualification (before the decision)
    response = self.app.patch_json(
        qualification_path,
        {"data": {"rejectionReasons": [{"code": codes[0], "rationale": "Пояснення замовника"}]}},
    )
    self.assertEqual(response.json["data"]["status"], "pending")
    self.assertEqual(
        response.json["data"]["rejectionReasons"],
        [{"code": codes[0], **reasons[codes[0]], "rationale": "Пояснення замовника"}],
    )

    # the reasons are replaced with the passed ones, the qualification is rejected
    response = self.app.patch_json(
        qualification_path,
        {"data": {"status": "unsuccessful", "rejectionReasons": [{"code": self.rejection_reason_code}]}},
    )
    expected_reasons = [{"code": self.rejection_reason_code, **reasons[self.rejection_reason_code]}]
    self.assertEqual(response.json["data"]["status"], "unsuccessful")
    self.assertEqual(response.json["data"]["rejectionReasons"], expected_reasons)

    # the decision is cancelled: the reasons stay with the cancelled qualification
    response = self.app.patch_json(qualification_path, {"data": {"status": "cancelled"}})
    self.assertEqual(response.json["data"]["status"], "cancelled")
    self.assertEqual(response.json["data"]["rejectionReasons"], expected_reasons)

    # the qualification generated instead of the cancelled one has no reasons
    response = self.app.get("/tenders/{}/qualifications".format(self.tender_id))
    qualifications = [q for q in response.json["data"] if q["id"] != self.qualification_id]
    self.assertIn("pending", [q["status"] for q in qualifications])
    for qualification in qualifications:
        self.assertNotIn("rejectionReasons", qualification)


def patch_tender_qualification_rejection_reasons_before_law_4888(self):
    """the qualifications of a tender created before Law 4888 are rejected by the previous rules"""
    qualification_path = "/tenders/{}/qualifications/{}?acc_token={}".format(
        self.tender_id, self.qualification_id, self.tender_token
    )
    with mock.patch(LAW_4888_TENDERS_FROM_PATH, get_now() + timedelta(days=1)):
        for rejection_reasons in ([{"code": self.rejection_reason_code}], None):
            response = self.app.patch_json(
                qualification_path, {"data": {"rejectionReasons": rejection_reasons}}, status=422
            )
            self.assertEqual(
                response.json["errors"],
                [{"location": "body", "name": "rejectionReasons", "description": "Rogue field"}],
            )

        response = self.app.patch_json(
            qualification_path,
            {"data": {"status": "unsuccessful", "title": "title", "description": "description"}},
        )
        qualification = response.json["data"]
        self.assertEqual(qualification["status"], "unsuccessful")
        self.assertEqual(qualification["title"], "title")
        self.assertNotIn("rejectionReasons", qualification)
