import jmespath

from openprocurement.tender.open.tests.below_threshold.base import (
    test_tender_below_claim,
    test_tender_below_complaint,
)
from openprocurement.tender.core.tests.utils import change_auth


def assert_statuses(self, rules: dict):
    data = self.get_tender(role="broker").json
    for rule in rules:
        value = jmespath.search(rule, data)
        self.assertEqual(value, rules[rule], f"{rule} is not {rules[rule]}: {value}")


def add_tender_complaints(self, statuses):
    # ['satisfied', 'stopped', 'declined', 'mistaken', 'invalid']
    for status in statuses:
        self.app.authorization = ("Basic", ("broker", ""))
        response = self.app.post_json(
            "/tenders/{}/complaints".format(self.tender_id),
            {"data": test_tender_below_complaint},
        )
        self.assertEqual(response.status, "201 Created")
        self.assertEqual(response.content_type, "application/json")
        complaint = response.json["data"]
        url_patch_complaint = "/tenders/{}/complaints/{}".format(self.tender_id, complaint["id"])

        with change_auth(self.app, ("Basic", ("bot", ""))):
            response = self.app.patch_json(
                url_patch_complaint,
                {"data": {"status": "pending"}},
            )
        self.assertEqual(response.status, "200 OK")
        self.assertEqual(response.content_type, "application/json")
        self.assertEqual(response.json["data"]["status"], "pending")

        with change_auth(self.app, ("Basic", ("reviewer", ""))):
            data = {"decision": "decision", "status": status}
            if status in ["invalid", "stopped"]:
                data.update({"rejectReason": "tenderCancelled", "rejectReasonDescription": "reject reason description"})
            response = self.app.patch_json(url_patch_complaint, {"data": data})
            self.assertEqual(response.status, "200 OK")
            self.assertEqual(response.content_type, "application/json")
            self.assertEqual(response.json["data"]["status"], status)
            self.assertEqual(response.json["data"]["decision"], "decision")


def cancellation_tender_active_tendering(self):
    response = self.get_tender(role="broker")
    self.assertEqual(response.json["data"]["status"], "active.tendering")
    # as POST claim already doesn't work, create claim via database just to test old tenders
    tender = self.mongodb.tenders.get(self.tender_id)
    tender["complaints"] = [test_tender_below_claim]
    self.mongodb.tenders.save(tender)

    self.set_complaint_period_end()

    self.cancel_tender()
    assert_statuses(
        self,
        rules={
            "data.status": "cancelled",
            "data.lots[*].status": ["active"],
            "data.bids[*].status": None,
            "data.qualifications[*].status": None,
            "data.awards[*].status": None,
            "data.agreements[*].status": None,
        },
    )


def cancellation_tender_active_pre_qualification(self):
    statuses = ["invalid"]
    add_tender_complaints(self, statuses)
    self.set_status("active.tendering", startend="end")
    self.check_chronograph()
    response = self.get_tender(role="broker")
    self.assertEqual(response.json["data"]["status"], "active.pre-qualification")
    self.cancel_tender()
    assert_statuses(
        self,
        rules={
            "data.status": "cancelled",
            "data.lots[*].status": ["active"],
            "data.bids[*].status": [
                "invalid.pre-qualification",
                "invalid.pre-qualification",
                "invalid.pre-qualification",
            ],
            "data.qualifications[*].status": ["pending", "pending", "pending"],
            "data.awards[*].status": None,
            "data.agreements[*].status": None,
            "data.complaints[*].status": statuses,
        },
    )


def cancellation_tender_active_pre_qualification_stand_still(self):
    response = self.get_tender(role="broker")
    self.assertEqual(response.json["data"]["status"], "active.tendering")
    response = self.app.post_json(
        "/tenders/{}/complaints".format(self.tender_id),
        {"data": test_tender_below_complaint},
    )
    self.assertEqual(response.status, "201 Created")
    complaint_id = response.json["data"]["id"]
    complaint_token = response.json["access"]["token"]

    with change_auth(self.app, ("Basic", ("bot", ""))):
        response = self.app.patch_json(
            "/tenders/{}/complaints/{}".format(self.tender_id, complaint_id),
            {"data": {"status": "pending"}},
        )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"]["status"], "pending")

    self.set_status("active.tendering", startend="end")
    self.app.authorization = ("Basic", ("reviewer", ""))
    data = {"status": "invalid"}
    data.update({"rejectReason": "tenderCancelled", "rejectReasonDescription": "reject reason description"})
    response = self.app.patch_json("/tenders/{}/complaints/{}".format(self.tender_id, complaint_id), {"data": data})
    self.assertEqual(response.status, "200 OK")
    self.check_chronograph()
    self.set_status("active.pre-qualification.stand-still")

    response = self.app.get("/tenders/{}".format(self.tender_id))
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"]["status"], "active.pre-qualification.stand-still")

    self.app.authorization = ("Basic", ("broker", ""))


def cancellation_tender_active_auction(self):
    statuses = ["invalid"]
    add_tender_complaints(self, statuses)
    self.set_status("active.auction")
    response = self.app.get("/tenders/{}".format(self.tender_id))
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"]["status"], "active.auction")


def cancellation_tender_active_qualification(self):
    statuses = ["invalid"]
    add_tender_complaints(self, statuses)
    self.set_status("active.qualification")
    response = self.get_tender(role="broker")
    self.assertEqual(response.json["data"]["status"], "active.qualification")
    self.cancel_tender()
    assert_statuses(
        self,
        rules={
            "data.status": "cancelled",
            "data.lots[*].status": ["active"],
            "data.bids[*].status": ["active", "active", "active"],
            "data.qualifications[*].status": ["active", "active", "active"],
            "data.awards[*].status": ["pending", "pending", "pending"],
            "data.agreements[*].status": None,
            "data.complaints[*].status": statuses,
        },
    )


def cancellation_tender_active_awarded(self):
    statuses = ["invalid"]
    add_tender_complaints(self, statuses)
    self.set_status("active.awarded")
    response = self.get_tender(role="broker")
    self.assertEqual(response.json["data"]["status"], "active.awarded")
    self.cancel_tender()
    assert_statuses(
        self,
        rules={
            "data.status": "cancelled",
            "data.lots[*].status": ["active"],
            "data.bids[*].status": ["active", "active", "active"],
            "data.qualifications[*].status": ["active", "active", "active"],
            "data.awards[*].status": ["active", "active", "active"],
            "data.agreements[*].status": ["cancelled"],
            "data.complaints[*].status": statuses,
        },
    )


# Cancellation lot
def cancel_lot_active_tendering(self):
    statuses = ["invalid"]
    add_tender_complaints(self, statuses)
    response = self.get_tender(role="broker")
    self.assertEqual(response.json["data"]["status"], "active.tendering")


def cancel_lot_active_pre_qualification(self):
    statuses = ["invalid"]
    add_tender_complaints(self, statuses)
    self.set_status("active.pre-qualification")
    response = self.get_tender(role="broker")
    self.assertEqual(response.json["data"]["status"], "active.pre-qualification")
    lot_id = response.json["data"]["lots"][0]["id"]
    self.cancel_tender(lot_id=lot_id)
    assert_statuses(
        self,
        rules={
            "data.status": "cancelled",
            "data.lots[*].status": ["cancelled"],
            "data.bids[*].status": [
                "invalid.pre-qualification",
                "invalid.pre-qualification",
                "invalid.pre-qualification",
            ],
            "data.qualifications[*].status": ["pending", "pending", "pending"],
            "data.awards[*].status": None,
            "data.agreements[*].status": None,
            "data.complaints[*].status": statuses,
        },
    )


def cancel_lot_active_pre_qualification_stand_still(self):
    statuses = ["invalid"]
    add_tender_complaints(self, statuses)
    self.set_status("active.pre-qualification.stand-still")
    response = self.get_tender(role="broker")
    self.assertEqual(response.json["data"]["status"], "active.pre-qualification.stand-still")


def cancel_lot_active_auction(self):
    statuses = ["invalid"]
    add_tender_complaints(self, statuses)
    self.set_status("active.auction")
    response = self.get_tender(role="broker")
    self.assertEqual(response.json["data"]["status"], "active.auction")
    response = self.app.post_json(
        "/tenders/{}/cancellations?acc_token={}".format(self.tender_id, self.tender_token),
        {"data": {"reasonType": "noDemand", "reason": "cancellation reason"}},
        status=403,
    )
    self.assertEqual(response.status, "403 Forbidden")
    self.assertEqual(
        response.json["errors"][0]["description"],
        "Can't perform cancellation in current (active.auction) tender status",
    )


def cancel_lot_active_qualification(self):
    self.set_status("active.qualification")
    response = self.get_tender(role="broker")
    self.assertEqual(response.json["data"]["status"], "active.qualification")
    lot_id = response.json["data"]["lots"][0]["id"]
    self.cancel_tender(lot_id=lot_id)
    assert_statuses(
        self,
        rules={
            "data.status": "cancelled",
            "data.lots[*].status": ["cancelled"],
            "data.bids[*].status": ["active", "active", "active"],
            "data.qualifications[*].status": ["active", "active", "active"],
            "data.awards[*].status": ["pending", "pending", "pending"],
            "data.agreements[*].status": None,
            "data.complaints[*].status": None,
        },
    )


def cancel_lot_active_qualification_stand_still(self):
    self.set_status("active.qualification.stand-still")
    response = self.get_tender(role="broker")
    self.assertEqual(response.json["data"]["status"], "active.qualification.stand-still")


def cancel_lot_active_awarded(self):
    self.set_status("active.awarded")
    response = self.get_tender(role="broker")
    self.assertEqual(response.json["data"]["status"], "active.awarded")
    lot_id = response.json["data"]["lots"][0]["id"]
    self.cancel_tender(lot_id=lot_id)
    assert_statuses(
        self,
        rules={
            "data.status": "cancelled",
            "data.lots[*].status": ["cancelled"],
            "data.bids[*].status": ["active", "active", "active"],
            "data.qualifications[*].status": ["active", "active", "active"],
            "data.awards[*].status": ["active", "active", "active"],
            "data.agreements[*].status": ["cancelled"],
            "data.complaints[*].status": None,
        },
    )
