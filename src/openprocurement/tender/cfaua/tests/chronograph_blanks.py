from datetime import timedelta

from openprocurement.api.procedure.utils import parse_date


def next_check_field_in_active_qualification(self):
    # the qualifications are pending: the tender stays in the pre-qualification
    response = self.set_status("active.pre-qualification")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    response = self.check_chronograph()
    self.assertEqual(response.json["data"]["status"], "active.pre-qualification")

    response = self.set_status("active.pre-qualification.stand-still", startend="end")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    response = self.check_chronograph()
    self.assertEqual(response.json["data"]["status"], "active.auction")
    self.assertIn("next_check", list(response.json["data"].keys()))

    # the auctions have started, the results aren't reported: the chronograph checks the replanning of them
    tender = self.mongodb.tenders.get(self.tender_id)
    starts = [parse_date(lot["auctionPeriod"]["startDate"]) for lot in tender["lots"]]
    self.travel_to_tender_date(tender, max(starts) + timedelta(seconds=1))
    response = self.check_chronograph()
    self.assertEqual(response.json["data"]["status"], "active.auction")
    self.assertGreater(parse_date(response.json["data"]["next_check"]), max(starts))


def active_tendering_to_pre_qual(self):
    response = self.set_status("active.tendering", startend="end")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"]["status"], "active.tendering")
    response = self.check_chronograph()
    self.assertEqual(response.json["data"]["status"], "active.pre-qualification")


def pre_qual_switch_to_stand_still(self):
    # the owner switches the tender to the stand-still, not the chronograph
    self.set_status("active.pre-qualification")
    response = self.check_chronograph()
    self.assertEqual(response.json["data"]["status"], "active.pre-qualification")


# TenderSwitchAuctionResourceTest


def switch_to_auction(self):
    response = self.set_status("active.pre-qualification.stand-still", startend="end")
    self.assertEqual(response.json["data"]["status"], "active.pre-qualification.stand-still")
    response = self.check_chronograph()
    self.assertEqual(response.json["data"]["status"], "active.auction")


def switch_to_unsuccessful(self):
    self.set_status(self.initial_status, startend="end")
    response = self.check_chronograph()
    self.assertEqual(response.json["data"]["status"], "unsuccessful")
    if self.initial_lots:
        self.assertEqual({i["status"] for i in response.json["data"]["lots"]}, {"unsuccessful"})


def switch_to_unsuccessful_from_qualification_stand_still(self):
    self.set_status("active.qualification")
    # check if number of active awards is less than 3
    self.app.authorization = ("Basic", ("broker", ""))
    response = self.app.get("/tenders/{}/awards".format(self.tender_id))
    self.assertEqual((response.status, response.content_type), ("200 OK", "application/json"))
    awards = response.json["data"]

    self.add_sign_doc(self.tender_id, self.tender_token, docs_url=f"/awards/{awards[0]['id']}/documents")
    response = self.app.patch_json(
        "/tenders/{}/awards/{}?acc_token={}".format(self.tender_id, awards[0]["id"], self.tender_token),
        {"data": {"status": "unsuccessful", "qualified": False, "eligible": False}},
    )
    self.assertEqual((response.status, response.content_type), ("200 OK", "application/json"))
    self.assertEqual(response.json["data"]["status"], "unsuccessful")

    self.set_status("active.qualification.stand-still", startend="end")
    response = self.check_chronograph()
    self.assertEqual(response.json["data"]["status"], "unsuccessful")


# TenderSwitchPreQualificationStandStillResourceTest


def switch_to_awarded(self):
    self.set_status(self.initial_status, startend="end")
    response = self.check_chronograph()
    self.assertEqual(response.json["data"]["status"], "active.awarded")

    response = self.app.get(f"/tenders/{self.tender_id}")
    self.assertEqual(response.json["data"]["status"], "active.awarded")
    self.assertEqual(len(response.json["data"]["agreements"]), 1)
    self.app.authorization = ("Basic", ("broker", ""))
    self.assertEqual(response.json["data"]["features"], response.json["data"]["agreements"][0]["features"])

    bids_parameters = {
        bid["id"]: bid["parameters"] for bid in response.json["data"]["bids"] if bid["status"] == "active"
    }
    contract_parameters = {
        contract["bidID"]: contract["parameters"] for contract in response.json["data"]["agreements"][0]["contracts"]
    }
    self.assertEqual(bids_parameters, contract_parameters)


def set_auction_period_0bid(self):
    response = self.check_chronograph()
    should_start_after = response.json["data"]["lots"][0]["auctionPeriod"]["shouldStartAfter"]

    start_date = "9999-01-01T00:00:00+00:00"
    response = self.check_chronograph({"data": {"auctionPeriod": {"startDate": start_date}}}, status=422)
    self.assertEqual(
        response.json,
        {
            "status": "error",
            "errors": [
                {"location": "body", "name": "auctionPeriod", "description": ["Auction url at tender lvl forbidden"]}
            ],
        },
    )

    response = self.check_chronograph()
    self.assertEqual(should_start_after, response.json["data"]["lots"][0]["auctionPeriod"]["shouldStartAfter"])
