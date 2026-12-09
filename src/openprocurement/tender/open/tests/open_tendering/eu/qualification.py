import unittest

from openprocurement.api.tests.base import snitch
from openprocurement.tender.open.tests.below_threshold.base import (
    test_tender_below_author,
    test_tender_below_draft_complaint,
)
from openprocurement.tender.core.tests.utils import generate_req_response
from openprocurement.tender.open.tests.open_tendering.eu.base import (
    BaseTenderContentWebTest,
    test_tender_open_tendering_eu_bids,
    test_tender_open_tendering_eu_criteria,
    test_tender_open_tendering_eu_lots,
)
from openprocurement.tender.open.tests.open_tendering.eu.qualification_blanks import (
    patch_tender_qualification_rejection_reasons,
    patch_tender_qualification_rejection_reasons_invalid_code,
    patch_tender_qualification_rejection_reasons_required,
    qualification_activation_blocked_by_exclusion_criteria,
)
from openprocurement.tender.open.tests.above_threshold_eu.qualification_blanks import (
    bot_patch_tender_qualification_complaint,
    bot_patch_tender_qualification_complaint_forbidden,
    change_status_to_standstill_with_complaint,
    check_reporting_date_publication,
    check_sign_doc_qualifications_before_stand_still,
    complaint_not_found,
    create_qualification_document,
    create_qualification_document_after_status_change,
    create_qualification_requirement_response,
    create_qualification_requirement_response_evidence,
    create_tender_2lot_qualification_complaint,
    create_tender_2lot_qualification_complaint_document,
    create_tender_lot_qualification_complaint,
    create_tender_qualification_claim,
    create_tender_qualification_complaint,
    create_tender_qualification_complaint_document,
    create_tender_qualification_complaint_invalid,
    create_tender_qualifications_document_json_bulk,
    delete_qualification_document,
    get_qualification_requirement_response,
    get_qualification_requirement_response_evidence,
    get_tender_lot_qualification_complaint,
    get_tender_lot_qualification_complaints,
    get_tender_qualification_complaint,
    get_tender_qualification_complaints,
    get_tender_qualifications,
    get_tender_qualifications_collection,
    lot_get_tender_qualifications_collection,
    lot_patch_tender_qualifications,
    lot_patch_tender_qualifications_lots_none,
    not_found,
    patch_qualification_document,
    patch_qualification_requirement_response,
    patch_qualification_requirement_response_evidence,
    patch_tender_lot_qualification_complaint,
    patch_tender_qualification_complaint,
    patch_tender_qualification_complaint_document,
    patch_tender_qualifications,
    patch_tender_qualifications_after_status_change,
    post_tender_qualifications,
    put_qualification_document,
    put_qualification_document_after_status_change,
    put_tender_2lot_qualification_complaint_document,
    put_tender_qualification_complaint_document,
    review_tender_award_claim,
    review_tender_qualification_complaint,
    switch_bid_status_unsuccessul_to_active,
    switch_pre_qualif_stand_still_to_pre_qualif,
    tender_owner_create_qualification_document,
    tender_qualification_cancelled,
)


# the exclusion criteria of the procedure (Law 4888)
test_tender_open_tendering_eu_exclusion_criteria = [
    criterion
    for criterion in test_tender_open_tendering_eu_criteria
    if criterion["classification"]["id"].startswith("CRITERION.EXCLUSION")
]


class TenderQualificationRequirementResponseTestMixin:
    test_create_qualification_requirement_response = snitch(create_qualification_requirement_response)
    test_patch_qualification_requirement_response = snitch(patch_qualification_requirement_response)
    test_get_qualification_requirement_response = snitch(get_qualification_requirement_response)

    initial_criteria = test_tender_open_tendering_eu_exclusion_criteria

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


class TenderQualificationRequirementResponseEvidenceTestMixin:
    test_create_qualification_requirement_response_evidence = snitch(create_qualification_requirement_response_evidence)
    test_patch_qualification_requirement_response_evidence = snitch(patch_qualification_requirement_response_evidence)
    test_get_qualification_requirement_response_evidence = snitch(get_qualification_requirement_response_evidence)

    initial_criteria = test_tender_open_tendering_eu_exclusion_criteria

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

        request_path = "/tenders/{}/qualifications/{}/requirement_responses?acc_token={}".format(
            self.tender_id, self.qualification_id, self.tender_token
        )

        rr_data = generate_req_response(requirement)

        response = self.app.post_json(request_path, {"data": rr_data})
        self.assertEqual(response.status, "201 Created")
        self.assertEqual(response.content_type, "application/json")
        self.rr_id = response.json["data"][0]["id"]

        auth = self.app.authorization
        self.app.authorization = ("Basic", ("bot", ""))
        response = self.app.post_json(
            "/tenders/{}/qualifications/{}/documents?acc_token={}".format(
                self.tender_id, self.qualification_id, self.tender_token
            ),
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

        self.app.authorization = auth


class TenderQualificationBaseTestCase(BaseTenderContentWebTest):
    initial_status = "active.tendering"  # 'active.pre-qualification' status sets in setUp
    initial_bids = test_tender_open_tendering_eu_bids
    author_data = test_tender_below_author
    initial_lots = test_tender_open_tendering_eu_lots
    initial_auth = ("Basic", ("broker", ""))

    def setUp(self):
        super().setUp()
        # update periods to have possibility to change tender status by chronograph
        self.set_status("active.tendering", startend="end")
        response = self.check_chronograph()
        self.assertEqual(response.json["data"]["status"], "active.pre-qualification")

        response = self.app.get("/tenders/{}/qualifications".format(self.tender_id))
        self.assertEqual(response.content_type, "application/json")
        qualifications = response.json["data"]
        self.qualification_id = qualifications[0]["id"]


class TenderQualificationResourceTest(TenderQualificationBaseTestCase):
    test_post_tender_qualifications = snitch(post_tender_qualifications)
    test_get_tender_qualifications_collection = snitch(get_tender_qualifications_collection)
    test_patch_tender_qualifications = snitch(patch_tender_qualifications)
    test_get_tender_qualifications = snitch(get_tender_qualifications)
    test_patch_tender_qualifications_after_status_change = snitch(patch_tender_qualifications_after_status_change)
    test_check_reporting_date_publication = snitch(check_reporting_date_publication)


class TenderQualificationRejectionReasonsResourceTest(TenderQualificationBaseTestCase):
    test_patch_tender_qualification_rejection_reasons_required = snitch(
        patch_tender_qualification_rejection_reasons_required
    )
    test_patch_tender_qualification_rejection_reasons_invalid_code = snitch(
        patch_tender_qualification_rejection_reasons_invalid_code
    )
    test_patch_tender_qualification_rejection_reasons = snitch(patch_tender_qualification_rejection_reasons)


class Tender2LotQualificationResourceTest(TenderQualificationBaseTestCase):
    initial_status = "active.tendering"  # 'active.pre-qualification.stand-still' status sets in setUp
    initial_lots = 2 * test_tender_open_tendering_eu_lots
    initial_bids = test_tender_open_tendering_eu_bids
    initial_auth = ("Basic", ("broker", ""))

    test_patch_tender_qualifications = snitch(lot_patch_tender_qualifications)
    test_get_tender_qualifications_collection = snitch(lot_get_tender_qualifications_collection)
    test_tender_qualification_cancelled = snitch(tender_qualification_cancelled)
    test_lot_patch_tender_qualifications_lots_none = snitch(lot_patch_tender_qualifications_lots_none)
    test_check_sign_doc_qualifications_before_stand_still = snitch(check_sign_doc_qualifications_before_stand_still)


class TenderQualificationDocumentResourceTest(TenderQualificationBaseTestCase):
    initial_status = "active.tendering"
    initial_bids = test_tender_open_tendering_eu_bids
    initial_auth = ("Basic", ("broker", ""))

    def setUp(self):
        super().setUp()
        # list qualifications
        response = self.app.get("/tenders/{}/qualifications?acc_token={}".format(self.tender_id, self.tender_token))
        self.assertEqual(response.status, "200 OK")
        self.qualifications = response.json["data"]
        self.assertEqual(len(self.qualifications), 2)

    test_not_found = snitch(not_found)
    test_tender_owner_create_qualification_document = snitch(tender_owner_create_qualification_document)
    test_create_qualification_document = snitch(create_qualification_document)
    test_put_qualification_document = snitch(put_qualification_document)
    test_patch_qualification_document = snitch(patch_qualification_document)
    test_delete_qualification_document = snitch(delete_qualification_document)
    test_create_qualification_document_after_status_change = snitch(create_qualification_document_after_status_change)
    test_put_qualification_document_after_status_change = snitch(put_qualification_document_after_status_change)

    test_create_tender_qualifications_document_json_bulk = snitch(create_tender_qualifications_document_json_bulk)


class TenderQualificationComplaintResourceTest(TenderQualificationBaseTestCase):
    initial_status = "active.tendering"  # 'active.pre-qualification.stand-still' status sets in setUp
    initial_bids = test_tender_open_tendering_eu_bids
    initial_auth = ("Basic", ("broker", ""))
    author_data = test_tender_below_author

    def setUp(self):
        super().setUp()

        response = self.app.get("/tenders/{}/qualifications".format(self.tender_id))
        self.assertEqual(response.content_type, "application/json")
        qualifications = response.json["data"]
        self.qualification_id = qualifications[0]["id"]

        for qualification in qualifications:
            response = self.app.patch_json(
                "/tenders/{}/qualifications/{}?acc_token={}".format(
                    self.tender_id, qualification["id"], self.tender_token
                ),
                {"data": {"status": "active", "qualified": True, "eligible": True}},
            )
            self.assertEqual(response.status, "200 OK")
            self.assertEqual(response.json["data"]["status"], "active")

        self.add_sign_doc(self.tender_id, self.tender_token, document_type="evaluationReports")
        response = self.app.patch_json(
            "/tenders/{}?acc_token={}".format(self.tender_id, self.tender_token),
            {"data": {"status": "active.pre-qualification.stand-still"}},
        )
        self.assertEqual(response.status, "200 OK")

    test_create_tender_qualification_complaint_invalid = snitch(create_tender_qualification_complaint_invalid)
    test_create_tender_qualification_complaint = snitch(create_tender_qualification_complaint)
    test_patch_tender_qualification_complaint = snitch(patch_tender_qualification_complaint)
    test_review_tender_qualification_complaint = snitch(review_tender_qualification_complaint)
    test_review_tender_award_claim = snitch(review_tender_award_claim)
    test_get_tender_qualification_complaint = snitch(get_tender_qualification_complaint)
    test_get_tender_qualification_complaints = snitch(get_tender_qualification_complaints)
    test_change_status_to_standstill_with_complaint = snitch(change_status_to_standstill_with_complaint)
    test_bot_patch_tender_qualification_complaint = snitch(bot_patch_tender_qualification_complaint)
    test_bot_patch_tender_qualification_complaint_forbidden = snitch(bot_patch_tender_qualification_complaint_forbidden)


class TenderLotQualificationComplaintResourceTest(TenderQualificationComplaintResourceTest):
    initial_lots = test_tender_open_tendering_eu_lots

    initial_auth = ("Basic", ("broker", ""))

    test_create_tender_qualification_complaint = snitch(create_tender_lot_qualification_complaint)
    test_patch_tender_qualification_complaint = snitch(patch_tender_lot_qualification_complaint)
    test_get_tender_qualification_complaint = snitch(get_tender_lot_qualification_complaint)
    test_get_tender_qualification_complaints = snitch(get_tender_lot_qualification_complaints)
    test_switch_pre_qualif_stand_still_to_pre_qualif = snitch(switch_pre_qualif_stand_still_to_pre_qualif)


class Tender2LotQualificationComplaintResourceTest(TenderLotQualificationComplaintResourceTest):
    initial_lots = 2 * test_tender_open_tendering_eu_lots

    initial_auth = ("Basic", ("broker", ""))
    after_qualification_switch_to = "active.auction"

    test_create_tender_qualification_complaint = snitch(create_tender_2lot_qualification_complaint)


class Tender2LotQualificationClaimResourceTest(Tender2LotQualificationComplaintResourceTest):
    after_qualification_switch_to = "unsuccessful"

    def setUp(self):
        super(TenderQualificationComplaintResourceTest, self).setUp()

        response = self.app.get("/tenders/{}/qualifications".format(self.tender_id))
        self.assertEqual(response.content_type, "application/json")
        qualifications = response.json["data"]
        self.qualification_id = qualifications[0]["id"]

        for qualification in qualifications:
            if qualification["bidID"] == self.initial_bids[0]["id"]:
                response = self.app.patch_json(
                    "/tenders/{}/qualifications/{}?acc_token={}".format(
                        self.tender_id, qualification["id"], self.tender_token
                    ),
                    {"data": {"status": "active", "qualified": True, "eligible": True}},
                )
                self.assertEqual(response.status, "200 OK")
                self.assertEqual(response.json["data"]["status"], "active")
            else:
                response = self.app.patch_json(
                    "/tenders/{}/qualifications/{}?acc_token={}".format(
                        self.tender_id, qualification["id"], self.tender_token
                    ),
                    {"data": self.get_rejection_data({"status": "unsuccessful"})},
                )
                self.assertEqual(response.status, "200 OK")
                self.assertEqual(response.json["data"]["status"], "unsuccessful")
                self.unsuccessful_qualification_id = qualification["id"]

        self.add_sign_doc(self.tender_id, self.tender_token, document_type="evaluationReports")
        response = self.app.patch_json(
            "/tenders/{}?acc_token={}".format(self.tender_id, self.tender_token),
            {"data": {"status": "active.pre-qualification.stand-still"}},
        )
        self.assertEqual(response.status, "200 OK")

    test_create_tender_qualification_claim = snitch(create_tender_qualification_claim)


class TenderQualificationComplaintDocumentResourceTest(TenderQualificationBaseTestCase):
    def setUp(self):
        super().setUp()

        response = self.app.get("/tenders/{}/qualifications".format(self.tender_id))
        self.assertEqual(response.content_type, "application/json")
        qualifications = response.json["data"]
        self.qualification_id = qualifications[0]["id"]

        for qualification in qualifications:
            response = self.app.patch_json(
                "/tenders/{}/qualifications/{}?acc_token={}".format(
                    self.tender_id, qualification["id"], self.tender_token
                ),
                {"data": {"status": "active", "qualified": True, "eligible": True}},
            )
            self.assertEqual(response.status, "200 OK")
            self.assertEqual(response.json["data"]["status"], "active")

        self.add_sign_doc(self.tender_id, self.tender_token, document_type="evaluationReports")
        response = self.app.patch_json(
            "/tenders/{}?acc_token={}".format(self.tender_id, self.tender_token),
            {"data": {"status": "active.pre-qualification.stand-still"}},
        )
        self.assertEqual(response.status, "200 OK")

        # Create complaint for qualification
        response = self.app.post_json(
            "/tenders/{}/qualifications/{}/complaints?acc_token={}".format(
                self.tender_id, self.qualification_id, list(self.initial_bids_tokens.values())[0]
            ),
            {"data": test_tender_below_draft_complaint},
        )
        complaint = response.json["data"]
        self.complaint_id = complaint["id"]
        self.complaint_owner_token = response.json["access"]["token"]

    test_not_found = snitch(complaint_not_found)
    test_create_tender_qualification_complaint_document = snitch(create_tender_qualification_complaint_document)
    test_put_tender_qualification_complaint_document = snitch(put_tender_qualification_complaint_document)
    test_patch_tender_qualification_complaint_document = snitch(patch_tender_qualification_complaint_document)


class Tender2LotQualificationComplaintDocumentResourceTest(TenderQualificationComplaintDocumentResourceTest):
    initial_lots = 2 * test_tender_open_tendering_eu_lots

    initial_auth = ("Basic", ("broker", ""))

    test_create_tender_qualification_complaint_document = snitch(create_tender_2lot_qualification_complaint_document)
    test_put_tender_qualification_complaint_document = snitch(put_tender_2lot_qualification_complaint_document)


class TenderIssueCBD1713Test(Tender2LotQualificationResourceTest):
    test_switch_bid_status_unsuccessul_to_active = snitch(switch_bid_status_unsuccessul_to_active)


class TenderQualificationRequirementResponseResourceTest(
    TenderQualificationRequirementResponseTestMixin,
    TenderQualificationBaseTestCase,
):
    pass


class TenderQualificationRequirementResponseEvidenceResourceTest(
    TenderQualificationRequirementResponseEvidenceTestMixin,
    TenderQualificationBaseTestCase,
):
    pass


class TenderQualificationExclusionCriteriaTest(TenderQualificationBaseTestCase):
    initial_criteria = test_tender_open_tendering_eu_criteria

    test_qualification_activation_blocked_by_exclusion_criteria = snitch(
        qualification_activation_blocked_by_exclusion_criteria
    )


def suite():
    suite = unittest.TestSuite()
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderQualificationResourceTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderQualificationRejectionReasonsResourceTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderQualificationRequirementResponseResourceTest))
    suite.addTest(
        unittest.defaultTestLoader.loadTestsFromTestCase(TenderQualificationRequirementResponseEvidenceResourceTest)
    )
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderQualificationExclusionCriteriaTest))
    return suite


if __name__ == "__main__":
    unittest.main(defaultTest="suite")
