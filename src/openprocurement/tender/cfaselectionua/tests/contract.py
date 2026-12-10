import unittest
from datetime import timedelta
from unittest.mock import patch

from openprocurement.api.tests.base import snitch
from openprocurement.api.utils import calculate_date, get_now
from openprocurement.tender.cfaselectionua.tests.base import (
    TenderContentWebTest,
    test_tender_cfaselectionua_bids,
    test_tender_cfaselectionua_data_with_milestones,
    test_tender_cfaselectionua_lots,
    test_tender_cfaselectionua_multi_buyers_data,
)
from openprocurement.tender.cfaselectionua.tests.contract_blanks import (  # TenderContractResourceTest; Tender2LotContractResourceTest; TenderContractDocumentResourceTest; Tender2LotContractDocumentResourceTest
    lot2_patch_tender_contract,
    patch_contract_single_item_unit_value,
    patch_tender_contract,
)
from openprocurement.tender.open.tests.below_threshold.contract import (
    TenderEContractMultiBuyersResourceTestMixin,
    TenderEcontractResourceTestMixin,
)
from openprocurement.tender.open.tests.below_threshold.contract_blanks import (
    create_tender_contract,
    patch_tender_contract_value,
    patch_tender_contract_value_vat_not_included,
    patch_tender_multi_contracts,
    patch_tender_multi_contracts_cancelled,
    patch_tender_multi_contracts_cancelled_validate_amount,
    patch_tender_multi_contracts_cancelled_with_one_activated,
)


class CreateActiveAwardMixin:
    def create_award(self):
        # the award of the auction winner (the tender is in the qualification)
        response = self.app.get(f"/tenders/{self.tender_id}/awards")
        award = [i for i in response.json["data"] if i["status"] == "pending"][0]
        self.award_id = award["id"]
        self.award_value = award["value"]
        self.award_suppliers = award["suppliers"]
        self.add_sign_doc(self.tender_id, self.tender_token, docs_url=f"/awards/{self.award_id}/documents")
        self.app.patch_json(
            f"/tenders/{self.tender_id}/awards/{self.award_id}?acc_token={self.tender_token}",
            {"data": {"status": "active", "qualified": True}},
        )

        response = self.app.get(f"/tenders/{self.tender_id}")
        self.contracts_ids = [i["id"] for i in response.json["data"]["contracts"]]
        self.bid_token = self.initial_bids_tokens[award["bid_id"]]


@patch(
    "openprocurement.tender.core.procedure.state.award.AWARD_NOTICE_DOC_REQUIRED_FROM",
    calculate_date(get_now(), timedelta(days=1)),
)
class TenderContractResourceTest(TenderContentWebTest, TenderEcontractResourceTestMixin):
    def setUp(self):
        super().setUp()
        response = self.app.get(f"/tenders/{self.tender_id}")
        self.contracts_ids = [i["id"] for i in response.json["data"]["contracts"]]

    initial_data = test_tender_cfaselectionua_data_with_milestones
    initial_status = "active.awarded"
    initial_bids = test_tender_cfaselectionua_bids
    initial_lots = test_tender_cfaselectionua_lots

    test_create_tender_contract = snitch(create_tender_contract)
    test_patch_tender_contract = snitch(patch_tender_contract)
    test_patch_tender_contract_value = snitch(patch_tender_contract_value)
    test_patch_contract_single_item_unit_value = snitch(patch_contract_single_item_unit_value)


class TenderContractVATNotIncludedResourceTest(TenderContentWebTest, CreateActiveAwardMixin):
    # (the unit prices of the agreement and the bids are without VAT)
    initial_status = "active.awarded"
    initial_bids = test_tender_cfaselectionua_bids
    initial_lots = test_tender_cfaselectionua_lots

    def setUp(self):
        super().setUp()
        response = self.app.get(f"/tenders/{self.tender_id}")
        self.contracts_ids = [i["id"] for i in response.json["data"]["contracts"]]

    test_patch_tender_contract_value_vat_not_included = snitch(patch_tender_contract_value_vat_not_included)


@unittest.skip("Skip multi-lots tests")
class Tender2LotContractResourceTest(TenderContentWebTest, CreateActiveAwardMixin):
    initial_status = "active.qualification"
    initial_bids = test_tender_cfaselectionua_bids
    initial_lots = 2 * test_tender_cfaselectionua_lots

    def setUp(self):
        super().setUp()
        # Create award
        self.create_award()

    test_lot2_patch_tender_contract = snitch(lot2_patch_tender_contract)


class TenderContractMultiBuyersResourceTest(TenderContentWebTest, CreateActiveAwardMixin):
    initial_status = "active.qualification"
    initial_bids = test_tender_cfaselectionua_bids
    initial_lots = test_tender_cfaselectionua_lots
    initial_data = test_tender_cfaselectionua_multi_buyers_data

    def setUp(self):
        super().setUp()
        self.create_award()

    test_patch_tender_multi_contracts = snitch(patch_tender_multi_contracts)
    test_patch_tender_multi_contracts_cancelled = snitch(patch_tender_multi_contracts_cancelled)
    test_patch_tender_multi_contracts_cancelled_with_one_activated = snitch(
        patch_tender_multi_contracts_cancelled_with_one_activated
    )
    test_patch_tender_multi_contracts_cancelled_validate_amount = snitch(
        patch_tender_multi_contracts_cancelled_validate_amount
    )


class TenderEContractResourceTest(TenderContentWebTest, CreateActiveAwardMixin, TenderEcontractResourceTestMixin):
    initial_status = "active.qualification"
    initial_bids = test_tender_cfaselectionua_bids
    initial_lots = test_tender_cfaselectionua_lots

    def setUp(self):
        super().setUp()
        self.create_award()


class TenderEContractMultiBuyersResourceTest(
    TenderContentWebTest,
    CreateActiveAwardMixin,
    TenderEContractMultiBuyersResourceTestMixin,
):
    initial_status = "active.qualification"
    initial_bids = test_tender_cfaselectionua_bids
    initial_lots = test_tender_cfaselectionua_lots
    initial_data = test_tender_cfaselectionua_multi_buyers_data

    def setUp(self):
        super().setUp()
        self.create_award()


def suite():
    suite = unittest.TestSuite()
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderContractResourceTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderContractVATNotIncludedResourceTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderEContractResourceTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderEContractMultiBuyersResourceTest))
    return suite


if __name__ == "__main__":
    unittest.main(defaultTest="suite")
