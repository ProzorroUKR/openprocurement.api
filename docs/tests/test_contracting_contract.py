import os
from copy import deepcopy
from datetime import datetime, timedelta
from uuid import uuid4

from dateutil.parser import parse

from openprocurement.api.utils import calculate_date, get_now
from openprocurement.contracting.core.procedure.models.guarantee import (
    GUARANTEE_DURATION_REQUIREMENT_TITLE,
    GUARANTEE_FORM_REQUIREMENT_TITLE,
    GUARANTEE_SIZE_REQUIREMENT_TITLE,
)
from openprocurement.contracting.core.tests.data import (
    test_contract_data,
    test_signer_info,
)
from openprocurement.tender.core.tests.base import test_contract_guarantee_criteria
from openprocurement.tender.core.tests.mock import patch_market
from openprocurement.tender.core.tests.utils import set_bid_items, set_items_unit, set_tender_criteria
from openprocurement.tender.open.tests.below_threshold.base import (
    BaseTenderWebTest as BaseBelowWebTest,
)
from openprocurement.tender.open.tests.below_threshold.base import (
    test_tender_below_data,
    test_tender_below_lots,
    test_tender_below_multi_buyers_data,
    test_tender_below_supplier,
)
from openprocurement.tender.pricequotation.tests.base import BaseTenderWebTest
from openprocurement.tender.pricequotation.tests.data import (
    test_tender_pq_category,
    test_tender_pq_criteria_1,
    test_tender_pq_data,
    test_tender_pq_supplier,
)
from openprocurement.tender.pricequotation.tests.utils import (
    criteria_drop_uuids,
)
from tests.base.constants import DOCS_URL, MOCK_DATETIME
from tests.base.test import DumpsWebTestApp, MockWebTestMixin

test_contract_data = deepcopy(test_contract_data)
test_tender_data = deepcopy(test_tender_pq_data)
test_tender_data["procuringEntity"]["identifier"]["id"] = "00037257"
test_tender_data_multi_buyers = deepcopy(test_tender_below_multi_buyers_data)

TARGET_DIR = "docs/source/contracting/contract/http/"


class TenderResourceTest(BaseTenderWebTest, MockWebTestMixin):
    AppClass = DumpsWebTestApp
    # the profile of the tender items in the market (the activation checks the tender criteria against it)
    initial_profile = {
        "id": "1" * 32,
        "relatedCategory": "655360-30230000-889652",
        "criteria": deepcopy(test_tender_pq_criteria_1),
        "agreementID": BaseTenderWebTest.agreement_id,
    }

    relative_to = os.path.dirname(__file__)
    initial_data = test_tender_data
    docservice_url = DOCS_URL

    def setUp(self):
        self.setUpMock()
        super().setUp()

    def tearDown(self):
        super().tearDown()
        self.tearDownMock()

    @patch_market(
        {
            "id": "1" * 32,
            "relatedCategory": "655360-30230000-889652",
            "criteria": deepcopy(test_tender_pq_criteria_1),
        },
        test_tender_pq_category,
    )
    def test_docs(self):
        with open(TARGET_DIR + "contracts-listing-0.http", "w") as self.app.file_obj:
            self.app.authorization = None
            response = self.app.get("/contracts")
            self.assertEqual(response.status, "200 OK")
            self.app.file_obj.write("\n")

        self.app.authorization = ("Basic", ("broker", ""))
        # empty tenders listing
        response = self.app.get("/tenders")
        self.assertEqual(response.json["data"], [])

        # create tender
        test_tender_data["items"].append(deepcopy(test_tender_data["items"][0]))
        test_tender_data["items"][0]["quantity"] = 10
        for item in test_tender_data["items"]:
            item["id"] = uuid4().hex
            item["deliveryDate"] = {
                "startDate": calculate_date(get_now(), timedelta(days=2)).isoformat(),
                "endDate": calculate_date(get_now(), timedelta(days=5)).isoformat(),
            }
        tender_criteria = []
        for item in test_tender_data["items"]:
            item_criteria = criteria_drop_uuids(deepcopy(test_tender_pq_criteria_1))
            set_tender_criteria(item_criteria, test_tender_data.get("lots", []), [item])
            tender_criteria.extend(item_criteria)
        test_tender_data.update(
            {
                "tenderPeriod": {"endDate": calculate_date(get_now(), timedelta(days=14)).isoformat()},
                "criteria": tender_criteria,
            }
        )

        agreement = {"id": self.agreement_id}
        test_tender_data["agreement"] = agreement

        response = self.app.post_json("/tenders", {"data": test_tender_data, "config": self.initial_config})
        tender_id = self.tender_id = response.json["data"]["id"]
        tender_token = self.tender_token = response.json["access"]["token"]
        tender_items = response.json["data"]["items"]
        # switch to active.tendering
        self.set_status("active.tendering")
        # create bid
        self.app.authorization = ("Basic", ("broker", ""))
        bid, bid_token = self.create_bid(
            self.tender_id,
            {
                "tenderers": [test_tender_pq_supplier],
                "value": {"amount": 500},
                "items": [
                    {
                        "id": tender_items[0]["id"],
                        "description": "Комп’ютерне обладнання для біда",
                        "quantity": 10,
                        "unit": {
                            "name": "кг",
                            "code": "KGM",
                            "value": {"amount": 40, "valueAddedTaxIncluded": False},
                        },
                        "product": uuid4().hex,
                    },
                    {
                        "id": tender_items[1]["id"],
                        "description": "Комп’ютерне обладнання",
                        "quantity": 5,
                        "unit": {
                            "name": "кг",
                            "code": "KGM",
                            "value": {"amount": 20, "valueAddedTaxIncluded": False},
                        },
                        "product": uuid4().hex,
                    },
                ],
            },
        )
        # switch to active.qualification
        self.set_status("active.qualification")

        # get awards
        self.app.authorization = ("Basic", ("broker", ""))
        response = self.app.get(f"/tenders/{tender_id}/awards?acc_token={tender_token}")
        # get pending award
        award_id = [i["id"] for i in response.json["data"] if i["status"] == "pending"][0]
        # set award as active
        self.add_sign_doc(tender_id, tender_token, docs_url=f"/awards/{award_id}/documents")
        self.app.patch_json(
            f"/tenders/{tender_id}/awards/{award_id}?acc_token={tender_token}",
            {"data": {"status": "active", "qualified": True}},
        )
        # get contract id
        response = self.app.get(f"/tenders/{tender_id}")
        contract = response.json["data"]["contracts"][-1]
        contract_id = contract["id"]

        self.app.authorization = ("Basic", ("broker", ""))

        with open(TARGET_DIR + "example_contract.http", "w") as self.app.file_obj:
            self.app.get(f"/tenders/{tender_id}/contracts/{contract_id}")

        request_path = "/contracts"

        #### Exploring basic rules

        # with open(TARGET_DIR + 'contracts-listing-0.http', 'w') as self.app.file_obj:
        #     self.app.authorization = None
        #     response = self.app.get(request_path)
        #     self.assertEqual(response.status, '200 OK')
        #     self.app.file_obj.write("\n")

        # Getting contract
        self.app.authorization = None

        with open(TARGET_DIR + "contract-view.http", "w") as self.app.file_obj:
            response = self.app.get(f"/contracts/{contract_id}")
        self.assertEqual(response.status, "200 OK")
        contract = response.json["data"]
        self.assertEqual(contract["status"], "pending")

        # Getting access
        # Deprecated method
        self.app.authorization = ("Basic", ("broker", ""))
        with open(TARGET_DIR + "deprecated-contract-credentials.http", "w") as self.app.file_obj:
            response = self.app.patch_json(f"/contracts/{contract_id}/credentials?acc_token={tender_token}")
        self.assertEqual(response.status, "200 OK")
        self.app.get(request_path)

        with open(TARGET_DIR + "contracts-listing-1.http", "w") as self.app.file_obj:
            response = self.app.get(request_path)
            self.assertEqual(response.status, "200 OK")
            self.assertEqual(len(response.json["data"]), 1)

        # Modifying pending contract

        contract["value"]["amount"] = 220
        contract["value"]["amountNet"] = 220

        ####  Set contract value

        with open(TARGET_DIR + "contract-set-contract-value.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                f"/contracts/{contract_id}?acc_token={tender_token}", {"data": {"value": contract["value"]}}
            )
        self.assertEqual(response.status, "200 OK")
        self.assertEqual(response.json["data"]["value"]["amount"], 220)

        #### Set contact.item.unit value

        contract["items"][0]["unit"]["value"] = {
            "amount": 12,
            "currency": contract["value"]["currency"],
            "valueAddedTaxIncluded": contract["value"]["valueAddedTaxIncluded"],
        }

        with open(TARGET_DIR + "contract-set-contract_items_unit-value.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                f"/contracts/{contract_id}?acc_token={tender_token}", {"data": {"items": contract["items"]}}
            )
            self.assertEqual(response.status, "200 OK")
            self.assertEqual(response.json["data"]["items"][0]["unit"]["value"]["amount"], 12)

        #### Setting contract signature date

        with open(TARGET_DIR + "contract-sign-date.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                f"/contracts/{contract_id}?acc_token={tender_token}", {"data": {"dateSigned": get_now().isoformat()}}
            )
            self.assertEqual(response.status, "200 OK")

        #### Setting contract period

        period_dates = {
            "period": {
                "startDate": get_now().isoformat(),
                "endDate": calculate_date(get_now(), timedelta(days=365)).isoformat(),
            }
        }
        with open(TARGET_DIR + "contract-period.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                f"/contracts/{contract_id}?acc_token={tender_token}", {"data": {"period": period_dates["period"]}}
            )
        self.assertEqual(response.status, "200 OK")

        #### Uploading Contract documentation

        with open(TARGET_DIR + "contract-upload-document.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                f"/contracts/{contract_id}/documents?acc_token={tender_token}",
                {
                    "data": {
                        "title": "contract_first_document.doc",
                        "url": self.generate_docservice_url(),
                        "hash": "md5:" + "0" * 32,
                        "format": "application/msword",
                    }
                },
            )
            self.assertEqual(response.status, "201 Created")

        with open(TARGET_DIR + "contract-get-documents.http", "w") as self.app.file_obj:
            response = self.app.get(f"/contracts/{contract_id}/documents?acc_token={tender_token}")
        self.assertEqual(response.status, "200 OK")

        with open(TARGET_DIR + "contract-upload-second-document.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                f"/contracts/{contract_id}/documents?acc_token={tender_token}",
                {
                    "data": {
                        "title": "contract_second_document.doc",
                        "url": self.generate_docservice_url(),
                        "hash": "md5:" + "0" * 32,
                        "format": "application/msword",
                    }
                },
            )
            self.assertEqual(response.status, "201 Created")

        with open(TARGET_DIR + "contract-get-documents-again.http", "w") as self.app.file_obj:
            response = self.app.get(f"/contracts/{contract_id}/documents?acc_token={tender_token}")
        self.assertEqual(response.status, "200 OK")

        # Cancelling contract

        with open(TARGET_DIR + "contract-cancelling-error.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                f"/contracts/{contract_id}?acc_token={tender_token}",
                {"data": {"status": "cancelled"}},
                status=403,
            )
        self.assertEqual(response.status, "403 Forbidden")
        self.assertEqual(
            response.json["errors"],
            [
                {
                    "location": "body",
                    "name": "data",
                    "description": "Can't update contract status",
                }
            ],
        )

        with open(TARGET_DIR + "award-cancelling.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                f"/tenders/{tender_id}/awards/{award_id}?acc_token={tender_token}",
                {"data": {"status": "cancelled"}},
            )

        self.assertEqual(response.status, "200 OK")

        with open(TARGET_DIR + "tender-contract-cancelled.http", "w") as self.app.file_obj:
            response = self.app.get(f"/tenders/{tender_id}/contracts/{contract_id}")
        self.assertEqual(response.status, "200 OK")
        self.assertEqual(response.json["data"]["status"], "cancelled")

        with open(TARGET_DIR + "contract-cancelled.http", "w") as self.app.file_obj:
            response = self.app.get(f"/contracts/{contract_id}")
        self.assertEqual(response.status, "200 OK")
        self.assertEqual(response.json["data"]["status"], "cancelled")

        # Rollback cancelling contract
        tender_document = self.mongodb.tenders.get(tender_id)
        tender_document["awards"][0]["status"] = "active"
        tender_document["contracts"][0]["status"] = "pending"
        self.mongodb.tenders.save(tender_document)

        contract_document = self.mongodb.contracts.get(contract_id)
        contract_document["status"] = "pending"
        # keep sum of items equal to contract.value.amount (VAT not included)
        contract_document["items"][0]["unit"]["value"]["amount"] = 12
        self.mongodb.contracts.save(contract_document)

        # Set contractTemplateName
        contract_document = self.mongodb.contracts.get(contract_id)
        contract_document["contractTemplateName"] = "00000000-0.0002.01"
        self.mongodb.contracts.save(contract_document)

        # Getting contract with contractTemplateName
        with open(TARGET_DIR + "tender-with-contract-template-name.http", "w") as self.app.file_obj:
            response = self.app.get(f"/contracts/{contract_id}")
        self.assertEqual(response.status, "200 OK")
        contract = response.json["data"]
        self.assertEqual(contract["status"], "pending")

        # Activating contract
        with open(TARGET_DIR + "contract-activating-error.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                f"/contracts/{contract_id}?acc_token={tender_token}",
                {"data": {"status": "active"}},
                status=422,
            )

        with open(TARGET_DIR + "contract-owner-add-signer-info.http", "w") as self.app.file_obj:
            response = self.app.put_json(
                f"/contracts/{contract_id}/buyer/signer_info?acc_token={tender_token}", {"data": test_signer_info}
            )
        self.assertEqual(response.status, "200 OK")

        with open(TARGET_DIR + "contract-supplier-add-signer-info.http", "w") as self.app.file_obj:
            response = self.app.put_json(
                f"/contracts/{contract_id}/suppliers/signer_info?acc_token={bid_token}", {"data": test_signer_info}
            )
        self.assertEqual(response.status, "200 OK")

        update_signer_info = deepcopy(test_signer_info)
        update_signer_info["iban"] = "234" * 5
        with open(TARGET_DIR + "update-contract-owner-add-signer-info.http", "w") as self.app.file_obj:
            response = self.app.put_json(
                f"/contracts/{contract_id}/buyer/signer_info?acc_token={tender_token}", {"data": update_signer_info}
            )
        self.assertEqual(response.status, "200 OK")

        with open(TARGET_DIR + "contract-activating-error-fields.http", "w") as self.app.file_obj:
            self.app.patch_json(
                f"/contracts/{contract_id}?acc_token={tender_token}",
                {"data": {"status": "active"}},
                status=422,
            )

        with open(TARGET_DIR + "contract-activate.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                f"/contracts/{contract_id}?acc_token={tender_token}",
                {"data": {"status": "active", "contractNumber": "contract #13111"}},
            )
        self.assertEqual(response.status, "200 OK")
        self.assertEqual(response.json["data"]["status"], "active")

        with open(TARGET_DIR + "tender-complete.http", "w") as self.app.file_obj:
            response = self.app.get(
                f"/tenders/{tender_id}",
            )
        self.assertEqual(response.status, "200 OK")
        self.assertEqual(response.json["data"]["status"], "complete")

        with open(TARGET_DIR + "tender-contract-activated.http", "w") as self.app.file_obj:
            response = self.app.get(
                f"/tenders/{tender_id}/contracts/{contract_id}",
            )
        self.assertEqual(response.status, "200 OK")
        self.assertEqual(response.json["data"]["status"], "active")

        # Modifying contract

        # Submitting contract change add contract change
        with open(TARGET_DIR + "add-contract-change-invalid-rationale-types.http", "w") as self.app.file_obj:
            self.app.post_json(
                f"/contracts/{contract_id}/changes?acc_token={tender_token}",
                {
                    "data": {
                        "rationale": "Опис причини змін контракту",
                        "rationale_en": "Contract change cause",
                        "rationaleTypes": ["taxRate", "priceReduction"],
                    }
                },
                status=422,
            )
        with open(TARGET_DIR + "add-contract-change.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                f"/contracts/{contract_id}/changes?acc_token={tender_token}",
                {
                    "data": {
                        "rationale": "Опис причини змін контракту",
                        "rationale_en": "Contract change cause",
                        "rationaleTypes": ["volumeCuts", "priceReductionWithoutQuantity"],
                    }
                },
            )
            self.assertEqual(response.status, "201 Created")
            self.assertEqual(response.content_type, "application/json")
            change = response.json["data"]

        with open(TARGET_DIR + "view-contract-change.http", "w") as self.app.file_obj:
            response = self.app.get(f"/contracts/{contract_id}/changes/{change['id']}")
            self.assertEqual(response.status, "200 OK")
            self.assertEqual(response.json["data"]["id"], change["id"])

        with open(TARGET_DIR + "patch-contract-change.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                f"/contracts/{contract_id}/changes/{change['id']}?acc_token={tender_token}",
                {"data": {"rationale": "Друга і третя поставка має бути розфасована"}},
            )
            self.assertEqual(response.status, "200 OK")
            self.assertEqual(response.content_type, "application/json")
            change = response.json["data"]

        # add contract change document
        with open(TARGET_DIR + "add-contract-change-document.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                f"/contracts/{contract_id}/documents?acc_token={tender_token}",
                {
                    "data": {
                        "title": "contract_changes.doc",
                        "url": self.generate_docservice_url(),
                        "hash": "md5:" + "0" * 32,
                        "format": "application/msword",
                    }
                },
            )
            self.assertEqual(response.status, "201 Created")
            self.assertEqual(response.content_type, "application/json")
            doc_id = response.json["data"]["id"]

        with open(TARGET_DIR + "set-document-of-change.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                f"/contracts/{contract_id}/documents/{doc_id}?acc_token={tender_token}",
                {
                    "data": {
                        "documentOf": "change",
                        "relatedItem": change["id"],
                    }
                },
            )
            self.assertEqual(response.status, "200 OK")

        # updating contract properties
        with open(TARGET_DIR + "contracts-patch.http", "w") as self.app.file_obj:
            custom_period_start_date = get_now().isoformat()
            custom_period_end_date = calculate_date(get_now(), timedelta(days=30)).isoformat()
            response = self.app.patch_json(
                f"/contracts/{contract_id}?acc_token={tender_token}",
                {
                    "data": {
                        "value": {"amount": 220, "amountNet": 220},
                        "period": {"startDate": custom_period_start_date, "endDate": custom_period_end_date},
                    }
                },
            )
            self.assertEqual(response.status, "200 OK")

        # update item
        contract["items"][0]["quantity"] = 20
        contract["items"][0]["unit"]["value"]["amount"] = 9
        # contract["items"][1] = {}
        with open(TARGET_DIR + "update-contract-item.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                f"/contracts/{contract_id}?acc_token={tender_token}",
                {
                    "data": {"value": {"amount": 280, "amountNet": 280}, "items": contract["items"]},
                },
            )
            self.assertEqual(response.status, "200 OK")
            item2 = response.json["data"]["items"][0]
            self.assertEqual(item2["quantity"], 20)

        items = deepcopy(contract["items"])
        new_item = deepcopy(items[0])
        new_item["classification"] = {
            "id": "22992000-0",
            "scheme": "ДК021",
            "description": "Папір або картон ручного виготовлення",
        }
        new_item["description"] = "Картон ручного виготовлення"
        new_item.pop("id", None)
        with open(TARGET_DIR + "add-item-invalid-classification.http", "w") as self.app.file_obj:
            self.app.patch_json(
                f"/contracts/{contract_id}?acc_token={tender_token}",
                {
                    "data": {"items": [items[0], items[1], new_item]},
                },
                status=403,
            )

        new_item["classification"] = items[0]["classification"]
        new_item["unit"]["value"]["amount"] = 4.5
        new_item["quantity"] = 20
        with open(TARGET_DIR + "add-item-invalid-price.http", "w") as self.app.file_obj:
            self.app.patch_json(
                f"/contracts/{contract_id}?acc_token={tender_token}",
                {
                    "data": {"items": [items[0], items[1], new_item]},
                },
                status=422,
            )

        items[0]["quantity"] = 10
        with open(TARGET_DIR + "add-contract-item.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                f"/contracts/{contract_id}?acc_token={tender_token}",
                {
                    "data": {"items": [items[0], items[1], new_item]},
                },
            )
            self.assertEqual(response.status, "200 OK")

        # apply contract change
        with open(TARGET_DIR + "apply-contract-change.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                f"/contracts/{contract_id}/changes/{change['id']}?acc_token={tender_token}",
                {"data": {"status": "active", "dateSigned": get_now().isoformat()}},
            )
            self.assertEqual(response.status, "200 OK")
            self.assertEqual(response.content_type, "application/json")

        with open(TARGET_DIR + "view-all-contract-changes.http", "w") as self.app.file_obj:
            response = self.app.get("/contracts/{}/changes".format(contract_id))
            self.assertEqual(response.status, "200 OK")
            self.assertEqual(len(response.json["data"]), 1)

        with open(TARGET_DIR + "view-contract.http", "w") as self.app.file_obj:
            response = self.app.get(f"/contracts/{contract_id}")
            self.assertEqual(response.status, "200 OK")
            self.assertIn("changes", response.json["data"])

        # Uploading documentation
        with open(TARGET_DIR + "upload-contract-document.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                f"/contracts/{contract_id}/documents?acc_token={tender_token}",
                {
                    "data": {
                        "title": "contract.doc",
                        "url": self.generate_docservice_url(),
                        "hash": "md5:" + "0" * 32,
                        "format": "application/pdf",
                    }
                },
            )

        with open(TARGET_DIR + "contract-documents.http", "w") as self.app.file_obj:
            response = self.app.get(f"/contracts/{contract_id}/documents?acc_token={tender_token}")

        with open(TARGET_DIR + "upload-contract-document-2.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                f"/contracts/{contract_id}/documents?acc_token={tender_token}",
                {
                    "data": {
                        "title": "contract_additional_docs.doc",
                        "url": self.generate_docservice_url(),
                        "hash": "md5:" + "0" * 32,
                        "format": "application/pdf",
                    }
                },
            )

        doc_id = response.json["data"]["id"]

        with open(TARGET_DIR + "upload-contract-document-3.http", "w") as self.app.file_obj:
            response = self.app.put_json(
                f"/contracts/{contract_id}/documents/{doc_id}?acc_token={tender_token}",
                {
                    "data": {
                        "title": "contract_additional_docs.doc",
                        "url": self.generate_docservice_url(),
                        "hash": "md5:" + "0" * 32,
                        "format": "application/pdf",
                    }
                },
            )

        with open(TARGET_DIR + "get-contract-document-3.http", "w") as self.app.file_obj:
            response = self.app.get(f"/contracts/{contract_id}/documents/{doc_id}?acc_token={tender_token}")

        # Finalize contract
        with open(TARGET_DIR + "contract-termination.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                f"/contracts/{contract_id}?acc_token={tender_token}",
                {
                    "data": {
                        "status": "terminated",
                        "amountPaid": {"amount": 240, "amountNet": 200, "valueAddedTaxIncluded": True},
                    }
                },
            )
            self.assertEqual(response.status, "200 OK")


class MultiContractsTenderResourceTest(BaseBelowWebTest, MockWebTestMixin):
    AppClass = DumpsWebTestApp

    relative_to = os.path.dirname(__file__)
    initial_data = test_tender_data_multi_buyers
    docservice_url = DOCS_URL

    def setUp(self):
        self.setUpMock()
        super().setUp()

    def tearDown(self):
        super().tearDown()
        self.tearDownMock()

    def test_docs(self):
        self.app.authorization = ("Basic", ("broker", ""))

        tender_data = deepcopy(test_tender_below_multi_buyers_data)
        tender_data["buyers"][0]["id"] = "1" * 32
        tender_data["buyers"][1]["id"] = "2" * 32
        tender_data["items"][0]["relatedBuyer"] = "1" * 32
        tender_data["items"][1]["relatedBuyer"] = "2" * 32
        tender_data["items"][2]["relatedBuyer"] = "2" * 32

        for item in tender_data["items"]:
            item["deliveryDate"] = {
                "startDate": calculate_date(get_now(), timedelta(days=2)).isoformat(),
                "endDate": calculate_date(get_now(), timedelta(days=5)).isoformat(),
            }

        tender_data.update(
            {
                "enquiryPeriod": {"endDate": calculate_date(get_now(), timedelta(days=7)).isoformat()},
                "tenderPeriod": {"endDate": calculate_date(get_now(), timedelta(days=14)).isoformat()},
            }
        )

        with open(TARGET_DIR + "create-multiple-buyers-tender.http", "w") as self.app.file_obj:
            response = self.app.post_json("/tenders", {"data": tender_data, "config": self.initial_config})
            self.assertEqual(response.status, "201 Created")
        self.tender_id = self.tender_id = response.json["data"]["id"]
        self.owner_token = self.tender_token = response.json["access"]["token"]

        self.process_tender_to_qualification()

        # get awards
        self.app.authorization = ("Basic", ("broker", ""))
        response = self.app.get(f"/tenders/{self.tender_id}/awards?acc_token={self.owner_token}")

        # get pending award
        award_id = [i["id"] for i in response.json["data"] if i["status"] == "pending"][0]

        # set award as active
        self.add_sign_doc(self.tender_id, self.owner_token, docs_url=f"/awards/{award_id}/documents")
        with open(TARGET_DIR + "set-active-award.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                f"/tenders/{self.tender_id}/awards/{award_id}?acc_token={self.owner_token}",
                {"data": {"status": "active", "qualified": True}},
            )
            self.assertEqual(response.status, "200 OK")

        self.process_tender_to_awarded()

        # get contracts
        with open(TARGET_DIR + "get-multi-contracts.http", "w") as self.app.file_obj:
            response = self.app.get("/contracts")
            self.assertEqual(response.status, "200 OK")
        contracts = response.json["data"]

        response = self.app.get(f"/contracts/{contracts[0]['id']}?acc_token={self.owner_token}")
        contract_1 = response.json["data"]
        response = self.app.get(f"/contracts/{contracts[1]['id']}?acc_token={self.owner_token}")
        contract_2 = response.json["data"]

        self.app.authorization = ("Basic", ("broker", ""))
        new_value = {"amount": 100, "amountNet": 100}
        new_items = deepcopy(contract_1["items"])
        set_items_unit(new_items, new_value)

        with open(TARGET_DIR + "patch-1st-contract-value.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                f"/contracts/{contracts[0]['id']}?acc_token={self.owner_token}",
                {"data": {"value": new_value, "items": new_items}},
            )
            self.assertEqual(response.status, "200 OK")

        new_value = {"amount": 200, "amountNet": 200}
        new_items = deepcopy(contract_2["items"])
        set_items_unit(new_items, new_value)
        with open(TARGET_DIR + "patch-2nd-contract-value.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                f"/contracts/{contracts[1]['id']}?acc_token={self.owner_token}",
                {"data": {"value": new_value, "items": new_items}},
            )
            self.assertEqual(response.status, "200 OK")

        response = self.app.put_json(
            f"/contracts/{contracts[0]['id']}/buyer/signer_info?acc_token={self.owner_token}",
            {"data": test_signer_info},
        )
        self.assertEqual(response.status, "200 OK")

        response = self.app.put_json(
            f"/contracts/{contracts[0]['id']}/suppliers/signer_info?acc_token={self.bid_token}",
            {"data": test_signer_info},
        )

        response = self.app.put_json(
            f"/contracts/{contracts[1]['id']}/buyer/signer_info?acc_token={self.owner_token}",
            {"data": test_signer_info},
        )
        self.assertEqual(response.status, "200 OK")

        response = self.app.put_json(
            f"/contracts/{contracts[1]['id']}/suppliers/signer_info?acc_token={self.bid_token}",
            {"data": test_signer_info},
        )

        response = self.app.patch_json(
            f"/contracts/{contracts[0]['id']}?acc_token={self.owner_token}",
            {
                "data": {
                    "status": "active",
                    "contractNumber": "contract #13111",
                    "period": {
                        "startDate": datetime(year=parse(MOCK_DATETIME).year, month=11, day=1).isoformat(),
                        "endDate": datetime(year=parse(MOCK_DATETIME).year, month=12, day=31).isoformat(),
                    },
                }
            },
        )
        self.assertEqual(response.status, "200 OK")

        response = self.app.patch_json(
            f"/contracts/{contracts[1]['id']}?acc_token={self.owner_token}",
            {
                "data": {
                    "status": "active",
                    "contractNumber": "contract #13111",
                    "period": {
                        "startDate": datetime(year=parse(MOCK_DATETIME).year, month=11, day=1).isoformat(),
                        "endDate": datetime(year=parse(MOCK_DATETIME).year, month=12, day=31).isoformat(),
                    },
                }
            },
        )
        self.assertEqual(response.status, "200 OK")

        response = self.app.get(f"/tenders/{self.tender_id}")
        self.assertEqual(response.json["data"]["status"], "complete")

    def test_docs_contracts_cancelled(self):
        self.app.authorization = ("Basic", ("broker", ""))

        tender_data = deepcopy(test_tender_below_multi_buyers_data)
        tender_data["buyers"][0]["id"] = "1" * 32
        tender_data["buyers"][1]["id"] = "2" * 32
        tender_data["items"][0]["relatedBuyer"] = "1" * 32
        tender_data["items"][1]["relatedBuyer"] = "2" * 32
        tender_data["items"][2]["relatedBuyer"] = "2" * 32

        for item in tender_data["items"]:
            item["deliveryDate"] = {
                "startDate": calculate_date(get_now(), timedelta(days=2)).isoformat(),
                "endDate": calculate_date(get_now(), timedelta(days=5)).isoformat(),
            }

        tender_data.update(
            {
                "enquiryPeriod": {"endDate": calculate_date(get_now(), timedelta(days=7)).isoformat()},
                "tenderPeriod": {"endDate": calculate_date(get_now(), timedelta(days=14)).isoformat()},
            }
        )

        response = self.app.post_json("/tenders", {"data": tender_data, "config": self.initial_config})

        self.assertEqual(response.status, "201 Created")
        self.tender_id = response.json["data"]["id"]
        self.owner_token = self.tender_token = response.json["access"]["token"]

        self.process_tender_to_qualification()

        # get awards
        self.app.authorization = ("Basic", ("broker", ""))
        response = self.app.get(f"/tenders/{self.tender_id}/awards?acc_token={self.owner_token}")

        # get pending award
        award_id = [i["id"] for i in response.json["data"] if i["status"] == "pending"][0]

        # set award as active
        self.add_sign_doc(self.tender_id, self.owner_token, docs_url=f"/awards/{award_id}/documents")
        response = self.app.patch_json(
            f"/tenders/{self.tender_id}/awards/{award_id}?acc_token={self.owner_token}",
            {"data": {"status": "active", "qualified": True}},
        )
        self.assertEqual(response.status, "200 OK")

        self.process_tender_to_awarded()

        # get contracts
        response = self.app.get(f"/tenders/{self.tender_id}/contracts")
        self.assertEqual(response.status, "200 OK")
        contracts = response.json["data"]

        self.app.authorization = ("Basic", ("broker", ""))

        with open(TARGET_DIR + "patch-to-cancelled-1st-contract.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                f"/contracts/{contracts[0]['id']}?acc_token={self.owner_token}", {"data": {"status": "cancelled"}}
            )
            self.assertEqual(response.status, "200 OK")

        with open(TARGET_DIR + "patch-to-cancelled-2nd-contract-error.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                f"/contracts/{contracts[1]['id']}?acc_token={self.owner_token}",
                {"data": {"status": "cancelled"}},
                status=403,
            )
            self.assertEqual(response.status, "403 Forbidden")

        # set award cancelled
        with open(TARGET_DIR + "set-cancelled-award.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                f"/tenders/{self.tender_id}/awards/{award_id}?acc_token={self.owner_token}",
                {"data": {"status": "cancelled"}},
            )
            self.assertEqual(response.status, "200 OK")

        # get contracts cancelled
        with open(TARGET_DIR + "get-multi-contracts-cancelled.http", "w") as self.app.file_obj:
            response = self.app.get("/contracts?opt_fields=status")
            self.assertEqual(response.status, "200 OK")

    def test_docs_contract_guarantee(self):
        """a standalone tender/contract, kept separate so the other contract examples above are unaffected"""
        self.app.authorization = ("Basic", ("broker", ""))

        tender_data = deepcopy(test_tender_below_data)
        for item in tender_data["items"]:
            item["deliveryDate"] = {
                "startDate": calculate_date(get_now(), timedelta(days=2)).isoformat(),
                "endDate": calculate_date(get_now(), timedelta(days=5)).isoformat(),
            }
        tender_data.update(
            {
                "enquiryPeriod": {"endDate": calculate_date(get_now(), timedelta(days=7)).isoformat()},
                "tenderPeriod": {"endDate": calculate_date(get_now(), timedelta(days=14)).isoformat()},
            }
        )
        response = self.app.post_json("/tenders", {"data": tender_data, "config": self.initial_config})
        self.assertEqual(response.status, "201 Created")
        self.tender_id = response.json["data"]["id"]
        self.owner_token = self.tender_token = response.json["access"]["token"]

        # the owner adds the contract guarantee criterion (source winner) to the draft tender
        guarantee_criteria = deepcopy(test_contract_guarantee_criteria)
        set_tender_criteria(guarantee_criteria, [], tender_data["items"])
        response = self.app.post_json(
            f"/tenders/{self.tender_id}/criteria?acc_token={self.tender_token}", {"data": guarantee_criteria}
        )
        self.assertEqual(response.status, "201 Created")

        # the bidder answers the requirements of the contract guarantee criterion in the bid
        self.process_tender_to_qualification(
            responses={
                GUARANTEE_FORM_REQUIREMENT_TITLE: {"values": ["Банківська гарантія"]},
                GUARANTEE_SIZE_REQUIREMENT_TITLE: {"value": 5},
                GUARANTEE_DURATION_REQUIREMENT_TITLE: {"value": 30},
            }
        )

        # get awards
        response = self.app.get(f"/tenders/{self.tender_id}/awards?acc_token={self.owner_token}")
        award_id = [i["id"] for i in response.json["data"] if i["status"] == "pending"][0]

        # set award as active
        self.add_sign_doc(self.tender_id, self.owner_token, docs_url=f"/awards/{award_id}/documents")
        response = self.app.patch_json(
            f"/tenders/{self.tender_id}/awards/{award_id}?acc_token={self.owner_token}",
            {"data": {"status": "active", "qualified": True}},
        )
        self.assertEqual(response.status, "200 OK")

        self.process_tender_to_awarded()

        # get contract id
        response = self.app.get(f"/tenders/{self.tender_id}/contracts")
        contract_id = response.json["data"][0]["id"]

        self.app.authorization = None
        with open(TARGET_DIR + "contract-guarantee.http", "w") as self.app.file_obj:
            response = self.app.get(f"/contracts/{contract_id}")
        self.assertEqual(response.status, "200 OK")
        self.assertEqual(response.json["data"]["guarantee"]["type"]["code"], "guarantor")

    def process_tender_to_qualification(self, responses=None):
        """`responses`: the responses of the bidder to the requirements (by the titles)"""
        # the owner adds the lot of the tender (the activation relates the items to it)
        response = self.app.post_json(
            f"/tenders/{self.tender_id}/lots?acc_token={self.tender_token}", {"data": test_tender_below_lots[0]}
        )
        self.assertEqual(response.status, "201 Created")
        lot_id = response.json["data"]["id"]

        # switch to active.tendering
        response = self.set_status("active.tendering")
        self.assertIn("auctionPeriod", response.json["data"]["lots"][0])
        tender = response.json["data"]

        # create bid
        self.app.authorization = ("Basic", ("broker", ""))
        bid_data = {
            "tenderers": [test_tender_below_supplier],
            "lotValues": [{"value": {"amount": 500}, "relatedLot": lot_id}],
            "status": "draft",
        }
        set_bid_items(self, bid_data, tender["items"])
        bid, self.bid_token = self.create_bid(self.tender_id, bid_data)
        self.bid_id = bid["id"]
        if responses:
            response = self.app.get(f"/tenders/{self.tender_id}")
            criteria = response.json["data"]["criteria"]
            requirement_ids = {
                requirement["title"]: requirement["id"]
                for criterion in criteria
                for group in criterion["requirementGroups"][:1]
                for requirement in group["requirements"]
            }
            response = self.app.post_json(
                f"/tenders/{self.tender_id}/bids/{self.bid_id}/requirement_responses?acc_token={self.bid_token}",
                {
                    "data": [
                        {"requirement": {"id": requirement_ids[title]}, **response}
                        for title, response in responses.items()
                    ]
                },
            )
            self.assertEqual(response.status, "201 Created")
        # the bidder responds to the criteria of the tender, signs the proposal and submits the bid
        self.submit_bid(self.tender_id, self.bid_id, self.bid_token)

        # switch to active.qualification
        self.set_status("active.tendering", startend="end")
        response = self.check_chronograph()
        self.assertNotIn("auctionPeriod", response.json["data"]["lots"][0])

    def process_tender_to_awarded(self):
        # after stand still period
        # self.app.authorization = ('Basic', ('chronograph', ''))
        self.set_status("active.awarded", startend="end")
        self.tick()

        # the complaint periods of the awards end
        self.end_awards_complaint_periods()
