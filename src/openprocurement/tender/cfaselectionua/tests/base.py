import json
import os
from copy import deepcopy
from datetime import datetime, timedelta
from uuid import uuid4

from openprocurement.api.constants import TZ
from openprocurement.api.tests.base import BaseWebTest
from openprocurement.api.utils import calculate_date
from openprocurement.tender.core.tests.base import (
    BaseCoreWebTest,
    get_criteria_by_ids,
    test_criteria_all,
)
from openprocurement.tender.core.tests.utils import (
    set_tender_multi_buyers,
)

here = os.path.dirname(os.path.abspath(__file__))
now = datetime.now(TZ)

with open(os.path.join(here, "data/milestones.json")) as _in:
    test_tender_cfaselectionua_milestones = json.load(_in)

with open(os.path.join(here, "data/agreement.json")) as _in:
    test_tender_cfaselectionua_agreement = json.load(_in)

with open(os.path.join(here, "data/organization.json")) as _in:
    test_tender_cfaselectionua_organization = json.load(_in)

test_tender_cfaselectionua_base_organization = deepcopy(test_tender_cfaselectionua_organization)
test_tender_cfaselectionua_base_organization.pop("scale")

test_tender_cfaselectionua_supplier = deepcopy(test_tender_cfaselectionua_organization)

test_tender_cfaselectionua_author = deepcopy(test_tender_cfaselectionua_base_organization)

with open(os.path.join(here, "data/features.json")) as _in:
    test_tender_cfaselectionua_features = json.load(_in)

test_tender_cfaselectionua_features[0]["relatedItem"] = test_tender_cfaselectionua_agreement["items"][0]["id"]

with open(os.path.join(here, "data/items.json")) as _in:
    test_tender_cfaselectionua_items = json.load(_in)

with open(os.path.join(here, "data/bids.json")) as _in:
    test_tender_cfaselectionua_bids = json.load(_in)
for bid in test_tender_cfaselectionua_bids:
    bid["tenderers"] = [test_tender_cfaselectionua_supplier]

with open(os.path.join(here, "data/procuringEntity.json")) as _in:
    test_tender_cfaselectionua_procuring_entity = json.load(_in)

test_tender_cfaselectionua_buyer = deepcopy(test_tender_cfaselectionua_procuring_entity)
test_tender_cfaselectionua_buyer.pop("contactPoint")
test_tender_cfaselectionua_buyer.pop("additionalContactPoints")

test_tender_cfaselectionua_items[0]["id"] = test_tender_cfaselectionua_agreement["items"][0]["id"]
test_tender_cfaselectionua_items[0]["deliveryDate"] = {
    "startDate": calculate_date(now, timedelta(days=2)).isoformat(),
    "endDate": calculate_date(now, timedelta(days=5)).isoformat(),
}

with open(os.path.join(here, "data/tender_data.json")) as _in:
    test_tender_cfaselectionua_data = json.load(_in)
test_tender_cfaselectionua_data["procuringEntity"] = test_tender_cfaselectionua_procuring_entity
test_tender_cfaselectionua_data["items"] = test_tender_cfaselectionua_items

test_tender_cfaselectionua_data_with_milestones = deepcopy(test_tender_cfaselectionua_data)
test_tender_cfaselectionua_data_with_milestones["milestones"] = test_tender_cfaselectionua_milestones


with open(os.path.join(here, "data/lots.json")) as _in:
    test_tender_cfaselectionua_lots = json.load(_in)


test_tender_cfaselectionua_agreement_features = deepcopy(test_tender_cfaselectionua_agreement)
test_tender_cfaselectionua_agreement_features["features"] = test_tender_cfaselectionua_features
# the parameters of the suppliers of the agreement (the bids of the suppliers have the same)
for _contract, _value in zip(test_tender_cfaselectionua_agreement_features["contracts"][:2], (0.1, 0.15)):
    _contract["parameters"] = [{"code": f["code"], "value": _value} for f in test_tender_cfaselectionua_features]

test_tender_cfaselectionua_multi_buyers_data = set_tender_multi_buyers(
    test_tender_cfaselectionua_data,
    test_tender_cfaselectionua_data["items"][0],
    test_tender_cfaselectionua_buyer,
)
# the items of the tender are the items of the agreement (the ids of them are known)
test_tender_cfaselectionua_multi_buyers_data["items"] = [
    {**deepcopy(item), "id": uuid4().hex} for item in test_tender_cfaselectionua_multi_buyers_data["items"]
]

test_tender_cfaselectionua_config = {
    "hasAuction": True,
    "hasAwardingOrder": True,
    "hasValueRestriction": True,
    "valueCurrencyEquality": True,
    "hasPrequalification": False,
    "minBidsNumber": 1,
    "hasPreSelectionAgreement": True,
    "hasTenderComplaints": False,
    "hasAwardComplaints": False,
    "hasCancellationComplaints": False,
    "hasValueEstimation": True,
    "hasQualificationComplaints": False,
    "tenderComplainRegulation": 0,
    "qualificationComplainDuration": 0,
    "awardComplainDuration": 0,
    "cancellationComplainDuration": 0,
    "clarificationUntilDuration": 0,
    "qualificationDuration": 0,
    "minTenderingDuration": 3,
    "hasEnquiries": True,
    "minEnquiriesDuration": 1,
    "enquiryPeriodRegulation": 0,
    "restricted": False,
}

test_tender_cfaselectionua_required_criteria_ids = set()

test_tender_cfaselectionua_criteria = []
test_tender_cfaselectionua_criteria.extend(
    get_criteria_by_ids(test_criteria_all, test_tender_cfaselectionua_required_criteria_ids)
)


class BaseApiWebTest(BaseWebTest):
    relative_to = os.path.dirname(__file__)


class BaseTenderWebTest(BaseCoreWebTest):
    relative_to = os.path.dirname(__file__)
    initial_data = test_tender_cfaselectionua_data
    initial_config = test_tender_cfaselectionua_config
    initial_agreement = deepcopy(test_tender_cfaselectionua_agreement)
    initial_status = None
    initial_criteria = None
    initial_bids = None
    # the bidders are the suppliers of the agreement
    default_bids = test_tender_cfaselectionua_bids
    initial_lots = None
    default_lots = test_tender_cfaselectionua_lots
    initial_auth = ("Basic", ("broker", ""))
    # Statuses for test, that will be imported from others procedures
    primary_tender_status = "draft.pending"  # status, to which tender should be switched from 'draft'
    forbidden_document_modification_actions_status = (
        "active.tendering"  # status, in which operations with tender documents (adding, updating) are forbidden
    )
    forbidden_question_add_actions_status = "active.tendering"  # status, in which adding tender questions is forbidden
    forbidden_question_update_actions_status = (
        "active.tendering"  # status, in which updating tender questions is forbidden
    )
    forbidden_lot_actions_status = (
        "active.tendering"  # status, in which operations with tender lots (adding, updating, deleting) are forbidden
    )
    forbidden_contract_document_modification_actions_status = (
        "unsuccessful"  # status, in which operations with tender's contract documents (adding, updating) are forbidden
    )
    # auction role actions
    forbidden_auction_actions_status = "active.tendering"  # status, in which operations with tender auction (getting auction info, reporting auction results, updating auction urls) and adding tender documents are forbidden
    forbidden_auction_document_create_actions_status = (
        "active.tendering"  # status, in which adding document to tender auction is forbidden
    )

    meta_initial_bids = test_tender_cfaselectionua_bids
    meta_initial_lots = test_tender_cfaselectionua_lots

    def setUp(self):
        super().setUp()
        self.agreement_id = uuid4().hex
        agreement = deepcopy(self.initial_agreement)
        if self.initial_data and self.initial_data.get("milestones"):
            # the milestones of the tender are the ones of the agreement (the decimals of the db)
            agreement["milestones"] = [
                {**milestone, "percentage": float(milestone["percentage"])}
                for milestone in self.initial_data["milestones"]
            ]
        if self.initial_data:
            # the items of the tender are the ones of the agreement
            items_ids = {item["id"] for item in agreement["items"]}
            for tender_item in self.initial_data.get("items", []):
                if tender_item["id"] not in items_ids:
                    items_ids.add(tender_item["id"])
                    item = deepcopy(agreement["items"][0])
                    item.update(id=tender_item["id"], description=tender_item["description"])
                    agreement["items"].append(item)
                    for contract in agreement["contracts"]:
                        unit_price = {**deepcopy(contract["unitPrices"][0]), "relatedItem": item["id"]}
                        contract["unitPrices"].append(unit_price)
        self.create_agreement(agreement)
        if self.initial_data and self.initial_data.get("agreements"):
            # the tenders are for the agreement (the owner selects the suppliers of it in draft.pending)
            self.initial_data["agreements"] = [{"id": self.agreement_id}]

    def create_tender(self, config=None):
        super().create_tender(config=config)
        if self.initial_bids:
            # the tests use the first bid
            self.bid_id = self.initial_bids[0]["id"]
            self.bid_token = self.initial_bids_tokens[self.bid_id]

    def reach_status(self, status, end=False):
        response = super().reach_status(status, end=end)
        awards = self.mongodb.tenders.get(self.tender_id).get("awards")
        if awards:
            # the tests use the award of the tender (the last one generated)
            self.award = awards[-1]
            self.award_id = self.award["id"]
        return response


class TenderContentWebTest(BaseTenderWebTest):
    initial_data = test_tender_cfaselectionua_data
    initial_status = None
    initial_bids = None
    initial_lots = None

    def setUp(self):
        super().setUp()
        self.create_tender()
