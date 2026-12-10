import json
import os
from copy import deepcopy
from datetime import timedelta

from openprocurement.api.constants_env import (
    RELEASE_ECRITERIA_ARTICLE_17,
)
from openprocurement.api.procedure.utils import parse_date
from openprocurement.api.utils import get_now
from openprocurement.tender.cfaua.constants import CFA_UA_MIN_BIDS_NUMBER
from openprocurement.tender.core.tests.base import (
    get_criteria_by_ids,
    test_criteria_all,
)
from openprocurement.tender.core.tests.cancellation import (
    activate_cancellation_with_complaints_after_2020_04_19,
)
from openprocurement.tender.core.tests.utils import set_bid_lotvalues, set_tender_lots, set_tender_periods
from openprocurement.tender.open.tests.above_threshold_ua.base import (
    BaseTenderUAWebTest as BaseBaseTenderWebTest,
)
from openprocurement.tender.open.tests.below_threshold.base import (
    test_tender_below_cancellation,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
now = get_now()


# Prepare test_bids_data
with open(os.path.join(BASE_DIR, "data/test_bids.json")) as fd:
    test_tender_cfaua_bids = json.load(fd)
    test_tender_cfaua_bids = [deepcopy(test_tender_cfaua_bids[0]) for _ in range(CFA_UA_MIN_BIDS_NUMBER)]
    for num, test_bid in enumerate(test_tender_cfaua_bids):
        if get_now() > RELEASE_ECRITERIA_ARTICLE_17:
            del test_bid["selfEligible"]
        test_bid["value"]["amount"] = test_bid["value"]["amount"] + num * 1

# Prepare test_tender_cfaua_data
with open(os.path.join(BASE_DIR, "data/test_tender.json")) as fd:
    test_tender_cfaua_data = json.load(fd)
    set_tender_periods(test_tender_cfaua_data, start=now)


# Prepare features_tender
with open(os.path.join(BASE_DIR, "data/test_features.json")) as fd:
    test_tender_cfaua_features_data = test_tender_cfaua_data.copy()
    test_tender_cfaua_features_item = test_tender_cfaua_features_data["items"][0].copy()
    test_tender_cfaua_features_item["id"] = "1"
    test_tender_cfaua_features_data["items"] = [test_tender_cfaua_features_item]
    test_tender_cfaua_features_data["features"] = json.load(fd)
    test_tender_cfaua_features_bids = deepcopy(test_tender_cfaua_bids)
    for x, bid in enumerate(test_tender_cfaua_features_bids):
        bid["parameters"] = [{"code": i["code"], "value": 0.1} for i in test_tender_cfaua_features_data["features"]]

test_tender_cfaua_features_bids_same_amount = deepcopy(test_tender_cfaua_features_bids)
for bid in test_tender_cfaua_features_bids_same_amount:
    bid["value"]["amount"] = 469

# Prepare features_tender
with open(os.path.join(BASE_DIR, "data/test_lots.json")) as fd:
    test_tender_cfaua_lots = json.load(fd)


# Prepare data for tender with lot
test_tender_cfaua_with_lots_data = deepcopy(test_tender_cfaua_data)
set_tender_lots(test_tender_cfaua_with_lots_data, test_tender_cfaua_lots)

test_tender_cfaua_lots_with_ids = deepcopy(test_tender_cfaua_with_lots_data["lots"])
test_tender_cfaua_bids_with_lotvalues = deepcopy(test_tender_cfaua_bids)
for bid in test_tender_cfaua_bids_with_lotvalues:
    set_bid_lotvalues(bid, test_tender_cfaua_lots_with_ids)


start_date = get_now()

test_tender_cfaua_agreement_period = {
    "startDate": start_date.isoformat(),
    "endDate": (start_date + timedelta(days=4 * 365)).isoformat(),
}


test_tender_cfaua_config = {
    "hasAuction": True,
    "hasAwardingOrder": True,
    "hasValueRestriction": True,
    "valueCurrencyEquality": True,
    "hasPrequalification": True,
    "minBidsNumber": 3,
    "hasPreSelectionAgreement": False,
    "hasTenderComplaints": True,
    "hasAwardComplaints": True,
    "hasCancellationComplaints": True,
    "hasValueEstimation": True,
    "hasQualificationComplaints": True,
    "tenderComplainRegulation": 4,
    "qualificationComplainDuration": 5,
    "awardComplainDuration": 10,
    "cancellationComplainDuration": 10,
    "clarificationUntilDuration": 3,
    "qualificationDuration": 20,
    "minTenderingDuration": 30,
    "hasEnquiries": False,
    "minEnquiriesDuration": 0,
    "enquiryPeriodRegulation": 10,
    "restricted": False,
}

test_tender_cfaua_required_criteria_ids = {
    "CRITERION.EXCLUSION.CONVICTIONS.PARTICIPATION_IN_CRIMINAL_ORGANISATION",
    "CRITERION.EXCLUSION.CONVICTIONS.FRAUD",
    "CRITERION.EXCLUSION.CONVICTIONS.CORRUPTION",
    "CRITERION.EXCLUSION.CONVICTIONS.CHILD_LABOUR-HUMAN_TRAFFICKING",
    "CRITERION.EXCLUSION.CONVICTIONS.TERRORIST_OFFENCES",
    "CRITERION.EXCLUSION.CONFLICT_OF_INTEREST.EARLY_TERMINATION",
    "CRITERION.EXCLUSION.CONTRIBUTIONS.PAYMENT_OF_TAXES",
    "CRITERION.EXCLUSION.BUSINESS.BANKRUPTCY",
    "CRITERION.EXCLUSION.MISCONDUCT.MARKET_DISTORTION",
    "CRITERION.EXCLUSION.CONFLICT_OF_INTEREST.MISINTERPRETATION",
    "CRITERION.EXCLUSION.NATIONAL.OTHER",
    "CRITERION.OTHER.BID.LANGUAGE",
    "CRITERION.OTHER.BID.VALIDITY_PERIOD",
    "CRITERION.SELECTION.TECHNICAL_PROFESSIONAL_ABILITY.MANAGEMENT.SUBCONTRACTING_PROPORTION",
}

test_tender_cfaua_criteria = []
test_tender_cfaua_criteria.extend(get_criteria_by_ids(test_criteria_all, test_tender_cfaua_required_criteria_ids))


class BaseTenderWebTest(BaseBaseTenderWebTest):
    relative_to = os.path.dirname(__file__)
    backup_attr_keys = [
        "initial_data",
        "initial_status",
        "initial_bids",
        "initial_lots",
        "initial_auth",
        "meta_initial_bids",
        "meta_initial_lots",
    ]
    min_bids_number = CFA_UA_MIN_BIDS_NUMBER
    initial_data = deepcopy(test_tender_cfaua_data)
    initial_config = test_tender_cfaua_config
    initial_status = "active.tendering"
    initial_bids = None
    initial_lots = None
    initial_auth = None

    meta_initial_bids = deepcopy(test_tender_cfaua_bids)
    meta_initial_lots = deepcopy(test_tender_cfaua_lots)

    default_bids = test_tender_cfaua_bids
    default_lots = test_tender_cfaua_lots
    # the framework agreement is signed instead of the contracts
    contract_proforma_required = False

    forbidden_agreement_document_modification_actions_status = (
        "unsuccessful"  # status, in which operations with tender's contract documents (adding, updating) are forbidden
    )
    forbidden_question_add_actions_status = (
        "active.pre-qualification"  # status, in which adding tender questions is forbidden
    )
    forbidden_question_update_actions_status = (
        "active.pre-qualification"  # status, in which updating tender questions is forbidden
    )
    question_claim_block_status = "active.pre-qualification"  # status, tender cannot be switched to while it has questions/complaints related to its lot
    # auction role actions
    forbidden_auction_actions_status = "active.pre-qualification.stand-still"  # status, in which operations with tender auction (getting auction info, reporting auction results, updating auction urls) and adding tender documents are forbidden
    forbidden_auction_document_create_actions_status = (
        "active.pre-qualification.stand-still"  # status, in which adding document to tender auction is forbidden
    )

    @classmethod
    def setUpClass(cls):
        super(BaseBaseTenderWebTest, cls).setUpClass()
        cls.backup_pure_data()

    @classmethod
    def backup_pure_data(cls):
        for attr in cls.backup_attr_keys:
            setattr(cls, "_{}".format(attr), deepcopy(getattr(cls, attr)))

    def restore_pure_data(self):
        for key in self.backup_attr_keys:
            setattr(self, key, deepcopy(getattr(self, "_{}".format(key))))

    def convert_bids_for_tender_with_lots(self, bids, lots):
        for bid in bids:
            set_bid_lotvalues(bid, lots)

    def setUp(self):
        super(BaseBaseTenderWebTest, self).setUp()
        self.app.authorization = self.initial_auth or ("Basic", ("broker", ""))

    def pass_active_qualification(self, tender):
        super().pass_active_qualification(tender)
        # the owner ends the qualification when all the awards are reviewed (the complaint periods of them start)
        response = self.app.patch_json(
            f"/tenders/{self.tender_id}?acc_token={self.tender_token}",
            {"data": {"status": "active.qualification.stand-still"}},
        )
        self.assertEqual(response.status, "200 OK", response.json)

    def pass_active_qualification_stand_still(self, tender):
        self.review_award_complaints()
        super().pass_active_qualification_stand_still(tender)

    def pass_active_awarded(self, tender):
        # the owner fills the unit prices of the contracts of the agreements and signs them
        # after the clarifications period (contractPeriod.clarificationsUntil)
        self.travel_to_tender_date(
            tender, parse_date(tender["contractPeriod"]["clarificationsUntil"]) + timedelta(seconds=1)
        )
        for agreement in tender.get("agreements", []):
            if agreement["status"] != "pending":
                continue
            agreement_url = f"/tenders/{self.tender_id}/agreements/{agreement['id']}"
            for contract in agreement.get("contracts", []):
                if contract["status"] != "active":
                    continue
                unit_prices = [
                    {**unit_price, "value": {**unit_price["value"], "amount": 1}}
                    for unit_price in contract.get("unitPrices", [])
                ]
                response = self.app.patch_json(
                    f"{agreement_url}/contracts/{contract['id']}?acc_token={self.tender_token}",
                    {"data": {"unitPrices": unit_prices}},
                )
                self.assertEqual(response.status, "200 OK", response.json)
            response = self.app.patch_json(
                f"{agreement_url}?acc_token={self.tender_token}",
                {
                    "data": {
                        "status": "active",
                        "period": {
                            "startDate": get_now().isoformat(),
                            "endDate": (get_now() + timedelta(days=4 * 365)).isoformat(),
                        },
                    }
                },
            )
            self.assertEqual(response.status, "200 OK", response.json)

    def tearDown(self):
        super().tearDown()
        self.restore_pure_data()

    def cancel_tender(self, lot_id=None):
        """
        :param lot_id: id of lot for cancellation
        :return: None
        """
        cancellation = deepcopy(test_tender_below_cancellation)
        cancellation.update(
            {
                "status": "active",
            }
        )
        if lot_id:
            cancellation.update({"cancellationOf": "lot", "relatedLot": lot_id})
        response = self.app.post_json(
            "/tenders/{}/cancellations?acc_token={}".format(self.tender_id, self.tender_token),
            {"data": cancellation},
        )
        self.assertEqual(response.status, "201 Created")
        cancellation = response.json["data"]

        self.assertEqual(cancellation["status"], "draft")
        activate_cancellation_with_complaints_after_2020_04_19(self, cancellation["id"])

        response = self.app.get("/tenders/{}".format(self.tender_id))
        tender = response.json["data"]
        if lot_id:
            for lot in tender["lots"]:
                if lot["id"] == lot_id:
                    self.assertEqual(lot["status"], "cancelled")
        else:
            self.assertEqual(tender["status"], "cancelled")


class BaseTenderContentWebTest(BaseTenderWebTest):
    initial_data = deepcopy(test_tender_cfaua_data)
    initial_status = "active.tendering"
    initial_bids = None
    initial_lots = deepcopy(test_tender_cfaua_lots)

    meta_initial_bids = deepcopy(test_tender_cfaua_bids)
    meta_initial_lots = deepcopy(test_tender_cfaua_lots)

    def setUp(self):
        super().setUp()
        self.create_tender()

        self.check_chronograph()
        # fixes tenders after inserting into fixture data
        # for ex auctionPeriod.shouldStartAfter is added


class BidsOverMaxAwardsMixin:
    initial_bids = deepcopy(test_tender_cfaua_bids) + deepcopy(test_tender_cfaua_bids)  # double testbids
    min_bids_number = CFA_UA_MIN_BIDS_NUMBER * 2
