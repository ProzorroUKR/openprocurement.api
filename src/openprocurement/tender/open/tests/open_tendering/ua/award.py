import unittest

from openprocurement.api.tests.base import snitch
from openprocurement.tender.open.tests.below_threshold.award import (
    Tender2LotAwardDocumentResourceTestMixin,
    TenderAwardComplaintDocumentResourceTestMixin,
    TenderAwardComplaintResourceTestMixin,
    TenderAwardDocumentResourceTestMixin,
    TenderAwardResourceTestMixin,
)
from openprocurement.tender.open.tests.below_threshold.award_blanks import (
    create_tender_award_document_json_bulk,
    create_tender_lots_award_complaint_document,
    get_tender_lot_award_complaint,
    get_tender_lot_award_complaints,
    patch_tender_lot_award_lots_none,
)
from openprocurement.tender.open.tests.below_threshold.base import (
    test_tender_below_draft_complaint,
    test_tender_below_lots,
    test_tender_below_supplier,
)
from openprocurement.tender.core.tests.utils import change_auth, generate_req_response
from openprocurement.tender.open.tests.above_threshold.award_blanks import award_sign
from openprocurement.tender.open.tests.above_threshold_ua.award_blanks import (
    bot_patch_tender_award_complaint,
    bot_patch_tender_award_complaint_forbidden,
    create_award_requirement_response,
    create_award_requirement_response_evidence,
    create_tender_award_claim,
    create_tender_award_complaint,
    create_tender_award_complaint_after_2020_04_19,
    create_tender_award_complaint_not_active,
    create_tender_award_no_scale_invalid,
    create_tender_lot_award,
    create_tender_lot_award_complaint,
    create_tender_lots_award,
    create_tender_lots_award_complaint,
    get_award_requirement_response,
    get_award_requirement_response_evidence,
    last_award_unsuccessful_next_check,
    patch_award_requirement_response,
    patch_award_requirement_response_evidence,
    patch_tender_award_active,
    patch_tender_award_complaint,
    patch_tender_award_complaint_document,
    patch_tender_lot_award,
    patch_tender_lot_award_complaint,
    patch_tender_lot_award_unsuccessful,
    patch_tender_lots_award,
    patch_tender_lots_award_complaint,
    patch_tender_lots_award_complaint_document,
    put_tender_lots_award_complaint_document,
    review_tender_award_claim,
    review_tender_award_complaint,
    review_tender_award_stopping_complaint,
    tender_award_complaint_period,
)
from openprocurement.tender.open.tests.open_tendering.ua.award_blanks import (
    award_activation_blocked_by_exclusion_criteria,
    rejection_reasons_dictionaries,
    patch_tender_award_rejection_reasons,
    patch_tender_award_rejection_reasons_cancelled,
    patch_tender_award_rejection_reasons_invalid_code,
    patch_tender_award_rejection_reasons_law_4888_procedure,
    patch_tender_award_rejection_reasons_required,
    patch_tender_award_rejection_reasons_rogue_fields,
)
from openprocurement.tender.open.tests.open_tendering.ua.base import (
    BaseTenderOpenTenderingUAContentWebTest,
    test_tender_open_tendering_ua_bids,
    test_tender_open_tendering_ua_criteria,
)


class TenderOpenTenderingUAAwardComplaintResourceTestMixin:
    test_create_tender_award_claim = snitch(create_tender_award_claim)
    test_create_tender_award_complaint_not_active = snitch(create_tender_award_complaint_not_active)
    test_create_tender_award_complaint_after_2020_04_19 = snitch(create_tender_award_complaint_after_2020_04_19)
    test_create_tender_award_complaint = snitch(create_tender_award_complaint)
    test_patch_tender_award_complaint = snitch(patch_tender_award_complaint)
    test_review_tender_award_complaint = snitch(review_tender_award_complaint)
    test_review_tender_award_claim = snitch(review_tender_award_claim)
    test_review_tender_award_stopping_complaint = snitch(review_tender_award_stopping_complaint)
    test_create_tender_award_no_scale_invalid = snitch(create_tender_award_no_scale_invalid)
    test_bot_patch_tender_award_complaint = snitch(bot_patch_tender_award_complaint)
    test_bot_patch_tender_award_complaint_forbidden = snitch(bot_patch_tender_award_complaint_forbidden)


class TenderAwardRequirementResponseTestMixin:
    initial_criteria = test_tender_open_tendering_ua_criteria

    test_create_award_requirement_response = snitch(create_award_requirement_response)
    test_patch_award_requirement_response = snitch(patch_award_requirement_response)
    test_get_award_requirement_response = snitch(get_award_requirement_response)


class TenderAwardRequirementResponseEvidenceTestMixin:
    initial_criteria = test_tender_open_tendering_ua_criteria

    test_create_award_requirement_response_evidence = snitch(create_award_requirement_response_evidence)
    test_patch_award_requirement_response_evidence = snitch(patch_award_requirement_response_evidence)
    test_get_award_requirement_response_evidence = snitch(get_award_requirement_response_evidence)


class TenderLotAwardResourceTest(BaseTenderOpenTenderingUAContentWebTest, TenderAwardResourceTestMixin):
    initial_status = "active.qualification"
    initial_lots = test_tender_below_lots
    initial_bids = test_tender_open_tendering_ua_bids

    test_create_lot_award = snitch(create_tender_lot_award)
    test_patch_tender_lot_award = snitch(patch_tender_lot_award)
    test_patch_tender_lot_award_unsuccessful = snitch(patch_tender_lot_award_unsuccessful)
    test_patch_tender_lot_award_lots_none = snitch(patch_tender_lot_award_lots_none)
    test_patch_tender_award_active = snitch(patch_tender_award_active)
    test_tender_award_complaint_period = snitch(tender_award_complaint_period)
    test_last_award_unsuccessful_next_check = snitch(last_award_unsuccessful_next_check)
    test_award_sign = snitch(award_sign)


class Tender2LotAwardResourceTest(BaseTenderOpenTenderingUAContentWebTest):
    initial_status = "active.qualification"
    initial_lots = 2 * test_tender_below_lots
    initial_bids = test_tender_open_tendering_ua_bids

    test_create_tender_lots_award = snitch(create_tender_lots_award)
    test_patch_tender_lots_award = snitch(patch_tender_lots_award)


class TenderAwardPendingResourceTestCase(BaseTenderOpenTenderingUAContentWebTest):
    initial_status = "active.qualification"
    initial_bids = test_tender_open_tendering_ua_bids

    def setUp(self):
        super().setUp()
        # Create award
        with change_auth(self.app, ("Basic", ("token", ""))):
            response = self.app.post_json(
                "/tenders/{}/awards".format(self.tender_id),
                {
                    "data": {
                        "suppliers": [test_tender_below_supplier],
                        "status": "pending",
                        "bid_id": self.initial_bids[0]["id"],
                        "lotID": self.initial_bids[0]["lotValues"][0]["relatedLot"] if self.initial_lots else None,
                    }
                },
            )
        award = response.json["data"]
        self.award_id = award["id"]


class TenderAwardExclusionCriteriaTest(TenderAwardPendingResourceTestCase):
    initial_criteria = test_tender_open_tendering_ua_criteria

    test_award_activation_blocked_by_exclusion_criteria = snitch(award_activation_blocked_by_exclusion_criteria)


class TenderAwardActiveResourceTestCase(TenderAwardPendingResourceTestCase):
    def setUp(self):
        super().setUp()
        self.add_sign_doc(self.tender_id, self.tender_token, docs_url=f"/awards/{self.award_id}/documents")

        with change_auth(self.app, ("Basic", ("token", ""))):
            self.app.patch_json(
                "/tenders/{}/awards/{}".format(self.tender_id, self.award_id),
                {"data": {"status": "active", "qualified": True, "eligible": True}},
            )
        self.bid_token = self.initial_bids_tokens[self.initial_bids[0]["id"]]


class TenderAwardRejectionReasonsResourceTestMixin:
    test_patch_tender_award_rejection_reasons_required = snitch(patch_tender_award_rejection_reasons_required)
    test_patch_tender_award_rejection_reasons_law_4888_procedure = snitch(
        patch_tender_award_rejection_reasons_law_4888_procedure
    )
    test_patch_tender_award_rejection_reasons_rogue_fields = snitch(patch_tender_award_rejection_reasons_rogue_fields)
    test_patch_tender_award_rejection_reasons_invalid_code = snitch(patch_tender_award_rejection_reasons_invalid_code)
    test_patch_tender_award_rejection_reasons = snitch(patch_tender_award_rejection_reasons)
    test_patch_tender_award_rejection_reasons_cancelled = snitch(patch_tender_award_rejection_reasons_cancelled)


class TenderAwardRejectionReasonsResourceTest(
    TenderAwardPendingResourceTestCase,
    TenderAwardRejectionReasonsResourceTestMixin,
):
    test_rejection_reasons_dictionaries = snitch(rejection_reasons_dictionaries)


class TenderAwardComplaintResourceTest(
    TenderAwardActiveResourceTestCase,
    TenderAwardComplaintResourceTestMixin,
    TenderOpenTenderingUAAwardComplaintResourceTestMixin,
):
    pass


class TenderLotAwardComplaintResourceTest(TenderAwardActiveResourceTestCase):
    initial_lots = test_tender_below_lots

    test_create_tender_lot_award_complaint = snitch(create_tender_lot_award_complaint)
    test_patch_tender_lot_award_complaint = snitch(patch_tender_lot_award_complaint)
    test_get_tender_lot_award_complaint = snitch(get_tender_lot_award_complaint)
    test_get_tender_lot_award_complaints = snitch(get_tender_lot_award_complaints)


class Tender2LotAwardComplaintResourceTest(TenderLotAwardComplaintResourceTest):
    initial_lots = 2 * test_tender_below_lots

    test_create_tender_lots_award_complaint = snitch(create_tender_lots_award_complaint)
    test_patch_tender_lots_award_complaint = snitch(patch_tender_lots_award_complaint)


class TenderAwardComplaintResourceTestCase(TenderAwardActiveResourceTestCase):
    def setUp(self):
        super().setUp()

        # Create complaint for award
        bid_token = self.initial_bids_tokens[self.initial_bids[0]["id"]]
        response = self.app.post_json(
            "/tenders/{}/awards/{}/complaints?acc_token={}".format(self.tender_id, self.award_id, bid_token),
            {"data": test_tender_below_draft_complaint},
        )
        complaint = response.json["data"]
        self.complaint_id = complaint["id"]
        self.complaint_owner_token = response.json["access"]["token"]


class TenderAwardComplaintDocumentResourceTest(
    TenderAwardComplaintResourceTestCase, TenderAwardComplaintDocumentResourceTestMixin
):
    test_patch_tender_award_complaint_document = snitch(patch_tender_award_complaint_document)


class Tender2LotAwardComplaintDocumentResourceTest(TenderAwardComplaintResourceTestCase):
    initial_lots = 2 * test_tender_below_lots
    test_create_tender_lots_award_document = snitch(create_tender_lots_award_complaint_document)
    test_put_tender_lots_award_complaint_document = snitch(put_tender_lots_award_complaint_document)
    test_patch_tender_lots_award_complaint_document = snitch(patch_tender_lots_award_complaint_document)


class TenderAwardDocumentResourceTest(TenderAwardPendingResourceTestCase, TenderAwardDocumentResourceTestMixin):
    test_create_tender_award_document_json_bulk = snitch(create_tender_award_document_json_bulk)


class Tender2LotAwardDocumentResourceTest(TenderAwardPendingResourceTestCase, Tender2LotAwardDocumentResourceTestMixin):
    initial_lots = 2 * test_tender_below_lots


class TenderAwardRequirementResponseResourceTest(
    TenderAwardRequirementResponseTestMixin, TenderAwardPendingResourceTestCase
):
    def setUp(self):
        super().setUp()
        response = self.app.get("/tenders/{}/criteria".format(self.tender_id))
        criteria = response.json["data"]

        boolean_requirement_criteria = []
        for criterion in criteria:
            if criterion["source"] in ("procuringEntity",):
                if criterion["requirementGroups"][0]["requirements"][0]["dataType"] == "boolean":
                    boolean_requirement_criteria.append(criterion)

        requirement = boolean_requirement_criteria[0]["requirementGroups"][0]["requirements"][0]
        self.requirement_id = requirement["id"]
        self.requirement_title = requirement["title"]


class TenderAwardRequirementResponsEvidenceResourceTest(
    TenderAwardRequirementResponseEvidenceTestMixin, TenderAwardPendingResourceTestCase
):
    def setUp(self):
        super().setUp()
        response = self.app.get("/tenders/{}/criteria".format(self.tender_id))
        criteria = response.json["data"]

        boolean_requirement_criteria = []
        for criterion in criteria:
            if criterion["source"] in ("procuringEntity",):
                if criterion["requirementGroups"][0]["requirements"][0]["dataType"] == "boolean":
                    boolean_requirement_criteria.append(criterion)

        requirement = boolean_requirement_criteria[0]["requirementGroups"][0]["requirements"][0]
        self.requirement_id = requirement["id"]
        self.requirement_title = requirement["title"]

        request_path = "/tenders/{}/awards/{}/requirement_responses?acc_token={}".format(
            self.tender_id, self.award_id, self.tender_token
        )

        rr_data = generate_req_response(requirement)

        response = self.app.post_json(request_path, {"data": rr_data})
        self.assertEqual(response.status, "201 Created")
        self.assertEqual(response.content_type, "application/json")
        self.rr_id = response.json["data"][0]["id"]

        response = self.app.post_json(
            "/tenders/{}/awards/{}/documents?acc_token={}".format(self.tender_id, self.award_id, self.tender_token),
            {
                "data": {
                    "title": "name.doc",
                    "url": self.generate_docservice_url(),
                    "hash": "md5:" + "0" * 32,
                    "format": "application/msword",
                    "documentType": "eligibilityDocuments",
                }
            },
        )
        self.assertEqual(response.status, "201 Created")
        self.assertEqual(response.content_type, "application/json")
        self.doc_id = response.json["data"]["id"]


def suite():
    suite = unittest.TestSuite()
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(Tender2LotAwardComplaintDocumentResourceTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(Tender2LotAwardComplaintResourceTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(Tender2LotAwardDocumentResourceTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(Tender2LotAwardResourceTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderAwardComplaintDocumentResourceTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderAwardComplaintResourceTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderAwardDocumentResourceTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderAwardRejectionReasonsResourceTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderLotAwardResourceTest))
    return suite


if __name__ == "__main__":
    unittest.main(defaultTest="suite")
