import json
import os

from openprocurement.api.tests.base import BaseWebTest
from openprocurement.tender.core.tests.base import BaseCoreWebTest
from openprocurement.tender.core.tests.mock import patch_market, patch_market_product
from openprocurement.tender.core.tests.utils import (
    set_bid_requirement_responses,
    set_bid_responses,
)
from openprocurement.tender.open.constants import BELOW_THRESHOLD_MIN_BIDS_NUMBER
from openprocurement.tender.pricequotation.tests.data import (
    test_agreement_pq_data,
    test_bid_pq_product,
    test_tender_pq_bids,
    test_tender_pq_category,
    test_tender_pq_config,
    test_tender_pq_criteria,
    test_tender_pq_data,
    test_tender_pq_short_profile,
)


class BaseApiWebTest(BaseWebTest):
    relative_to = os.path.dirname(__file__)


class BaseTenderWebTest(BaseCoreWebTest):
    relative_to = os.path.dirname(__file__)
    initial_data = test_tender_pq_data
    lots_allowed = False
    initial_config = test_tender_pq_config
    initial_status = None
    maxDiff = None
    initial_agreement_data = test_agreement_pq_data
    agreement_id = initial_agreement_data["_id"]

    initial_bids = None
    initial_auth = ("Basic", ("broker", ""))
    min_bids_number = BELOW_THRESHOLD_MIN_BIDS_NUMBER
    # Statuses for test, that will be imported from others procedures
    primary_tender_status = "active.tendering"  # status, to which tender should be switched from 'draft'
    forbidden_document_modification_actions_status = (
        "active.qualification"  # status, in which operations with tender documents (adding, updating) are forbidden
    )
    forbidden_question_add_actions_status = "active.tendering"  # status, in which adding tender questions is forbidden
    forbidden_question_update_actions_status = (
        "active.tendering"  # status, in which updating tender questions is forbidden
    )
    forbidden_contract_document_modification_actions_status = (
        "unsuccessful"  # status, in which operations with tender's contract documents (adding, updating) are forbidden
    )
    forbidden_auction_document_create_actions_status = (
        "active.tendering"  # status, in which adding document to tender auction is forbidden
    )
    meta_initial_bids = test_tender_pq_bids
    initial_profile = test_tender_pq_short_profile
    initial_category = test_tender_pq_category
    bid_item_product_required = True
    # the statuses of the procedure (no auction, the award of the lowest bid is created after the tendering)
    status_flow = ("draft", "active.tendering", "active.qualification", "active.awarded", "complete")
    status_aliases = {"active.auction": "active.qualification"}
    default_bids = test_tender_pq_bids
    # the criteria the owner adds to activate the tender (the technical features of the profile, the exclusion ones)
    default_criteria = test_tender_pq_criteria

    def setUp(self):
        super().setUp()
        self.create_agreement()
        self.initial_data["agreement"] = {"id": self.agreement_id}

    def tearDown(self):
        self.delete_agreement()
        super().tearDown()

    @property
    def tender_token(self):
        data = self.mongodb.tenders.get(self.tender_id)
        return data["owner_token"]

    @tender_token.setter
    def tender_token(self, value):
        pass

    def create_tender(self):
        with patch_market(self.initial_profile, self.initial_category):
            super().create_tender()

    def pass_draft(self, tender):
        # the activation of the tender checks its profile and category in the market
        with patch_market(self.initial_profile, self.initial_category):
            super().pass_draft(tender)

    def create_bid(self, tender_id, bid_data, status=None):
        # the product of the bidder has the responses of the bid (to the criteria of the tender)
        set_bid_requirement_responses(self, bid_data, self.mongodb.tenders.get(tender_id) or {})
        with patch_market_product(self.build_market_product(tender_id, bid_data)):
            return super().create_bid(tender_id, bid_data, status)

    def submit_bid(self, tender_id, bid_id, bid_token):
        # the product of the bidder has the responses of the bid, the ones the bidder adds to submit it too
        tender = self.mongodb.tenders.get(tender_id)
        bid = next(bid for bid in tender.get("bids", []) if bid["id"] == bid_id)
        # (the db decimals are the json numbers)
        responses = json.loads(json.dumps(bid.get("requirementResponses") or [], default=float))
        criteria = json.loads(json.dumps(tender.get("criteria") or [], default=float))
        responded = {response["requirement"]["id"] for response in responses}
        responses = responses + [
            response for response in set_bid_responses(criteria) if response["requirement"]["id"] not in responded
        ]
        with patch_market_product(self.build_market_product(tender_id, {"requirementResponses": responses})):
            return super().submit_bid(tender_id, bid_id, bid_token)

    def build_market_product(self, tender_id, bid_data):
        tender = self.mongodb.tenders.get(tender_id) or {}
        titles = {
            req["id"]: req["title"]
            for criterion in tender.get("criteria") or []
            for group in criterion.get("requirementGroups") or []
            for req in group.get("requirements") or []
        }
        responses = []
        for rr in bid_data.get("requirementResponses") or []:
            title = titles.get((rr.get("requirement") or {}).get("id"))
            if title is None:
                continue
            product_rr = {"requirement": title}
            for field in ("value", "values"):
                if field in rr:
                    product_rr[field] = rr[field]
            responses.append(product_rr)
        return {**test_bid_pq_product, "requirementResponses": responses}


class TenderContentWebTest(BaseTenderWebTest):
    initial_status = None
    initial_bids = None

    initial_criteria = test_tender_pq_criteria

    def setUp(self):
        super().setUp()
        self.create_tender()
