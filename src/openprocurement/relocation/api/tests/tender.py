import os
import uuid
from copy import deepcopy
from datetime import timedelta

from openprocurement.api.procedure.utils import parse_date
from openprocurement.api.utils import get_now
from openprocurement.tender.competitivedialogue.tests.base import (
    CD_STAGE1_STATUS_FLOW,
    test_tender_cd_lots,
    test_tender_cd_stage1_bids,
    test_tender_cdeu_config,
    test_tender_cdeu_data,
    test_tender_cdua_config,
    test_tender_cdua_data,
    test_tender_cdua_stage2_data,
)
from openprocurement.tender.core.tests.criteria_utils import add_criteria
from openprocurement.tender.core.tests.utils import change_auth, set_tender_periods
from openprocurement.tender.core.utils import calculate_tender_full_date
from openprocurement.tender.limited.tests.base import (
    test_lots,
    test_tender_negotiation_config,
    test_tender_negotiation_data,
    test_tender_negotiation_quick_config,
    test_tender_negotiation_quick_data,
    test_tender_reporting_config,
    test_tender_reporting_data,
)
from openprocurement.tender.open.tests.above_threshold.base import (
    test_tender_open_config,
    test_tender_open_data,
)
from openprocurement.tender.open.tests.above_threshold_eu.base import (
    test_tender_openeu_config,
    test_tender_openeu_data,
)
from openprocurement.tender.open.tests.above_threshold_ua.base import (
    test_tender_openua_config,
    test_tender_openua_data,
)
from openprocurement.tender.open.tests.above_threshold_ua_defense.base import (
    test_tender_openuadefense_config,
    test_tender_openuadefense_data,
)
from openprocurement.tender.open.tests.below_threshold.base import (
    BaseTenderWebTest,
    test_tender_below_config,
    test_tender_below_data,
)
from openprocurement.tender.open.tests.simple_defense.base import (
    test_tender_simpledefense_config,
    test_tender_simpledefense_data,
)


class BaseTenderOwnershipChangeTest(BaseTenderWebTest):
    relative_to = os.path.dirname(__file__)
    initial_data = test_tender_below_data
    initial_config = test_tender_below_config
    first_owner = "brokerx"
    initial_auth = ("Basic", (first_owner, ""))

    def setUp(self):
        super().setUp()
        self.create_tender()

    def create_tender(self):
        data = deepcopy(self.initial_data)
        config = deepcopy(self.initial_config)
        response = self.app.post_json("/tenders", {"data": data, "config": config})
        tender = response.json["data"]
        self.tender_token = response.json["access"]["token"]
        self.tender_transfer = response.json["access"]["transfer"]
        self.tender_id = tender["id"]


class TenderOwnershipChangeTest(BaseTenderOwnershipChangeTest):
    second_owner = "broker1"
    test_owner = "broker1t"
    invalid_owner = "broker3"
    central_owner = "broker5"

    def setUp(self):
        super().setUp()
        self.create_tender()

    def create_tender(self):
        response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
        tender = response.json["data"]
        self.tender_token = response.json["access"]["token"]
        self.tender_transfer = response.json["access"]["transfer"]
        self.tender_id = tender["id"]

    def test_transfer_required(self):
        response = self.app.post_json("/tenders/{}/ownership".format(self.tender_id), {"data": {"id": 12}}, status=422)
        self.assertEqual(response.status, "422 Unprocessable Entity")
        self.assertEqual(
            response.json["errors"],
            [{"description": "This field is required.", "location": "body", "name": "transfer"}],
        )

    def test_change_ownership(self):
        # check first tender created
        response = self.app.get("/tenders/{}".format(self.tender_id))
        self.assertEqual(response.status, "200 OK")
        self.assertEqual(response.json["data"]["owner"], self.first_owner)

        # create Transfer with second owner
        with change_auth(self.app, ("Basic", (self.second_owner, ""))):
            response = self.app.post_json("/transfers", {"data": {}})
        self.assertEqual(response.status, "201 Created")
        transfer = response.json["data"]
        self.assertIn("date", transfer)
        transfer_creation_date = transfer["date"]
        new_access_token = response.json["access"]["token"]
        new_transfer_token = response.json["access"]["transfer"]

        # change tender ownership
        with change_auth(self.app, ("Basic", (self.second_owner, ""))):
            response = self.app.post_json(
                "/tenders/{}/ownership".format(self.tender_id),
                {"data": {"id": transfer["id"], "transfer": self.tender_transfer}},
            )
        self.assertEqual(response.status, "200 OK")
        self.assertNotIn("transfer", response.json["data"])
        self.assertNotIn("transfer_token", response.json["data"])
        self.assertEqual(self.second_owner, response.json["data"]["owner"])

        # tender location is stored in Transfer
        response = self.app.get("/transfers/{}".format(transfer["id"]))
        transfer = response.json["data"]
        transfer_modification_date = transfer["date"]
        self.assertEqual(transfer["usedFor"], "/tenders/" + self.tender_id)
        self.assertNotEqual(transfer_creation_date, transfer_modification_date)

        # try to use already applied transfer
        response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
        tender = response.json["data"]
        access = response.json["access"]
        with change_auth(self.app, ("Basic", (self.second_owner, ""))):
            response = self.app.post_json(
                "/tenders/{}/ownership".format(tender["id"]),
                {"data": {"id": transfer["id"], "transfer": access["transfer"]}},
                status=403,
            )
        self.assertEqual(response.status, "403 Forbidden")
        self.assertEqual(
            response.json["errors"],
            [{"description": "Transfer already used", "location": "body", "name": "transfer"}],
        )
        # simulate half-applied transfer activation process (i.e. transfer
        # is successfully applied to a tender and relation is saved in transfer,
        # but tender is not stored with new credentials)
        transfer_doc = self.mongodb.transfers.get(transfer["id"])
        transfer_doc["usedFor"] = "/tenders/" + tender["id"]
        self.mongodb.transfers.save(transfer_doc)
        response = self.app.post_json(
            "/tenders/{}/ownership".format(tender["id"]),
            {"data": {"id": transfer["id"], "transfer": access["transfer"]}},
            status=200,
        )
        self.assertEqual(self.second_owner, response.json["data"]["owner"])

        # broker2 can change the tender (first tender which created in test setup)
        with change_auth(self.app, ("Basic", (self.second_owner, ""))):
            response = self.app.patch_json(
                "/tenders/{}?acc_token={}".format(self.tender_id, new_access_token),
                {"data": {"description": "broker2 now can change the tender"}},
            )
        self.assertEqual(response.status, "200 OK")
        self.assertNotIn("transfer", response.json["data"])
        self.assertNotIn("transfer_token", response.json["data"])
        self.assertIn("owner", response.json["data"])
        self.assertEqual(response.json["data"]["description"], "broker2 now can change the tender")
        self.assertEqual(response.json["data"]["owner"], self.second_owner)

        # old owner now can`t change tender
        response = self.app.patch_json(
            "/tenders/{}?acc_token={}".format(self.tender_id, new_access_token),
            {"data": {"description": "yummy donut"}},
            status=403,
        )
        self.assertEqual(response.status, "403 Forbidden")

    def test_transfer_invalid(self):
        response = self.app.post_json(
            "/tenders/{}/ownership".format(self.tender_id),
            {"data": {"id": "fake id", "transfer": "fake transfer"}},
            status=403,
        )
        self.assertEqual(response.status, "403 Forbidden")
        self.assertEqual(
            response.json["errors"], [{"description": "Invalid transfer", "location": "body", "name": "transfer"}]
        )

        response = self.app.post_json(
            "/tenders/{}/ownership".format(self.tender_id),
            {"data": {"id": "fake id", "transfer": "трансфер з кирилицею"}},
            status=403,
        )
        self.assertEqual(response.status, "403 Forbidden")
        self.assertEqual(
            response.json["errors"], [{"description": "Invalid transfer", "location": "body", "name": "transfer"}]
        )

    def test_accreditation_level(self):
        # try to use transfer by broker without appropriate accreditation level
        with change_auth(self.app, ("Basic", (self.invalid_owner, ""))):
            response = self.app.post_json("/transfers", {"data": {}})
        self.assertEqual(response.status, "201 Created")
        transfer = response.json["data"]
        transfer_tokens = response.json["access"]

        with change_auth(self.app, ("Basic", (self.invalid_owner, ""))):
            response = self.app.post_json(
                "/tenders/{}/ownership".format(self.tender_id),
                {"data": {"id": transfer["id"], "transfer": self.tender_transfer}},
                status=403,
            )
        self.assertEqual(response.status, "403 Forbidden")
        self.assertEqual(
            response.json["errors"],
            [
                {
                    "description": "Broker Accreditation level does not permit ownership change",
                    "location": "url",
                    "name": "accreditation",
                }
            ],
        )

    def test_accreditation_level_mode_test(self):
        # test level permits to change ownership for 'test' tenders
        # first try on non-test tender
        with change_auth(self.app, ("Basic", (self.test_owner, ""))):
            response = self.app.post_json("/transfers", {"data": {}})
        self.assertEqual(response.status, "201 Created")
        transfer = response.json["data"]
        transfer_tokens = response.json["access"]

        with change_auth(self.app, ("Basic", (self.test_owner, ""))):
            response = self.app.post_json(
                "/tenders/{}/ownership".format(self.tender_id),
                {"data": {"id": transfer["id"], "transfer": self.tender_transfer}},
                status=403,
            )
        self.assertEqual(response.status, "403 Forbidden")
        self.assertEqual(
            response.json["errors"],
            [
                {
                    "description": "Broker Accreditation level does not permit ownership change",
                    "location": "url",
                    "name": "mode",
                }
            ],
        )

        # set test mode and try to change ownership
        tender = self.mongodb.tenders.get(self.tender_id)
        tender["mode"] = "test"
        self.mongodb.tenders.save(tender)

        with change_auth(self.app, ("Basic", (self.test_owner, ""))):
            response = self.app.post_json(
                "/tenders/{}/ownership".format(self.tender_id),
                {"data": {"id": transfer["id"], "transfer": self.tender_transfer}},
            )
        self.assertEqual(response.status, "200 OK")
        self.assertIn("owner", response.json["data"])
        self.assertEqual(response.json["data"]["owner"], self.test_owner)

        # test accreditation levels are also separated
        with change_auth(self.app, ("Basic", (self.invalid_owner, ""))):
            response = self.app.post_json("/transfers", {"data": {}})
        self.assertEqual(response.status, "201 Created")
        transfer = response.json["data"]

        new_transfer_token = transfer_tokens["transfer"]
        with change_auth(self.app, ("Basic", (self.invalid_owner, ""))):
            response = self.app.post_json(
                "/tenders/{}/ownership".format(self.tender_id),
                {"data": {"id": transfer["id"], "transfer": new_transfer_token}},
                status=403,
            )
        self.assertEqual(response.status, "403 Forbidden")
        self.assertEqual(
            response.json["errors"],
            [
                {
                    "description": "Broker Accreditation level does not permit ownership change",
                    "location": "url",
                    "name": "accreditation",
                }
            ],
        )

    def test_accreditation_level_central(self):
        # test level permits to change ownership for 'central' kind tenders
        # first try on non 5th level broker
        tender = self.mongodb.tenders.get(self.tender_id)
        tender["procuringEntity"]["kind"] = "central"
        tender["buyers"] = [
            {
                "id": uuid.uuid4().hex,
                "name": tender["procuringEntity"]["name"],
                "identifier": tender["procuringEntity"]["identifier"],
            }
        ]
        for item in tender["items"]:
            item["relatedBuyer"] = tender["buyers"][0]["id"]
        self.mongodb.tenders.save(tender)

        # create Transfer with second owner
        with change_auth(self.app, ("Basic", (self.second_owner, ""))):
            response = self.app.post_json("/transfers", {"data": {}})
        self.assertEqual(response.status, "201 Created")
        transfer = response.json["data"]
        transfer_tokens = response.json["access"]

        # try to change ownership
        with change_auth(self.app, ("Basic", (self.second_owner, ""))):
            response = self.app.post_json(
                "/tenders/{}/ownership".format(self.tender_id),
                {"data": {"id": transfer["id"], "transfer": self.tender_transfer}},
                status=403,
            )
        self.assertEqual(response.status, "403 Forbidden")
        self.assertEqual(
            response.json["errors"],
            [
                {
                    "description": "Broker Accreditation level does not permit ownership change",
                    "location": "url",
                    "name": "accreditation",
                }
            ],
        )

        # create Transfer with central owner
        with change_auth(self.app, ("Basic", (self.central_owner, ""))):
            response = self.app.post_json("/transfers", {"data": {}})
        self.assertEqual(response.status, "201 Created")
        transfer = response.json["data"]
        transfer_tokens = response.json["access"]

        # try to change ownership with 5th level
        with change_auth(self.app, ("Basic", (self.central_owner, ""))):
            response = self.app.post_json(
                "/tenders/{}/ownership".format(self.tender_id),
                {"data": {"id": transfer["id"], "transfer": self.tender_transfer}},
            )
        self.assertEqual(response.status, "200 OK")
        self.assertIn("owner", response.json["data"])
        self.assertEqual(response.json["data"]["owner"], self.central_owner)

    def test_validate_status(self):
        # the cancelled tender is also protected: the owner activates the tender and cancels it
        self.set_status(self.primary_tender_status)
        response = self.app.post_json(
            f"/tenders/{self.tender_id}/cancellations?acc_token={self.tender_token}",
            {"data": {"reason": "cancellation reason", "reasonType": "noDemand"}},
        )
        self.assertEqual(response.status, "201 Created")
        cancellation_id = response.json["data"]["id"]
        self.add_sign_doc(
            self.tender_id,
            self.tender_token,
            docs_url=f"/cancellations/{cancellation_id}/documents",
            document_type="cancellationReport",
        )
        tender = self.mongodb.tenders.get(self.tender_id)
        # (the cancellation with the complaints is pending during its complaint period)
        status = "pending" if tender["config"]["hasCancellationComplaints"] else "active"
        response = self.app.patch_json(
            f"/tenders/{self.tender_id}/cancellations/{cancellation_id}?acc_token={self.tender_token}",
            {"data": {"status": status}},
        )
        self.assertEqual(response.status, "200 OK")
        if status == "pending":
            # the complaint period of the cancellation ends
            end = parse_date(response.json["data"]["complaintPeriod"]["endDate"])
            self.travel_to_tender_date(tender, end + timedelta(seconds=1))
            self.check_chronograph()
        response = self.app.get(f"/tenders/{self.tender_id}")
        self.assertEqual(response.json["data"]["status"], "cancelled")

        response = self.app.post_json(
            "/tenders/{}/ownership".format(self.tender_id),
            {"data": {"id": "test_id", "transfer": "test_transfer"}},
            status=403,
        )
        self.assertEqual(response.status, "403 Forbidden")
        self.assertEqual(
            response.json["errors"],
            [
                {
                    "description": "Can't update credentials in current (cancelled) tender status",
                    "location": "body",
                    "name": "data",
                }
            ],
        )


class OpenTenderOwnershipChangeTest(TenderOwnershipChangeTest):
    initial_data = test_tender_open_data
    initial_config = test_tender_open_config
    second_owner = "broker3"
    test_owner = "broker3t"
    invalid_owner = "broker1"
    primary_tender_status = "active.tendering"


class OpenUATenderOwnershipChangeTest(TenderOwnershipChangeTest):
    initial_data = test_tender_openua_data
    initial_config = test_tender_openua_config
    second_owner = "broker3"
    test_owner = "broker3t"
    invalid_owner = "broker1"
    primary_tender_status = "active.tendering"


class OpenUADefenseTenderOwnershipChangeTest(TenderOwnershipChangeTest):
    initial_data = test_tender_openuadefense_data
    initial_config = test_tender_openuadefense_config
    second_owner = "broker3"
    test_owner = "broker3t"
    invalid_owner = "broker1"
    primary_tender_status = "active.tendering"


class SimpleDefenseTenderOwnershipChangeTest(TenderOwnershipChangeTest):
    initial_data = test_tender_simpledefense_data
    initial_config = test_tender_simpledefense_config
    second_owner = "broker3"
    test_owner = "broker3t"
    invalid_owner = "broker1"
    primary_tender_status = "active.tendering"


class OpenUACompetitiveTenderOwnershipChangeTest(TenderOwnershipChangeTest):
    initial_data = test_tender_cdua_data
    initial_config = test_tender_cdua_config
    second_owner = "broker3"
    test_owner = "broker3t"
    invalid_owner = "broker1"
    primary_tender_status = "active.tendering"
    status_flow = CD_STAGE1_STATUS_FLOW
    # (the first stage has no contracts)
    contract_proforma_required = False


class OpenEUCompetitiveTenderOwnershipChangeTest(TenderOwnershipChangeTest):
    initial_data = test_tender_cdeu_data
    initial_config = test_tender_cdeu_config
    second_owner = "broker3"
    test_owner = "broker3t"
    invalid_owner = "broker1"
    primary_tender_status = "active.tendering"
    status_flow = CD_STAGE1_STATUS_FLOW
    # (the first stage has no contracts)
    contract_proforma_required = False


class OpenUACompetitiveDialogueStage2TenderOwnershipChangeTest(TenderOwnershipChangeTest):
    # the first stage (the dialogue) creates the second stage tender
    initial_data = test_tender_cdua_data
    initial_config = test_tender_cdua_config
    initial_lots = test_tender_cd_lots
    primary_tender_status = "active.tendering"
    status_flow = CD_STAGE1_STATUS_FLOW
    default_bids = test_tender_cd_stage1_bids
    # (the first stage has no contracts)
    contract_proforma_required = False
    second_owner = "broker3"
    test_owner = "broker3t"
    invalid_owner = "broker1"

    def create_tender(self):
        # the first stage ends with the pre-qualification: the owner sends the dialogue to the second stage
        # (the periods of the dialogue from now: the test creates another one later)
        set_tender_periods(self.initial_data)
        super().create_tender()
        dialogue_token = self.tender_token
        self.set_status("active.stage2.pending")
        response = self.app.patch_json(
            f"/tenders/{self.tender_id}?acc_token={dialogue_token}",
            {"data": {"status": "active.stage2.waiting"}},
        )
        self.assertEqual(response.status, "200 OK")
        self.tender_id = response.json["data"]["stage2TenderID"]

        # the second stage tender (in draft.stage2): the owner of the dialogue gets its credentials
        response = self.app.patch_json(
            f"/tenders/{self.tender_id}/credentials?acc_token={dialogue_token}", {"data": ""}
        )
        self.assertEqual(response.status, "200 OK")
        self.assertIn("transfer", response.json["access"])
        self.assertNotIn("transfer_token", response.json["data"])
        self.tender_transfer = response.json["access"]["transfer"]
        self.tender_token = response.json["access"]["token"]

        # the owner adds the milestones (the second stage requires the delivery and the financing ones) and the criteria
        response = self.app.patch_json(
            f"/tenders/{self.tender_id}?acc_token={self.tender_token}",
            {"data": {"milestones": deepcopy(test_tender_cdua_stage2_data["milestones"])}},
        )
        self.assertEqual(response.status, "200 OK")
        add_criteria(self, tender_token=self.tender_token)

        response = self.app.patch_json(
            "/tenders/{}?acc_token={}".format(self.tender_id, self.tender_token),
            {"data": {"status": "active.tendering"}},
        )

    def test_change_ownership(self):
        # check first tender created
        response = self.app.get("/tenders/{}".format(self.tender_id))
        self.assertEqual(response.status, "200 OK")
        tender = response.json["data"]
        self.assertEqual(tender["owner"], self.first_owner)

        # create Transfer with second owner
        with change_auth(self.app, ("Basic", (self.second_owner, ""))):
            response = self.app.post_json("/transfers", {"data": {}})
        self.assertEqual(response.status, "201 Created")
        transfer = response.json["data"]
        self.assertIn("date", transfer)
        transfer_creation_date = transfer["date"]
        new_access_token = response.json["access"]["token"]
        new_transfer_token = response.json["access"]["transfer"]

        # change tender ownership
        with change_auth(self.app, ("Basic", (self.second_owner, ""))):
            response = self.app.post_json(
                "/tenders/{}/ownership".format(self.tender_id),
                {"data": {"id": transfer["id"], "transfer": self.tender_transfer}},
            )
        self.assertEqual(response.status, "200 OK")
        self.assertNotIn("transfer", response.json["data"])
        self.assertNotIn("transfer_token", response.json["data"])
        self.assertEqual(self.second_owner, response.json["data"]["owner"])

        # tender location is stored in Transfer
        response = self.app.get("/transfers/{}".format(transfer["id"]))
        transfer = response.json["data"]
        transfer_modification_date = transfer["date"]
        self.assertEqual(transfer["usedFor"], "/tenders/" + self.tender_id)
        self.assertNotEqual(transfer_creation_date, transfer_modification_date)

        # second owner can change the tender
        end_date = calculate_tender_full_date(get_now(), timedelta(days=30))
        with change_auth(self.app, ("Basic", (self.second_owner, ""))):
            response = self.app.patch_json(
                "/tenders/{}?acc_token={}".format(self.tender_id, new_access_token),
                {
                    "data": {
                        "tenderPeriod": {
                            "startDate": tender["tenderPeriod"]["startDate"],
                            "endDate": end_date.isoformat(),
                        }
                    }
                },
            )
        self.assertEqual(response.status, "200 OK")
        self.assertNotIn("transfer", response.json["data"])
        self.assertNotIn("transfer_token", response.json["data"])
        self.assertIn("owner", response.json["data"])
        self.assertEqual(response.json["data"]["owner"], self.second_owner)
        self.assertEqual(response.json["data"]["tenderPeriod"]["endDate"], end_date.isoformat())

        # first owner now can`t change tender
        response = self.app.patch_json(
            "/tenders/{}?acc_token={}".format(self.tender_id, new_access_token),
            {"data": {"tenderPeriod": {"endDate": end_date.isoformat()}}},
            status=403,
        )
        self.assertEqual(response.status, "403 Forbidden")

        # try to use already applied transfer on new tender created by another dialogue
        self.create_tender()
        with change_auth(self.app, ("Basic", (self.second_owner, ""))):
            response = self.app.post_json(
                "/tenders/{}/ownership".format(self.tender_id),
                {"data": {"id": transfer["id"], "transfer": self.tender_transfer}},
                status=403,
            )
        self.assertEqual(response.status, "403 Forbidden")
        self.assertEqual(
            response.json["errors"],
            [{"description": "Transfer already used", "location": "body", "name": "transfer"}],
        )

        # simulate half-applied transfer activation process (i.e. transfer
        # is successfully applied to a tender and relation is saved in transfer,
        # but tender is not stored with new credentials)
        transfer_doc = self.mongodb.transfers.get(transfer["id"])
        transfer_doc["usedFor"] = "/tenders/" + self.tender_id
        self.mongodb.transfers.save(transfer_doc)
        with change_auth(self.app, ("Basic", (self.second_owner, ""))):
            response = self.app.post_json(
                "/tenders/{}/ownership".format(self.tender_id),
                {"data": {"id": transfer["id"], "transfer": self.tender_transfer}},
                status=200,
            )
        self.assertEqual(self.second_owner, response.json["data"]["owner"])


class OpenEUCompetitiveDialogueStage2TenderOwnershipChangeTest(
    OpenUACompetitiveDialogueStage2TenderOwnershipChangeTest
):
    initial_data = test_tender_cdeu_data
    initial_config = test_tender_cdeu_config
    second_owner = "broker3"
    invalid_owner = "broker1"
    test_owner = "broker3t"


class OpenEUTenderOwnershipChangeTest(TenderOwnershipChangeTest):
    initial_data = test_tender_openeu_data
    initial_config = test_tender_openeu_config
    second_owner = "broker3"
    test_owner = "broker3t"
    invalid_owner = "broker1"
    primary_tender_status = "active.tendering"


class ReportingTenderOwnershipChangeTest(TenderOwnershipChangeTest):
    initial_data = test_tender_reporting_data
    lots_allowed = False
    initial_config = test_tender_reporting_config
    second_owner = "broker1"
    test_owner = "broker1t"
    invalid_owner = "broker4"
    primary_tender_status = "active"
    status_flow = ("draft", "active", "complete")


class NegotiationTenderOwnershipChangeTest(TenderOwnershipChangeTest):
    initial_data = test_tender_negotiation_data
    lots_allowed = True
    default_lots = test_lots  # (no auction: no minimalStep)
    initial_config = test_tender_negotiation_config
    second_owner = "broker3"
    test_owner = "broker3t"
    invalid_owner = "broker1"
    primary_tender_status = "active"
    status_flow = ("draft", "active", "complete")


class NegotiationQuickTenderOwnershipChangeTest(TenderOwnershipChangeTest):
    initial_data = test_tender_negotiation_quick_data
    lots_allowed = True
    default_lots = test_lots  # (no auction: no minimalStep)
    initial_config = test_tender_negotiation_quick_config
    second_owner = "broker3"
    test_owner = "broker3t"
    invalid_owner = "broker1"
    primary_tender_status = "active"
    status_flow = ("draft", "active", "complete")


class TenderOwnerOwnershipChangeTest(BaseTenderOwnershipChangeTest):
    first_owner = "broker"
    second_owner = "broker1"
    initial_auth = ("Basic", (first_owner, ""))

    def test_owner_accreditation_level(self):
        # try to use transfer with owner without appropriate accreditation level
        with change_auth(self.app, ("Basic", (self.second_owner, ""))):
            response = self.app.post_json("/transfers", {"data": {}})
        self.assertEqual(response.status, "201 Created")
        transfer = response.json["data"]
        transfer_tokens = response.json["access"]
        with change_auth(self.app, ("Basic", (self.second_owner, ""))):
            response = self.app.post_json(
                "/tenders/{}/ownership".format(self.tender_id),
                {"data": {"id": transfer["id"], "transfer": self.tender_transfer}},
                status=403,
            )
        self.assertEqual(response.status, "403 Forbidden")
        self.assertEqual(
            response.json["errors"],
            [
                {
                    "description": "Owner Accreditation level does not permit ownership change",
                    "location": "url",
                    "name": "accreditation",
                }
            ],
        )

    def test_owner_deleted(self):
        # try to use transfer with owner without appropriate accreditation level
        with change_auth(self.app, ("Basic", (self.second_owner, ""))):
            response = self.app.post_json("/transfers", {"data": {}})
        self.assertEqual(response.status, "201 Created")
        transfer = response.json["data"]
        transfer_tokens = response.json["access"]

        tender_doc = self.mongodb.tenders.get(self.tender_id)
        tender_doc["owner"] = "deleted_broker"
        self.mongodb.tenders.save(tender_doc)

        with change_auth(self.app, ("Basic", (self.second_owner, ""))):
            response = self.app.post_json(
                "/tenders/{}/ownership".format(self.tender_id),
                {"data": {"id": transfer["id"], "transfer": self.tender_transfer}},
            )
        self.assertEqual(response.status, "200 OK")
        self.assertNotIn("transfer", response.json["data"])
        self.assertNotIn("transfer_token", response.json["data"])
        self.assertEqual(self.second_owner, response.json["data"]["owner"])
