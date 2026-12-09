import os
from copy import deepcopy
from datetime import timedelta
from uuid import uuid4

from openprocurement.tender.core.tests.base import test_localization_criteria
from openprocurement.tender.core.tests.mock import patch_market_category, patch_market_product
from openprocurement.tender.core.tests.utils import set_tender_criteria
from openprocurement.tender.limited.tests.base import (
    test_tender_negotiation_config,
    test_tender_negotiation_quick_config,
    test_tender_reporting_config,
)
from openprocurement.tender.limited.tests.tender import BaseTenderWebTest
from tests.base.constants import AUCTIONS_URL, DOCS_URL
from tests.base.data import test_docs_award, test_docs_lots, test_docs_tender_limited
from tests.base.test import DumpsWebTestApp, MockWebTestMixin
from tests.test_tender_config import TenderConfigCSVMixin

test_tender_data = deepcopy(test_docs_tender_limited)
test_lots = deepcopy(test_docs_lots)

test_tender_reporting_data = deepcopy(test_tender_data)
test_tender_negotiation_data = deepcopy(test_tender_data)
test_tender_negotiation_quick_data = deepcopy(test_tender_data)

award_reporting = deepcopy(test_docs_award)
award_negotiation = deepcopy(test_docs_award)
award_negotiation["value"]["valueAddedTaxIncluded"] = False

test_tender_negotiation_data["value"]["valueAddedTaxIncluded"] = False
test_tender_negotiation_data["procurementMethodType"] = "negotiation"
test_tender_negotiation_data["causeDetails"] = {
    "code": "defenseNeeds",
    "description": "Закупівля для нагальних потреб ЗСУ, військових формувань, ДСНС тощо (фортифікації, мобілізаційні завдання, територіальна оборона, договори з обмеженим доступом)",
    "description_en": "Procurement for urgent needs of the Armed Forces, military formations, State Emergency Service, etc. (fortifications, mobilization tasks, territorial defense, restricted access contracts)",
}
test_tender_negotiation_quick_data["value"]["valueAddedTaxIncluded"] = False
test_tender_negotiation_quick_data["procurementMethodType"] = "negotiation.quick"
test_tender_negotiation_quick_data["causeDetails"] = {
    "code": "tenderDecisionAppeal",
    "description": "Нагальна потребаздійснити закупівлю, зокрема, але не виключно в разі: оскарження прийнятих рішень, дій чи бездіяльності замовника щодо відкритих торгів, що тривають після розгляду/оцінки тендерних пропозицій учасників, в обсязі, що не перевищує 20 відсотків очікуваної вартості відкритих торгів, без урахування податку на додану вартість, що оскаржуються",
    "description_en": "An urgent need to make a purchase, in particular, but not limited to the following cases: appeals against the contracting authority’s decisions, actions, or inaction regarding open tenders that are ongoing after the review/evaluation of participants’ bids, in an amount not exceeding 20 percent of the expected value of the open tender, excluding value-added tax, which is being appealed",
}
test_lots[0]["value"] = test_tender_negotiation_data["value"]

BASE_DIR = "docs/source/tendering/limited/"
TARGET_DIR = BASE_DIR + "http/"
TARGET_CSV_DIR = BASE_DIR + "csv/"
product_data = {
    "relatedCategory": "655360-30230000-889652-00000",
    "id": "655360-30230000-889652-11111",
}


class TenderLimitedResourceTestBase(BaseTenderWebTest, MockWebTestMixin, TenderConfigCSVMixin):
    AppClass = DumpsWebTestApp

    relative_to = os.path.dirname(__file__)
    initial_data = test_tender_data

    docservice_url = DOCS_URL
    auctions_url = AUCTIONS_URL

    def setUp(self):
        self.setUpMock()
        super().setUp()

    def tearDown(self):
        super().tearDown()
        self.tearDownMock()


class TenderLimitedResourceTest(TenderLimitedResourceTestBase):
    initial_data = test_tender_reporting_data
    initial_config = test_tender_reporting_config

    def test_docs_config_reporting_csv(self):
        self.write_config_pmt_csv(
            pmt="reporting",
            file_path=TARGET_CSV_DIR + "config-reporting.csv",
        )

    def test_docs_allowed_kind_csv_reporting(self):
        self.write_allowed_kind_csv(
            pmt="reporting",
            file_path=TARGET_CSV_DIR + "kind-reporting.csv",
        )

    def test_docs(self):
        request_path = "/tenders?opt_pretty=1"

        #### Creating tender for negotiation/reporting procedure

        self.app.authorization = ("Basic", ("broker", ""))
        reporting_data = deepcopy(self.initial_data)
        reporting_data.pop("procurementMethodRationale", None)

        with open(TARGET_DIR + "tutorial/create-tender-reporting-invalid.http", "w") as self.app.file_obj:
            self.app.post_json(
                "/tenders?opt_pretty=1", {"data": reporting_data, "config": self.initial_config}, status=422
            )

        reporting_data["causeDetails"] = {
            "description": "Задоволення нагальних потреб Збройних Сил, інших військових формувань та правоохоронних органів на їх запит",
        }
        with open(TARGET_DIR + "tutorial/create-tender-reporting-invalid-cause-details.http", "w") as self.app.file_obj:
            self.app.post_json(
                "/tenders?opt_pretty=1", {"data": reporting_data, "config": self.initial_config}, status=422
            )

        reporting_data["causeDetails"] = {
            "code": "energyCrisisRecovery0109",
        }
        with open(
            TARGET_DIR + "tutorial/create-tender-reporting-cause-details-description-required.http", "w"
        ) as self.app.file_obj:
            self.app.post_json(
                "/tenders?opt_pretty=1", {"data": reporting_data, "config": self.initial_config}, status=422
            )

        reporting_data["causeDetails"] = {
            "code": "energyCrisisRecovery0109",
            "description": "Здійснюється закупівля парових турбін, газопоршневих установок",
        }

        category_data = {
            "classification": {"description": "Послуги їдалень та буфетів", "id": "55500000-5", "scheme": "ДК021"},
            "id": "655360-30230000-889652-00000",
            "criteria": test_localization_criteria,
        }
        reporting_data["items"][0]["category"] = category_data["id"]
        original_item_classification = deepcopy(reporting_data["items"][0]["classification"])
        with patch_market_product(product_data), patch_market_category(category_data):
            with open(
                TARGET_DIR + "tutorial/create-tender-reporting-items-with-category-without-product.http", "w"
            ) as self.app.file_obj:
                response = self.app.post_json(
                    "/tenders?opt_pretty=1", {"data": reporting_data, "config": self.initial_config}
                )
                self.assertEqual(response.status, "201 Created")

            reporting_data["items"][0]["classification"] = {
                "description": "Продукти харчування різні",
                "id": "15800000-6",
                "scheme": "ДК021",
            }
            reporting_data["items"][0]["product"] = product_data["id"]
            with open(
                TARGET_DIR + "tutorial/create-tender-reporting-items-with-invalid-classification.http", "w"
            ) as self.app.file_obj:
                self.app.post_json(
                    "/tenders?opt_pretty=1", {"data": reporting_data, "config": self.initial_config}, status=422
                )

            reporting_data["items"][0]["classification"] = original_item_classification

            with open(TARGET_DIR + "tutorial/create-tender-reporting-procuringEntity.http", "w") as self.app.file_obj:
                response = self.app.post_json(
                    "/tenders?opt_pretty=1", {"data": reporting_data, "config": self.initial_config}
                )
                self.assertEqual(response.status, "201 Created")

        tender = response.json["data"]
        owner_token = response.json["access"]["token"]

        with (
            patch_market_product(product_data),
            patch_market_category(category_data),
            open(TARGET_DIR + "tutorial/tender-activating-without-criteria.http", "w") as self.app.file_obj,
        ):
            self.app.patch_json(
                "/tenders/{}?acc_token={}".format(tender["id"], owner_token),
                {"data": {"status": "active"}},
                status=403,
            )

        criteria_data = deepcopy(test_localization_criteria)
        set_tender_criteria(
            criteria_data,
            tender.get("lots", []),
            tender.get("items", []),
        )

        with patch_market_product(product_data), patch_market_category(category_data):
            with open(TARGET_DIR + "tutorial/create-tender-criteria-invalid-source.http", "w") as self.app.file_obj:
                self.app.post_json(
                    "/tenders/{}/criteria?acc_token={}".format(tender["id"], owner_token),
                    {"data": criteria_data},
                    status=422,
                )
            criteria_data[0]["source"] = "procuringEntity"
            with open(TARGET_DIR + "tutorial/create-tender-criteria.http", "w") as self.app.file_obj:
                response = self.app.post_json(
                    "/tenders/{}/criteria?acc_token={}".format(tender["id"], owner_token),
                    {"data": criteria_data},
                )
                requirement_id = response.json["data"][0]["requirementGroups"][0]["requirements"][0]["id"]

        with open(TARGET_DIR + "tutorial/tender-listing-after-procuringEntity.http", "w") as self.app.file_obj:
            response = self.app.get("/tenders?opt_pretty=1")
            self.assertEqual(response.status, "200 OK")

        #### Tender activating

        with (
            patch_market_product(product_data),
            patch_market_category(category_data),
            open(TARGET_DIR + "tutorial/tender-activating.http", "w") as self.app.file_obj,
        ):
            response = self.app.patch_json(
                "/tenders/{}?acc_token={}".format(tender["id"], owner_token), {"data": {"status": "active"}}
            )
            self.assertEqual(response.status, "200 OK")

        with open(TARGET_DIR + "tutorial/active-tender-listing-after-procuringEntity.http", "w") as self.app.file_obj:
            response = self.app.get("/tenders?opt_pretty=1")
            self.assertEqual(response.status, "200 OK")

        #### Modifying tender

        items = deepcopy(tender["items"])
        items[0].update({"quantity": 9, "unit": {"code": "MON", "name": "month"}})
        with open(TARGET_DIR + "tutorial/patch-items-value-periods.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/tenders/{}?acc_token={}".format(tender["id"], owner_token), {"data": {"items": items}}
            )

        with open(TARGET_DIR + "tutorial/tender-listing-after-patch.http", "w") as self.app.file_obj:
            self.app.authorization = None
            response = self.app.get(request_path)
            self.assertEqual(response.status, "200 OK")

        self.app.authorization = ("Basic", ("broker", ""))
        self.tender_id = tender["id"]

        #### Uploading documentation

        with open(TARGET_DIR + "tutorial/upload-tender-notice.http", "w") as self.app.file_obj:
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

        with open(TARGET_DIR + "tutorial/update-tender-notice.http", "w") as self.app.file_obj:
            response = self.app.put_json(
                "/tenders/{}/documents/{}?acc_token={}".format(self.tender_id, doc_id, owner_token),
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

        #### Adding supplier information

        with open(TARGET_DIR + "tutorial/tender-award.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/tenders/{}/awards?acc_token={}".format(self.tender_id, owner_token), {"data": award_reporting}
            )
            self.assertEqual(response.status, "201 Created")
        self.award_id = response.json["data"]["id"]

        #### Uploading Award documentation

        with open(TARGET_DIR + "tutorial/tender-award-upload-document.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/tenders/{}/awards/{}/documents?acc_token={}".format(self.tender_id, self.award_id, owner_token),
                {
                    "data": {
                        "title": "award_first_document.doc",
                        "url": self.generate_docservice_url(),
                        "hash": "md5:" + "0" * 32,
                        "format": "application/msword",
                    }
                },
            )
            self.assertEqual(response.status, "201 Created")

        with open(TARGET_DIR + "tutorial/tender-award-get-documents.http", "w") as self.app.file_obj:
            response = self.app.get(
                "/tenders/{}/awards/{}/documents?acc_token={}".format(self.tender_id, self.award_id, owner_token)
            )
        self.assertEqual(response.status, "200 OK")

        with open(TARGET_DIR + "tutorial/tender-award-upload-second-document.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/tenders/{}/awards/{}/documents?acc_token={}".format(self.tender_id, self.award_id, owner_token),
                {
                    "data": {
                        "title": "award_second_document.doc",
                        "url": self.generate_docservice_url(),
                        "hash": "md5:" + "0" * 32,
                        "format": "application/msword",
                    }
                },
            )
            self.assertEqual(response.status, "201 Created")

        with open(TARGET_DIR + "tutorial/tender-award-get-documents-again.http", "w") as self.app.file_obj:
            response = self.app.get(
                "/tenders/{}/awards/{}/documents?acc_token={}".format(self.tender_id, self.award_id, owner_token)
            )
        self.assertEqual(response.status, "200 OK")

        # award requirement responses

        response_data = [
            {
                "requirement": {
                    "id": requirement_id,
                },
                "value": 35,
            }
        ]

        with open(TARGET_DIR + "tutorial/tender-award-requirement-responses.http", "w") as self.app.file_obj:
            self.app.post_json(
                "/tenders/{}/awards/{}/requirement_responses?acc_token={}".format(
                    self.tender_id, self.award_id, owner_token
                ),
                {"data": response_data},
            )

        #### Award confirmation

        with (
            patch_market_product(product_data),
            open(TARGET_DIR + "tutorial/tender-award-approve.http", "w") as self.app.file_obj,
        ):
            response = self.app.patch_json(
                "/tenders/{}/awards/{}?acc_token={}".format(self.tender_id, self.award_id, owner_token),
                {"data": {"status": "active", "qualified": True}},
            )
            self.assertEqual(response.status, "200 OK")

        contract_id = self.app.get(f"/tenders/{self.tender_id}/contracts?acc_token={owner_token}").json["data"][0]["id"]

        # add confidential doc as public
        with open(TARGET_DIR + "tutorial/tender-reporting-contract-conf-docs-as-public.http", "w") as self.app.file_obj:
            self.app.post_json(
                f"/contracts/{contract_id}/documents?acc_token={owner_token}",
                {
                    "data": [
                        {
                            "title": "annexe.doc",
                            "url": self.generate_docservice_url(),
                            "hash": "md5:" + "0" * 32,
                            "format": "application/msword",
                            "documentType": "contractAnnexe",
                            "confidentiality": "public",
                        },
                        {
                            "title": "schedule.doc",
                            "url": self.generate_docservice_url(),
                            "hash": "md5:" + "0" * 32,
                            "format": "application/msword",
                            "documentType": "contractSchedule",
                            "confidentiality": "public",
                        },
                    ]
                },
                status=422,
            )
        # add confidential doc without rationale
        with open(
            TARGET_DIR + "tutorial/tender-reporting-contract-conf-docs-wo-rationale.http", "w"
        ) as self.app.file_obj:
            self.app.post_json(
                f"/contracts/{contract_id}/documents?acc_token={owner_token}",
                {
                    "data": [
                        {
                            "title": "annexe.doc",
                            "url": self.generate_docservice_url(),
                            "hash": "md5:" + "0" * 32,
                            "format": "application/msword",
                            "documentType": "contractAnnexe",
                            "confidentiality": "buyerOnly",
                        },
                        {
                            "title": "schedule.doc",
                            "url": self.generate_docservice_url(),
                            "hash": "md5:" + "0" * 32,
                            "format": "application/msword",
                            "documentType": "contractSchedule",
                            "confidentiality": "public",
                        },
                    ]
                },
                status=422,
            )
        with open(TARGET_DIR + "tutorial/tender-reporting-contract-conf-docs.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                f"/contracts/{contract_id}/documents?acc_token={owner_token}",
                {
                    "data": [
                        {
                            "title": "annexe.doc",
                            "url": self.generate_docservice_url(),
                            "hash": "md5:" + "0" * 32,
                            "format": "application/msword",
                            "documentType": "contractAnnexe",
                            "confidentiality": "buyerOnly",
                            "confidentialityRationale": "Файл буде оприлюднено в електронній системі закупівель "
                            "через 90 днів з дня припинення або скасування правового "
                            "режиму воєнного стану в Україні відповідно до п 13, "
                            "пп 21 Постанови 1178",
                        },
                        {
                            "title": "schedule.doc",
                            "url": self.generate_docservice_url(),
                            "hash": "md5:" + "0" * 32,
                            "format": "application/msword",
                            "documentType": "contractSchedule",
                        },
                    ]
                },
            )
            self.assertEqual(response.status, "201 Created")
            doc_id = response.json["data"][0]["id"]

        # get doc directly as tender owner
        with open(
            TARGET_DIR + "tutorial/get-tender-reporting-contract-conf-docs-by-owner.http", "w"
        ) as self.app.file_obj:
            response = self.app.get(f"/contracts/{contract_id}/documents/{doc_id}?acc_token={owner_token}")
            self.assertIn("url", response.json["data"])

        # get doc directly as public
        with open(
            TARGET_DIR + "tutorial/get-tender-reporting-contract-conf-docs-by-public.http", "w"
        ) as self.app.file_obj:
            response = self.app.get(f"/contracts/{contract_id}/documents/{doc_id}")
            self.assertNotIn("url", response.json["data"])

        # download as tender public
        with open(
            TARGET_DIR + "tutorial/upload-tender-reporting-contract-conf-doc-by-public.http", "w"
        ) as self.app.file_obj:
            self.app.get(
                f"/contracts/{contract_id}/documents/{doc_id}?download=1",
                status=403,
            )

    def test_docs_items_unit_value(self):
        # items.unit.value validation for tender with VAT included value (CS-22553)
        self.app.authorization = ("Basic", ("broker", ""))

        data = deepcopy(self.initial_data)
        data["causeDetails"] = {
            "code": "energyCrisisRecovery0109",
            "description": "Здійснюється закупівля парових турбін, газопоршневих установок",
        }
        data["items"][0]["quantity"] = 5
        data["items"][0]["unit"]["value"] = {"amount": 100000, "currency": "UAH", "valueAddedTaxIncluded": True}

        with open(TARGET_DIR + "tutorial/create-tender-unit-value-vat-included.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/tenders?opt_pretty=1", {"data": data, "config": self.initial_config}, status=422
            )
            self.assertEqual(
                response.json["errors"],
                [
                    {
                        "location": "body",
                        "name": "items.unit.value.valueAddedTaxIncluded",
                        "description": "valueAddedTaxIncluded of items unit value should be False",
                    }
                ],
            )

        # 5 * 100000 is not greater than tender.value.amount and not less than net tender amount
        data["items"][0]["unit"]["value"]["valueAddedTaxIncluded"] = False
        with open(TARGET_DIR + "tutorial/create-tender-unit-value.http", "w") as self.app.file_obj:
            response = self.app.post_json("/tenders?opt_pretty=1", {"data": data, "config": self.initial_config})
            self.assertEqual(response.status, "201 Created")

        tender = response.json["data"]
        owner_token = response.json["access"]["token"]
        self.assertTrue(tender["value"]["valueAddedTaxIncluded"])
        self.assertFalse(tender["items"][0]["unit"]["value"]["valueAddedTaxIncluded"])

        # 5 * 50000 is less than net tender amount (500000 / 1.2)
        items = deepcopy(tender["items"])
        items[0]["unit"]["value"]["amount"] = 50000
        with open(TARGET_DIR + "tutorial/patch-items-unit-value-amount-invalid.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/tenders/{}?acc_token={}".format(tender["id"], owner_token),
                {"data": {"items": items}},
                status=422,
            )
            self.assertEqual(
                response.json["errors"],
                [
                    {
                        "location": "body",
                        "name": "items",
                        "description": "Total amount of unit values must be no more than tender.value.amount "
                        "and no less than net tender amount",
                    }
                ],
            )

        items = deepcopy(tender["items"])
        items[0]["quantity"] = 0
        with open(TARGET_DIR + "tutorial/patch-items-unit-value-zero-quantity.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/tenders/{}?acc_token={}".format(tender["id"], owner_token),
                {"data": {"items": items}},
                status=422,
            )
            self.assertEqual(
                response.json["errors"],
                [
                    {
                        "location": "body",
                        "name": "items.unit.value.amount",
                        "description": "Item.unit.value.amount should be updated to 0 if item.quantity equal to 0",
                    }
                ],
            )

        # 5 * 90000 is between net and gross tender amount
        items = deepcopy(tender["items"])
        items[0]["unit"]["value"]["amount"] = 90000
        with open(TARGET_DIR + "tutorial/patch-items-unit-value.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/tenders/{}?acc_token={}".format(tender["id"], owner_token), {"data": {"items": items}}
            )
            self.assertEqual(response.status, "200 OK")
            self.assertEqual(response.json["data"]["items"][0]["unit"]["value"]["amount"], 90000)


class TenderNegotiationLimitedResourceTest(TenderLimitedResourceTestBase):
    initial_data = test_tender_negotiation_data
    initial_config = test_tender_negotiation_config
    initial_lots = deepcopy(test_lots[:1])

    def test_docs_config_negotiation_csv(self):
        self.write_config_pmt_csv(
            pmt="negotiation",
            file_path=TARGET_CSV_DIR + "config-negotiation.csv",
        )

    def test_docs_allowed_kind_csv_negotiation(self):
        self.write_allowed_kind_csv(
            pmt="negotiation",
            file_path=TARGET_CSV_DIR + "kind-negotiation.csv",
        )

    def test_docs(self):
        #### Creating tender for negotiation/reporting procedure

        self.app.authorization = ("Basic", ("broker", ""))

        # value.valueAddedTaxIncluded must be False for negotiation (CS-22385)
        with open(TARGET_DIR + "tutorial/create-tender-negotiation-vat-included.http", "w") as self.app.file_obj:
            data = deepcopy(self.initial_data)
            data["value"]["valueAddedTaxIncluded"] = True
            self.app.post_json("/tenders?opt_pretty=1", {"data": data, "config": self.initial_config}, status=422)

        with open(TARGET_DIR + "tutorial/create-tender-negotiation-procuringEntity.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/tenders?opt_pretty=1", {"data": self.initial_data, "config": self.initial_config}
            )
            self.assertEqual(response.status, "201 Created")

        tender = response.json["data"]
        self.tender_id = tender["id"]
        owner_token = self.tender_token = response.json["access"]["token"]
        self.set_status("active")

        #### Adding supplier information

        award_negotiation["lotID"] = self.initial_lots[0]["id"]

        with open(TARGET_DIR + "tutorial/tender-negotiation-award.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/tenders/{}/awards?acc_token={}".format(self.tender_id, owner_token), {"data": award_negotiation}
            )
            self.assertEqual(response.status, "201 Created")
        self.award_id = response.json["data"]["id"]

        #### Award confirmation

        with open(TARGET_DIR + "tutorial/unsuccessful-qualified-award.http", "w") as self.app.file_obj:
            self.app.patch_json(
                "/tenders/{}/awards/{}?acc_token={}".format(self.tender_id, self.award_id, owner_token),
                {"data": {"status": "unsuccessful", "qualified": True}},
                status=422,
            )

        with open(TARGET_DIR + "tutorial/activate-non-qualified-award.http", "w") as self.app.file_obj:
            self.app.patch_json(
                "/tenders/{}/awards/{}?acc_token={}".format(self.tender_id, self.award_id, owner_token),
                {"data": {"status": "active", "qualified": False}},
                status=422,
            )

        with open(TARGET_DIR + "tutorial/award-notice-document-required.http", "w") as self.app.file_obj:
            self.app.patch_json(
                "/tenders/{}/awards/{}?acc_token={}".format(self.tender_id, self.award_id, owner_token),
                {"data": {"status": "active", "qualified": True}},
                status=422,
            )
        with open(TARGET_DIR + "tutorial/award-unsuccessful-notice-document-required.http", "w") as self.app.file_obj:
            self.app.patch_json(
                "/tenders/{}/awards/{}?acc_token={}".format(self.tender_id, self.award_id, owner_token),
                {"data": {"status": "unsuccessful", "qualified": False}},
                status=422,
            )
        with open(TARGET_DIR + "tutorial/award-add-notice-document.http", "w") as self.app.file_obj:
            self.add_sign_doc(self.tender_id, owner_token, docs_url=f"/awards/{self.award_id}/documents")

        with open(TARGET_DIR + "tutorial/tender-negotiation-award-approve.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/tenders/{}/awards/{}?acc_token={}".format(self.tender_id, self.award_id, owner_token),
                {"data": {"status": "active", "qualified": True}},
            )
            self.assertEqual(response.status, "200 OK")

        contract_id = self.app.get(f"/tenders/{self.tender_id}/contracts?acc_token={owner_token}").json["data"][0]["id"]

        # award is VAT-free, the contract may include VAT: amountNet <= award amount, amount <= amountNet * 1.2
        contract_value = self.app.get(f"/contracts/{contract_id}").json["data"]["value"]
        with open(
            TARGET_DIR + "tutorial/tender-negotiation-contract-vat-amount-invalid.http", "w"
        ) as self.app.file_obj:
            self.app.patch_json(
                f"/contracts/{contract_id}?acc_token={owner_token}",
                {"data": {"value": {**contract_value, "valueAddedTaxIncluded": True, "amount": 580000}}},
                status=403,
            )

        with open(TARGET_DIR + "tutorial/tender-negotiation-contract-vat.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                f"/contracts/{contract_id}?acc_token={owner_token}",
                {"data": {"value": {**contract_value, "valueAddedTaxIncluded": True, "amount": 570000}}},
            )
            self.assertEqual(response.status, "200 OK")

        # add confidential doc as public
        with open(
            TARGET_DIR + "tutorial/tender-negotiation-contract-conf-docs-as-public.http", "w"
        ) as self.app.file_obj:
            self.app.post_json(
                f"/contracts/{contract_id}/documents?acc_token={owner_token}",
                {
                    "data": [
                        {
                            "title": "annexe.doc",
                            "url": self.generate_docservice_url(),
                            "hash": "md5:" + "0" * 32,
                            "format": "application/msword",
                            "documentType": "contractAnnexe",
                            "confidentiality": "public",
                        },
                        {
                            "title": "schedule.doc",
                            "url": self.generate_docservice_url(),
                            "hash": "md5:" + "0" * 32,
                            "format": "application/msword",
                            "documentType": "contractSchedule",
                            "confidentiality": "public",
                        },
                    ]
                },
                status=422,
            )
        # add confidential doc without rationale
        with open(
            TARGET_DIR + "tutorial/tender-negotiation-contract-conf-docs-wo-rationale.http", "w"
        ) as self.app.file_obj:
            self.app.post_json(
                f"/contracts/{contract_id}/documents?acc_token={owner_token}",
                {
                    "data": [
                        {
                            "title": "annexe.doc",
                            "url": self.generate_docservice_url(),
                            "hash": "md5:" + "0" * 32,
                            "format": "application/msword",
                            "documentType": "contractAnnexe",
                            "confidentiality": "buyerOnly",
                        },
                        {
                            "title": "schedule.doc",
                            "url": self.generate_docservice_url(),
                            "hash": "md5:" + "0" * 32,
                            "format": "application/msword",
                            "documentType": "contractSchedule",
                            "confidentiality": "public",
                        },
                    ]
                },
                status=422,
            )
        with open(TARGET_DIR + "tutorial/tender-negotiation-contract-conf-docs.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                f"/contracts/{contract_id}/documents?acc_token={owner_token}",
                {
                    "data": [
                        {
                            "title": "annexe.doc",
                            "url": self.generate_docservice_url(),
                            "hash": "md5:" + "0" * 32,
                            "format": "application/msword",
                            "documentType": "contractAnnexe",
                            "confidentiality": "buyerOnly",
                            "confidentialityRationale": "Файл буде оприлюднено в електронній системі закупівель "
                            "через 90 днів з дня припинення або скасування правового "
                            "режиму воєнного стану в Україні відповідно до п 13, "
                            "пп 21 Постанови 1178",
                        },
                        {
                            "title": "schedule.doc",
                            "url": self.generate_docservice_url(),
                            "hash": "md5:" + "0" * 32,
                            "format": "application/msword",
                            "documentType": "contractSchedule",
                        },
                    ]
                },
            )
            self.assertEqual(response.status, "201 Created")
            doc_id = response.json["data"][0]["id"]

        # get doc directly as tender owner
        with open(
            TARGET_DIR + "tutorial/get-tender-negotiation-contract-conf-docs-by-owner.http", "w"
        ) as self.app.file_obj:
            response = self.app.get(f"/contracts/{contract_id}/documents/{doc_id}?acc_token={owner_token}")
            self.assertIn("url", response.json["data"])

        # get doc directly as public
        with open(
            TARGET_DIR + "tutorial/get-tender-negotiation-contract-conf-docs-by-public.http", "w"
        ) as self.app.file_obj:
            response = self.app.get(f"/contracts/{contract_id}/documents/{doc_id}")
            self.assertNotIn("url", response.json["data"])

        # download as tender public
        with open(
            TARGET_DIR + "tutorial/upload-tender-negotiation-contract-conf-doc-by-public.http", "w"
        ) as self.app.file_obj:
            self.app.get(
                f"/contracts/{contract_id}/documents/{doc_id}?download=1",
                status=403,
            )

        # Cancellation of tender
        with open(TARGET_DIR + "tutorial/negotiation-prepare-cancellation.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/tenders/{}/cancellations?acc_token={}".format(self.tender_id, owner_token),
                {"data": {"reason": "cancellation reason", "reasonType": "noDemand"}},
            )
            self.assertEqual(response.status, "201 Created")

        cancellation_id = response.json["data"]["id"]

        with open(TARGET_DIR + "tutorial/negotiation-update-cancellation-reasonType.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/tenders/{}/cancellations/{}?acc_token={}".format(self.tender_id, cancellation_id, owner_token),
                {"data": {"reasonType": "dateViolation"}},
            )
            self.assertEqual(response.status, "200 OK")

    def test_tender_cancellation(self):
        self.app.authorization = ("Basic", ("broker", ""))
        response = self.app.post_json(
            "/tenders?opt_pretty=1", {"data": self.initial_data, "config": self.initial_config}
        )
        self.assertEqual(response.status, "201 Created")

        tender = response.json["data"]
        self.tender_id = tender["id"]
        owner_token = self.tender_token = response.json["access"]["token"]
        self.set_status("active")

        award_negotiation["lotID"] = self.initial_lots[0]["id"]
        response = self.app.post_json(
            "/tenders/{}/awards?acc_token={}".format(self.tender_id, owner_token), {"data": award_negotiation}
        )
        self.assertEqual(response.status, "201 Created")
        self.award_id = response.json["data"]["id"]

        #### Award confirmation
        self.add_sign_doc(self.tender_id, owner_token, docs_url=f"/awards/{self.award_id}/documents")
        response = self.app.patch_json(
            "/tenders/{}/awards/{}?acc_token={}".format(self.tender_id, self.award_id, owner_token),
            {"data": {"status": "active", "qualified": True}},
        )
        self.assertEqual(response.status, "200 OK")

        #### Preparing the cancellation request
        with open(TARGET_DIR + "tutorial/prepare-cancellation.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/tenders/{}/cancellations?acc_token={}".format(self.tender_id, owner_token),
                {"data": {"reason": "cancellation reason", "reasonType": "noDemand", "status": "draft"}},
            )
            self.assertEqual(response.status, "201 Created")

        cancellation_id = response.json["data"]["id"]

        with open(TARGET_DIR + "tutorial/update-cancellation-reasonType.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/tenders/{}/cancellations/{}?acc_token={}".format(self.tender_id, cancellation_id, owner_token),
                {"data": {"reasonType": "unFixable"}},
            )
            self.assertEqual(response.status, "200 OK")

        #### Filling cancellation with protocol and supplementary documentation

        with open(TARGET_DIR + "tutorial/upload-cancellation-doc.http", "w") as self.app.file_obj:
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

        with open(TARGET_DIR + "tutorial/patch-cancellation.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/tenders/{}/cancellations/{}/documents/{}?acc_token={}".format(
                    self.tender_id, cancellation_id, cancellation_doc_id, owner_token
                ),
                {"data": {"description": "Changed description"}},
            )
            self.assertEqual(response.status, "200 OK")

        with open(TARGET_DIR + "tutorial/update-cancellation-doc.http", "w") as self.app.file_obj:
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

        with open(TARGET_DIR + "tutorial/cancellation-sign-doc-is-required.http", "w") as self.app.file_obj:
            self.app.patch_json(
                "/tenders/{}/cancellations/{}?acc_token={}".format(self.tender_id, cancellation_id, owner_token),
                {"data": {"status": "pending"}},
                status=422,
            )

        with open(TARGET_DIR + "tutorial/upload-cancellation-report-doc.http", "w") as self.app.file_obj:
            self.add_sign_doc(
                self.tender_id,
                owner_token,
                docs_url=f"/cancellations/{cancellation_id}/documents",
                document_type="cancellationReport",
            )

        #### Activating the request and cancelling tender
        with open(TARGET_DIR + "tutorial/pending-cancellation.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/tenders/{}/cancellations/{}?acc_token={}".format(self.tender_id, cancellation_id, owner_token),
                {"data": {"status": "pending"}},
            )
            self.assertEqual(response.status, "200 OK")

        self.tick(delta=timedelta(days=11))

        with open(TARGET_DIR + "tutorial/active-cancellation.http", "w") as self.app.file_obj:
            response = self.app.get(
                "/tenders/{}/cancellations/{}?acc_token={}".format(self.tender_id, cancellation_id, owner_token)
            )
            self.assertEqual(response.status, "200 OK")

    def test_multiple_lots(self):
        request_path = "/tenders?opt_pretty=1"

        #### Creating tender

        self.app.authorization = ("Basic", ("broker", ""))

        tender_data = deepcopy(self.initial_data)
        tender_data.pop("lots", None)
        tender_data["items"] = test_tender_negotiation_data["items"]
        for milestone in tender_data["milestones"]:
            milestone.pop("relatedLot", None)
        with open(TARGET_DIR + "multiple_lots_tutorial/tender-post-attempt-json-data.http", "w") as self.app.file_obj:
            response = self.app.post_json("/tenders?opt_pretty=1", {"data": tender_data, "config": self.initial_config})
            self.assertEqual(response.status, "201 Created")

        tender = response.json["data"]
        tender_id = self.tender_id = tender["id"]
        owner_token = self.tender_token = response.json["access"]["token"]

        # add lots
        with open(TARGET_DIR + "multiple_lots_tutorial/tender-add-lot.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/tenders/{}/lots?acc_token={}".format(tender_id, owner_token), {"data": test_lots[0]}
            )
            self.assertEqual(response.status, "201 Created")
            lot_id1 = response.json["data"]["id"]

        # add relatedLot for item
        items = deepcopy(tender["items"])
        items[0]["relatedLot"] = lot_id1
        with open(TARGET_DIR + "multiple_lots_tutorial/tender-add-relatedLot-to-item.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/tenders/{}?acc_token={}".format(tender_id, owner_token), {"data": {"items": items}}
            )
            self.assertEqual(response.status, "200 OK")

        with open(TARGET_DIR + "multiple_lots_tutorial/activating-tender.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                f"/tenders/{self.tender_id}?acc_token={owner_token}", {"data": {"status": "active"}}
            )
            self.assertEqual(response.status, "200 OK")

        while True:
            with open(TARGET_DIR + "multiple_lots_tutorial/tender-listing-no-auth.http", "w") as self.app.file_obj:
                self.app.authorization = None
                response = self.app.get(request_path)
                self.assertEqual(response.status, "200 OK")
                if len(response.json["data"]):
                    break

        with open(TARGET_DIR + "multiple_lots_tutorial/tender-view.http", "w") as self.app.file_obj:
            response = self.app.get("/tenders/{}".format(tender["id"]))
            self.assertEqual(response.status, "200 OK")

        #### Adding supplier information
        self.app.authorization = ("Basic", ("broker", ""))
        suspplier_loc = deepcopy({"data": award_negotiation})
        suspplier_loc["data"]["lotID"] = lot_id1
        with open(TARGET_DIR + "multiple_lots_tutorial/tender-award.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/tenders/{}/awards?acc_token={}".format(tender_id, owner_token), suspplier_loc
            )
            self.assertEqual(response.status, "201 Created")
        self.award_id = response.json["data"]["id"]

        #### Award confirmation

        self.add_sign_doc(self.tender_id, owner_token, docs_url=f"/awards/{self.award_id}/documents")
        with (
            patch_market_product(product_data),
            open(TARGET_DIR + "multiple_lots_tutorial/tender-award-approve.http", "w") as self.app.file_obj,
        ):
            response = self.app.patch_json(
                "/tenders/{}/awards/{}?acc_token={}".format(self.tender_id, self.award_id, owner_token),
                {"data": {"status": "active", "qualified": True}},
            )
            self.assertEqual(response.status, "200 OK")

    def test_docs_items_unit_value(self):
        # items.unit.value validation for tender with VAT excluded value (CS-22553)
        self.app.authorization = ("Basic", ("broker", ""))

        data = deepcopy(self.initial_data)
        data.pop("lots", None)
        for item in data["items"]:
            item.pop("relatedLot", None)
        for milestone in data.get("milestones", []):
            milestone.pop("relatedLot", None)
        data["items"][0]["quantity"] = 5
        data["items"][0]["unit"]["value"] = {"amount": 90000, "currency": "UAH", "valueAddedTaxIncluded": False}

        # 5 * 90000 is not equal to tender.value.amount
        with open(TARGET_DIR + "tutorial/create-tender-negotiation-unit-value-invalid.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/tenders?opt_pretty=1", {"data": data, "config": self.initial_config}, status=422
            )
            self.assertEqual(
                response.json["errors"],
                [
                    {
                        "location": "body",
                        "name": "items",
                        "description": "Total amount of unit values should be equal tender.value.amount "
                        "if VAT is not included in tender",
                    }
                ],
            )

        data["items"][0]["unit"]["value"]["amount"] = 100000
        with open(TARGET_DIR + "tutorial/create-tender-negotiation-unit-value.http", "w") as self.app.file_obj:
            response = self.app.post_json("/tenders?opt_pretty=1", {"data": data, "config": self.initial_config})
            self.assertEqual(response.status, "201 Created")

    def test_docs_items_unit_value_with_lots(self):
        # items.unit.value is summed up within each lot separately (CS-22553)
        self.app.authorization = ("Basic", ("broker", ""))

        first_lot_id, second_lot_id = uuid4().hex, uuid4().hex
        data = deepcopy(self.initial_data)
        data["lots"] = [
            {
                "id": first_lot_id,
                "title": "Лот №1",
                "description": "Опис Лот №1",
                "value": {"amount": 300000, "currency": "UAH", "valueAddedTaxIncluded": False},
            },
            {
                "id": second_lot_id,
                "title": "Лот №2",
                "description": "Опис Лот №2",
                "value": {"amount": 200000, "currency": "UAH", "valueAddedTaxIncluded": False},
            },
        ]
        first_item = deepcopy(data["items"][0])
        first_item["relatedLot"] = first_lot_id
        first_item["quantity"] = 5
        first_item["unit"]["value"] = {"amount": 60000, "currency": "UAH", "valueAddedTaxIncluded": False}
        second_item = deepcopy(data["items"][0])
        second_item["relatedLot"] = second_lot_id
        second_item["quantity"] = 2
        second_item["unit"]["value"] = {"amount": 100000, "currency": "UAH", "valueAddedTaxIncluded": False}
        data["items"] = [first_item, second_item]
        for milestone in data.get("milestones", []):
            milestone["relatedLot"] = first_lot_id

        # 5 * 60000 is equal to the first lot value, 2 * 100000 is equal to the second lot value
        with open(
            TARGET_DIR + "multiple_lots_tutorial/tender-post-attempt-json-data-unit-value.http", "w"
        ) as self.app.file_obj:
            response = self.app.post_json("/tenders?opt_pretty=1", {"data": data, "config": self.initial_config})
            self.assertEqual(response.status, "201 Created")

        tender = response.json["data"]
        owner_token = response.json["access"]["token"]

        lot_amount_error = [
            {
                "location": "body",
                "name": "items",
                "description": "Total amount of unit values should be equal lot.value.amount "
                "if VAT is not included in lot",
            }
        ]

        # the sum of the first lot items is not compensated by the second lot items
        items = deepcopy(tender["items"])
        items[0]["unit"]["value"]["amount"] = 50000
        items[1]["unit"]["value"]["amount"] = 125000
        with open(
            TARGET_DIR + "multiple_lots_tutorial/tender-patch-items-unit-value-invalid.http", "w"
        ) as self.app.file_obj:
            response = self.app.patch_json(
                "/tenders/{}?acc_token={}".format(tender["id"], owner_token),
                {"data": {"items": items}},
                status=422,
            )
            self.assertEqual(response.json["errors"], lot_amount_error)

        # the first lot can be fixed on its own
        items = deepcopy(tender["items"])
        items[0]["quantity"] = 3
        items[0]["unit"]["value"]["amount"] = 100000
        with open(TARGET_DIR + "multiple_lots_tutorial/tender-patch-items-unit-value.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/tenders/{}?acc_token={}".format(tender["id"], owner_token), {"data": {"items": items}}
            )
            self.assertEqual(response.status, "200 OK")
            self.assertEqual(response.json["data"]["items"][0]["unit"]["value"]["amount"], 100000)


class TenderNegotiationQuickLimitedResourceTest(TenderLimitedResourceTestBase):
    initial_data = test_tender_negotiation_quick_data
    initial_config = test_tender_negotiation_quick_config
    initial_lots = deepcopy(test_lots[:1])

    def test_docs_config_negotiation_quick_csv(self):
        self.write_config_pmt_csv(
            pmt="negotiation.quick",
            file_path=TARGET_CSV_DIR + "config-negotiation-quick.csv",
        )

    def test_docs_allowed_kind_csv_negotiation_quick(self):
        self.write_allowed_kind_csv(
            pmt="negotiation.quick",
            file_path=TARGET_CSV_DIR + "kind-negotiation-quick.csv",
        )

    def test_docs(self):
        #### Creating tender for negotiation/reporting procedure

        self.app.authorization = ("Basic", ("broker", ""))

        with open(
            TARGET_DIR + "tutorial/create-tender-negotiation-quick-procuringEntity.http", "w"
        ) as self.app.file_obj:
            response = self.app.post_json(
                "/tenders?opt_pretty=1", {"data": self.initial_data, "config": self.initial_config}
            )
            self.assertEqual(response.status, "201 Created")

        tender = response.json["data"]
        self.tender_id = tender["id"]
        owner_token = self.tender_token = response.json["access"]["token"]

        with open(TARGET_DIR + "tutorial/activating-negotiation-quick-tender.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                f"/tenders/{self.tender_id}?acc_token={owner_token}", {"data": {"status": "active"}}
            )
            self.assertEqual(response.status, "200 OK")

        #### Adding supplier information

        award_negotiation["lotID"] = self.initial_lots[0]["id"]
        with open(TARGET_DIR + "tutorial/tender-negotiation-quick-award.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/tenders/{}/awards?acc_token={}".format(self.tender_id, owner_token), {"data": award_negotiation}
            )
            self.assertEqual(response.status, "201 Created")
        self.award_id = response.json["data"]["id"]

        #### Award confirmation

        self.add_sign_doc(self.tender_id, owner_token, docs_url=f"/awards/{self.award_id}/documents")
        with open(TARGET_DIR + "tutorial/tender-negotiation-quick-award-approve.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/tenders/{}/awards/{}?acc_token={}".format(self.tender_id, self.award_id, owner_token),
                {"data": {"status": "active", "qualified": True}},
            )
            self.assertEqual(response.status, "200 OK")
