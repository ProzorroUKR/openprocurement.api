import copy
import os
from datetime import timedelta

from openprocurement.api.constants import SANDBOX_MODE
from openprocurement.api.constants_env import RELEASE_ECRITERIA_ARTICLE_17
from openprocurement.api.tests.base import test_signer_info
from openprocurement.api.utils import calculate_date, get_now
from openprocurement.tender.core.tests.base import (
    get_criteria_by_ids,
    test_article_20_criteria,
    test_criteria_all_law_4888,
)
from openprocurement.tender.core.tests.utils import change_auth, set_tender_multi_buyers, set_tender_periods
from openprocurement.tender.open.tests.below_threshold.base import (
    test_tender_below_buyer,
    test_tender_below_milestones,
)
from openprocurement.tender.open.tests.open_tendering.eu.periods import PERIODS
from openprocurement.tender.open.tests.open_tendering.ua.base import BaseTenderOpenTenderingUAWebTest

test_tender_open_tendering_eu_milestones = copy.deepcopy(test_tender_below_milestones)

test_tender_open_tendering_eu_supplier = {
    "name": "Державне управління справами",
    "name_en": "State administration",
    "identifier": {
        "legalName_en": "dus.gov.ua",
        "legalName": "Державне управління справами",
        "scheme": "UA-IPN",
        "id": "00037256",
        "uri": "http://www.dus.gov.ua/",
    },
    "address": {
        "countryName": "Україна",
        "postalCode": "01220",
        "region": "м. Київ",
        "locality": "м. Київ",
        "streetAddress": "вул. Банкова, 11, корпус 1",
    },
    "contactPoint": {
        "name": "Державне управління справами",
        "name_en": "State administration",
        "telephone": "+0440000000",
    },
    "scale": "micro",
    "signerInfo": test_signer_info,
}

test_tender_open_tendering_eu_bids = [
    {
        "tenderers": [copy.deepcopy(test_tender_open_tendering_eu_supplier)],
        "value": {"amount": 469, "currency": "UAH", "valueAddedTaxIncluded": False},
    },
    {
        "tenderers": [copy.deepcopy(test_tender_open_tendering_eu_supplier)],
        "value": {"amount": 479, "currency": "UAH", "valueAddedTaxIncluded": False},
    },
]

for bid in test_tender_open_tendering_eu_bids:
    if get_now() < RELEASE_ECRITERIA_ARTICLE_17:
        bid["selfEligible"] = True

test_tender_open_tendering_eu_three_bids = copy.deepcopy(test_tender_open_tendering_eu_bids)
test_tender_open_tendering_eu_three_bids.append(
    {
        "tenderers": [test_tender_open_tendering_eu_supplier.copy()],
        "value": {"amount": 489, "currency": "UAH", "valueAddedTaxIncluded": False},
    }
)
for bid in test_tender_open_tendering_eu_three_bids:
    if get_now() < RELEASE_ECRITERIA_ARTICLE_17:
        bid["selfEligible"] = True

now = get_now()

test_tender_open_tendering_eu_procuring_entity = {
    "kind": "general",
    "name": "Державне управління справами",
    "name_en": "State administration",
    "identifier": {
        "legalName_en": "dus.gov.ua",
        "scheme": "UA-EDR",
        "id": "00037256",
        "uri": "http://www.dus.gov.ua/",
    },
    "address": {
        "countryName": "Україна",
        "postalCode": "01220",
        "region": "м. Київ",
        "locality": "м. Київ",
        "streetAddress": "вул. Банкова, 11, корпус 1",
    },
    "contactPoint": {
        "name": "Державне управління справами",
        "name_en": "State administration",
        "telephone": "+0440000000",
    },
    "signerInfo": test_signer_info,
}

test_tender_open_tendering_eu_data = {
    "title": "футляри до державних нагород",
    "title_en": "Cases for state awards",
    "mainProcurementCategory": "goods",
    "procuringEntity": test_tender_open_tendering_eu_procuring_entity.copy(),
    "value": {"amount": 500, "currency": "UAH"},
    "items": [
        {
            "description": "футляри до державних нагород",
            "description_en": "Cases for state awards",
            "classification": {"scheme": "ДК021", "id": "44617100-9", "description": "Cartons"},
            "additionalClassifications": [
                {
                    "scheme": "ДКПП",
                    "id": "17.21.1",
                    "description": "папір і картон гофровані, паперова й картонна тара",
                }
            ],
            "unit": {"name": "item", "code": "KGM"},
            "quantity": 5,
            "deliveryDate": {
                "startDate": calculate_date(now, timedelta(days=2)).isoformat(),
                "endDate": calculate_date(now, timedelta(days=5)).isoformat(),
            },
            "deliveryAddress": {
                "countryName": "Україна",
                "postalCode": "79000",
                "region": "м. Київ",
                "locality": "м. Київ",
                "streetAddress": "вул. Банкова 1",
            },
        }
    ],
    "procurementMethodType": "openTendering",
    "procedure": {"euPublished": True},
    "milestones": test_tender_open_tendering_eu_milestones,
}
set_tender_periods(test_tender_open_tendering_eu_data, start=now)
if SANDBOX_MODE:
    test_tender_open_tendering_eu_data["procurementMethodDetails"] = "quick, accelerator=1440"

test_tender_open_tendering_eu_features_data = test_tender_open_tendering_eu_data.copy()
test_tender_open_tendering_eu_features_item = test_tender_open_tendering_eu_features_data["items"][0].copy()
test_tender_open_tendering_eu_features_item["id"] = "1"
test_tender_open_tendering_eu_features_data["items"] = [test_tender_open_tendering_eu_features_item]
test_tender_open_tendering_eu_features_data["features"] = [
    {
        "code": "OCDS-123454-AIR-INTAKE",
        "featureOf": "item",
        "relatedItem": "1",
        "title": "Потужність всмоктування",
        "title_en": "Air Intake",
        "description": "Ефективна потужність всмоктування пилососа, в ватах (аероватах)",
        "enum": [{"value": 0.1, "title": "До 1000 Вт"}, {"value": 0.15, "title": "Більше 1000 Вт"}],
    },
    {
        "code": "OCDS-123454-YEARS",
        "featureOf": "tenderer",
        "title": "Років на ринку",
        "title_en": "Years trading",
        "description": "Кількість років, які організація учасник працює на ринку",
        "enum": [
            {"value": 0.05, "title": "До 3 років"},
            {"value": 0.1, "title": "Більше 3 років, менше 5 років"},
            {"value": 0.15, "title": "Більше 5 років"},
        ],
    },
]

test_tender_open_tendering_eu_lots = [
    {
        "title": "lot title",
        "title_en": "lot title en",
        "description": "lot description",
        "value": test_tender_open_tendering_eu_data["value"],
        "minimalStep": {"amount": 15, "currency": "UAH"},
    }
]

test_tender_open_tendering_eu_multi_buyers_data = set_tender_multi_buyers(
    test_tender_open_tendering_eu_data,
    test_tender_open_tendering_eu_data["items"][0],
    test_tender_below_buyer,
)

test_tender_open_tendering_eu_restricted_data = test_tender_open_tendering_eu_features_data.copy()

test_tender_open_tendering_eu_restricted_bids = test_tender_open_tendering_eu_bids

test_tender_open_tendering_eu_config = {
    "hasAuction": True,
    "hasAwardingOrder": True,
    "hasValueRestriction": True,
    "valueCurrencyEquality": True,
    "hasPrequalification": True,
    "minBidsNumber": 1,
    "hasPreSelectionAgreement": False,
    "hasTenderComplaints": True,
    "hasAwardComplaints": True,
    "hasCancellationComplaints": True,
    "hasValueEstimation": True,
    "hasQualificationComplaints": True,
    "tenderComplainRegulation": 4,
    "qualificationComplainDuration": 10,
    "awardComplainDuration": 10,
    "cancellationComplainDuration": 10,
    "clarificationUntilDuration": 3,
    "qualificationDuration": 20,
    "minTenderingDuration": 30,
    "hasEnquiries": False,
    "minEnquiriesDuration": 0,
    "enquiryPeriodRegulation": 6,
    "restricted": False,
    "hasMultiSourcing": False,
}

test_tender_open_tendering_eu_required_criteria_ids = {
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
    "CRITERION.EXCLUSION.CONFLICT_OF_INTEREST.PROCEDURE_PREPARATION",
    "CRITERION.EXCLUSION.CONFLICT_OF_INTEREST.PROCEDURE_PARTICIPATION",
    "CRITERION.EXCLUSION.NATIONAL.OTHER",
    "CRITERION.SELECTION.TECHNICAL_PROFESSIONAL_ABILITY.MANAGEMENT.SUBCONTRACTING_PROPORTION",
}

test_tender_open_tendering_eu_optional_criteria_ids = {
    "CRITERION.OTHER.BID.LANGUAGE",
    "CRITERION.OTHER.BID.VALIDITY_PERIOD",
}

test_tender_open_tendering_eu_criteria = get_criteria_by_ids(
    test_criteria_all_law_4888,
    test_tender_open_tendering_eu_required_criteria_ids | test_tender_open_tendering_eu_optional_criteria_ids,
)
test_tender_open_tendering_eu_criteria.extend(test_article_20_criteria[:1])


class BaseTenderWebTest(BaseTenderOpenTenderingUAWebTest):
    default_criteria = test_tender_open_tendering_eu_criteria
    relative_to = os.path.dirname(__file__)
    min_bids_number = 2  # the bids needed for an auction (config.minBidsNumber is 1)
    tender_period_extra_days = 7  # the tender period is extended so that 7 days remain
    initial_data = test_tender_open_tendering_eu_data
    initial_config = test_tender_open_tendering_eu_config
    initial_status = "active.tendering"
    initial_bids = None
    initial_lots = None
    initial_auth = None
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

    periods = PERIODS

    def set_enquiry_period_end(self):
        self.set_status("active.tendering", startend="enquiry_end")

    def set_complaint_period_end(self):
        self.set_status("active.tendering", startend="complaint_end")

    def setUp(self):
        super(BaseTenderOpenTenderingUAWebTest, self).setUp()
        self.app.authorization = self.initial_auth or ("Basic", ("broker", ""))

    def prepare_award(self):
        # switch to active.pre-qualification
        self.set_status("active.pre-qualification", {"id": self.tender_id, "status": "active.tendering"})
        response = self.check_chronograph()
        self.assertEqual(response.json["data"]["status"], "active.pre-qualification")

        # qualify bids
        response = self.app.get("/tenders/{}/qualifications".format(self.tender_id))
        for qualification in response.json["data"]:
            response = self.app.patch_json(
                "/tenders/{}/qualifications/{}?acc_token={}".format(
                    self.tender_id, qualification["id"], self.tender_token
                ),
                {"data": {"status": "active", "qualified": True, "eligible": True}},
            )
            self.assertEqual(response.status, "200 OK")
        self.add_sign_doc(self.tender_id, self.tender_token, document_type="evaluationReports")

        # switch to active.pre-qualification.stand-still
        response = self.app.patch_json(
            "/tenders/{}?acc_token={}".format(self.tender_id, self.tender_token),
            {"data": {"status": "active.pre-qualification.stand-still"}},
        )
        self.assertEqual(response.json["data"]["status"], "active.pre-qualification.stand-still")

        # switch to active.auction
        self.set_status("active.auction", {"id": self.tender_id, "status": "active.pre-qualification.stand-still"})
        response = self.check_chronograph()
        self.assertEqual(response.json["data"]["status"], "active.auction")

        with change_auth(self.app, ("Basic", ("auction", ""))):
            response = self.app.get("/tenders/{}/auction".format(self.tender_id))
            auction_bids_data = response.json["data"]["bids"]
            for lot_id in self.initial_lots:
                response = self.app.post_json(
                    "/tenders/{}/auction/{}".format(self.tender_id, lot_id["id"]),
                    {
                        "data": {
                            "bids": [
                                {
                                    "id": b["id"],
                                    "lotValues": [
                                        {
                                            "relatedLot": l["relatedLot"],
                                            "value": (
                                                {
                                                    "yearlyPaymentsPercentage": l["value"]["yearlyPaymentsPercentage"],
                                                    "contractDuration": l["value"]["contractDuration"],
                                                }
                                                if "contractDuration" in l["value"]
                                                else {"amount": l["value"]["amount"]}
                                            ),
                                        }
                                        for l in b["lotValues"]
                                    ],
                                }
                                for b in auction_bids_data
                            ]
                        }
                    },
                )
                self.assertEqual(response.status, "200 OK")
                self.assertEqual(response.content_type, "application/json")
        response = self.app.get("/tenders/{}".format(self.tender_id))
        self.assertEqual(response.json["data"]["status"], "active.qualification")


class BaseTenderContentWebTest(BaseTenderWebTest):
    initial_status = "active.tendering"
    initial_bids = None
    initial_lots = None

    def setUp(self):
        super().setUp()
        self.create_tender()
