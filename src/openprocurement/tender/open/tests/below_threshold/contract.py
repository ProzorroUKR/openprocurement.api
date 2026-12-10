import unittest
from copy import deepcopy
from uuid import uuid4

from openprocurement.api.tests.base import snitch, with_kind_details
from openprocurement.tender.core.constants import CRITERION_TECHNICAL_FEATURES
from openprocurement.tender.open.tests.below_threshold.base import (
    TenderContentWebTest,
    test_tender_below_bids,
    test_tender_below_data,
    test_tender_below_lots,
    test_tender_below_multi_buyers_data,
    test_tender_below_supplier,
)
from openprocurement.tender.open.tests.below_threshold.contract_blanks import (  # TenderContractResourceTest; Tender2LotContractResourceTest; TenderContractDocumentResourceTest; Tender2LotContractDocumentResourceTest; Econtract
    cancelling_award_contract_sync,
    contract_buyer_kind_details,
    create_contract_item_attributes,
    create_tender_contract,
    patch_active_contract_item_derived_fields,
    patch_active_contract_item_product,
    patch_active_contract_split_item_derived_fields,
    patch_contract_multi_items_unit_value,
    patch_contract_single_item_unit_value,
    patch_contract_single_item_unit_value_round,
    patch_contract_single_item_unit_value_with_status,
    patch_multiple_contracts_in_contracting,
    patch_tender_contract,
    patch_tender_contract_rationale_simple,
    patch_tender_contract_value,
    patch_tender_contract_value_vat_not_included,
    patch_tender_multi_contracts,
    patch_tender_multi_contracts_cancelled,
    patch_tender_multi_contracts_cancelled_validate_amount,
    patch_tender_multi_contracts_cancelled_with_one_activated,
)


class TenderEcontractResourceTestMixin:
    test_cancelling_award_contract_sync = snitch(cancelling_award_contract_sync)

    def activate_contract(self, contract_id, status=200):
        # prepare contract for activating
        doc = self.mongodb.tenders.get(self.tender_id)
        for i in doc.get("awards", []):
            if "complaintPeriod" in i:
                i["complaintPeriod"]["endDate"] = i["complaintPeriod"]["startDate"]
        self.mongodb.tenders.save(doc)

        response = self.app.put_json(
            f"/contracts/{contract_id}/buyer/signer_info?acc_token={self.tender_token}",
            {
                "data": {
                    "name": "Test Testovich",
                    "telephone": "+380950000000",
                    "email": "example@email.com",
                    "iban": "1" * 15,
                    "authorizedBy": "документ який дозволяє",
                    "position": "статус",
                }
            },
        )
        self.assertEqual(response.status, "200 OK")
        self.assertEqual(response.content_type, "application/json")

        response = self.app.put_json(
            f"/contracts/{contract_id}/suppliers/signer_info?acc_token={self.bid_token}",
            {
                "data": {
                    "name": "Test Testovich",
                    "telephone": "+380950000000",
                    "email": "example@email.com",
                    "iban": "1" * 15,
                    "authorizedBy": "документ який дозволяє",
                    "position": "статус",
                }
            },
        )
        self.assertEqual(response.status, "200 OK")
        self.assertEqual(response.content_type, "application/json")

        response = self.app.patch_json(
            f"/contracts/{contract_id}?acc_token={self.tender_token}",
            {
                "data": {
                    "status": "active",
                    "contractNumber": "123",
                    "period": {
                        "startDate": "2023-03-18T18:47:47.155143+02:00",
                        "endDate": "2023-05-18T18:47:47.155143+02:00",
                    },
                }
            },
            status=status,
        )
        return response


class TenderEContractMultiBuyersResourceTestMixin:
    test_patch_multiple_contracts_in_contracting = snitch(patch_multiple_contracts_in_contracting)


class CreateActiveAwardMixin:
    def create_award(self):
        auth = self.app.authorization
        self.app.authorization = ("Basic", ("token", ""))
        response = self.app.post_json(
            f"/tenders/{self.tender_id}/awards",
            {
                "data": {
                    "suppliers": [test_tender_below_supplier],
                    "status": "pending",
                    "bid_id": self.initial_bids[0]["id"],
                    "value": self.initial_bids[0].get("value") or self.initial_bids[0].get("lotValues")[0].get("value"),
                }
            },
        )
        self.app.authorization = auth
        award = response.json["data"]
        self.award_id = award["id"]
        self.award_value = award["value"]
        self.award_suppliers = award["suppliers"]

        self.add_sign_doc(self.tender_id, self.tender_token, docs_url=f"/awards/{self.award_id}/documents")
        response = self.app.patch_json(
            f"/tenders/{self.tender_id}/awards/{self.award_id}?acc_token={self.tender_token}",
            {"data": {"status": "active", "qualified": True}},
        )

        response = self.app.get(f"/tenders/{self.tender_id}")
        self.contracts_ids = [i["id"] for i in response.json["data"].get("contracts", "")]
        self.bid_token = self.initial_bids_tokens[award["bid_id"]]


class ItemCriterionMixin:
    item_product = "655360-30230000-889652-40000777"
    item_category = "655360-30230000-889652"

    def inject_item_criterion(self, source, responses_on):
        tender = self.mongodb.tenders.get(self.tender_id)
        item = tender["items"][0]

        self.item_requirement = {
            "id": uuid4().hex,
            "title": "Колір",
            "dataType": "string",
            "status": "active",
            "unit": {"name": "штука", "code": "H87"},
        }
        self.item_criterion = {
            "id": uuid4().hex,
            "title": "Технічні, якісні та кількісні характеристики предмета закупівлі",
            "source": source,
            "relatesTo": "item",
            "relatedItem": item["id"],
            "classification": {"scheme": "LAW922", "id": CRITERION_TECHNICAL_FEATURES},
            "requirementGroups": [{"id": uuid4().hex, "requirements": [self.item_requirement]}],
        }
        tender["criteria"] = tender.get("criteria", []) + [self.item_criterion]

        item["category"] = self.item_category

        responses = [
            {
                "id": uuid4().hex,
                "requirement": {"id": self.item_requirement["id"]},
                "value": "червоний",
            }
        ]
        bid = tender["bids"][0]
        bid["items"] = [{**deepcopy(item), "product": self.item_product}]
        if responses_on == "bid":
            bid["requirementResponses"] = responses
        else:
            for award in tender.get("awards", []):
                award["requirementResponses"] = responses

        self.mongodb.tenders.save(tender, insert=False)

    def assert_item_attributes(self, contract_id):
        item = self.app.get(f"/contracts/{contract_id}").json["data"]["items"][0]
        self.assertEqual(
            item["attributes"],
            [
                {
                    "name": self.item_requirement["title"],
                    "unit": self.item_requirement["unit"],
                    "value": "червоний",
                }
            ],
        )
        self.assertEqual(item["product"], self.item_product)
        self.assertEqual(item["category"], self.item_category)


class TenderContractItemAttributesTest(
    TenderContentWebTest, CreateActiveAwardMixin, ItemCriterionMixin, TenderEcontractResourceTestMixin
):
    initial_status = "active.qualification"
    initial_bids = test_tender_below_bids

    def setUp(self):
        super().setUp()
        self.inject_item_criterion(source="tenderer", responses_on="bid")
        self.create_award()

    test_create_contract_item_attributes = snitch(create_contract_item_attributes)
    test_patch_active_contract_item_product = snitch(patch_active_contract_item_product)
    test_patch_active_contract_item_derived_fields = snitch(patch_active_contract_item_derived_fields)
    test_patch_active_contract_split_item_derived_fields = snitch(patch_active_contract_split_item_derived_fields)


class TenderContractAwardItemAttributesTest(TenderContentWebTest, ItemCriterionMixin):
    initial_status = "active.qualification"
    initial_bids = test_tender_below_bids

    def setUp(self):
        super().setUp()

        auth = self.app.authorization
        self.app.authorization = ("Basic", ("token", ""))
        response = self.app.post_json(
            f"/tenders/{self.tender_id}/awards",
            {
                "data": {
                    "suppliers": [test_tender_below_supplier],
                    "status": "pending",
                    "bid_id": self.initial_bids[0]["id"],
                    "value": self.initial_bids[0].get("value"),
                }
            },
        )
        self.app.authorization = auth
        self.award_id = response.json["data"]["id"]

        self.inject_item_criterion(source="procuringEntity", responses_on="award")

        self.add_sign_doc(self.tender_id, self.tender_token, docs_url=f"/awards/{self.award_id}/documents")
        self.app.patch_json(
            f"/tenders/{self.tender_id}/awards/{self.award_id}?acc_token={self.tender_token}",
            {"data": {"status": "active", "qualified": True}},
        )
        response = self.app.get(f"/tenders/{self.tender_id}")
        self.contracts_ids = [i["id"] for i in response.json["data"].get("contracts", "")]

    test_create_contract_item_attributes = snitch(create_contract_item_attributes)


class TenderContractResourceTest(TenderContentWebTest, CreateActiveAwardMixin, TenderEcontractResourceTestMixin):
    initial_status = "active.qualification"
    initial_bids = test_tender_below_bids

    def setUp(self):
        super().setUp()
        self.create_award()

    test_create_tender_contract = snitch(create_tender_contract)
    test_patch_tender_contract = snitch(patch_tender_contract)
    test_patch_tender_contract_rationale_simple = snitch(patch_tender_contract_rationale_simple)
    test_patch_tender_contract_value = snitch(patch_tender_contract_value)
    test_patch_contract_single_item_unit_value = snitch(patch_contract_single_item_unit_value)
    test_patch_contract_single_item_unit_value_with_status = snitch(patch_contract_single_item_unit_value_with_status)
    test_patch_contract_single_item_unit_value_round = snitch(patch_contract_single_item_unit_value_round)
    test_patch_contract_multi_items_unit_value = snitch(patch_contract_multi_items_unit_value)
    # the tender procuringEntity has only kind
    test_contract_buyer_kind_details = snitch(contract_buyer_kind_details)


class TenderContractKindDetailsResourceTest(TenderContentWebTest, CreateActiveAwardMixin):
    initial_data = with_kind_details(test_tender_below_data)
    initial_status = "active.qualification"
    initial_bids = test_tender_below_bids

    def setUp(self):
        super().setUp()
        self.create_award()

    test_contract_buyer_kind_details = snitch(contract_buyer_kind_details)


class TenderContractVATNotIncludedResourceTest(TenderContentWebTest):
    initial_status = "active.qualification"
    initial_bids = test_tender_below_bids

    def create_award(self):
        auth = self.app.authorization
        self.app.authorization = ("Basic", ("token", ""))
        response = self.app.post_json(
            f"/tenders/{self.tender_id}/awards",
            {
                "data": {
                    "suppliers": [test_tender_below_supplier],
                    "status": "pending",
                    "bid_id": self.initial_bids[0]["id"],
                    "items": self.initial_data["items"],
                    "value": {
                        "amount": self.initial_data["value"]["amount"],
                        "currency": self.initial_data["value"]["currency"],
                        "valueAddedTaxIncluded": False,
                    },
                }
            },
        )
        self.app.authorization = auth
        award = response.json["data"]
        self.award_id = award["id"]
        self.add_sign_doc(self.tender_id, self.tender_token, docs_url=f"/awards/{self.award_id}/documents")
        self.app.patch_json(
            f"/tenders/{self.tender_id}/awards/{self.award_id}?acc_token={self.tender_token}",
            {"data": {"status": "active", "qualified": True}},
        )
        response = self.app.get(f"/tenders/{self.tender_id}")
        self.contracts_ids = [i["id"] for i in response.json["data"].get("contracts", "")]
        self.bid_token = self.initial_bids_tokens[award["bid_id"]]

    def setUp(self):
        super().setUp()
        self.create_award()

    test_patch_tender_contract_value_vat_not_included = snitch(patch_tender_contract_value_vat_not_included)


class TenderContractMultiBuyersResourceTest(TenderContentWebTest):
    initial_status = "active.qualification"
    initial_bids = test_tender_below_bids
    initial_data = test_tender_below_multi_buyers_data

    def setUp(self):
        super().setUp()
        TenderContractResourceTest.create_award(self)

    test_patch_tender_multi_contracts = snitch(patch_tender_multi_contracts)
    test_patch_tender_multi_contracts_cancelled = snitch(patch_tender_multi_contracts_cancelled)
    test_patch_tender_multi_contracts_cancelled_with_one_activated = snitch(
        patch_tender_multi_contracts_cancelled_with_one_activated
    )
    test_patch_tender_multi_contracts_cancelled_validate_amount = snitch(
        patch_tender_multi_contracts_cancelled_validate_amount
    )


class TenderLotContractMultiBuyersResourceTest(TenderContentWebTest):
    initial_status = "active.qualification"
    initial_data = test_tender_below_multi_buyers_data
    initial_bids = test_tender_below_bids
    initial_lots = test_tender_below_lots

    def setUp(self):
        super().setUp()
        # Create award

        auth = self.app.authorization
        self.app.authorization = ("Basic", ("token", ""))
        response = self.app.post_json(
            f"/tenders/{self.tender_id}/awards",
            {
                "data": {
                    "suppliers": [test_tender_below_supplier],
                    "status": "pending",
                    "bid_id": self.initial_bids[0]["id"],
                    "lotID": self.initial_lots[0]["id"],
                    "value": self.initial_data["value"],
                }
            },
        )
        award = response.json["data"]
        self.award_id = award["id"]
        self.app.authorization = auth
        self.add_sign_doc(self.tender_id, self.tender_token, docs_url=f"/awards/{self.award_id}/documents")
        self.app.patch_json(
            f"/tenders/{self.tender_id}/awards/{self.award_id}?acc_token={self.tender_token}",
            {"data": {"status": "active", "qualified": True}},
        )
        self.bid_token = self.initial_bids_tokens[award["bid_id"]]

    test_patch_lot_tender_multi_contracts = snitch(patch_tender_multi_contracts)


class TenderEContractMultiBuyersResourceTest(
    TenderContentWebTest,
    CreateActiveAwardMixin,
    TenderEContractMultiBuyersResourceTestMixin,
):
    initial_status = "active.qualification"
    initial_bids = test_tender_below_bids
    initial_data = test_tender_below_multi_buyers_data

    def setUp(self):
        super().setUp()
        self.create_award()


def suite():
    suite = unittest.TestSuite()
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderContractResourceTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderContractVATNotIncludedResourceTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderContractMultiBuyersResourceTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderLotContractMultiBuyersResourceTest))
    return suite


if __name__ == "__main__":
    unittest.main(defaultTest="suite")
