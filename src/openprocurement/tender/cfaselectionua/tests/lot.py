import unittest
from copy import deepcopy
from datetime import timedelta

from openprocurement.api.tests.base import snitch
from openprocurement.api.constants_env import EST_VALUE_VAT_NOT_INCLUDED_VALIDATION_FROM
from openprocurement.tender.cfaselectionua.tests.base import (
    BaseTenderWebTest,
    TenderContentWebTest,
    test_tender_cfaselectionua_agreement,
    test_tender_cfaselectionua_lots,
)
from openprocurement.tender.cfaselectionua.tests.lot_blanks import (
    create_tender_bid_invalid,
    create_tender_bid_invalid_feature,
    create_tender_lot_invalid,
    get_tender_lot,
    get_tender_lots,
    patch_lot_guarantee_on_active_enquiries,
    patch_lot_vat_inherited_from_root_tender,
    patch_tender_bid,
    patch_tender_currency,
    patch_tender_lot,
    patch_tender_lot_invalid,
    patch_tender_vat,
    proc_1lot_0bid,
    proc_1lot_1bid,
    proc_1lot_2bid,
    tender_features_invalid,
    tender_lot_document,
    tender_lot_guarantee,
    tender_value,
)


class TenderLotResourceTestMixin:
    test_create_tender_lot_invalid = snitch(create_tender_lot_invalid)
    # test_create_tender_lot = snitch(create_tender_lot)
    test_patch_tender_lot = snitch(patch_tender_lot)
    test_patch_tender_lot_invalid = snitch(patch_tender_lot_invalid)
    # test_delete_tender_lot = snitch(delete_tender_lot)


class TenderLotValueTestMixin:
    test_patch_tender_currency = snitch(patch_tender_currency)
    test_patch_tender_vat = snitch(patch_tender_vat)
    test_tender_lot_guarantee = snitch(tender_lot_guarantee)


class TenderLotFeatureResourceTestMixin:
    test_tender_value = snitch(tender_value)
    test_tender_features_invalid = snitch(tender_features_invalid)
    test_tender_lot_document = snitch(tender_lot_document)


class TenderLotProcessTestMixin:
    test_proc_1lot_0bid = snitch(proc_1lot_0bid)
    # test_proc_2lot_0bid = snitch(proc_2lot_0bid)
    # test_proc_2lot_2can = snitch(proc_2lot_2can)


class TenderLotResourceTest(TenderContentWebTest, TenderLotResourceTestMixin):
    initial_status = "active.enquiries"
    initial_lots = test_tender_cfaselectionua_lots
    test_lots_data = test_tender_cfaselectionua_lots

    test_get_tender_lot = snitch(get_tender_lot)
    test_get_tender_lots = snitch(get_tender_lots)
    test_patch_lot_guarantee_on_active_enquiries = snitch(patch_lot_guarantee_on_active_enquiries)


@unittest.skip("Skip multi-lots tests")
class TenderLotFeatureResourceTest(TenderContentWebTest, TenderLotFeatureResourceTestMixin):
    initial_status = "active.enquiries"
    initial_lots = 2 * test_tender_cfaselectionua_lots
    invalid_feature_value = 0.5
    max_feature_value = 0.3
    sum_of_max_value_of_all_features = 0.3


class TenderLotBidResourceTest(TenderContentWebTest):
    initial_status = "active.tendering"
    initial_lots = test_tender_cfaselectionua_lots

    test_create_tender_bid_invalid = snitch(create_tender_bid_invalid)
    test_patch_tender_bid = snitch(patch_tender_bid)


@unittest.skip("Skip multi-lots tests")
class TenderLotFeatureBidResourceTest(TenderContentWebTest):
    initial_status = "active.enquiries"
    initial_lots = test_tender_cfaselectionua_lots

    def setUp(self):
        super().setUp()
        self.lot_id = self.initial_lots[0]["id"]
        response = self.app.patch_json(
            "/tenders/{}?acc_token={}".format(self.tender_id, self.tender_token),
            {
                "data": {
                    "items": [{"relatedLot": self.lot_id, "id": "1"}],
                    "features": [
                        {
                            "code": "code_item",
                            "featureOf": "item",
                            "relatedItem": "1",
                            "title": "item feature",
                            "enum": [{"value": 0.01, "title": "good"}, {"value": 0.02, "title": "best"}],
                        },
                        {
                            "code": "code_lot",
                            "featureOf": "lot",
                            "relatedItem": self.lot_id,
                            "title": "lot feature",
                            "enum": [{"value": 0.01, "title": "good"}, {"value": 0.02, "title": "best"}],
                        },
                        {
                            "code": "code_tenderer",
                            "featureOf": "tenderer",
                            "title": "tenderer feature",
                            "enum": [{"value": 0.01, "title": "good"}, {"value": 0.02, "title": "best"}],
                        },
                    ],
                }
            },
        )
        self.assertEqual(response.status, "200 OK")
        self.assertEqual(response.content_type, "application/json")
        self.assertEqual(response.json["data"]["items"][0]["relatedLot"], self.lot_id)
        self.set_status("active.tendering")

    test_create_tender_bid_invalid_feature = snitch(create_tender_bid_invalid_feature)
    # test_create_tender_bid_feature = snitch(create_tender_bid_feature)


class TenderLotProcessTest(BaseTenderWebTest, TenderLotProcessTestMixin):
    # initial_status = 'active.enquiries'
    test_lots_data = test_tender_cfaselectionua_lots
    # the tests create the lots of the tender by the API
    lots_required = False
    initial_lots = test_tender_cfaselectionua_lots
    days_till_auction_starts = 10

    test_proc_1lot_1bid = snitch(proc_1lot_1bid)
    test_proc_1lot_2bid = snitch(proc_1lot_2bid)
    # test_proc_2lot_2bid_0com_1can_before_auction = snitch(proc_2lot_2bid_0com_1can_before_auction)
    # test_proc_2lot_1bid_0com_1can = snitch(proc_2lot_1bid_0com_1can)
    # test_proc_2lot_1bid_2com_1win = snitch(proc_2lot_1bid_2com_1win)
    # test_proc_2lot_1bid_0com_0win = snitch(proc_2lot_1bid_0com_0win)
    # test_proc_2lot_1bid_1com_1win = snitch(proc_2lot_1bid_1com_1win)
    # test_proc_2lot_2bid_2com_2win = snitch(proc_2lot_2bid_2com_2win)
    # test_proc_2lot_1feature_2bid_2com_2win = snitch(proc_2lot_1feature_2bid_2com_2win)
    # test_proc_2lot_2diff_bids_check_auction = snitch(proc_2lot_2diff_bids_check_auction)


class TenderLotVATInheritedFromRootTenderTest(TenderContentWebTest):
    """Agreement signed on a pre-release cfaua tender carries valueAddedTaxIncluded=true
    into this tender, where nobody can edit it anymore. See CS-21518."""

    initial_status = "active.enquiries"
    initial_lots = test_tender_cfaselectionua_lots

    initial_agreement = deepcopy(test_tender_cfaselectionua_agreement)
    for _contract in initial_agreement["contracts"]:
        for _unit_price in _contract["unitPrices"]:
            _unit_price["value"]["valueAddedTaxIncluded"] = True

    def create_tender(self, config=None):
        # the agreement is signed on the pre-release cfaua tender
        self.set_root_tender_created(EST_VALUE_VAT_NOT_INCLUDED_VALIDATION_FROM - timedelta(days=1))
        super().create_tender(config=config)

    def set_root_tender_created(self, dt):
        self.mongodb.tenders.collection.update_one(
            {"_id": self.initial_agreement["tender_id"]},
            {"$set": {"revisions": [{"date": dt.isoformat()}]}},
            upsert=True,
        )

    test_patch_lot_vat_inherited_from_root_tender = snitch(patch_lot_vat_inherited_from_root_tender)


def suite():
    suite = unittest.TestSuite()
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderLotResourceTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderLotBidResourceTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderLotFeatureBidResourceTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderLotProcessTest))
    return suite


if __name__ == "__main__":
    unittest.main(defaultTest="suite")
