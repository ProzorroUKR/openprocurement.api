from datetime import timedelta
from unittest.mock import patch

from openprocurement.api.constants import (
    REJECTION_REASONS_DICTIONARIES,
    REJECTION_REASONS_RULES,
)
from openprocurement.api.procedure.utils import parse_date
from openprocurement.api.utils import calculate_date, get_now
from openprocurement.tender.core.procedure.utils import dt_from_iso
from openprocurement.tender.core.utils import calculate_tender_date
from openprocurement.tender.open.tests.request_for_proposal.base import test_tender_rfp_claim


def get_pending_award(self):
    """the pending award of the first lot"""
    response = self.app.get(f"/tenders/{self.tender_id}/awards")
    return next(
        a for a in response.json["data"] if a["status"] == "pending" and a.get("lotID") == self.initial_lots[0]["id"]
    )


def patch_award(self, award_id, data, status=200):
    return self.app.patch_json(
        "/tenders/{}/awards/{}?acc_token={}".format(self.tender_id, award_id, self.tender_token),
        {"data": data},
        status=status,
    )


def award_sign_not_required(self):
    """the decision on the award is made without signing"""
    award_id = get_pending_award(self)["id"]

    # make unsuccessful award without signing
    response = patch_award(self, award_id, self.get_rejection_data({"status": "unsuccessful", "qualified": False}))
    self.assertEqual(response.json["data"]["status"], "unsuccessful")
    self.assertNotIn("documents", response.json["data"])
    self.assertIn("Location", response.headers)
    new_award_id = response.headers["Location"].split("/")[-1]

    response = self.app.get(f"/tenders/{self.tender_id}/awards")
    self.assertEqual(len(response.json["data"]), 2)
    self.assertEqual(response.json["data"][-1]["id"], new_award_id)

    # make active award without signing
    response = patch_award(self, new_award_id, {"status": "active", "qualified": True})
    self.assertEqual(response.json["data"]["status"], "active")
    self.assertNotIn("documents", response.json["data"])


def patch_tender_award_rejection_reasons_dictionary(self):
    """
    The awards are rejected with the reasons of the dictionary of the procedure (rejection_reasons_RFP):
    the dictionary of Law 4888 has the same codes with the different details
    """
    winner_code = "REJECTION.OTHER.REFUSAL_TO_SIGN_CONTRACT"
    law_4888_reasons = REJECTION_REASONS_DICTIONARIES["rejection_reasons_4888.json"]
    reasons = REJECTION_REASONS_DICTIONARIES["rejection_reasons_RFP.json"]
    codes = REJECTION_REASONS_RULES["requestForProposal"]["codes"]
    for code in (self.rejection_reason_code, winner_code):
        self.assertIn(code, law_4888_reasons)
        self.assertNotEqual(reasons[code], law_4888_reasons[code])

    award_id = get_pending_award(self)["id"]
    unsuccessful_data = {"status": "unsuccessful", "qualified": False}

    # the reasons of the dictionary of Law 4888 only can't be used
    law_4888_code = "REJECTION.OTHER.BID_EXPIRED"
    self.assertNotIn(law_4888_code, reasons)
    response = patch_award(
        self, award_id, {**unsuccessful_data, "rejectionReasons": [{"code": law_4888_code}]}, status=422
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

    # the award is rejected for the bidder and the winner reasons of the procedure
    response = patch_award(
        self,
        award_id,
        {
            **unsuccessful_data,
            "rejectionReasons": [
                {"code": self.rejection_reason_code, "rationale": "Пояснення замовника"},
                {"code": winner_code},
            ],
        },
    )
    expected_reasons = [
        {
            "code": self.rejection_reason_code,
            "title": "Невідповідність технічній специфікації або вимогам до предмета закупівлі",
            "title_en": "Technical specification or subject matter non-compliance",
            "description": reasons[self.rejection_reason_code]["description"],
            "description_en": reasons[self.rejection_reason_code]["description_en"],
            "relatesTo": "tenderer",
            "scheme": "ORGANIZER_RULES",
            # the reasons are not defined by the legislation
            "legislation": [],
            "rationale": "Пояснення замовника",
        },
        {
            "code": winner_code,
            "title": "Відмова від підписання або непідписання договору",
            "title_en": "Refusal or failure to sign the contract",
            "description": reasons[winner_code]["description"],
            "description_en": reasons[winner_code]["description_en"],
            "relatesTo": "winner",
            "scheme": "ORGANIZER_RULES",
            "legislation": [],
        },
    ]
    award = response.json["data"]
    self.assertEqual(award["status"], "unsuccessful")
    self.assertEqual(award["rejectionReasons"], expected_reasons)
    self.assertNotIn("title", award)
    self.assertNotIn("description", award)

    response = self.app.get("/tenders/{}/awards/{}".format(self.tender_id, award_id))
    self.assertEqual(response.json["data"]["rejectionReasons"], expected_reasons)
    response = self.app.get("/tenders/{}".format(self.tender_id))
    award = [a for a in response.json["data"]["awards"] if a["id"] == award_id][0]
    self.assertEqual(award["rejectionReasons"], expected_reasons)

    # the reasons of the decision can't be changed
    response = patch_award(self, award_id, {"rejectionReasons": [{"code": winner_code}]}, status=403)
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

    # the decision is cancelled: the reasons stay with the cancelled award (the empty legislation as well)
    response = patch_award(self, award_id, {"status": "cancelled"})
    self.assertEqual(response.json["data"]["status"], "cancelled")
    self.assertEqual(response.json["data"]["rejectionReasons"], expected_reasons)

    # the awards generated instead of the cancelled one have no reasons
    response = self.app.get("/tenders/{}/awards".format(self.tender_id))
    awards = [award for award in response.json["data"] if award["id"] != award_id]
    self.assertIn("pending", [award["status"] for award in awards])
    for award in awards:
        self.assertNotIn("rejectionReasons", award)


def milestone_24h(self):
    self.app.authorization = ("Basic", ("broker", ""))
    response = self.app.get("/tenders/{}".format(self.tender_id))
    procurement_method_type = response.json["data"]["procurementMethodType"]

    # try upload documents
    context = response.json["data"]["{}s".format(self.context_name)][0]
    bid_id = context.get("bid_id") or context.get("bidID")  # awards and qualifications developed on different days
    winner_token = self.initial_bids_tokens[bid_id]

    # invalid creation
    response = self.app.post_json(
        "/tenders/{}/{}s/{}/milestones".format(self.tender_id, self.context_name, self.context_id),
        {"data": {}},
        status=403,
    )
    self.assertEqual(
        response.json,
        {"status": "error", "errors": [{"location": "url", "name": "permission", "description": "Forbidden"}]},
    )
    response = self.app.post_json(
        "/tenders/{}/{}s/{}/milestones?acc_token={}".format(
            self.tender_id, self.context_name, self.context_id, self.tender_token
        ),
        {"data": {"code": "alp"}},
        status=422,
    )
    milestones_codes = ["24h", "extensionPeriod"] if self.context_name == "award" else ["24h"]
    self.assertEqual(
        response.json,
        {
            "status": "error",
            "errors": [
                {
                    "location": "body",
                    "name": "code",
                    "description": [f"Value must be one of {milestones_codes}."],
                }
            ],
        },
    )

    # valid creation
    request_data = {
        "code": "24h",
        "description": "One ring to bring them all and in the darkness bind them",
        "dueDate": calculate_date(get_now(), timedelta(days=10)).isoformat(),
    }
    response = self.app.post_json(
        "/tenders/{}/{}s/{}/milestones?acc_token={}".format(
            self.tender_id, self.context_name, self.context_id, self.tender_token
        ),
        {"data": request_data},
    )
    self.assertEqual(response.status, "201 Created")
    created_milestone = response.json["data"]

    # get milestone from tender
    response = self.app.get("/tenders/{}".format(self.tender_id))
    tender_data = response.json["data"]
    context = tender_data["{}s".format(self.context_name)][0]
    public_milestone = context["milestones"][0]

    self.assertEqual(created_milestone, public_milestone)
    self.assertEqual(
        set(created_milestone.keys()),
        {
            "id",
            "date",
            "code",
            "description",
            "dueDate",
        },
    )
    self.assertEqual(created_milestone["code"], request_data["code"])
    self.assertEqual(created_milestone["description"], request_data["description"])
    self.assertEqual(created_milestone["dueDate"], request_data["dueDate"])

    # get milestone by its direct link
    response = self.app.get(
        "/tenders/{}/{}s/{}/milestones/{}".format(
            self.tender_id, self.context_name, self.context_id, created_milestone["id"]
        )
    )
    direct_milestone = response.json["data"]
    self.assertEqual(created_milestone, direct_milestone)

    # can't post another
    response = self.app.post_json(
        "/tenders/{}/{}s/{}/milestones?acc_token={}".format(
            self.tender_id, self.context_name, self.context_id, self.tender_token
        ),
        {"data": request_data},
        status=422,
    )
    self.assertEqual(
        response.json,
        {
            "status": "error",
            "errors": [
                {
                    "description": [{"milestones": ["There can be only one '24h' milestone"]}],
                    "location": "body",
                    "name": "{}s".format(self.context_name),
                }
            ],
        },
    )

    # can't update status of context until dueDate
    if procurement_method_type in ("belowThreshold", "simple.defense", "requestForProposal"):
        activation_data = {"status": "active", "qualified": True}
    else:
        activation_data = {"status": "active", "qualified": True, "eligible": True}
    response = self.app.patch_json(
        "/tenders/{}/{}s/{}?acc_token={}".format(self.tender_id, self.context_name, self.context_id, self.tender_token),
        {"data": activation_data},
        status=403,
    )
    self.assertEqual(
        response.json,
        {
            "status": "error",
            "errors": [
                {
                    "description": (
                        "Can't change status to 'active' until milestone.dueDate: {}".format(
                            created_milestone["dueDate"]
                        )
                    ),
                    "location": "body",
                    "name": "data",
                }
            ],
        },
    )

    # try upload documents
    self.assert_upload_docs_status(bid_id, winner_token)

    # wait until milestone dueDate ends
    with patch(
        "openprocurement.tender.core.procedure.state.tender.get_request_now",
        lambda: dt_from_iso(created_milestone["dueDate"]) + timedelta(seconds=1),
    ):
        # self.assert_upload_docs_status(bid_id, winner_token, success=upload_allowed_by_default)

        response = self.app.patch_json(
            "/tenders/{}/{}s/{}?acc_token={}".format(
                self.tender_id, self.context_name, self.context_id, self.tender_token
            ),
            {"data": activation_data},
            status=200,
        )
        self.assertEqual(response.json["data"]["status"], "active")

    # check appending milestone at active qualification status
    # remove milestone to skip "only one" validator
    tender = self.mongodb.tenders.get(self.tender_id)
    context = tender["{}s".format(self.context_name)][0]
    context["milestones"] = []
    self.mongodb.tenders.save(tender)

    response = self.app.post_json(
        "/tenders/{}/{}s/{}/milestones?acc_token={}".format(
            self.tender_id, self.context_name, self.context_id, self.tender_token
        ),
        {"data": request_data},
        status=403,
    )
    self.assertEqual(
        response.json,
        {
            "status": "error",
            "errors": [
                {
                    "description": "Not allowed in current 'active' {} status".format(self.context_name),
                    "location": "body",
                    "name": "data",
                }
            ],
        },
    )


def milestone_24h_dueDate_less_than_24h(self):
    # valid creation
    request_data = {
        "code": "24h",
        "description": "One ring to bring them all and in the darkness bind them",
        "dueDate": (get_now() - timedelta(hours=1)).isoformat(),
    }
    response = self.app.post_json(
        "/tenders/{}/{}s/{}/milestones?acc_token={}".format(
            self.tender_id, self.context_name, self.context_id, self.tender_token
        ),
        {"data": request_data},
    )
    self.assertEqual(response.status, "201 Created")
    created_milestone = response.json["data"]

    # get milestone from tender
    response = self.app.get("/tenders/{}".format(self.tender_id))
    tender_data = response.json["data"]
    context = tender_data["{}s".format(self.context_name)][0]
    public_milestone = context["milestones"][0]

    self.assertEqual(created_milestone, public_milestone)
    self.assertEqual(
        set(created_milestone.keys()),
        {
            "id",
            "date",
            "code",
            "description",
            "dueDate",
        },
    )
    self.assertEqual(created_milestone["code"], request_data["code"])
    self.assertEqual(created_milestone["description"], request_data["description"])
    self.assertNotEqual(created_milestone["dueDate"], request_data["dueDate"])
    expected_date = calculate_tender_date(
        parse_date(created_milestone["date"]),
        timedelta(hours=24),
        tender=tender_data,
    )
    self.assertEqual(created_milestone["dueDate"], expected_date.isoformat())


def patch_tender_award_unsuccessful_to_cancelled_cancels_subsequent_award_complaints(self):
    # the award of the qualification (generated for the winner of the auction)
    response = self.app.get(f"/tenders/{self.tender_id}/awards")
    award = next(
        a for a in response.json["data"] if a["status"] == "pending" and a.get("lotID") == self.initial_lots[0]["id"]
    )

    response = self.app.patch_json(
        "/tenders/{}/awards/{}?acc_token={}".format(self.tender_id, award["id"], self.tender_token),
        {"data": self.get_rejection_data({"status": "unsuccessful", "qualified": False})},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["status"], "unsuccessful")
    # rejecting the first bid generates a new award for the next-ranked bid
    self.assertIn("Location", response.headers)
    next_award_id = response.headers["Location"].split("/")[-1]

    # activate the next-ranked bid's award, creating a pending contract for it
    response = self.app.patch_json(
        "/tenders/{}/awards/{}?acc_token={}".format(self.tender_id, next_award_id, self.tender_token),
        {"data": {"status": "active", "qualified": True}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["status"], "active")

    response = self.app.get("/tenders/{}".format(self.tender_id))
    tender = response.json["data"]
    self.assertEqual(tender["status"], "active.awarded")
    self.assertEqual(len(tender["contracts"]), 1)
    self.assertEqual(tender["contracts"][0]["awardID"], next_award_id)
    self.assertEqual(tender["contracts"][0]["status"], "pending")

    # a bidder submits a claim on the active award
    bid_token = self.initial_bids_tokens[self.initial_bids[0]["id"]]
    response = self.app.post_json(
        "/tenders/{}/awards/{}/complaints?acc_token={}".format(self.tender_id, next_award_id, bid_token),
        {"data": test_tender_rfp_claim},
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.json["data"]["status"], "claim")
    complaint_id = response.json["data"]["id"]

    # hasAwardingOrder=True: cancelling the unsuccessful award also cancels the later awards
    # of the same lot together with their complaints
    response = self.app.patch_json(
        "/tenders/{}/awards/{}?acc_token={}".format(self.tender_id, award["id"], self.tender_token),
        {"data": {"status": "cancelled"}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["status"], "cancelled")
    self.assertIn("Location", response.headers)
    new_award_id = response.headers["Location"].split("/")[-1]

    response = self.app.get("/tenders/{}".format(self.tender_id))
    tender = response.json["data"]
    self.assertEqual(tender["status"], "active.qualification")
    self.assertNotIn("endDate", tender["awardPeriod"])

    awards = tender["awards"]
    self.assertEqual(len(awards), 3)
    self.assertEqual(awards[0]["id"], award["id"])
    self.assertEqual(awards[0]["status"], "cancelled")
    self.assertEqual(awards[1]["id"], next_award_id)
    self.assertEqual(awards[1]["status"], "cancelled")
    self.assertEqual(len(awards[1]["complaints"]), 1)
    self.assertEqual(awards[1]["complaints"][0]["id"], complaint_id)
    self.assertEqual(awards[1]["complaints"][0]["status"], "cancelled")
    self.assertEqual(awards[1]["complaints"][0]["cancellationReason"], "cancelled")
    self.assertIn("dateCanceled", awards[1]["complaints"][0])
    # qualification restarts from the first-ranked bid
    self.assertEqual(awards[2]["id"], new_award_id)
    self.assertEqual(awards[2]["status"], "pending")
    self.assertEqual(awards[2]["bid_id"], self.initial_bids[0]["id"])

    self.assertEqual(len(tender["contracts"]), 1)
    self.assertEqual(tender["contracts"][0]["awardID"], next_award_id)
    self.assertEqual(tender["contracts"][0]["status"], "cancelled")


def patch_tender_award_unsuccessful_to_cancelled_cancels_subsequent_lot_awards(self):
    # the auction results generated a pending award for the first-ranked bid
    self.app.authorization = ("Basic", ("broker", ""))
    response = self.app.get("/tenders/{}/awards".format(self.tender_id))
    awards = response.json["data"]
    self.assertEqual(len(awards), 1)
    self.assertEqual(awards[0]["status"], "pending")
    first_award = awards[0]

    response = self.app.patch_json(
        "/tenders/{}/awards/{}?acc_token={}".format(self.tender_id, first_award["id"], self.tender_token),
        {"data": self.get_rejection_data({"status": "unsuccessful", "qualified": False})},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["status"], "unsuccessful")
    self.assertIn("Location", response.headers)
    second_award_id = response.headers["Location"].split("/")[-1]

    response = self.app.patch_json(
        "/tenders/{}/awards/{}?acc_token={}".format(self.tender_id, second_award_id, self.tender_token),
        {"data": self.get_rejection_data({"status": "unsuccessful", "qualified": False})},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["status"], "unsuccessful")
    self.assertIn("Location", response.headers)
    third_award_id = response.headers["Location"].split("/")[-1]

    response = self.app.get("/tenders/{}/awards/{}".format(self.tender_id, second_award_id))
    second_award = response.json["data"]

    # hasAwardingOrder=True: cancelling the second award cancels only the awards after it
    # in the same lot; the first (unsuccessful) award stays untouched
    response = self.app.patch_json(
        "/tenders/{}/awards/{}?acc_token={}".format(self.tender_id, second_award_id, self.tender_token),
        {"data": {"status": "cancelled"}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["status"], "cancelled")
    self.assertIn("Location", response.headers)
    new_award_id = response.headers["Location"].split("/")[-1]

    response = self.app.get("/tenders/{}".format(self.tender_id))
    tender = response.json["data"]
    self.assertEqual(tender["status"], "active.qualification")

    awards = tender["awards"]
    self.assertEqual(len(awards), 4)
    self.assertEqual(awards[0]["id"], first_award["id"])
    self.assertEqual(awards[0]["status"], "unsuccessful")
    self.assertEqual(awards[1]["id"], second_award_id)
    self.assertEqual(awards[1]["status"], "cancelled")
    self.assertEqual(awards[2]["id"], third_award_id)
    self.assertEqual(awards[2]["status"], "cancelled")
    # qualification continues from the cancelled award's bid, the first-ranked one still eligible
    self.assertEqual(awards[3]["id"], new_award_id)
    self.assertEqual(awards[3]["status"], "pending")
    self.assertEqual(awards[3]["bid_id"], second_award["bid_id"])


def patch_tender_award_unsuccessful_to_cancelled_keeps_other_lot_awards(self):
    # the award of the qualification (generated for the winner of the auction)
    response = self.app.get(f"/tenders/{self.tender_id}/awards")
    award = next(
        a for a in response.json["data"] if a["status"] == "pending" and a.get("lotID") == self.initial_lots[0]["id"]
    )

    # the second lot has its own award (the qualifications of the lots go in parallel)
    response = self.app.get("/tenders/{}/awards".format(self.tender_id))
    other_lot_award_id = next(a["id"] for a in response.json["data"] if a["lotID"] == self.initial_lots[1]["id"])

    # rejecting the first bid generates the next award of the first lot
    response = self.app.patch_json(
        "/tenders/{}/awards/{}?acc_token={}".format(self.tender_id, award["id"], self.tender_token),
        {"data": self.get_rejection_data({"status": "unsuccessful", "qualified": False})},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["status"], "unsuccessful")

    response = self.app.get("/tenders/{}/awards".format(self.tender_id))
    awards = response.json["data"]
    self.assertEqual(len(awards), 3)
    self.assertEqual(awards[0]["id"], award["id"])
    self.assertEqual(awards[0]["status"], "unsuccessful")
    self.assertEqual(awards[1]["id"], other_lot_award_id)
    self.assertEqual(awards[1]["status"], "pending")
    self.assertEqual(awards[2]["lotID"], self.initial_lots[0]["id"])
    self.assertEqual(awards[2]["status"], "pending")
    next_award_id = awards[2]["id"]

    # hasAwardingOrder=True: only the later awards of the same lot are cancelled,
    # the other lot's award stays pending
    response = self.app.patch_json(
        "/tenders/{}/awards/{}?acc_token={}".format(self.tender_id, award["id"], self.tender_token),
        {"data": {"status": "cancelled"}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["status"], "cancelled")
    self.assertIn("Location", response.headers)
    new_award_id = response.headers["Location"].split("/")[-1]

    response = self.app.get("/tenders/{}".format(self.tender_id))
    tender = response.json["data"]
    self.assertEqual(tender["status"], "active.qualification")

    awards = tender["awards"]
    self.assertEqual(len(awards), 4)
    self.assertEqual(awards[0]["id"], award["id"])
    self.assertEqual(awards[0]["status"], "cancelled")
    self.assertEqual(awards[1]["id"], other_lot_award_id)
    self.assertEqual(awards[1]["status"], "pending")
    self.assertEqual(awards[2]["id"], next_award_id)
    self.assertEqual(awards[2]["status"], "cancelled")
    # qualification of the first lot restarts from the first-ranked bid
    self.assertEqual(awards[3]["id"], new_award_id)
    self.assertEqual(awards[3]["lotID"], self.initial_lots[0]["id"])
    self.assertEqual(awards[3]["status"], "pending")
    self.assertEqual(awards[3]["bid_id"], award["bid_id"])
