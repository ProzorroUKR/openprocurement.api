import os
from copy import deepcopy
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from openprocurement.api.procedure.utils import parse_date
from openprocurement.api.utils import calculate_date, get_now, raise_operation_error
from openprocurement.tender.core.tests.criteria_utils import generate_responses
from openprocurement.tender.core.tests.utils import (
    set_bid_items,
    set_bid_lotvalues,
    set_tender_criteria,
)
from openprocurement.tender.open.tests.above_threshold_ua.base import test_tender_openua_criteria
from openprocurement.tender.open.tests.above_threshold_ua.tender import BaseTenderUAWebTest
from openprocurement.tender.open.tests.below_threshold.base import test_tender_below_lots
from tests.base.constants import AUCTIONS_URL, DOCS_URL
from tests.base.data import (
    test_docs_bid2,
    test_docs_bid_draft,
    test_docs_complaint,
    test_docs_question,
    test_docs_subcontracting,
    test_docs_tender_openua,
)
from tests.base.test import DumpsWebTestApp, MockWebTestMixin
from tests.test_tender_config import TenderConfigCSVMixin

test_tender_ua_data = deepcopy(test_docs_tender_openua)
bid = deepcopy(test_docs_bid_draft)
bid2 = deepcopy(test_docs_bid2)

bid.update(test_docs_subcontracting)

BASE_DIR = "docs/source/tendering/openua/"
TARGET_DIR = BASE_DIR + "http/"
TARGET_CSV_DIR = BASE_DIR + "csv/"


class TenderUAResourceTest(BaseTenderUAWebTest, MockWebTestMixin, TenderConfigCSVMixin):
    AppClass = DumpsWebTestApp

    relative_to = os.path.dirname(__file__)
    initial_data = test_tender_ua_data
    initial_lots = test_tender_below_lots
    docservice_url = DOCS_URL
    auctions_url = AUCTIONS_URL

    def setUp(self):
        self.setUpMock()
        super().setUp()

    def tearDown(self):
        super().tearDown()
        self.tearDownMock()

    def test_docs_config_csv(self):
        self.write_config_pmt_csv(
            pmt="aboveThresholdUA",
            file_path=TARGET_CSV_DIR + "config.csv",
        )

    def test_docs_allowed_kind_csv(self):
        self.write_allowed_kind_csv(
            pmt="aboveThresholdUA",
            file_path=TARGET_CSV_DIR + "kind.csv",
        )

    def test_docs(self):
        request_path = "/tenders?opt_pretty=1"

        self.app.authorization = ("Basic", ("broker", ""))

        #### Creating tender

        with open(TARGET_DIR + "tender-post-attempt-json-data.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/tenders?opt_pretty=1", {"data": test_tender_ua_data, "config": self.initial_config}
            )
            self.assertEqual(response.status, "201 Created")

        tender = response.json["data"]
        owner_token = self.tender_token = response.json["access"]["token"]
        self.tender_id = tender["id"]

        with open(TARGET_DIR + "blank-tender-view.http", "w") as self.app.file_obj:
            response = self.app.get("/tenders/{}".format(tender["id"]))
            self.assertEqual(response.status, "200 OK")

        with open(TARGET_DIR + "tender-listing-no-auth.http", "w") as self.app.file_obj:
            self.app.authorization = None
            response = self.app.get(request_path)
            self.assertEqual(response.status, "200 OK")

        self.app.authorization = ("Basic", ("broker", ""))

        # add lots
        with open(TARGET_DIR + "tender-add-lot.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/tenders/{}/lots?acc_token={}".format(self.tender_id, owner_token), {"data": self.initial_lots[0]}
            )
            self.assertEqual(response.status, "201 Created")
            lot_id = response.json["data"]["id"]

        # add relatedLot for item
        items = deepcopy(tender["items"])
        items[0]["relatedLot"] = lot_id
        with open(TARGET_DIR + "tender-add-relatedLot-to-item.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/tenders/{}?acc_token={}".format(self.tender_id, owner_token), {"data": {"items": items}}
            )
            self.assertEqual(response.status, "200 OK")

        # Tender activating
        response = self.app.get("/tenders/{}".format(self.tender_id))
        tender = response.json["data"]

        test_criteria_data = deepcopy(test_tender_openua_criteria)
        set_tender_criteria(test_criteria_data, tender["lots"], tender["items"])

        with open(TARGET_DIR + "add-exclusion-criteria.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/tenders/{}/criteria?acc_token={}".format(tender["id"], owner_token), {"data": test_criteria_data}
            )
            self.assertEqual(response.status, "201 Created")

        self.add_contract_proforma_doc(tender["id"], owner_token)

        with open(TARGET_DIR + "notice-document-required.http", "w") as self.app.file_obj:
            self.app.patch_json(
                "/tenders/{}?acc_token={}".format(tender["id"], owner_token),
                {"data": {"status": "active.tendering"}},
                status=422,
            )

        with open(TARGET_DIR + "add-notice-document.http", "w") as self.app.file_obj:
            self.add_sign_doc(tender["id"], owner_token)

        with open(TARGET_DIR + "tender-activating.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/tenders/{}?acc_token={}".format(tender["id"], owner_token), {"data": {"status": "active.tendering"}}
            )
            self.assertEqual(response.status, "200 OK")

        with open(TARGET_DIR + "active-tender-listing-no-auth.http", "w") as self.app.file_obj:
            self.app.authorization = None
            response = self.app.get(request_path)
            self.assertEqual(response.status, "200 OK")

        self.app.authorization = ("Basic", ("broker", ""))

        #### Modifying tender

        tender_period_end_date = calculate_date(get_now(), timedelta(days=16))
        with open(TARGET_DIR + "patch-items-value-periods.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/tenders/{}?acc_token={}".format(tender["id"], owner_token),
                {
                    "data": {
                        "tenderPeriod": {
                            "startDate": tender["tenderPeriod"]["startDate"],
                            "endDate": tender_period_end_date.isoformat(),
                        }
                    }
                },
            )

        with open(TARGET_DIR + "tender-listing-after-patch.http", "w") as self.app.file_obj:
            self.app.authorization = None
            response = self.app.get(request_path)
            self.assertEqual(response.status, "200 OK")

        self.app.authorization = ("Basic", ("broker", ""))
        self.tender_id = tender["id"]

        # Setting Bid guarantee

        with open(TARGET_DIR + "set-bid-guarantee.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/tenders/{}?acc_token={}".format(self.tender_id, owner_token),
                {"data": {"guarantee": {"amount": 8, "currency": "USD"}}},
            )
            self.assertEqual(response.status, "200 OK")
            self.assertIn("guarantee", response.json["data"])

        #### Uploading documentation

        with open(TARGET_DIR + "upload-tender-notice.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/tenders/{}/documents?acc_token={}".format(self.tender_id, owner_token),
                {
                    "data": {
                        "title": "Notice.pdf",
                        "url": self.generate_docservice_url(),
                        "hash": "md5:" + "0" * 32,
                        "format": "application/pdf",
                    }
                },
            )
            self.assertEqual(response.status, "201 Created")

        doc_id = response.json["data"]["id"]
        with open(TARGET_DIR + "tender-documents.http", "w") as self.app.file_obj:
            response = self.app.get("/tenders/{}/documents/{}?acc_token={}".format(self.tender_id, doc_id, owner_token))
            self.assertEqual(response.status, "200 OK")

        with open(TARGET_DIR + "upload-award-criteria.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/tenders/{}/documents?acc_token={}".format(self.tender_id, owner_token),
                {
                    "data": {
                        "title": "AwardCriteria.pdf",
                        "url": self.generate_docservice_url(),
                        "hash": "md5:" + "0" * 32,
                        "format": "application/pdf",
                    }
                },
            )
            self.assertEqual(response.status, "201 Created")

        doc_id = response.json["data"]["id"]

        with open(TARGET_DIR + "tender-documents-2.http", "w") as self.app.file_obj:
            response = self.app.get("/tenders/{}/documents?acc_token={}".format(self.tender_id, owner_token))
            self.assertEqual(response.status, "200 OK")

        with open(TARGET_DIR + "update-award-criteria.http", "w") as self.app.file_obj:
            response = self.app.put_json(
                "/tenders/{}/documents/{}?acc_token={}".format(self.tender_id, doc_id, owner_token),
                {
                    "data": {
                        "title": "AwardCriteria.pdf",
                        "url": self.generate_docservice_url(),
                        "hash": "md5:" + "0" * 32,
                        "format": "application/pdf",
                    }
                },
            )
            self.assertEqual(response.status, "200 OK")

        with open(TARGET_DIR + "tender-documents-3.http", "w") as self.app.file_obj:
            response = self.app.get("/tenders/{}/documents".format(self.tender_id))
            self.assertEqual(response.status, "200 OK")

        #### Enquiries

        with open(TARGET_DIR + "ask-question.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/tenders/{}/questions".format(self.tender_id), {"data": test_docs_question}, status=201
            )
            question_id = response.json["data"]["id"]
            self.assertEqual(response.status, "201 Created")

        with open(TARGET_DIR + "answer-question.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/tenders/{}/questions/{}?acc_token={}".format(self.tender_id, question_id, owner_token),
                {"data": {"answer": 'Таблицю додано в файлі "Kalorijnist.xslx"'}},
                status=200,
            )
            self.assertEqual(response.status, "200 OK")

        with open(TARGET_DIR + "list-question.http", "w") as self.app.file_obj:
            response = self.app.get("/tenders/{}/questions".format(self.tender_id))
            self.assertEqual(response.status, "200 OK")

        with open(TARGET_DIR + "get-answer.http", "w") as self.app.file_obj:
            response = self.app.get("/tenders/{}/questions/{}".format(self.tender_id, question_id))
            self.assertEqual(response.status, "200 OK")

        self.set_enquiry_period_end()
        # the end of the tendering is close: the changes need the tender period to be extended
        tender_doc = self.mongodb.tenders.get(self.tender_id)
        self.travel_to_tender_date(tender_doc, parse_date(tender_doc["tenderPeriod"]["endDate"]) - timedelta(days=1))
        self.tick()
        self.app.authorization = ("Basic", ("broker", ""))

        with open(TARGET_DIR + "update-tender-after-enqiery.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/tenders/{}?acc_token={}".format(tender["id"], owner_token),
                {"data": {"value": {"amount": 501.0}}},
                status=403,
            )
            self.assertEqual(response.status, "403 Forbidden")

        with open(TARGET_DIR + "ask-question-after-enquiry-period.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/tenders/{}/questions".format(self.tender_id), {"data": test_docs_question}, status=403
            )
            self.assertEqual(response.status, "403 Forbidden")

        response = self.app.get(f"/tenders/{self.tender_id}")
        tender = response.json["data"]
        with open(TARGET_DIR + "update-tender-after-enqiery-with-update-periods.http", "w") as self.app.file_obj:
            tender_period_end_date = calculate_date(get_now(), timedelta(days=8))
            response = self.app.patch_json(
                "/tenders/{}?acc_token={}".format(tender["id"], owner_token),
                {
                    "data": {
                        "value": {"amount": 501, "currency": "UAH"},
                        "tenderPeriod": {
                            "startDate": tender["tenderPeriod"]["startDate"],
                            "endDate": tender_period_end_date.isoformat(),
                        },
                    }
                },
            )
            self.assertEqual(response.status, "200 OK")

        #### Registering bid

        bids_access = {}
        bid_data = deepcopy(bid)
        set_bid_lotvalues(bid_data, self.initial_lots)
        set_bid_items(self, bid_data, tender["items"])
        with open(TARGET_DIR + "register-bidder.http", "w") as self.app.file_obj:
            response = self.app.post_json("/tenders/{}/bids".format(self.tender_id), {"data": bid_data})
            bid1_id = response.json["data"]["id"]
            bids_access[bid1_id] = response.json["access"]["token"]
            self.assertEqual(response.status, "201 Created")

        requirementResponses = generate_responses(self)
        with open(TARGET_DIR + "add-requirement-responses-to-bidder.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/tenders/{}/bids/{}?acc_token={}".format(self.tender_id, bid1_id, bids_access[bid1_id]),
                {"data": {"requirementResponses": requirementResponses}},
            )
            self.assertEqual(response.status, "200 OK")

        with open(TARGET_DIR + "activate-bidder-without-proposal.http", "w") as self.app.file_obj:
            self.app.patch_json(
                "/tenders/{}/bids/{}?acc_token={}".format(self.tender_id, bid1_id, bids_access[bid1_id]),
                {"data": {"status": "pending"}},
                status=422,
            )

        with open(TARGET_DIR + "upload-bid-proposal.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/tenders/{}/bids/{}/documents?acc_token={}".format(self.tender_id, bid1_id, bids_access[bid1_id]),
                {
                    "data": {
                        "title": "Proposal.p7s",
                        "url": self.generate_docservice_url(),
                        "hash": "md5:" + "0" * 32,
                        "format": "sign/p7s",
                        "documentType": "proposal",
                    }
                },
            )
            self.assertEqual(response.status, "201 Created")
            doc_id = response.json["data"]["id"]

        with open(TARGET_DIR + "activate-bidder.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/tenders/{}/bids/{}?acc_token={}".format(self.tender_id, bid1_id, bids_access[bid1_id]),
                {"data": {"status": "pending"}},
            )
            self.assertEqual(response.status, "200 OK")

        with open(TARGET_DIR + "bidder-documents.http", "w") as self.app.file_obj:
            response = self.app.get(
                "/tenders/{}/bids/{}/documents?acc_token={}".format(self.tender_id, bid1_id, bids_access[bid1_id])
            )
            self.assertEqual(response.status, "200 OK")

        tenderers = deepcopy(test_docs_bid_draft["tenderers"])
        tenderers[0]["name"] = "Школяр"
        with open(TARGET_DIR + "patch-pending-bid.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/tenders/{}/bids/{}?acc_token={}".format(self.tender_id, bid1_id, bids_access[bid1_id]),
                {"data": {"tenderers": tenderers}},
            )
            self.assertEqual(response.status, "200 OK")

        with open(TARGET_DIR + "activate-bidder-without-sign.http", "w") as self.app.file_obj:
            self.app.patch_json(
                "/tenders/{}/bids/{}?acc_token={}".format(self.tender_id, bid1_id, bids_access[bid1_id]),
                {"data": {"status": "pending"}},
                status=422,
            )

        self.tick_delta = None
        self.tick(timedelta(minutes=1))
        self.add_sign_doc(
            self.tender_id,
            bids_access[bid1_id],
            docs_url=f"/bids/{bid1_id}/documents",
            document_type="proposal",
            doc_id=doc_id,
        )
        self.app.patch_json(
            "/tenders/{}/bids/{}?acc_token={}".format(self.tender_id, bid1_id, bids_access[bid1_id]),
            {"data": {"status": "pending"}},
        )

        response = self.app.patch_json(
            "/tenders/{}?acc_token={}".format(tender["id"], owner_token), {"data": {"value": {"amount": 501.0}}}
        )
        self.assertEqual(response.status, "200 OK")

        #### Bid invalidation

        with open(TARGET_DIR + "bidder-after-changing-tender.http", "w") as self.app.file_obj:
            response = self.app.get(
                "/tenders/{}/bids/{}?acc_token={}".format(self.tender_id, bid1_id, bids_access[bid1_id])
            )
            self.assertEqual(response.status, "200 OK")

        #### Bid confirmation

        self.tick()
        self.add_sign_doc(
            self.tender_id,
            bids_access[bid1_id],
            docs_url=f"/bids/{bid1_id}/documents",
            document_type="proposal",
            doc_id=doc_id,
        )
        with open(TARGET_DIR + "bidder-activate-after-changing-tender.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/tenders/{}/bids/{}?acc_token={}".format(self.tender_id, bid1_id, bids_access[bid1_id]),
                {"data": {"status": "pending"}},
            )
            self.assertEqual(response.status, "200 OK")

        bid2_data = deepcopy(bid2)
        bid2_data["status"] = "draft"
        set_bid_lotvalues(bid2_data, self.initial_lots)
        set_bid_items(self, bid2_data, tender["items"])
        with open(TARGET_DIR + "register-2nd-bidder.http", "w") as self.app.file_obj:
            response = self.app.post_json("/tenders/{}/bids".format(self.tender_id), {"data": bid2_data})
            bid2_id = response.json["data"]["id"]
            bids_access[bid2_id] = response.json["access"]["token"]
            self.assertEqual(response.status, "201 Created")

        self.add_sign_doc(
            self.tender_id,
            bids_access[bid2_id],
            docs_url=f"/bids/{bid2_id}/documents",
            document_type="proposal",
        )
        self.set_responses(self.tender_id, response.json)

        #### Auction
        self.set_status("active.auction")
        self.app.authorization = ("Basic", ("auction", ""))
        auction_url = "{}/tenders/{}_{}".format(self.auctions_url, self.tender_id, lot_id)
        patch_data = {
            "lots": [
                {
                    "id": lot_id,
                    "auctionUrl": auction_url,
                },
            ],
            "bids": [
                {"id": bid1_id, "lotValues": [{"participationUrl": "{}?key_for_bid={}".format(auction_url, bid1_id)}]},
                {
                    "id": bid2_id,
                    "lotValues": [
                        {"participationUrl": "{}?key_for_bid={}".format(auction_url, bid2_id)},
                    ],
                },
            ],
        }
        response = self.app.patch_json(
            "/tenders/{}/auction/{}?acc_token={}".format(self.tender_id, lot_id, owner_token), {"data": patch_data}
        )
        self.assertEqual(response.status, "200 OK")

        self.app.authorization = ("Basic", ("broker", ""))

        with open(TARGET_DIR + "auction-url.http", "w") as self.app.file_obj:
            response = self.app.get("/tenders/{}".format(self.tender_id))
            self.assertEqual(response.status, "200 OK")

        with open(TARGET_DIR + "bidder-participation-url.http", "w") as self.app.file_obj:
            response = self.app.get(
                "/tenders/{}/bids/{}?acc_token={}".format(self.tender_id, bid1_id, bids_access[bid1_id])
            )
            self.assertEqual(response.status, "200 OK")

        with open(TARGET_DIR + "bidder2-participation-url.http", "w") as self.app.file_obj:
            response = self.app.get(
                "/tenders/{}/bids/{}?acc_token={}".format(self.tender_id, bid2_id, bids_access[bid2_id])
            )
            self.assertEqual(response.status, "200 OK")

        #### Confirming qualification
        self.app.authorization = ("Basic", ("auction", ""))
        response = self.app.get("/tenders/{}/auction".format(self.tender_id))
        auction_bids_data = response.json["data"]["bids"]
        auction_bids_data[0]["lotValues"][0]["value"]["amount"] = 250  # too low price

        self.app.post_json(
            "/tenders/{}/auction/{}".format(self.tender_id, lot_id),
            {
                "data": {
                    "bids": [
                        {
                            "id": b["id"],
                            "lotValues": [
                                {"value": lot["value"], "relatedLot": lot["relatedLot"]} for lot in b["lotValues"]
                            ],
                        }
                        for b in auction_bids_data
                    ]
                }
            },
        )
        self.app.authorization = ("Basic", ("broker", ""))

        # get pending award
        with open(TARGET_DIR + "get-awards-list.http", "w") as self.app.file_obj:
            response = self.app.get("/tenders/{}/awards?acc_token={}".format(self.tender_id, owner_token))

        award = response.json["data"][0]
        award_id = award["id"]
        award_bid_id = award["bid_id"]
        self.assertEqual(len(award.get("milestones", "")), 1)

        with open(TARGET_DIR + "fail-disqualification.http", "w") as self.app.file_obj:
            self.app.patch_json(
                "/tenders/{}/awards/{}?acc_token={}".format(self.tender_id, award_id, owner_token),
                {
                    "data": {
                        "status": "unsuccessful",
                        "qualified": False,
                        "eligible": False,
                    }
                },
                status=403,
            )

        with open(TARGET_DIR + "post-evidence-document.http", "w") as self.app.file_obj:
            self.app.post_json(
                "/tenders/{}/bids/{}/documents?acc_token={}".format(
                    self.tender_id, award_bid_id, bids_access[award_bid_id]
                ),
                {
                    "data": {
                        "title": "lorem.doc",
                        "url": self.generate_docservice_url(),
                        "hash": "md5:" + "0" * 32,
                        "format": "application/msword",
                        "documentType": "evidence",
                    }
                },
                status=201,
            )

        # the due date of the milestone of the award comes
        tender = self.mongodb.tenders.get(self.tender_id)
        due_date = parse_date(tender["awards"][0]["milestones"][0]["dueDate"])
        self.travel_to_tender_date(tender, due_date + timedelta(seconds=1))

        with open(TARGET_DIR + "unsuccessful-qualified-award.http", "w") as self.app.file_obj:
            self.app.patch_json(
                "/tenders/{}/awards/{}?acc_token={}".format(self.tender_id, award_id, owner_token),
                {"data": {"status": "unsuccessful", "qualified": True, "eligible": True}},
                status=422,
            )

        with open(TARGET_DIR + "activate-non-qualified-award.http", "w") as self.app.file_obj:
            self.app.patch_json(
                "/tenders/{}/awards/{}?acc_token={}".format(self.tender_id, award_id, owner_token),
                {"data": {"status": "active", "qualified": False, "eligible": True}},
                status=422,
            )

        with open(TARGET_DIR + "award-notice-document-required.http", "w") as self.app.file_obj:
            self.app.patch_json(
                "/tenders/{}/awards/{}?acc_token={}".format(self.tender_id, award_id, owner_token),
                {"data": {"status": "active", "qualified": True, "eligible": True}},
                status=422,
            )
        with open(TARGET_DIR + "award-unsuccessful-notice-document-required.http", "w") as self.app.file_obj:
            self.app.patch_json(
                "/tenders/{}/awards/{}?acc_token={}".format(self.tender_id, award_id, owner_token),
                {"data": {"status": "unsuccessful"}},
                status=422,
            )
        with open(TARGET_DIR + "award-add-notice-document.http", "w") as self.app.file_obj:
            self.add_sign_doc(self.tender_id, owner_token, docs_url=f"/awards/{award_id}/documents")

        with open(TARGET_DIR + "confirm-qualification.http", "w") as self.app.file_obj:
            self.app.patch_json(
                "/tenders/{}/awards/{}?acc_token={}".format(self.tender_id, award_id, owner_token),
                {"data": {"status": "active", "qualified": True, "eligible": True}},
                status=200,
            )

        #### Preparing the cancellation request

        with open(TARGET_DIR + "prepare-cancellation.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/tenders/{}/cancellations?acc_token={}".format(self.tender_id, owner_token),
                {"data": {"reason": "cancellation reason", "reasonType": "unFixable"}},
            )
            self.assertEqual(response.status, "201 Created")

        cancellation_id = response.json["data"]["id"]

        with open(TARGET_DIR + "update-cancellation-reasonType.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/tenders/{}/cancellations/{}?acc_token={}".format(self.tender_id, cancellation_id, owner_token),
                {"data": {"reasonType": "forceMajeure"}},
            )
            self.assertEqual(response.status, "200 OK")

        #### Filling cancellation with protocol and supplementary documentation

        with open(TARGET_DIR + "upload-cancellation-doc.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/tenders/{}/cancellations/{}/documents?acc_token={}".format(
                    self.tender_id, cancellation_id, owner_token
                ),
                {
                    "data": {
                        "title": "Notice.pdf",
                        "url": self.generate_docservice_url(),
                        "hash": "md5:" + "0" * 32,
                        "format": "application/pdf",
                    }
                },
            )
            cancellation_doc_id = response.json["data"]["id"]
            self.assertEqual(response.status, "201 Created")

        with open(TARGET_DIR + "patch-cancellation.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/tenders/{}/cancellations/{}/documents/{}?acc_token={}".format(
                    self.tender_id, cancellation_id, cancellation_doc_id, owner_token
                ),
                {"data": {"description": "Changed description"}},
            )
            self.assertEqual(response.status, "200 OK")

        with open(TARGET_DIR + "update-cancellation-doc.http", "w") as self.app.file_obj:
            response = self.app.put_json(
                "/tenders/{}/cancellations/{}/documents/{}?acc_token={}".format(
                    self.tender_id, cancellation_id, cancellation_doc_id, owner_token
                ),
                {
                    "data": {
                        "title": "Notice.pdf",
                        "url": self.generate_docservice_url(),
                        "hash": "md5:" + "0" * 32,
                        "format": "application/pdf",
                    }
                },
            )
            self.assertEqual(response.status, "200 OK")

        with open(TARGET_DIR + "cancellation-sign-doc-is-required.http", "w") as self.app.file_obj:
            self.app.patch_json(
                "/tenders/{}/cancellations/{}?acc_token={}".format(self.tender_id, cancellation_id, owner_token),
                {"data": {"status": "pending"}},
                status=422,
            )

        with open(TARGET_DIR + "upload-cancellation-report-doc.http", "w") as self.app.file_obj:
            self.add_sign_doc(
                self.tender_id,
                owner_token,
                docs_url=f"/cancellations/{cancellation_id}/documents",
                document_type="cancellationReport",
            )

        #### Activating the request and cancelling tender
        with open(TARGET_DIR + "pending-cancellation.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/tenders/{}/cancellations/{}?acc_token={}".format(self.tender_id, cancellation_id, owner_token),
                {"data": {"status": "pending"}},
            )
            self.assertEqual(response.status, "200 OK")

        self.tick(delta=timedelta(days=11))
        self.check_chronograph()

        with open(TARGET_DIR + "active-cancellation.http", "w") as self.app.file_obj:
            response = self.app.get(
                "/tenders/{}/cancellations/{}?acc_token={}".format(self.tender_id, cancellation_id, owner_token)
            )
            self.assertEqual(response.status, "200 OK")

        #### Creating tender

        # (the time has gone on: the tender period from now)
        tender_data = deepcopy(test_tender_ua_data)
        tender_data["tenderPeriod"] = {"endDate": calculate_date(get_now(), timedelta(days=16)).isoformat()}
        with open(TARGET_DIR + "tender-post-attempt-json-data.http", "w") as self.app.file_obj:
            response = self.app.post_json("/tenders?opt_pretty=1", {"data": tender_data, "config": self.initial_config})

            self.assertEqual(response.status, "201 Created")


TARGET_DIR_DOCS = "docs/source/tendering/basic-actions/http/confidential-documents/"


class TenderConfidentialDocumentsTest(BaseTenderUAWebTest, MockWebTestMixin):
    AppClass = DumpsWebTestApp
    relative_to = os.path.dirname(__file__)
    initial_data = test_tender_ua_data
    initial_lots = deepcopy(test_tender_below_lots)
    initial_bids = [bid]
    docservice_url = DOCS_URL
    auctions_url = AUCTIONS_URL
    initial_status = "active.tendering"

    def setUp(self):
        self.setUpMock()
        super().setUp()

    def tearDown(self):
        super().tearDown()
        self.tearDownMock()

    def test_docs(self):
        # Create tender
        response = self.app.post_json(
            "/tenders?opt_pretty=1", {"data": self.initial_data, "config": self.initial_config}
        )
        self.assertEqual(response.status, "201 Created")
        self.tender_id = tender_id = response.json["data"]["id"]
        self.tender_token = tender_token = response.json["access"]["token"]
        self.set_status("active.tendering")
        tender = response.json["data"]

        # Create bid
        bid_data = deepcopy(self.initial_bids[0])
        set_bid_lotvalues(bid_data, self.initial_lots)
        set_bid_items(self, bid_data, tender["items"])

        response = self.app.post_json(
            "/tenders/{}/bids".format(tender_id),
            {"data": bid_data},
        )
        bid_id = response.json["data"]["id"]
        bid_token = response.json["access"]["token"]

        # create private document
        with open(TARGET_DIR_DOCS + "create-document.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/tenders/{}/bids/{}/documents?acc_token={}".format(tender_id, bid_id, bid_token),
                {
                    "data": {
                        "title": "private.doc",
                        "url": self.generate_docservice_url(),
                        "hash": "md5:" + "0" * 32,
                        "format": "application/msword",
                        "confidentiality": "buyerOnly",
                        "confidentialityRationale": "This document contains some secret data that shouldn't be public",
                    }
                },
                status=201,
            )

        response = self.app.post_json(
            "/tenders/{}/bids/{}/documents?acc_token={}".format(tender_id, bid_id, bid_token),
            {
                "data": {
                    "title": "public-to-private.doc",
                    "url": self.generate_docservice_url(),
                    "hash": "md5:" + "0" * 32,
                    "format": "application/msword",
                }
            },
            status=201,
        )
        public_to_private_doc_id = response.json["data"]["id"]

        # change to private
        with open(TARGET_DIR_DOCS + "patch-public-document.http", "w") as self.app.file_obj:
            self.app.patch_json(
                "/tenders/{}/bids/{}/documents/{}?acc_token={}".format(
                    tender_id, bid_id, public_to_private_doc_id, bid_token
                ),
                {
                    "data": {
                        "confidentiality": "buyerOnly",
                        "confidentialityRationale": "Lol, this document contains some secret data "
                        "that shouldn't be public, I'm changing it's confidentiality",
                    }
                },
                status=200,
            )

        # just public for ex.
        self.app.post_json(
            "/tenders/{}/bids/{}/documents?acc_token={}".format(tender_id, bid_id, bid_token),
            {
                "data": {
                    "title": "public.doc",
                    "url": self.generate_docservice_url(),
                    "hash": "md5:" + "0" * 32,
                    "format": "application/msword",
                }
            },
            status=201,
        )

        # the bidder submits the bid, the tender goes to the qualification
        self.submit_bid(tender_id, bid_id, bid_token)
        self.set_status("active.qualification")

        # get list as tender owner
        with open(TARGET_DIR_DOCS + "document-list-private.http", "w") as self.app.file_obj:
            response = self.app.get(
                "/tenders/{}/bids/{}/documents?acc_token={}".format(tender_id, bid_id, tender_token)
            )
        # (the documents and the signed proposal)
        self.assertEqual(len(response.json["data"]), 4)
        for index in range(len(response.json["data"])):
            self.assertIn("url", response.json["data"][index])

        # get list as public
        with open(TARGET_DIR_DOCS + "document-list-public.http", "w") as self.app.file_obj:
            response = self.app.get("/tenders/{}/bids/{}/documents".format(tender_id, bid_id))
        self.assertEqual(len(response.json["data"]), 4)
        self.assertNotIn("url", response.json["data"][0])
        self.assertNotIn("url", response.json["data"][1])
        self.assertIn("url", response.json["data"][2])
        self.assertIn("url", response.json["data"][3])


TARGET_VALUE_DIR = "docs/source/tendering/basic-actions/http/complaints-value/"


class ComplaintsValueResourceTest(BaseTenderUAWebTest, MockWebTestMixin):
    AppClass = DumpsWebTestApp
    relative_to = os.path.dirname(__file__)
    initial_data = deepcopy(test_tender_ua_data)
    initial_lots = deepcopy(test_tender_below_lots)

    def setUp(self):
        self.setUpMock()
        super().setUp()

    def tearDown(self):
        super().tearDown()
        self.tearDownMock()

    def test_complaint_value(self):
        for item in self.initial_data["items"]:
            item["id"] = uuid4().hex
            item["deliveryDate"] = {
                "startDate": calculate_date(get_now(), timedelta(days=2)).isoformat(),
                "endDate": calculate_date(get_now(), timedelta(days=5)).isoformat(),
            }

        self.initial_data.update(
            {
                "enquiryPeriod": {"endDate": calculate_date(get_now(), timedelta(days=8)).isoformat()},
                "tenderPeriod": {"endDate": calculate_date(get_now(), timedelta(days=16)).isoformat()},
            }
        )

        response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
        self.set_initial_status(response.json, "active.tendering")

        with open(TARGET_VALUE_DIR + "complaint-creation.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/tenders/{}/complaints".format(response.json["data"]["id"]), {"data": test_docs_complaint}
            )
            self.assertEqual(response.status, "201 Created")

        self.initial_data["value"]["currency"] = "USD"

        response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
        self.set_initial_status(response.json, "active.tendering")

        with open(TARGET_VALUE_DIR + "complaint-creation-decoding.http", "w") as self.app.file_obj:

            def mock_get_uah_amount_from_value(r, *_):
                raise raise_operation_error(r, "Failure of decoding data from bank.gov.ua", status=409)

            with patch(
                "openprocurement.tender.core.procedure.state.complaint.get_uah_amount_from_value",
                mock_get_uah_amount_from_value,
            ):
                self.app.post_json(
                    "/tenders/{}/complaints".format(response.json["data"]["id"]),
                    {"data": test_docs_complaint},
                    status=409,
                )

        with open(TARGET_VALUE_DIR + "complaint-creation-connection.http", "w") as self.app.file_obj:

            def mock_get_uah_amount_from_value(r, *_):
                raise raise_operation_error(
                    r, "Error while getting data from bank.gov.ua: Connection closed", status=409
                )

            with patch(
                "openprocurement.tender.core.procedure.state.complaint.get_uah_amount_from_value",
                mock_get_uah_amount_from_value,
            ):
                self.app.post_json(
                    "/tenders/{}/complaints".format(response.json["data"]["id"]),
                    {"data": test_docs_complaint},
                    status=409,
                )

        with open(TARGET_VALUE_DIR + "complaint-creation-rur.http", "w") as self.app.file_obj:

            def mock_get_uah_amount_from_value(r, *_):
                raise raise_operation_error(r, "Couldn't find currency RUR on bank.gov.ua", status=422)

            with patch(
                "openprocurement.tender.core.procedure.state.complaint.get_uah_amount_from_value",
                mock_get_uah_amount_from_value,
            ):
                self.app.post_json(
                    "/tenders/{}/complaints".format(response.json["data"]["id"]),
                    {"data": test_docs_complaint},
                    status=422,
                )
