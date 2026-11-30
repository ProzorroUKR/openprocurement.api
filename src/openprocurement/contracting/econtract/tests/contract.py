import unittest

from parameterized import parameterized

from openprocurement.api.tests.base import snitch
from openprocurement.contracting.core.tests.base import BaseContractTest
from openprocurement.contracting.core.tests.contract_blanks import (
    cancel_tender_award,
    contract_guarantee_deposit,
    contract_guarantee_guarantor,
    contract_tender_fields,
    contract_tender_without_main_procurement_category,
    create_contract_transfer_token,
    empty_listing,
    get_contract,
    listing,
    listing_changes,
    not_found,
    put_transaction_to_contract,
)
from openprocurement.contracting.econtract.tests.base import (
    BaseEContractContentWebTest,
    BaseEContractWebTest,
)
from openprocurement.contracting.econtract.tests.contract_blanks import (
    change_contract_milestones,
    change_contract_milestones_params,
    contract_cancellation_via_award,
    post_new_version_of_contract,
    post_new_version_of_contract_remove_field,
    post_new_version_of_contract_tender_fields,
    post_new_version_of_contract_test_mode,
    post_new_version_of_restricted_contract,
)
from openprocurement.contracting.econtract.tests.data import test_econtract_data


class ContractListingTests(BaseContractTest):
    initial_auth = ("Basic", ("broker", ""))
    initial_contract_data = test_econtract_data

    test_empty_listing = snitch(empty_listing)
    test_listing = snitch(listing)
    test_listing_changes = snitch(listing_changes)


class ContractResourceTest(BaseEContractContentWebTest):
    test_get_contract = snitch(get_contract)
    test_not_found = snitch(not_found)
    test_create_contract_transfer_token = snitch(create_contract_transfer_token)
    test_contract_tender_fields = snitch(contract_tender_fields)


class EContractTenderFieldsTest(BaseEContractWebTest):
    """Award is created in setUp, the contract is created inside the test."""

    def setUp(self):
        BaseContractTest.setUp(self)

    test_contract_tender_without_main_procurement_category = snitch(contract_tender_without_main_procurement_category)
    test_contract_guarantee_guarantor = snitch(contract_guarantee_guarantor)
    test_contract_guarantee_deposit = snitch(contract_guarantee_deposit)


class ContractResource4BrokersTest(BaseEContractContentWebTest):
    test_cancel_tender_award = snitch(cancel_tender_award)
    test_put_transaction_to_contract = snitch(put_transaction_to_contract)
    test_post_new_version_of_contract = snitch(post_new_version_of_contract)
    test_post_new_version_of_contract_test_mode = snitch(post_new_version_of_contract_test_mode)
    test_post_new_version_of_contract_remove_field = snitch(post_new_version_of_contract_remove_field)
    test_post_new_version_of_contract_tender_fields = snitch(post_new_version_of_contract_tender_fields)
    test_post_new_version_of_restricted_contract = snitch(post_new_version_of_restricted_contract)
    test_contract_cancellation_via_award = snitch(contract_cancellation_via_award)

    test_change_contract_milestones = parameterized.expand(change_contract_milestones_params)(
        snitch(change_contract_milestones)
    )


class ContractActiveResource4BrokersTest(BaseEContractContentWebTest):
    initial_contract_status = "active"

    # TODO: add these tests after amountPaid will be added on PATCH or via change
    # test_patch_tender_contract_identical = snitch(patch_tender_contract_identical)
    # test_patch_tender_contract_single_request = snitch(patch_tender_contract_single_request)
    # test_patch_tender_contract_without_value = snitch(patch_tender_contract_without_value)
    # test_patch_tender_contract_amount_paid_zero = snitch(patch_tender_contract_amount_paid_zero)


def suite():
    suite = unittest.TestSuite()
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(ContractResourceTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(ContractResource4BrokersTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(ContractActiveResource4BrokersTest))
    return suite


if __name__ == "__main__":
    unittest.main(defaultTest="suite")
