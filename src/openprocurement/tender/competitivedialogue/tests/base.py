import os
from copy import deepcopy
from types import SimpleNamespace
from uuid import uuid4

from openprocurement.api.constants import ProcurementMethodType
from openprocurement.api.tests.base import BaseWebTest
from openprocurement.api.utils import get_now
from openprocurement.tender.core.tests.base import (
    get_criteria_by_ids,
    test_article_16_criteria,
    test_criteria_all,
)
from openprocurement.tender.core.tests.class_cache import reach_state
from openprocurement.tender.core.tests.utils import (
    change_auth,
    set_tender_multi_buyers,
    set_tender_periods,
)
from openprocurement.tender.open.tests.above_threshold_eu.base import (
    test_tender_openeu_bids,
    test_tender_openeu_data,
    test_tender_openeu_features_data,
)
from openprocurement.tender.open.tests.above_threshold_ua.base import (
    BaseTenderUAWebTest as BaseTenderWebTest,
)
from openprocurement.tender.open.tests.above_threshold_ua.base import test_tender_openua_data
from openprocurement.tender.open.tests.below_threshold.base import (
    test_tender_below_buyer,
    test_tender_below_supplier,
)

test_tender_cd_bids = deepcopy(test_tender_openeu_bids)
test_tender_cd_bids.append(deepcopy(test_tender_cd_bids[0]))  # Minimal number of bits is 3

test_tender_cd_stage1_bids = deepcopy(test_tender_cd_bids)
for n, b in enumerate(test_tender_cd_stage1_bids):
    for f in tuple(b.keys()):
        if f not in ("tenderers", "selfQualified", "selfEligible", "lotValues"):
            del b[f]
    # the different bidders: the second stage is for 3 firms at least (shortlistedFirms)
    b["tenderers"][0]["identifier"]["id"] = "0003725{}".format(6 + n)

now = get_now()

test_tender_cdeu_data = deepcopy(test_tender_openeu_data)
test_tender_cdeu_data["procurementMethodType"] = ProcurementMethodType.COMPETITIVE_DIALOGUE_EU
test_tender_cdeu_data["mainProcurementCategory"] = "services"

test_tender_cdua_data = deepcopy(test_tender_cdeu_data)
del test_tender_cdua_data["title_en"]
test_tender_cdua_data["procurementMethodType"] = ProcurementMethodType.COMPETITIVE_DIALOGUE_UA
set_tender_periods(test_tender_cdua_data, start=now)


# stage 2
test_tender_cdeu_stage2_data = deepcopy(test_tender_cdeu_data)
test_tender_cdeu_stage2_data["tenderID"] = "bla bla bla this iis stage 2 eu"
test_tender_cdeu_stage2_data["procurementMethodType"] = ProcurementMethodType.COMPETITIVE_DIALOGUE_EU_STAGE2
test_tender_cdeu_stage2_data["procurementMethod"] = "selective"

test_tender_cdua_stage2_data = deepcopy(test_tender_openua_data)
test_tender_cdua_stage2_data["tenderID"] = "bla bla bla this iis stage 2 ua"
test_tender_cdua_stage2_data["procurementMethodType"] = ProcurementMethodType.COMPETITIVE_DIALOGUE_UA_STAGE2
test_tender_cdua_stage2_data["procurementMethod"] = "selective"
test_tender_cdua_stage2_data["mainProcurementCategory"] = "services"

test_tender_cd_shortlisted_firms: list[dict] = [
    {
        "identifier": {
            "scheme": test_tender_below_supplier["identifier"]["scheme"],
            "id": "00037257",
            "uri": test_tender_below_supplier["identifier"]["uri"],
        },
        "name": "Test org name 1",
    },
    {
        "identifier": {
            "scheme": test_tender_below_supplier["identifier"]["scheme"],
            "id": "00037257",
            "uri": test_tender_below_supplier["identifier"]["uri"],
        },
        "name": "Test org name 2",
    },
    {
        "identifier": {
            "scheme": test_tender_below_supplier["identifier"]["scheme"],
            "id": "00037257",
            "uri": test_tender_below_supplier["identifier"]["uri"],
        },
        "name": "Test org name 3",
    },
]
test_tender_cdeu_stage2_data["shortlistedFirms"] = test_tender_cd_shortlisted_firms
test_tender_cdua_stage2_data["shortlistedFirms"] = test_tender_cd_shortlisted_firms
test_tender_cdua_stage2_data["owner"] = "broker"
test_tender_cdeu_stage2_data["owner"] = "broker"
test_tender_cdua_stage2_data["status"] = "draft"
test_tender_cdeu_stage2_data["status"] = "draft"
test_tender_cdua_stage2_data["dialogueID"] = uuid4().hex
test_tender_cdeu_stage2_data["dialogueID"] = uuid4().hex

test_tender_cd_lot_base = {
    "title": "lot title",
    "description": "lot description",
}
test_tender_cd_lots = [
    {
        **test_tender_cd_lot_base,
        "value": test_tender_cdeu_data["value"],
        "minimalStep": {"amount": 15, "currency": "UAH"},
    }
]

test_tender_cdeu_features_data = deepcopy(test_tender_openeu_features_data)
test_tender_cdeu_features_data["procurementMethodType"] = ProcurementMethodType.COMPETITIVE_DIALOGUE_EU
test_tender_cdeu_features_data["mainProcurementCategory"] = "services"

test_tender_cd_tenderer = deepcopy(test_tender_cd_bids[0]["tenderers"][0])
test_tender_cd_tenderer["identifier"]["id"] = test_tender_cd_shortlisted_firms[0]["identifier"]["id"]
test_tender_cd_tenderer["identifier"]["scheme"] = test_tender_cd_shortlisted_firms[0]["identifier"]["scheme"]

# the bids of the second stage: the shortlisted firm bids
test_tender_cd_stage2_bids = deepcopy(test_tender_openeu_bids[:2])
for test_bid in test_tender_cd_stage2_bids:
    test_bid["tenderers"] = [deepcopy(test_tender_cd_tenderer)]

test_tender_cd_author = deepcopy(test_tender_cd_tenderer)
del test_tender_cd_author["scale"]
del test_tender_cd_author["signerInfo"]


test_tender_cdeu_config = {
    "hasAuction": False,
    "hasAwardingOrder": True,
    "hasValueRestriction": True,
    "valueCurrencyEquality": True,
    "hasPrequalification": True,
    "minBidsNumber": 3,
    "hasPreSelectionAgreement": False,
    "hasTenderComplaints": True,
    "hasAwardComplaints": False,
    "hasCancellationComplaints": True,
    "hasValueEstimation": True,
    "hasQualificationComplaints": True,
    "tenderComplainRegulation": 4,
    "qualificationComplainDuration": 5,
    "awardComplainDuration": 0,
    "cancellationComplainDuration": 10,
    "clarificationUntilDuration": 3,
    "qualificationDuration": 20,
    "minTenderingDuration": 30,
    "hasEnquiries": False,
    "minEnquiriesDuration": 0,
    "enquiryPeriodRegulation": 10,
    "restricted": False,
}

test_tender_cdua_config = {
    "hasAuction": False,
    "hasAwardingOrder": True,
    "hasValueRestriction": True,
    "valueCurrencyEquality": True,
    "hasPrequalification": True,
    "minBidsNumber": 3,
    "hasPreSelectionAgreement": False,
    "hasTenderComplaints": True,
    "hasAwardComplaints": False,
    "hasCancellationComplaints": True,
    "hasValueEstimation": True,
    "hasQualificationComplaints": True,
    "tenderComplainRegulation": 4,
    "qualificationComplainDuration": 5,
    "awardComplainDuration": 0,
    "cancellationComplainDuration": 10,
    "clarificationUntilDuration": 3,
    "qualificationDuration": 20,
    "minTenderingDuration": 30,
    "hasEnquiries": False,
    "minEnquiriesDuration": 0,
    "enquiryPeriodRegulation": 10,
    "restricted": False,
}

test_tender_cdeu_stage2_config = {
    "hasAuction": True,
    "hasAwardingOrder": True,
    "hasValueRestriction": True,
    "valueCurrencyEquality": True,
    "hasPrequalification": True,
    "minBidsNumber": 2,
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

test_tender_cdua_stage2_config = {
    "hasAuction": True,
    "hasAwardingOrder": True,
    "hasValueRestriction": True,
    "valueCurrencyEquality": True,
    "hasPrequalification": False,
    "minBidsNumber": 2,
    "hasPreSelectionAgreement": False,
    "hasTenderComplaints": True,
    "hasAwardComplaints": True,
    "hasCancellationComplaints": True,
    "hasValueEstimation": True,
    "hasQualificationComplaints": False,
    "tenderComplainRegulation": 4,
    "qualificationComplainDuration": 0,
    "awardComplainDuration": 10,
    "cancellationComplainDuration": 10,
    "clarificationUntilDuration": 3,
    "qualificationDuration": 0,
    "minTenderingDuration": 15,
    "hasEnquiries": False,
    "minEnquiriesDuration": 0,
    "enquiryPeriodRegulation": 10,
    "restricted": False,
}

test_tender_cdeu_required_criteria_ids = {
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

test_tender_cdua_required_criteria_ids = {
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

test_tender_cdeu_criteria = []
test_tender_cdeu_criteria.extend(get_criteria_by_ids(test_criteria_all, test_tender_cdeu_required_criteria_ids))
test_tender_cdeu_criteria.extend(test_article_16_criteria[:1])

test_tender_cdua_criteria = []
test_tender_cdua_criteria.extend(get_criteria_by_ids(test_criteria_all, test_tender_cdua_required_criteria_ids))
test_tender_cdua_criteria.extend(test_article_16_criteria[:1])

test_tender_cdeu_stage2_multi_buyers_data = set_tender_multi_buyers(
    test_tender_cdeu_stage2_data,
    test_tender_cdeu_stage2_data["items"][0],
    test_tender_below_buyer,
)

test_tender_cdua_stage2_multi_buyers_data = set_tender_multi_buyers(
    test_tender_cdua_stage2_data,
    test_tender_cdua_stage2_data["items"][0],
    test_tender_below_buyer,
)

set_tender_periods(test_tender_cdeu_stage2_data, start=now)
set_tender_periods(test_tender_cdua_stage2_data, start=now)


# the first stage: the dialogue ends when the owner sends it to the second stage (the second stage tender is created)
CD_STAGE1_STATUS_FLOW = (
    "draft",
    "active.tendering",
    "active.pre-qualification",
    "active.pre-qualification.stand-still",
    "active.stage2.pending",
    "complete",
)
# the first stage has no auction and qualification: the tests reach the end of the pre-qualification instead
CD_STAGE1_STATUS_ALIASES = {
    "active.auction": "active.stage2.pending",
    "active.qualification": "active.stage2.pending",
    "active.qualification.stand-still": "active.stage2.pending",
    "active.awarded": "active.stage2.pending",
}
# the second stage tender is created in draft.stage2 (the owner activates it)
CD_STAGE2_STATUS_FLOW = ("draft", "draft.stage2") + BaseTenderWebTest.status_flow[1:]


class BaseCompetitiveDialogApiWebTest(BaseWebTest):
    relative_to = os.path.dirname(__file__)


class BaseCompetitiveDialogWebTest(BaseTenderWebTest):
    relative_to = os.path.dirname(__file__)
    initial_status = None
    initial_bids = None
    initial_lots = None
    default_lots = test_tender_cd_lots
    initial_auth = None
    forbidden_lot_actions_status = "active.pre-qualification"  # status, in which operations with tender lots (adding, updating, deleting) are forbidden

    status_flow = CD_STAGE2_STATUS_FLOW

    def pass_draft_stage2(self, tender):
        super().pass_draft(tender)

    def pass_active_stage2_pending(self, tender):
        # the owner sends the dialogue to the second stage: the second stage tender is created, the first one completes
        response = self.app.patch_json(
            f"/tenders/{self.tender_id}?acc_token={self.tender_token}",
            {"data": {"status": "active.stage2.waiting"}},
        )
        self.assertEqual(response.status, "200 OK")

    def setUp(self):
        super().setUp()
        self.app.authorization = self.initial_auth or ("Basic", ("broker", ""))
        if self.initial_data and self.initial_data.get("shortlistedFirms") and self.initial_data.get("lots"):
            # the firms are shortlisted for the lots of the second stage (the first stage passes them with the lots)
            for firm in self.initial_data["shortlistedFirms"]:
                firm["lots"] = [{"id": lot["id"]} for lot in self.initial_data["lots"]]


class BaseCompetitiveDialogEUStage2WebTest(BaseCompetitiveDialogWebTest):
    initial_data = test_tender_cdeu_stage2_data
    initial_config = test_tender_cdeu_stage2_config
    test_bids_data = test_tender_cd_bids
    # the bidders of the second stage are the shortlisted firms
    default_bids = test_tender_cd_stage2_bids
    contract_proforma_required = True


class BaseCompetitiveDialogUAStage2WebTest(BaseCompetitiveDialogWebTest):
    initial_data = test_tender_cdua_stage2_data
    initial_config = test_tender_cdua_stage2_config
    test_bids_data = test_tender_cd_bids
    # the bidders of the second stage are the shortlisted firms
    default_bids = test_tender_cd_stage2_bids
    contract_proforma_required = True


class BaseCompetitiveDialogEUWebTest(BaseCompetitiveDialogWebTest):
    initial_data = test_tender_cdeu_data
    initial_config = test_tender_cdeu_config
    status_flow = CD_STAGE1_STATUS_FLOW
    status_aliases = CD_STAGE1_STATUS_ALIASES
    default_bids = test_tender_cd_stage1_bids
    # the bids of the first stage have no parameters (the features are evaluated at the second stage)
    bids_have_parameters = False
    # the first stage has no contracts
    contract_proforma_required = False
    # (the first stage ends with the pre-qualification: the tender waits for the second stage)
    forbidden_document_modification_actions_status = "active.stage2.pending"
    forbidden_question_add_actions_status = "active.stage2.pending"
    forbidden_question_update_actions_status = "active.stage2.pending"
    question_claim_block_status = "active.pre-qualification"  # status, tender cannot be switched to while it has questions/complaints related to its lot
    # auction role actions
    forbidden_auction_actions_status = "active.pre-qualification.stand-still"  # status, in which operations with tender auction (getting auction info, reporting auction results, updating auction urls) and adding tender documents are forbidden
    forbidden_auction_document_create_actions_status = (
        "active.pre-qualification.stand-still"  # status, in which adding document to tender auction is forbidden
    )


class BaseCompetitiveDialogUAWebTest(BaseCompetitiveDialogWebTest):
    initial_data = test_tender_cdua_data
    initial_config = test_tender_cdua_config
    status_flow = CD_STAGE1_STATUS_FLOW
    status_aliases = CD_STAGE1_STATUS_ALIASES
    default_bids = test_tender_cd_stage1_bids
    # the bids of the first stage have no parameters (the features are evaluated at the second stage)
    bids_have_parameters = False
    # the first stage has no contracts
    contract_proforma_required = False
    # (the first stage ends with the pre-qualification: the tender waits for the second stage)
    forbidden_document_modification_actions_status = "active.stage2.pending"
    forbidden_question_add_actions_status = "active.stage2.pending"
    forbidden_question_update_actions_status = "active.stage2.pending"
    # auction role actions
    forbidden_auction_actions_status = "active.tendering"  # status, in which operations with tender auction (getting auction info, reporting auction results, updating auction urls) and adding tender documents are forbidden
    forbidden_auction_document_create_actions_status = (
        "active.tendering"  # status, in which adding document to tender auction is forbidden
    )


class BaseCompetitiveDialogUAContentWebTest(BaseCompetitiveDialogUAWebTest):
    initial_status = "active.tendering"
    initial_bids = None
    initial_lots = None

    def setUp(self):
        self.app.authorization = ("Basic", ("broker", ""))
        super().setUp()
        self.create_tender()


class BaseCompetitiveDialogEUContentWebTest(BaseCompetitiveDialogEUWebTest):
    initial_status = "active.tendering"
    initial_bids = None
    initial_lots = None

    def setUp(self):
        self.app.authorization = ("Basic", ("broker", ""))
        super().setUp()
        self.create_tender()


class BaseCompetitiveDialogEUStage2ContentWebTest(BaseCompetitiveDialogEUWebTest):
    initial_data = test_tender_cdeu_stage2_data
    initial_config = test_tender_cdeu_stage2_config
    initial_status = "active.tendering"
    status_flow = CD_STAGE2_STATUS_FLOW
    status_aliases: dict = {}
    initial_bids = None
    default_bids = test_tender_cd_stage2_bids
    initial_lots = None
    initial_features = None
    contract_proforma_required = True
    bids_have_parameters = True
    # (the second stage goes on as the open EU procedure)
    forbidden_lot_actions_status = "active.auction"
    forbidden_document_modification_actions_status = "active.auction"
    forbidden_question_add_actions_status = "active.pre-qualification"
    forbidden_question_update_actions_status = "active.pre-qualification"

    def setUp(self):
        self.app.authorization = ("Basic", ("broker", ""))
        super().setUp()
        self.create_tender()

    def create_tender(self, initial_lots=None, initial_data=None, features=None, initial_bids=None):
        return create_tender_stage2(
            self, initial_lots=initial_lots, initial_data=initial_data, features=features, initial_bids=initial_bids
        )


class BaseCompetitiveDialogUAStage2ContentWebTest(BaseCompetitiveDialogUAWebTest):
    initial_data = test_tender_cdua_stage2_data
    initial_config = test_tender_cdua_stage2_config
    initial_status = "active.tendering"
    status_flow = CD_STAGE2_STATUS_FLOW
    status_aliases: dict = {}
    initial_bids = None
    default_bids = test_tender_cd_stage2_bids
    initial_lots = None
    initial_features = None
    contract_proforma_required = True
    bids_have_parameters = True
    # (the second stage goes on as the open UA procedure)
    forbidden_lot_actions_status = "active.auction"
    forbidden_document_modification_actions_status = "active.auction"
    forbidden_question_add_actions_status = "active.auction"
    forbidden_question_update_actions_status = "active.auction"

    def create_tenderers(self, count=1):
        tenderers = []
        for i in range(count):
            tenderer = deepcopy(test_tender_openeu_bids[0]["tenderers"])
            identifier = self.initial_data["shortlistedFirms"][i if i < 3 else 3]["identifier"]
            tenderer[0]["identifier"]["id"] = identifier["id"]
            tenderer[0]["identifier"]["scheme"] = identifier["scheme"]
            tenderers.append(tenderer)
        return tenderers

    def setUp(self):
        self.app.authorization = ("Basic", ("broker", ""))
        super().setUp()
        self.create_tender()

    def create_tender(self, initial_lots=None, initial_data=None, features=None, initial_bids=None):
        return create_tender_stage2(
            self, initial_lots=initial_lots, initial_data=initial_data, features=features, initial_bids=initial_bids
        )


def create_tender_stage2(self, initial_lots=None, initial_data=None, features=None, initial_bids=None):
    # (the tests of the class start from the second stage tender the first of them reaches)
    return reach_state(
        self,
        "create_tender_stage2",
        lambda: create_initial_tender_stage2(self, initial_lots, initial_data, features, initial_bids),
        key=[initial_lots, initial_data, features, initial_bids],
    )


def create_initial_tender_stage2(self, initial_lots=None, initial_data=None, features=None, initial_bids=None):
    """the second stage tender of the initial data reaches the initial status (the dialogue goes first)"""
    if initial_lots is None:
        initial_lots = self.initial_lots
    if initial_data is None:
        initial_data = self.initial_data
    if initial_bids is None:
        initial_bids = self.initial_bids
    auth = self.app.authorization
    self.app.authorization = ("Basic", ("broker", ""))
    data = deepcopy(initial_data)
    if initial_lots:  # add lots
        lots = []
        for i in initial_lots:
            lot = deepcopy(i)
            if "id" not in lot:
                lot["id"] = uuid4().hex
            lots.append(lot)
        data["lots"] = self.lots = lots
        self.initial_lots = lots
        for i, item in enumerate(data["items"]):
            item["relatedLot"] = lots[i % len(lots)]["id"]
        for firm in data["shortlistedFirms"]:
            firm["lots"] = [{"id": lot["id"]} for lot in lots]
        for milestone in data["milestones"]:
            milestone["relatedLot"] = lots[0]["id"]
        self.lots_id = [lot["id"] for lot in lots]
    if features:  # add features
        for feature in features:
            if feature["featureOf"] == "lot":
                feature["relatedItem"] = data["lots"][0]["id"]
            if feature["featureOf"] == "item":
                feature["relatedItem"] = data["items"][0]["id"]
        data["features"] = self.features = features
    create_dialogue_stage2(self, data)
    status = self.tender["status"]

    if self.initial_criteria:
        response = self.app.post_json(
            "/tenders/{id}/criteria?acc_token={token}".format(id=self.tender_id, token=self.tender_token),
            {"data": self.initial_criteria},
        )
        self.assertEqual(response.status, "201 Created", response.json)
    self.app.authorization = auth
    if self.initial_status in ("draft", "draft.stage2"):
        # the draft of the second stage is the draft.stage2 tender (the owner hasn't activated it yet)
        return
    if initial_bids:
        self.initial_bids_tokens = {}
        response = self.set_status("active.tendering")
        status = response.json["data"]["status"]
        bids = []
        for i in initial_bids:
            # (create_bid responds to the criteria of the tender)
            bid, bid_token = self.create_bid(self.tender_id, i.copy())
            bids.append(bid)
            self.initial_bids_tokens[bid["id"]] = bid_token
        self.bids = self.initial_bids = bids

    if self.initial_status and self.initial_status != status:
        self.set_status(self.initial_status)


# the fields of the second stage tender the API sets (the first stage has no them)
CD_STAGE2_ONLY_FIELDS = (
    "dialogueID",
    "dialogue_token",
    "owner",
    "procurementMethod",
    "shortlistedFirms",
    "status",
    "tenderID",
    "milestones",
)


def dialogue_bids(data):
    """the bids of the dialogue: the firms the data shortlists (the bids of the test data otherwise)"""
    firms = data.get("shortlistedFirms")
    if not firms:
        return test_tender_cd_stage1_bids
    identifiers = []
    for firm in firms:
        if firm["identifier"] not in identifiers:
            identifiers.append(firm["identifier"])
    # (the second stage shortlists 3 firms at least: the other firms bid too)
    for number in range(3 - len(identifiers)):
        identifiers.append({**identifiers[0], "id": f"1234567{number}"})
    bids = []
    for i, identifier in enumerate(identifiers):
        bid = deepcopy(test_tender_cd_stage1_bids[i % len(test_tender_cd_stage1_bids)])
        tenderer = bid["tenderers"][0]
        tenderer["identifier"] = {**tenderer["identifier"], **identifier}
        bids.append(bid)
    return bids


def create_dialogue_stage2(self, data):
    """
    The second stage tender of the data (the items, the lots, the features, the procuring entity):
    the owner publishes the dialogue (the first stage), the firms bid and are admitted, the owner sends
    the dialogue to the second stage (the API creates the second stage tender in draft.stage2),
    the owner gets the access to it (the response of the credentials: the tender and its token)
    """
    with change_auth(self.app, ("Basic", ("broker", ""))):
        return _create_dialogue_stage2(self, data)


def _create_dialogue_stage2(self, data):
    stage1_data = {k: deepcopy(v) for k, v in data.items() if k not in CD_STAGE2_ONLY_FIELDS}
    stage1_data["procurementMethodType"] = data["procurementMethodType"].removesuffix(".stage2")
    criteria = stage1_data.pop("criteria", None)
    set_tender_periods(stage1_data)
    eu = stage1_data["procurementMethodType"].endswith("EU")
    response = self.app.post_json(
        "/tenders",
        {"data": stage1_data, "config": deepcopy(test_tender_cdeu_config if eu else test_tender_cdua_config)},
    )
    self.assertEqual(response.status, "201 Created", response.json)
    self.tender_id = response.json["data"]["id"]
    # (the token of the dialogue gives the access to the second stage)
    self.tender_token = self.dialogue_token = dialogue_token = response.json["access"]["token"]

    # the first stage goes on by its real flow
    stage2_attrs = {
        "status_flow": self.status_flow,
        "status_aliases": self.status_aliases,
        "default_bids": self.default_bids,
        "contract_proforma_required": self.contract_proforma_required,
        "bids_have_parameters": self.bids_have_parameters,
    }
    self.status_flow = CD_STAGE1_STATUS_FLOW
    self.status_aliases = CD_STAGE1_STATUS_ALIASES
    self.default_bids = dialogue_bids(data)
    self.contract_proforma_required = False
    self.bids_have_parameters = False
    try:
        self.set_status("active.stage2.pending")
        response = self.app.patch_json(
            f"/tenders/{self.tender_id}?acc_token={dialogue_token}",
            {"data": {"status": "active.stage2.waiting"}},
        )
        self.assertEqual(response.status, "200 OK", response.json)
    finally:
        for name, value in stage2_attrs.items():
            setattr(self, name, value)

    # the second stage tender: the owner of the dialogue gets the access to it
    self.tender_id = response.json["data"]["stage2TenderID"]
    credentials = self.app.patch_json(f"/tenders/{self.tender_id}/credentials?acc_token={dialogue_token}", {})
    self.assertEqual(credentials.status, "200 OK", credentials.json)
    self.tender_token = credentials.json["access"]["token"]
    self.tender = credentials.json["data"]
    self.assertEqual(self.tender["owner"], "broker")
    if data.get("milestones"):
        # (the milestones aren't passed to the second stage: the owner sets them)
        response = self.app.patch_json(
            f"/tenders/{self.tender_id}?acc_token={self.tender_token}",
            {"data": {"milestones": data["milestones"]}},
        )
        self.assertEqual(response.status, "200 OK", response.json)
        self.tender = response.json["data"]
    if criteria:
        # the owner adds the criteria of the second stage
        response = self.app.post_json(
            f"/tenders/{self.tender_id}/criteria?acc_token={self.tender_token}", {"data": criteria}
        )
        self.assertEqual(response.status, "201 Created", response.json)
    # (the response of the creation: the second stage tender and the access to it)
    return SimpleNamespace(
        status=credentials.status,
        content_type=credentials.content_type,
        json={"data": self.tender, "access": credentials.json["access"]},
    )
