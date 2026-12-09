import unittest
from copy import deepcopy
from datetime import timedelta
from unittest import mock
from uuid import uuid4

from openprocurement.api.tests.base import snitch
from openprocurement.api.utils import calculate_date, get_now
from openprocurement.tender.open.tests.above_threshold_ua.lot_blanks import (  # TenderLotResourceTest; TenderLotEdgeCasesTest; TenderLotBidderResourceTest; TenderLotFeatureBidderResourceTest; TenderLotProcessTest
    claim_blocking,
    create_tender_bidder_feature,
    create_tender_bidder_feature_invalid,
    create_tender_bidder_invalid,
    create_tender_lot_with_another_lot_cancellation,
    get_tender_lot,
    get_tender_lots,
    lots_features_delete,
    next_check_value_with_unanswered_claim,
    next_check_value_with_unanswered_question,
    patch_tender_bidder,
    patch_tender_currency,
    patch_tender_vat,
    proc_1lot_1bid,
    proc_1lot_1bid_patch,
    proc_1lot_2bid,
    proc_1lot_3bid_1un,
    proc_2lot_1bid_0com_0win,
    proc_2lot_1bid_0com_1can,
    proc_2lot_1bid_1com_1win,
    proc_2lot_1bid_2com_1win,
    proc_2lot_2bid_1claim_1com_1win,
    proc_2lot_2bid_1lot_del,
    proc_2lot_2bid_2com_2win,
    question_blocking,
)
from openprocurement.tender.open.tests.below_threshold.base import test_tender_below_lots
from openprocurement.tender.open.tests.below_threshold.lot import (
    TenderLotFeatureResourceTestMixin,
    TenderLotProcessTestMixin,
    TenderLotResourceTestMixin,
)
from openprocurement.tender.open.tests.below_threshold.lot_blanks import (  # TenderLotResourceTest
    create_tender_lot_minimalstep_validation,
    patch_tender_lot_minimalstep_validation,
    tender_lot_guarantee,
    tender_lot_milestones,
)
from openprocurement.tender.open.tests.open_tendering.ua.base import (
    BaseTenderOpenTenderingUAContentWebTest,
    test_tender_open_tendering_ua_bids,
    test_tender_open_tendering_ua_criteria,
    test_tender_open_tendering_ua_data,
    test_tender_open_tendering_ua_features_data,
)


class TenderOpenTenderingUALotResourceTestMixin:
    test_patch_tender_currency = snitch(patch_tender_currency)
    test_patch_tender_vat = snitch(patch_tender_vat)
    test_get_tender_lot = snitch(get_tender_lot)
    test_get_tender_lots = snitch(get_tender_lots)


class TenderOpenTenderingUALotProcessTestMixin:
    test_proc_1lot_1bid_patch = snitch(proc_1lot_1bid_patch)
    test_proc_1lot_2bid = snitch(proc_1lot_2bid)
    test_proc_1lot_3bid_1un = snitch(proc_1lot_3bid_1un)
    test_proc_2lot_2bid_2com_2win = snitch(proc_2lot_2bid_2com_2win)


class TenderLotResourceTest(
    BaseTenderOpenTenderingUAContentWebTest, TenderLotResourceTestMixin, TenderOpenTenderingUALotResourceTestMixin
):
    initial_data = test_tender_open_tendering_ua_data
    initial_lots = test_lots_data = test_tender_below_lots
    initial_criteria = test_tender_open_tendering_ua_criteria

    test_tender_lot_guarantee = snitch(tender_lot_guarantee)
    test_tender_lot_milestones = snitch(tender_lot_milestones)
    test_create_tender_lot_minimalstep_validation = snitch(create_tender_lot_minimalstep_validation)
    test_patch_tender_lot_minimalstep_validation = snitch(patch_tender_lot_minimalstep_validation)
    test_create_tender_lot_with_another_lot_cancellation = snitch(create_tender_lot_with_another_lot_cancellation)


class TenderLotEdgeCasesTest(BaseTenderOpenTenderingUAContentWebTest):
    initial_data = test_tender_open_tendering_ua_data
    initial_lots = test_tender_below_lots * 2
    initial_bids = test_tender_open_tendering_ua_bids

    test_question_blocking = snitch(question_blocking)
    test_claim_blocking = snitch(claim_blocking)
    test_next_check_value_with_unanswered_question = snitch(next_check_value_with_unanswered_question)
    test_next_check_value_with_unanswered_claim = snitch(next_check_value_with_unanswered_claim)


class TenderLotFeatureResourceTest(BaseTenderOpenTenderingUAContentWebTest, TenderLotFeatureResourceTestMixin):
    initial_data = test_tender_open_tendering_ua_data
    initial_lots = 2 * test_tender_below_lots
    test_bids_data = test_tender_open_tendering_ua_bids
    initial_criteria = test_tender_open_tendering_ua_criteria
    invalid_feature_value = 0.5
    max_feature_value = 0.3
    sum_of_max_value_of_all_features = 0.3


class TenderLotBidderResourceTest(BaseTenderOpenTenderingUAContentWebTest):
    initial_data = test_tender_open_tendering_ua_data
    initial_lots = test_tender_below_lots
    test_bids_data = test_tender_open_tendering_ua_bids
    initial_criteria = test_tender_open_tendering_ua_criteria

    test_create_tender_bidder_invalid = snitch(create_tender_bidder_invalid)
    test_patch_tender_bidder = snitch(patch_tender_bidder)


class TenderLotFeatureBidderResourceTest(BaseTenderOpenTenderingUAContentWebTest):
    initial_data = test_tender_open_tendering_ua_data
    initial_lots = test_tender_below_lots
    test_bids_data = test_tender_open_tendering_ua_bids
    initial_criteria = test_tender_open_tendering_ua_criteria

    def setUp(self):
        super().setUp()
        self.lot_id = self.initial_lots[0]["id"]
        self.item_id = uuid4().hex
        items = [deepcopy(self.initial_data["items"][0])]
        items[0]["id"] = self.item_id
        items[0]["relatedLot"] = self.lot_id
        response = self.app.patch_json(
            "/tenders/{}?acc_token={}".format(self.tender_id, self.tender_token),
            {
                "data": {
                    "items": items,
                    "features": [
                        {
                            "code": "code_item",
                            "featureOf": "item",
                            "relatedItem": self.item_id,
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

    test_create_tender_bidder_feature_invalid = snitch(create_tender_bidder_feature_invalid)
    test_create_tender_bidder_feature = snitch(create_tender_bidder_feature)


@mock.patch(
    "openprocurement.tender.core.procedure.state.tender_details.MILESTONES_SEQUENCE_NUMBER_VALIDATION_FROM",
    calculate_date(get_now(), timedelta(days=1)),
)
class TenderLotProcessTest(
    BaseTenderOpenTenderingUAContentWebTest, TenderLotProcessTestMixin, TenderOpenTenderingUALotProcessTestMixin
):
    initial_data = test_tender_open_tendering_ua_data
    initial_status = None  # (the tender of setUp isn't used)

    test_bids_data = test_tender_open_tendering_ua_bids
    test_lots_data = test_tender_below_lots
    # the tests create the lots of the tender by the API
    lots_required = False
    test_features_tender_data = test_tender_open_tendering_ua_features_data

    setUp = BaseTenderOpenTenderingUAContentWebTest.setUp

    days_till_auction_starts = 16

    test_proc_1lot_1bid = snitch(proc_1lot_1bid)
    test_proc_2lot_1bid_0com_1can = snitch(proc_2lot_1bid_0com_1can)
    test_proc_2lot_2bid_1lot_del = snitch(proc_2lot_2bid_1lot_del)
    test_proc_2lot_1bid_2com_1win = snitch(proc_2lot_1bid_2com_1win)
    test_proc_2lot_1bid_0com_0win = snitch(proc_2lot_1bid_0com_0win)
    test_proc_2lot_1bid_1com_1win = snitch(proc_2lot_1bid_1com_1win)
    test_lots_features_delete = snitch(lots_features_delete)
    test_proc_2lot_2bid_1claim_1com_1win = snitch(proc_2lot_2bid_1claim_1com_1win)


def suite():
    suite = unittest.TestSuite()
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderLotResourceTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderLotBidderResourceTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderLotFeatureBidderResourceTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderLotProcessTest))
    return suite


if __name__ == "__main__":
    unittest.main(defaultTest="suite")
