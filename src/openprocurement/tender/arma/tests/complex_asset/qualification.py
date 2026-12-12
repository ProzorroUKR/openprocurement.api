import unittest

from openprocurement.api.tests.base import snitch
from openprocurement.tender.arma.tests.complex_asset.base import (
    BaseTenderContentWebTest,
    test_tender_arma_bids,
    test_tender_arma_lots,
)
from openprocurement.tender.arma.tests.complex_asset.qualification_blanks import (
    check_reporting_date_publication,
    check_sign_doc_qualifications_before_stand_still,
    create_qualification_document,
    create_qualification_document_after_status_change,
    create_qualification_requirement_response,
    create_qualification_requirement_response_evidence,
    create_tender_qualifications_document_json_bulk,
    delete_qualification_document,
    get_qualification_requirement_response,
    get_qualification_requirement_response_evidence,
    get_tender_qualifications,
    get_tender_qualifications_collection,
    lot_get_tender_qualifications_collection,
    lot_patch_tender_qualifications,
    lot_patch_tender_qualifications_lots_none,
    not_found,
    patch_qualification_document,
    patch_qualification_requirement_response,
    patch_qualification_requirement_response_evidence,
    patch_tender_qualifications,
    patch_tender_qualifications_after_status_change,
    post_tender_qualifications,
    put_qualification_document,
    put_qualification_document_after_status_change,
    switch_bid_status_unsuccessul_to_active,
    tender_owner_create_qualification_document,
    tender_qualification_cancelled,
)
from openprocurement.tender.open.tests.below_threshold.base import test_tender_below_author
from openprocurement.tender.core.tests.base import test_exclusion_criteria
from openprocurement.tender.core.constants import (
    PROCURING_ENTITY_EVIDENCE_DOCUMENT_RULES,
)
from openprocurement.tender.core.tests.utils import generate_req_response


class TenderQualificationRequirementResponseTestMixin:
    test_create_qualification_requirement_response = snitch(create_qualification_requirement_response)
    test_patch_qualification_requirement_response = snitch(patch_qualification_requirement_response)
    test_get_qualification_requirement_response = snitch(get_qualification_requirement_response)

    initial_criteria = test_exclusion_criteria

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

    initial_criteria = test_exclusion_criteria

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
        # the document of the evidences of the criterion (the documentType the law 4888 rules require)
        rule = PROCURING_ENTITY_EVIDENCE_DOCUMENT_RULES.get(boolean_requirement_criteria[0]["classification"]["id"])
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
                    "documentType": (rule or {}).get("documentType"),
                }
            },
        )
        self.assertEqual(response.status, "201 Created")
        self.assertEqual(response.content_type, "application/json")
        self.doc_id = response.json["data"]["id"]

        self.app.authorization = auth


class TenderQualificationBaseTestCase(BaseTenderContentWebTest):
    initial_status = "active.tendering"  # 'active.pre-qualification' status sets in setUp
    initial_bids = test_tender_arma_bids
    author_data = test_tender_below_author
    initial_lots = test_tender_arma_lots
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


class Tender2LotQualificationResourceTest(TenderQualificationBaseTestCase):
    initial_status = "active.tendering"  # 'active.pre-qualification.stand-still' status sets in setUp
    initial_lots = 2 * test_tender_arma_lots
    initial_bids = test_tender_arma_bids
    initial_auth = ("Basic", ("broker", ""))

    test_patch_tender_qualifications = snitch(lot_patch_tender_qualifications)
    test_get_tender_qualifications_collection = snitch(lot_get_tender_qualifications_collection)
    test_tender_qualification_cancelled = snitch(tender_qualification_cancelled)
    test_lot_patch_tender_qualifications_lots_none = snitch(lot_patch_tender_qualifications_lots_none)
    test_check_sign_doc_qualifications_before_stand_still = snitch(check_sign_doc_qualifications_before_stand_still)
    test_switch_bid_status_unsuccessul_to_active = snitch(switch_bid_status_unsuccessul_to_active)


class TenderQualificationDocumentResourceTest(TenderQualificationBaseTestCase):
    initial_status = "active.tendering"
    initial_bids = test_tender_arma_bids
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


def suite():
    suite = unittest.TestSuite()
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderQualificationResourceTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderQualificationRequirementResponseResourceTest))
    suite.addTest(
        unittest.defaultTestLoader.loadTestsFromTestCase(TenderQualificationRequirementResponseEvidenceResourceTest)
    )
    return suite


if __name__ == "__main__":
    unittest.main(defaultTest="suite")
