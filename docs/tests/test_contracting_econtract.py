import os
from copy import deepcopy
from datetime import timedelta
from unittest.mock import Mock, patch
from uuid import uuid4

from openprocurement.api.tests.base import test_signer_info
from openprocurement.api.utils import calculate_date, get_now
from openprocurement.contracting.core.procedure.models.guarantee import (
    GUARANTEE_CRITERION_CLASSIFICATION_ID,
    GUARANTEE_IBAN_REQUIREMENT_TITLE,
    GUARANTEE_SIZE_REQUIREMENT_TITLE,
)
from openprocurement.contracting.core.tests.data import test_contract_data
from openprocurement.tender.core.tests.base import test_contract_guarantee_criteria
from openprocurement.tender.core.tests.mock import patch_market
from openprocurement.tender.core.tests.utils import change_auth, set_items_unit, set_tender_criteria
from openprocurement.tender.open.tests.below_threshold.base import (
    test_tender_below_multi_buyers_data,
)
from openprocurement.tender.pricequotation.tests.base import (
    BaseTenderWebTest as BasePQWebTest,
)
from openprocurement.tender.pricequotation.tests.data import (
    test_tender_pq_category,
    test_tender_pq_criteria_1,
    test_tender_pq_data,
    test_tender_pq_supplier,
)
from openprocurement.tender.pricequotation.tests.utils import (
    criteria_drop_uuids,
)
from tests.base.constants import DOCS_URL
from tests.base.test import DumpsWebTestApp, MockWebTestMixin

test_contract_data = deepcopy(test_contract_data)
test_tender_data = deepcopy(test_tender_pq_data)
test_tender_data["procuringEntity"]["identifier"]["id"] = "00037257"
test_tender_data_multi_buyers = deepcopy(test_tender_below_multi_buyers_data)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TARGET_DIR = os.path.join(BASE_DIR, "source/contracting/econtract/http/")


class TenderPQResourceTest(BasePQWebTest, MockWebTestMixin):
    AppClass = DumpsWebTestApp
    # the profile of the tender items in the market (the activation checks the tender criteria against it)
    initial_profile = {
        "id": "1" * 32,
        "relatedCategory": "655360-30230000-889652",
        "criteria": deepcopy(test_tender_pq_criteria_1),
        "agreementID": BasePQWebTest.agreement_id,
    }

    relative_to = os.path.dirname(__file__)
    docservice_url = DOCS_URL

    def setUp(self):
        self.setUpMock()
        super().setUp()
        contract_owner_required_from_patcher = patch(
            "openprocurement.tender.core.procedure.validation.CONTRACT_OWNER_REQUIRED_FROM",
            get_now() - timedelta(days=1),
        )
        contract_owner_required_from_patcher.start()
        self.addCleanup(contract_owner_required_from_patcher.stop)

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
        tender_data = deepcopy(test_tender_pq_data)
        tender_data["procuringEntity"]["identifier"]["id"] = "00037257"
        self.app.authorization = ("Basic", ("broker", ""))
        # empty tenders listing
        response = self.app.get("/tenders")
        self.assertEqual(response.json["data"], [])

        # create tender
        tender_data["items"].append(deepcopy(tender_data["items"][0]))
        tender_data["items"][0]["quantity"] = 10
        for item in tender_data["items"]:
            item["id"] = uuid4().hex
            item["deliveryDate"] = {
                "startDate": calculate_date(get_now(), timedelta(days=2)).isoformat(),
                "endDate": calculate_date(get_now(), timedelta(days=5)).isoformat(),
            }
        tender_criteria = []
        for item in tender_data["items"]:
            item_criteria = criteria_drop_uuids(deepcopy(test_tender_pq_criteria_1))
            set_tender_criteria(item_criteria, tender_data.get("lots", []), [item])
            tender_criteria.extend(item_criteria)
        tender_data.update(
            {
                "tenderPeriod": {"endDate": calculate_date(get_now(), timedelta(days=14)).isoformat()},
                "criteria": tender_criteria,
            }
        )

        agreement = {"id": self.agreement_id}
        tender_data["agreement"] = agreement

        # get all brokers
        with open(TARGET_DIR + "get-brokers-all.http", "w") as self.app.file_obj:
            self.app.get("/brokers")

        # try to create tender with broker1
        tender_data["contractTemplateName"] = "GENERAL.0001.01"
        tender_data["procuringEntity"]["signerInfo"] = test_signer_info
        tender_data["procuringEntity"]["contract_owner"] = "broker1"
        with open(TARGET_DIR + "create-tender-broker-1-fail.http", "w") as self.app.file_obj:
            response = self.app.post_json("/tenders", {"data": tender_data, "config": self.initial_config}, status=422)
        self.assertEqual(response.status, "422 Unprocessable Entity")
        self.assertEqual(
            response.json["errors"][0]["description"],
            {"contract_owner": "should be one of brokers with level 6"},
        )

        # get brokers with level 6
        with open(TARGET_DIR + "get-brokers-level-6.http", "w") as self.app.file_obj:
            self.app.get("/brokers?levels=6")

        # create tender with broker6
        tender_data["procuringEntity"]["contract_owner"] = "broker6"
        with open(TARGET_DIR + "create-tender-broker-6.http", "w") as self.app.file_obj:
            response = self.app.post_json("/tenders", {"data": tender_data, "config": self.initial_config})
        self.assertEqual(response.status, "201 Created")
        tender_id = self.tender_id = response.json["data"]["id"]
        tender_token = self.tender_token = response.json["access"]["token"]

        tender_items = response.json["data"]["items"]

        # switch to active.tendering
        self.set_status("active.tendering")

        # create bid
        self.app.authorization = ("Basic", ("broker", ""))
        supplier = deepcopy(test_tender_pq_supplier)
        supplier["contract_owner"] = "broker6"
        supplier["signerInfo"] = test_signer_info
        product = {"id": "1" * 32, "status": "active"}
        with patch(
            "openprocurement.api.utils.requests.get",
            Mock(return_value=Mock(status_code=200, json=Mock(return_value={"data": product}))),
        ):
            bid, bid_token = self.create_bid(
                self.tender_id,
                {
                    "tenderers": [supplier],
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
                            "product": product["id"],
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
                            "product": product["id"],
                        },
                    ],
                },
            )

        # get bid
        bid_id = bid["id"]
        with open(TARGET_DIR + "get-bid.http", "w") as self.app.file_obj:
            self.app.get(f"/tenders/{tender_id}/bids/{bid_id}?acc_token={bid_token}")

        # switch to active.qualification
        self.set_status("active.qualification")
        # get awards
        self.app.authorization = ("Basic", ("broker", ""))
        response = self.app.get(f"/tenders/{tender_id}/awards?acc_token={tender_token}")
        # get pending award
        award_id = [i["id"] for i in response.json["data"] if i["status"] == "pending"][0]
        # set award as active
        self.add_sign_doc(tender_id, tender_token, docs_url=f"/awards/{award_id}/documents")
        pdf_data = {
            "url": self.generate_docservice_url(),
            "format": "application/pdf",
            "hash": "md5:" + "0" * 32,
            "title": "contract.pdf",
        }
        upload_mock_path = "openprocurement.tender.core.procedure.contracting.upload_contract_pdf"
        with patch(upload_mock_path) as mock_upload_contract_pdf:
            mock_upload_contract_pdf.return_value = {"data": pdf_data}
            self.app.patch_json(
                f"/tenders/{tender_id}/awards/{award_id}?acc_token={tender_token}",
                {"data": {"status": "active", "qualified": True}},
            )
            mock_upload_contract_pdf.assert_called_once()
        # get contract id
        response = self.app.get(f"/tenders/{tender_id}")
        contract = response.json["data"]["contracts"][-1]
        self.contract_id = contract["id"]

        with open(TARGET_DIR + "example-contract.http", "w") as self.app.file_obj:
            self.app.get(f"/tenders/{tender_id}/contracts/{self.contract_id}")

        with open(TARGET_DIR + "contract-list.http", "w") as self.app.file_obj:
            self.app.get("/contracts?opt_fields=status")

        with open(TARGET_DIR + "contract-view.http", "w") as self.app.file_obj:
            response = self.app.get(f"/contracts/{self.contract_id}")
            self.contract = response.json["data"]
            self.assertEqual(self.contract["buyer"]["contract_owner"], "broker6")
            self.assertEqual(self.contract["suppliers"][0]["contract_owner"], "broker6")

        # Getting access for contract
        self.app.authorization = ("Basic", ("broker6", ""))

        with open(TARGET_DIR + "contract-access-invalid.http", "w") as self.app.file_obj:
            self.app.post_json(
                f"/contracts/{self.contract_id}/access",
                {
                    "data": {
                        "identifier": {"scheme": "UA-EDR", "id": "123456780"},
                    }
                },
                status=403,
            )

        with (
            open(TARGET_DIR + "contract-access-owner-invalid.http", "w") as self.app.file_obj,
            change_auth(self.app, ("Basic", ("token", ""))),
        ):
            self.app.post_json(
                f"/contracts/{self.contract_id}/access",
                {
                    "data": {
                        "identifier": self.contract["buyer"]["identifier"],
                    }
                },
                status=403,
            )

        with open(TARGET_DIR + "contract-access-by-buyer.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                f"/contracts/{self.contract_id}/access",
                {
                    "data": {
                        "identifier": self.contract["buyer"]["identifier"],
                    }
                },
            )
            buyer_token_1 = response.json["access"]["token"]
        with open(TARGET_DIR + "contract-access-by-buyer-2.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                f"/contracts/{self.contract_id}/access",
                {
                    "data": {
                        "identifier": self.contract["buyer"]["identifier"],
                    }
                },
            )
            buyer_token_2 = response.json["access"]["token"]

        # try to sign contract using previous token
        contract_sign_data = {
            "documentType": "contractSignature",
            "title": "sign.p7s",
            "url": self.generate_docservice_url(),
            "hash": "md5:" + "0" * 32,
            "format": "application/pkcs7-signature",
        }
        with open(TARGET_DIR + "contract-patch-by-buyer-1-forbidden.http", "w") as self.app.file_obj:
            self.app.post_json(
                f"/contracts/{self.contract_id}/documents?acc_token={buyer_token_1}",
                {"data": contract_sign_data},
                status=403,
            )

        with (
            change_auth(self.app, ("Basic", ("broker6", ""))),
            open(TARGET_DIR + "contract-access-by-supplier.http", "w") as self.app.file_obj,
        ):
            response = self.app.post_json(
                f"/contracts/{self.contract_id}/access",
                {
                    "data": {
                        "identifier": self.contract["suppliers"][0]["identifier"],
                    }
                },
            )
            supplier_token = response.json["access"]["token"]

        # buyer signs the current version of contract
        response = self.app.post_json(
            f"/contracts/{self.contract_id}/documents?acc_token={buyer_token_2}", {"data": contract_sign_data}
        )
        self.assertEqual(response.status, "201 Created")

        # buyer provides signatory confirmation
        self.app.post_json(
            f"/contracts/{self.contract_id}/signatories?acc_token={buyer_token_2}",
            {"data": {}},
        )

        self.app.authorization = ("Basic", ("broker6", ""))
        with open(TARGET_DIR + "contract-supplier-cancels-contract.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                f"/contracts/{self.contract_id}/cancellations?acc_token={supplier_token}",
                {"data": {"reasonType": "requiresChanges", "reason": "want to change signerInfo"}},
            )
        self.assertEqual(response.status, "201 Created")

        with open(TARGET_DIR + "cancellation-of-contract.http", "w") as self.app.file_obj:
            self.app.get(
                f"/contracts/{self.contract_id}",
            )

        with open(TARGET_DIR + "cancellation-of-contract-duplicated.http", "w") as self.app.file_obj:
            self.app.post_json(
                f"/contracts/{self.contract_id}/cancellations?acc_token={supplier_token}",
                {"data": {"reasonType": "requiresChanges", "reason": "want to change signerInfo"}},
                status=403,
            )

        with open(TARGET_DIR + "contract-supplier-add-signature-forbidden.http", "w") as self.app.file_obj:
            self.app.post_json(
                f"/contracts/{self.contract_id}/documents?acc_token={supplier_token}",
                {"data": contract_sign_data},
                status=403,
            )

        # POST new version of contract
        contract_data = deepcopy(self.contract)
        contract_data.pop("dateModified")
        contract_data.pop("dateCreated")
        contract_data.pop("id")
        contract_data.pop("documents")

        prev_buyer_name = self.contract["buyer"]["signerInfo"]["name"]
        contract_data["buyer"]["signerInfo"]["name"] = "Another buyer"

        with open(TARGET_DIR + "contract-supplier-post-contract-invalid.http", "w") as self.app.file_obj:
            self.app.post_json(
                f"/contracts?acc_token={supplier_token}",
                {"data": contract_data},
                status=422,
            )

        contract_data["buyer"]["signerInfo"]["name"] = prev_buyer_name
        contract_data["suppliers"][0]["signerInfo"]["name"] = "Another supplier"
        contract_data.update(
            {
                "period": {
                    "startDate": "2022-01-01",
                    "endDate": "2026-01-01",
                },
            }
        )

        with open(TARGET_DIR + "contract-supplier-post-contract-version.http", "w") as self.app.file_obj:
            with patch(upload_mock_path) as mock_upload_contract_pdf:
                mock_upload_contract_pdf.return_value = {"data": pdf_data}
                response = self.app.post_json(
                    f"/contracts?acc_token={supplier_token}",
                    {"data": contract_data},
                )
                mock_upload_contract_pdf.assert_called_once()
        new_contract = response.json["data"]

        with open(TARGET_DIR + "get-previous-contract-version.http", "w") as self.app.file_obj:
            self.app.get(
                f"/contracts/{self.contract_id}",
            )

        with open(TARGET_DIR + "get-tender-contracts.http", "w") as self.app.file_obj:
            self.app.get(
                f"/tenders/{self.tender_id}/contracts",
            )

        with open(TARGET_DIR + "contract-supplier-cancels-contract-2.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                f"/contracts/{new_contract['id']}/cancellations?acc_token={supplier_token}",
                {"data": {"reasonType": "signingRefusal", "reason": "want to quid"}},
            )
        self.assertEqual(response.status, "201 Created")

        with open(TARGET_DIR + "winner-cancellation-of-contract.http", "w") as self.app.file_obj:
            self.app.get(
                f"/contracts/{new_contract['id']}",
            )

        with (
            open(TARGET_DIR + "winner-award-cancellation.http", "w") as self.app.file_obj,
            change_auth(self.app, ("Basic", ("broker", ""))),
        ):
            self.app.patch_json(
                f"/tenders/{tender_id}/awards/{award_id}?acc_token={tender_token}",
                {"data": {"status": "cancelled"}},
            )

        with open(TARGET_DIR + "contract-with-winner-cancellation.http", "w") as self.app.file_obj:
            self.app.get(
                f"/contracts/{new_contract['id']}",
            )

        with open(TARGET_DIR + "tender-with-winner-cancellation-of-contract.http", "w") as self.app.file_obj:
            response = self.app.get(
                f"/tenders/{tender_id}?acc_token={tender_token}",
            )

        new_award_id = response.json["data"]["awards"][-1]["id"]
        with patch(upload_mock_path) as mock_upload_contract_pdf, change_auth(self.app, ("Basic", ("broker", ""))):
            mock_upload_contract_pdf.return_value = {"data": pdf_data}
            self.add_sign_doc(tender_id, tender_token, docs_url=f"/awards/{new_award_id}/documents")
            self.app.patch_json(
                f"/tenders/{tender_id}/awards/{new_award_id}?acc_token={tender_token}",
                {"data": {"status": "active", "qualified": True}},
            )
            mock_upload_contract_pdf.assert_called_once()
        # get contract id
        response = self.app.get(f"/tenders/{tender_id}")
        contract = response.json["data"]["contracts"][-1]
        self.contract_id = contract["id"]

        # Getting access for contract
        response = self.app.post_json(
            f"/contracts/{self.contract_id}/access",
            {
                "data": {
                    "identifier": self.contract["buyer"]["identifier"],
                }
            },
        )
        buyer_token_2 = response.json["access"]["token"]

        response = self.app.post_json(
            f"/contracts/{self.contract_id}/access",
            {
                "data": {
                    "identifier": self.contract["suppliers"][0]["identifier"],
                }
            },
        )
        supplier_token = response.json["access"]["token"]

        with open(TARGET_DIR + "changes-for-pending-contract.http", "w") as self.app.file_obj:
            self.app.post_json(
                f"/contracts/{self.contract_id}/changes?acc_token={supplier_token}",
                {
                    "data": {
                        "rationale": "причина зміни укр",
                        "rationale_en": "change cause en",
                        "rationaleTypes": ["priceReductionWithoutQuantity"],
                        "modifications": {"value": {"amount": 235, "amountNet": 235}},
                    }
                },
                status=403,
            )

        with open(TARGET_DIR + "contract-supplier-add-signature-doc.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                f"/contracts/{self.contract_id}/documents?acc_token={supplier_token}", {"data": contract_sign_data}
            )
            self.assertEqual(response.status, "201 Created")

        with open(TARGET_DIR + "contract-supplier-add-signature-second-doc.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                f"/contracts/{self.contract_id}/documents?acc_token={supplier_token}", {"data": contract_sign_data}
            )
            self.assertEqual(response.status, "201 Created")

        with open(TARGET_DIR + "contract-supplier-add-signatory.http", "w") as self.app.file_obj:
            # supplier provides signatory confirmation
            self.app.post_json(
                f"/contracts/{self.contract_id}/signatories?acc_token={supplier_token}",
                {"data": {}},
            )
            self.assertEqual(response.status, "201 Created")

        with (
            change_auth(self.app, ("Basic", ("broker6", ""))),
            open(TARGET_DIR + "contract-buyer-add-signature-doc.http", "w") as self.app.file_obj,
        ):
            response = self.app.post_json(
                f"/contracts/{self.contract_id}/documents?acc_token={buyer_token_2}", {"data": contract_sign_data}
            )
            self.assertEqual(response.status, "201 Created")

        with open(TARGET_DIR + "contract-buyer-add-signatory.http", "w") as self.app.file_obj:
            # buyer provides signatory confirmation
            self.app.post_json(
                f"/contracts/{self.contract_id}/signatories?acc_token={buyer_token_2}",
                {"data": {}},
            )
            self.assertEqual(response.status, "201 Created")

        with open(TARGET_DIR + "get-active-contract.http", "w") as self.app.file_obj:
            self.app.get(f"/contracts/{self.contract_id}?acc_token={buyer_token_2}")

        with (
            change_auth(self.app, ("Basic", ("broker6", ""))),
            open(TARGET_DIR + "change-modifications-invalid-currency.http", "w") as self.app.file_obj,
        ):
            self.app.post_json(
                f"/contracts/{self.contract_id}/changes?acc_token={buyer_token_2}",
                {
                    "data": {
                        "rationale": "причина зміни укр",
                        "rationaleTypes": ["volumeCuts"],
                        "modifications": {"value": {"currency": "USD", "amount": 500}},
                    }
                },
                status=403,
            )

        with open(TARGET_DIR + "change-modifications-invalid-period.http", "w") as self.app.file_obj:
            self.app.post_json(
                f"/contracts/{self.contract_id}/changes?acc_token={supplier_token}",
                {
                    "data": {
                        "rationale": "причина зміни укр",
                        "rationale_en": "change cause en",
                        "rationaleTypes": ["durationExtension"],
                        "modifications": {
                            "period": {
                                "endDate": "2021-01-01T00:00:00+02:00",
                            },
                        },
                    }
                },
                status=422,
            )

        pdf_data = {
            "url": self.generate_docservice_url(),
            "format": "application/pdf",
            "hash": "md5:" + "0" * 32,
            "title": "contract_change.pdf",
        }
        upload_change_mock_path = "openprocurement.tender.core.procedure.contracting.upload_contract_change_pdf"
        with patch(upload_change_mock_path) as mock_upload_contract_change_pdf:
            mock_upload_contract_change_pdf.return_value = {"data": pdf_data}
            with open(TARGET_DIR + "create-change-invalid-rationale-types.http", "w") as self.app.file_obj:
                self.app.post_json(
                    f"/contracts/{self.contract_id}/changes?acc_token={supplier_token}",
                    {
                        "data": {
                            "rationale": "причина зміни укр",
                            "rationale_en": "change cause en",
                            "rationaleTypes": ["priceReduction"],
                            "modifications": {
                                "value": {"amount": 535, "amountNet": 535},
                            },
                        }
                    },
                    status=422,
                )

            change_value = {"amount": 450, "amountNet": 450}
            current_contract = self.app.get(f"/contracts/{self.contract_id}").json["data"]
            change_items = deepcopy(current_contract["items"])
            set_items_unit(change_items, change_value)
            with open(TARGET_DIR + "create-change.http", "w") as self.app.file_obj:
                response = self.app.post_json(
                    f"/contracts/{self.contract_id}/changes?acc_token={supplier_token}",
                    {
                        "data": {
                            "rationale": "причина зміни укр",
                            "rationale_en": "change cause en",
                            "rationaleTypes": ["priceReductionWithoutQuantity"],
                            "modifications": {
                                "value": change_value,
                                "items": change_items,
                            },
                        }
                    },
                )
                change_id = response.json["data"]["id"]
            mock_upload_contract_change_pdf.assert_called_once()

        with open(TARGET_DIR + "change-supplier-add-signature-doc.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                f"/contracts/{self.contract_id}/changes/{change_id}/documents?acc_token={supplier_token}",
                {"data": contract_sign_data},
            )
            self.assertEqual(response.status, "201 Created")

        with open(TARGET_DIR + "change-supplier-add-signature-second-doc.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                f"/contracts/{self.contract_id}/changes/{change_id}/documents?acc_token={supplier_token}",
                {"data": contract_sign_data},
            )
            self.assertEqual(response.status, "201 Created")

        with open(TARGET_DIR + "change-supplier-add-signatory.http", "w") as self.app.file_obj:
            # supplier provides signatory confirmation
            self.app.post_json(
                f"/contracts/{self.contract_id}/changes/{change_id}/signatories?acc_token={supplier_token}",
                {"data": {}},
            )
            self.assertEqual(response.status, "201 Created")

        with (
            change_auth(self.app, ("Basic", ("broker6", ""))),
            open(TARGET_DIR + "change-buyer-add-signature-doc.http", "w") as self.app.file_obj,
        ):
            response = self.app.post_json(
                f"/contracts/{self.contract_id}/changes/{change_id}/documents?acc_token={buyer_token_2}",
                {"data": contract_sign_data},
            )
            self.assertEqual(response.status, "201 Created")

        with open(TARGET_DIR + "change-buyer-add-signatory.http", "w") as self.app.file_obj:
            # buyer provides signatory confirmation
            self.app.post_json(
                f"/contracts/{self.contract_id}/changes/{change_id}/signatories?acc_token={buyer_token_2}",
                {"data": {}},
            )
            self.assertEqual(response.status, "201 Created")

        with (
            change_auth(self.app, ("Basic", ("broker6", ""))),
            open(TARGET_DIR + "get-active-change.http", "w") as self.app.file_obj,
        ):
            self.app.get(f"/contracts/{self.contract_id}/changes/{change_id}?acc_token={buyer_token_2}")

        # cancellations
        with patch(upload_change_mock_path) as mock_upload_contract_change_pdf:
            mock_upload_contract_change_pdf.return_value = {"data": pdf_data}
            with open(TARGET_DIR + "create-change-2.http", "w") as self.app.file_obj:
                response = self.app.post_json(
                    f"/contracts/{self.contract_id}/changes?acc_token={supplier_token}",
                    {
                        "data": {
                            "rationale": "причина зміни укр",
                            "rationale_en": "change cause en",
                            "rationaleTypes": ["durationExtension"],
                            "modifications": {
                                "period": {"endDate": calculate_date(get_now(), timedelta(days=365)).isoformat()},
                            },
                        }
                    },
                )
            mock_upload_contract_change_pdf.assert_called_once()

        change_id_2 = response.json["data"]["id"]
        with open(TARGET_DIR + "contract-supplier-cancels-change.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                f"/contracts/{self.contract_id}/changes/{change_id_2}/cancellations?acc_token={supplier_token}",
                {"data": {"reasonType": "requiresChanges", "reason": "not actual change"}},
            )
        self.assertEqual(response.status, "201 Created")

        with open(TARGET_DIR + "cancellation-of-change.http", "w") as self.app.file_obj:
            self.app.get(
                f"/contracts/{self.contract_id}/changes/{change_id_2}",
            )

        with open(TARGET_DIR + "cancellation-of-change-duplicated.http", "w") as self.app.file_obj:
            self.app.post_json(
                f"/contracts/{self.contract_id}/changes/{change_id_2}/cancellations?acc_token={supplier_token}",
                {"data": {"reasonType": "requiresChanges", "reason": "not actual change"}},
                status=403,
            )

        with open(TARGET_DIR + "contract-supplier-add-signature-to-change-forbidden.http", "w") as self.app.file_obj:
            self.app.post_json(
                f"/contracts/{self.contract_id}/changes/{change_id_2}/documents?acc_token={supplier_token}",
                {"data": contract_sign_data},
                status=403,
            )

        with open(TARGET_DIR + "get-contract-with-changes.http", "w") as self.app.file_obj:
            response = self.app.get(
                f"/contracts/{self.contract_id}?acc_token={supplier_token}",
            )

        items = deepcopy(response.json["data"]["items"])
        # logical contract state after change_id (value=450 balanced across items)
        set_items_unit(items, change_value)
        new_item = deepcopy(items[0])
        new_item["classification"] = {
            "id": "22992000-0",
            "scheme": "ДК021",
            "description": "Папір або картон ручного виготовлення",
        }
        new_item["description"] = "Картон ручного виготовлення"
        new_item.pop("id", None)
        with open(TARGET_DIR + "create-change-items-invalid-classification.http", "w") as self.app.file_obj:
            self.app.post_json(
                f"/contracts/{self.contract_id}/changes?acc_token={supplier_token}",
                {
                    "data": {
                        "rationale": "причина зміни укр",
                        "rationale_en": "change cause en",
                        "rationaleTypes": ["itemPriceChange"],
                        "modifications": {
                            "items": [items[0], items[1], new_item],
                        },
                    }
                },
                status=403,
            )

        new_item["classification"] = items[0]["classification"]
        new_item["unit"]["value"]["amount"] = 2
        new_item["quantity"] = 15
        new_item["description"] = "Додаткове комп’ютерне обладнання"

        with open(TARGET_DIR + "create-change-items-invalid-price.http", "w") as self.app.file_obj:
            self.app.post_json(
                f"/contracts/{self.contract_id}/changes?acc_token={supplier_token}",
                {
                    "data": {
                        "rationale": "причина зміни укр",
                        "rationale_en": "change cause en",
                        "rationaleTypes": ["itemPriceChange"],
                        "modifications": {
                            "items": [items[0], items[1], new_item],
                        },
                    }
                },
                status=422,
            )

        item_1 = deepcopy(items[0])
        item_1["quantity"] = 9
        with patch(upload_change_mock_path) as mock_upload_contract_change_pdf:
            mock_upload_contract_change_pdf.return_value = {"data": pdf_data}
            with open(TARGET_DIR + "create-change-items.http", "w") as self.app.file_obj:
                response = self.app.post_json(
                    f"/contracts/{self.contract_id}/changes?acc_token={supplier_token}",
                    {
                        "data": {
                            "rationale": "причина зміни укр",
                            "rationale_en": "change cause en",
                            "rationaleTypes": ["itemPriceChange"],
                            "modifications": {
                                "items": [item_1, items[1], new_item],
                            },
                        }
                    },
                )
                change_id_3 = response.json["data"]["id"]
            mock_upload_contract_change_pdf.assert_called_once()

        # a pending change blocks terminationDetails creation, so it has to be
        # resolved (here: cancelled) before the termination tutorial can continue
        self.app.post_json(
            f"/contracts/{self.contract_id}/changes/{change_id_3}/cancellations?acc_token={supplier_token}",
            {"data": {"reasonType": "requiresChanges", "reason": "not actual change"}},
        )

        with open(TARGET_DIR + "termination-details-patch.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                f"/contracts/{self.contract_id}/termination_details?acc_token={buyer_token_2}",
                {
                    "data": {
                        "terminationDetails": {
                            "reasonType": "disrupted",
                            "reason": "Договір розірвано достроково за згодою сторін",
                            "amountPaid": {
                                "amount": 200,
                                "amountNet": 200,
                                "currency": "UAH",
                                "valueAddedTaxIncluded": False,
                            },
                        }
                    }
                },
            )
        self.assertEqual(response.json["data"]["status"], "draft")

        with open(TARGET_DIR + "termination-details-get.http", "w") as self.app.file_obj:
            self.app.get(f"/contracts/{self.contract_id}/termination_details?opt_context=true")

        with open(TARGET_DIR + "termination-details-delete.http", "w") as self.app.file_obj:
            response = self.app.delete(
                f"/contracts/{self.contract_id}/termination_details?acc_token={buyer_token_2}",
            )
        self.assertEqual(response.json["data"]["reasonType"], "disrupted")

        with open(TARGET_DIR + "termination-details-delete-not-found.http", "w") as self.app.file_obj:
            self.app.get(f"/contracts/{self.contract_id}/termination_details", status=404)

        # terminationDetails is re-created so the rest of the tutorial flow (signing,
        # activation) can continue as if the deletion above never happened
        self.app.patch_json(
            f"/contracts/{self.contract_id}/termination_details?acc_token={buyer_token_2}",
            {
                "data": {
                    "terminationDetails": {
                        "reasonType": "disrupted",
                        "reason": "Договір розірвано достроково за згодою сторін",
                        "amountPaid": {
                            "amount": 200,
                            "amountNet": 200,
                            "currency": "UAH",
                            "valueAddedTaxIncluded": False,
                        },
                    }
                }
            },
        )

        termination_signature_data = {
            "documentType": "terminationReport",
            "title": "sign.p7s",
            "url": self.generate_docservice_url(),
            "hash": "md5:" + "0" * 32,
            "format": "application/pkcs7-signature",
        }

        with open(TARGET_DIR + "termination-signature-forbidden.http", "w") as self.app.file_obj:
            self.app.post_json(
                f"/contracts/{self.contract_id}/termination_details/documents?acc_token={supplier_token}",
                {"data": termination_signature_data},
                status=403,
            )

        with open(TARGET_DIR + "termination-signature-activate.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                f"/contracts/{self.contract_id}/termination_details/documents?acc_token={buyer_token_2}",
                {"data": termination_signature_data},
            )
        self.assertEqual(response.status, "201 Created")

        with open(TARGET_DIR + "contract-terminated.http", "w") as self.app.file_obj:
            response = self.app.get(f"/contracts/{self.contract_id}")
        self.assertEqual(response.json["data"]["status"], "terminated")
        self.assertEqual(response.json["data"]["terminationDetails"]["status"], "active")

        with open(TARGET_DIR + "termination-details-patch-after-active-forbidden.http", "w") as self.app.file_obj:
            self.app.patch_json(
                f"/contracts/{self.contract_id}/termination_details?acc_token={buyer_token_2}",
                {"data": {"terminationDetails": {"reasonType": "disrupted", "reason": "інша причина"}}},
                status=403,
            )

        with open(TARGET_DIR + "termination-details-delete-after-active-forbidden.http", "w") as self.app.file_obj:
            self.app.delete(
                f"/contracts/{self.contract_id}/termination_details?acc_token={buyer_token_2}",
                status=403,
            )

    @patch_market(
        {
            "id": "1" * 32,
            "relatedCategory": "655360-30230000-889652",
            "criteria": deepcopy(test_tender_pq_criteria_1),
        },
        test_tender_pq_category,
    )
    def test_docs_contract_guarantee(self):
        """a standalone tender/contract, kept separate so the other contract examples above are unaffected"""
        tender_data = deepcopy(test_tender_pq_data)
        tender_data["procuringEntity"]["identifier"]["id"] = "00037257"
        self.app.authorization = ("Basic", ("broker", ""))

        tender_data["items"].append(deepcopy(tender_data["items"][0]))
        tender_data["items"][0]["quantity"] = 10
        for item in tender_data["items"]:
            item["id"] = uuid4().hex
            item["deliveryDate"] = {
                "startDate": calculate_date(get_now(), timedelta(days=2)).isoformat(),
                "endDate": calculate_date(get_now(), timedelta(days=5)).isoformat(),
            }
        tender_criteria = []
        for item in tender_data["items"]:
            item_criteria = criteria_drop_uuids(deepcopy(test_tender_pq_criteria_1))
            set_tender_criteria(item_criteria, tender_data.get("lots", []), [item])
            tender_criteria.extend(item_criteria)
        # the contract guarantee criterion (source winner): the bidder answers it in the bid
        guarantee_criteria = deepcopy(test_contract_guarantee_criteria)
        set_tender_criteria(guarantee_criteria, [], tender_data["items"])
        tender_criteria.extend(guarantee_criteria)
        tender_data.update(
            {
                "tenderPeriod": {"endDate": calculate_date(get_now(), timedelta(days=14)).isoformat()},
                "criteria": tender_criteria,
            }
        )
        tender_data["agreement"] = {"id": self.agreement_id}
        tender_data["contractTemplateName"] = "GENERAL.0001.01"
        tender_data["procuringEntity"]["signerInfo"] = test_signer_info
        tender_data["procuringEntity"]["contract_owner"] = "broker6"

        response = self.app.post_json("/tenders", {"data": tender_data, "config": self.initial_config})
        self.assertEqual(response.status, "201 Created")
        tender_id = self.tender_id = response.json["data"]["id"]
        tender_token = self.tender_token = response.json["access"]["token"]
        tender_items = response.json["data"]["items"]

        self.set_status("active.tendering")

        self.app.authorization = ("Basic", ("broker", ""))
        supplier = deepcopy(test_tender_pq_supplier)
        supplier["contract_owner"] = "broker6"
        supplier["signerInfo"] = test_signer_info
        product = {"id": "1" * 32, "status": "active"}
        with patch(
            "openprocurement.api.utils.requests.get",
            Mock(return_value=Mock(status_code=200, json=Mock(return_value={"data": product}))),
        ):
            bid, bid_token = self.create_bid(
                self.tender_id,
                {
                    "status": "draft",
                    "tenderers": [supplier],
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
                            "product": product["id"],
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
                            "product": product["id"],
                        },
                    ],
                },
            )
        bid_id = bid["id"]

        # the bidder answers the requirements of the contract guarantee criterion (deposit type) and submits the bid
        response = self.app.get(f"/tenders/{tender_id}")
        criteria = response.json["data"]["criteria"]
        criterion = next(
            criterion
            for criterion in criteria
            if criterion["classification"]["id"] == GUARANTEE_CRITERION_CLASSIFICATION_ID
        )
        requirement_ids = {
            requirement["title"]: requirement["id"]
            for group in criterion["requirementGroups"]
            if any(r["title"] == GUARANTEE_IBAN_REQUIREMENT_TITLE for r in group["requirements"])
            for requirement in group["requirements"]
        }
        response = self.app.post_json(
            f"/tenders/{tender_id}/bids/{bid_id}/requirement_responses?acc_token={bid_token}",
            {
                "data": [
                    {
                        "requirement": {"id": requirement_ids[GUARANTEE_IBAN_REQUIREMENT_TITLE]},
                        "values": ["UA213223130000026007233566001"],
                    },
                    {"requirement": {"id": requirement_ids[GUARANTEE_SIZE_REQUIREMENT_TITLE]}, "value": 5},
                ]
            },
        )
        self.assertEqual(response.status, "201 Created")
        self.submit_bid(tender_id, bid_id, bid_token)

        # switch to active.qualification
        self.set_status("active.qualification")

        # get awards
        self.app.authorization = ("Basic", ("broker", ""))
        response = self.app.get(f"/tenders/{tender_id}/awards?acc_token={tender_token}")
        award_id = [i["id"] for i in response.json["data"] if i["status"] == "pending"][0]

        # set award as active
        self.add_sign_doc(tender_id, tender_token, docs_url=f"/awards/{award_id}/documents")
        pdf_data = {
            "url": self.generate_docservice_url(),
            "format": "application/pdf",
            "hash": "md5:" + "0" * 32,
            "title": "contract.pdf",
        }
        upload_mock_path = "openprocurement.tender.core.procedure.contracting.upload_contract_pdf"
        with patch(upload_mock_path) as mock_upload_contract_pdf:
            mock_upload_contract_pdf.return_value = {"data": pdf_data}
            self.app.patch_json(
                f"/tenders/{tender_id}/awards/{award_id}?acc_token={tender_token}",
                {"data": {"status": "active", "qualified": True}},
            )

        # get contract id
        response = self.app.get(f"/tenders/{tender_id}")
        contract_id = response.json["data"]["contracts"][-1]["id"]

        with open(TARGET_DIR + "contract-guarantee.http", "w") as self.app.file_obj:
            response = self.app.get(f"/contracts/{contract_id}")
        self.assertEqual(response.status, "200 OK")
        self.assertEqual(response.json["data"]["guarantee"]["type"]["code"], "deposit")
