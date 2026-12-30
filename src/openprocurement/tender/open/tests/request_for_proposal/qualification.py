from copy import deepcopy

from openprocurement.api.tests.base import snitch
from openprocurement.tender.core.tests.rejection_reasons import (
    patch_tender_qualification_procedure_rejection_reasons,
    patch_tender_qualification_rejection_reasons_before_law_4888,
)
from openprocurement.tender.open.tests.request_for_proposal.base import (
    TenderContentWebTest,
    test_tender_rfp_author,
    test_tender_rfp_bids,
    test_tender_rfp_config,
)

test_tender_rfp_qualification_config = deepcopy(test_tender_rfp_config)
test_tender_rfp_qualification_config["hasPrequalification"] = True


class TenderQualificationBaseTestCase(TenderContentWebTest):
    initial_status = "active.tendering"  # 'active.pre-qualification' status sets in setUp
    initial_bids = test_tender_rfp_bids
    initial_auth = ("Basic", ("broker", ""))
    author_data = test_tender_rfp_author
    initial_config = test_tender_rfp_qualification_config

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


class TenderQualificationRejectionReasonsResourceTest(TenderQualificationBaseTestCase):
    test_patch_tender_qualification_procedure_rejection_reasons = snitch(
        patch_tender_qualification_procedure_rejection_reasons
    )
    test_patch_tender_qualification_rejection_reasons_before_law_4888 = snitch(
        patch_tender_qualification_rejection_reasons_before_law_4888
    )
