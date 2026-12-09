import os
from copy import deepcopy
from datetime import datetime, timedelta

from openprocurement.api.utils import get_now
from openprocurement.tender.open.tests.below_threshold.base import (
    BaseTenderWebTest as BaseBaseTenderWebTest,
)
from openprocurement.tender.open.tests.below_threshold.base import (
    test_tender_below_buyer,
    test_tender_below_data,
    test_tender_below_supplier,
)
from openprocurement.tender.core.tests.utils import set_tender_multi_buyers

now = datetime.now()
test_tender_reporting_data = test_tender_below_data.copy()
del test_tender_reporting_data["enquiryPeriod"]
del test_tender_reporting_data["tenderPeriod"]

test_tender_reporting_data["procurementMethodType"] = "reporting"
test_tender_reporting_data["procurementMethodRationale"] = "simple"
test_tender_reporting_data["procuringEntity"]["kind"] = "general"

test_tender_negotiation_data = deepcopy(test_tender_reporting_data)
test_tender_negotiation_data["procurementMethodType"] = "negotiation"
test_tender_negotiation_data["causeDetails"] = {
    "code": "additionalConstruction",
    "description": "chupacabra",
}

test_tender_negotiation_data_2items = deepcopy(test_tender_negotiation_data)
test_tender_negotiation_data_2items["items"] = [
    deepcopy(test_tender_negotiation_data_2items["items"][0]),
    deepcopy(test_tender_negotiation_data_2items["items"][0]),
]

test_tender_negotiation_quick_data = deepcopy(test_tender_reporting_data)
test_tender_negotiation_quick_data["procurementMethodType"] = "negotiation.quick"
test_tender_negotiation_quick_data["causeDetails"] = {
    "code": "tenderDecisionAppeal",
    "description": "chupacabra",
}

test_tender_negotiation_quick_data_2items = deepcopy(test_tender_negotiation_quick_data)
test_tender_negotiation_quick_data_2items["items"] = [
    deepcopy(test_tender_negotiation_quick_data_2items["items"][0]),
    deepcopy(test_tender_negotiation_quick_data_2items["items"][0]),
]

test_lots = [
    {"title": "lot title", "description": "lot description", "value": deepcopy(test_tender_negotiation_data["value"])}
]

test_tender_data_multi_buyers = set_tender_multi_buyers(
    test_tender_reporting_data,
    test_tender_reporting_data["items"][0],
    test_tender_below_buyer,
)

test_tender_negotiation_data_multi_buyers = set_tender_multi_buyers(
    test_tender_negotiation_data,
    test_tender_negotiation_data["items"][0],
    test_tender_below_buyer,
)

test_tender_negotiation_quick_data_multi_buyers = set_tender_multi_buyers(
    test_tender_negotiation_quick_data,
    test_tender_negotiation_quick_data["items"][0],
    test_tender_below_buyer,
)

test_tender_reporting_config = {
    "hasAuction": False,
    "hasAwardingOrder": True,
    "hasValueRestriction": True,
    "valueCurrencyEquality": True,
    "hasPrequalification": False,
    "minBidsNumber": 1,
    "hasPreSelectionAgreement": False,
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
    "minTenderingDuration": 0,
    "hasEnquiries": False,
    "minEnquiriesDuration": 0,
    "enquiryPeriodRegulation": 0,
    "restricted": False,
}

test_tender_negotiation_config = {
    "hasAuction": False,
    "hasAwardingOrder": True,
    "hasValueRestriction": True,
    "valueCurrencyEquality": True,
    "hasPrequalification": False,
    "minBidsNumber": 1,
    "hasPreSelectionAgreement": False,
    "hasTenderComplaints": False,
    "hasAwardComplaints": True,
    "hasCancellationComplaints": True,
    "hasValueEstimation": True,
    "hasQualificationComplaints": False,
    "tenderComplainRegulation": 0,
    "qualificationComplainDuration": 0,
    "awardComplainDuration": 5,
    "cancellationComplainDuration": 10,
    "clarificationUntilDuration": 0,
    "qualificationDuration": 0,
    "minTenderingDuration": 0,
    "hasEnquiries": False,
    "minEnquiriesDuration": 0,
    "enquiryPeriodRegulation": 0,
    "restricted": False,
}

test_tender_negotiation_quick_config = {
    "hasAuction": False,
    "hasAwardingOrder": True,
    "hasValueRestriction": True,
    "valueCurrencyEquality": True,
    "hasPrequalification": False,
    "minBidsNumber": 1,
    "hasPreSelectionAgreement": False,
    "hasTenderComplaints": False,
    "hasAwardComplaints": True,
    "hasCancellationComplaints": True,
    "hasValueEstimation": True,
    "hasQualificationComplaints": False,
    "tenderComplainRegulation": 0,
    "qualificationComplainDuration": 0,
    "awardComplainDuration": 3,
    "cancellationComplainDuration": 10,
    "clarificationUntilDuration": 0,
    "qualificationDuration": 0,
    "minTenderingDuration": 0,
    "hasEnquiries": False,
    "minEnquiriesDuration": 0,
    "enquiryPeriodRegulation": 0,
    "restricted": False,
}


class BaseTenderWebTest(BaseBaseTenderWebTest):
    relative_to = os.path.dirname(__file__)
    initial_data = test_tender_reporting_data
    initial_config = test_tender_reporting_config
    initial_status = "active"
    initial_bids = None
    initial_lots = None
    initial_auth = ("Basic", ("broker", ""))
    primary_tender_status = "active"  # status, to which tender should be switched from 'draft'
    forbidden_document_modification_actions_status = (
        "complete"  # status, in which operations with tender documents (adding, updating) are forbidden
    )
    forbidden_contract_document_modification_actions_status = (
        "complete"  # status, in which operations with tender's contract documents (adding, updating) are forbidden
    )

    periods = {}

    def set_all_awards_complaint_period_end(self):
        now = get_now()
        startDate = (now - timedelta(days=2)).isoformat()
        endDate = (now - timedelta(days=1)).isoformat()
        tender_document = self.mongodb.tenders.get(self.tender_id)
        for award in tender_document["awards"]:
            award.update({"complaintPeriod": {"startDate": startDate, "endDate": endDate}})
        self.mongodb.tenders.save(tender_document)


class BaseTenderContentWebTest(BaseTenderWebTest):
    initial_status = "active"
    initial_bids = None
    initial_lots = None

    def setUp(self):
        super().setUp()
        self.create_tender()


test_tender_negotiated_without_prior_notice_data = deepcopy(test_tender_negotiation_data)
test_tender_negotiated_without_prior_notice_data["procurementMethodType"] = "negotiatedWithoutPriorNotice"
test_tender_negotiated_without_prior_notice_data["procedure"] = {"accelerated": False}
test_tender_negotiated_without_prior_notice_data["causeDetails"] = {
    "code": "twiceUnsuccessful",
    "title": "chupacabra",
    "scheme": "LAW4888",
}
test_tender_negotiated_without_prior_notice_data["lots"] = [{**deepcopy(test_lots[0]), "id": "c" * 32}]
for item in test_tender_negotiated_without_prior_notice_data["items"]:
    item["relatedLot"] = "c" * 32

test_tender_negotiated_without_prior_notice_multilot_data = deepcopy(test_tender_negotiated_without_prior_notice_data)
test_tender_negotiated_without_prior_notice_multilot_data["lots"] += deepcopy(test_lots)

test_tender_negotiated_without_prior_notice_config = deepcopy(test_tender_negotiation_config)
test_tender_negotiated_without_prior_notice_config["hasAwardingOrder"] = False
test_tender_negotiated_without_prior_notice_config["awardComplainDuration"] = 10

test_other_supplier = deepcopy(test_tender_below_supplier)
test_other_supplier["identifier"]["id"] = "00037257"
test_other_supplier["name"] = "Інший учасник переговорів"


class BaseNegotiatedWithoutPriorNoticeWebTest(BaseTenderWebTest):
    initial_data = test_tender_negotiated_without_prior_notice_data
    initial_config = test_tender_negotiated_without_prior_notice_config
    initial_status = "draft"

    def setUp(self):
        super().setUp()
        self.create_tender()

    def tender_url(self, path=""):
        return f"/tenders/{self.tender_id}{path}?acc_token={self.tender_token}"

    def create_award(self, supplier=None, lot_id=None, status=201):
        data = {
            "suppliers": [supplier or test_tender_below_supplier],
            "value": {"amount": 469, "currency": "UAH", "valueAddedTaxIncluded": False},
        }
        data["lotID"] = lot_id or self.initial_data["lots"][0]["id"]
        response = self.app.post_json(self.tender_url("/awards"), {"data": data}, status=status)
        return response.json["data"] if status == 201 else response

    def patch_award(self, award_id, data, status=200):
        return self.app.patch_json(self.tender_url(f"/awards/{award_id}"), {"data": data}, status=status)

    def activate_award(self, award_id, status=200, sign=True):
        if sign:
            self.add_sign_doc(self.tender_id, self.tender_token, docs_url=f"/awards/{award_id}/documents")
        return self.patch_award(
            award_id,
            {"status": "active", "qualified": True, "description": "the best offer"},
            status=status,
        )

    def sign_award_again(self, award_id):
        award = self.app.get(f"/tenders/{self.tender_id}/awards/{award_id}").json["data"]
        doc_id = next(doc["id"] for doc in award["documents"] if doc["documentType"] == "notice")
        return self.add_sign_doc(
            self.tender_id, self.tender_token, docs_url=f"/awards/{award_id}/documents", doc_id=doc_id
        )

    def publish(self, *award_ids):
        for award_id in award_ids:
            response = self.activate_award(award_id)
            self.assertEqual(response.json["data"]["status"], "active")
        response = self.app.patch_json(self.tender_url(), {"data": {"status": "active.awarded"}})
        self.assertEqual(response.json["data"]["status"], "active.awarded")
        return response

    def get_tender(self):
        return self.app.get(f"/tenders/{self.tender_id}").json["data"]

    def end_award_complaint_periods(self):
        tender = self.mongodb.tenders.get(self.tender_id)
        for award in tender["awards"]:
            if award.get("complaintPeriod"):
                award["complaintPeriod"]["endDate"] = award["complaintPeriod"]["startDate"]
        self.mongodb.tenders.save(tender)
