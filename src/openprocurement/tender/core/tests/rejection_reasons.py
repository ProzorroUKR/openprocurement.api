from datetime import timedelta
from unittest import mock

from openprocurement.api.constants import (
    REJECTION_REASONS,
    REJECTION_REASONS_RULES,
)
from openprocurement.api.utils import get_now

# the date is_law_4888_tender compares the tender creation date with
LAW_4888_TENDERS_FROM_PATH = "openprocurement.tender.core.procedure.utils.LAW_4888_TENDERS_FROM"

# the blanks for the procedures which awards are rejected with the rejection reasons (rejectionReasons),
# the test case defines rejection_reason_code - a tenderer reason of the procedure


def patch_tender_award_procedure_rejection_reasons(self):
    """a pending award of the procedure is rejected with the rejection reasons of the procedure only"""
    procedure = self.initial_data["procurementMethodType"]
    codes = [
        code
        for code in REJECTION_REASONS_RULES[procedure]["codes"]
        if REJECTION_REASONS[code]["relatesTo"] in ("tenderer", "winner")
    ]
    self.assertIn(self.rejection_reason_code, codes)
    winner_code = next(code for code in codes if REJECTION_REASONS[code]["relatesTo"] == "winner")
    other_procedure_code = next(code for code in REJECTION_REASONS if code not in codes)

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
                **REJECTION_REASONS[self.rejection_reason_code],
                "rationale": "Пояснення замовника",
            },
            {"code": winner_code, **REJECTION_REASONS[winner_code]},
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
