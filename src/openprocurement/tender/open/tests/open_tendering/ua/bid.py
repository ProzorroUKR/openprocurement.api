import unittest
from copy import deepcopy
from datetime import timedelta
from unittest.mock import patch

from openprocurement.api.tests.base import snitch
from openprocurement.api.utils import calculate_date, get_now
from openprocurement.tender.core.tests.utils import (
    set_bid_items,
    set_bid_lotvalues,
    set_bid_responses,
)
from openprocurement.tender.open.tests.above_threshold_ua.bid_blanks import (
    bid_activate,
    bid_activate_with_cancelled_tenderer_criterion,
    bid_Administrator_change,
    bid_invalidation_after_requirement_put,
    bids_activation_on_tender_documents,
    bids_related_product,
    create_bid_after_removing_lot,
    create_bid_requirement_response,
    create_bid_requirement_response_evidence,
    create_tender_bid_no_scale_invalid,
    create_tender_biddder_invalid,
    create_tender_bidder,
    create_tender_bidder_document_json,
    create_tender_bidder_document_nopending_json,
    create_tender_bidder_with_selfQualified,
    delete_tender_bidder,
    doc_date_modified,
    draft1_bid,
    draft2_bids,
    features_bidder,
    features_bidder_invalid,
    get_bid_requirement_response,
    get_bid_requirement_response_evidence,
    get_tender_bidder,
    get_tender_tenderers,
    patch_bid_during_qualification_forbidden,
    patch_bid_during_qualification_with_24h_milestone,
    patch_bid_requirement_response,
    patch_bid_requirement_response_evidence,
    patch_bid_with_responses,
    patch_tender_bidder,
    patch_tender_bidder_decimal_problem,
    patch_tender_bidder_document_json,
    patch_tender_draft_bidder,
    patch_tender_with_bids_lots_none,
    put_tender_bidder_document_json,
    tender_bidder_confidential_document,
)
from openprocurement.tender.open.tests.below_threshold.base import (
    test_tender_below_author,
    test_tender_below_lots,
    test_tender_below_supplier,
)
from openprocurement.tender.open.tests.below_threshold.bid_blanks import (
    bid_proposal_doc,
    create_tender_bid_with_document,
    create_tender_bid_with_document_invalid,
    create_tender_bid_with_documents,
    not_found,
    patch_pending_bid,
    patch_tender_bid_with_exceeded_lot_values,
    post_tender_bid_with_exceeded_lot_values,
)
from openprocurement.tender.open.tests.open_tendering.ua.award import (
    TenderAwardActiveResourceTestCase,
    TenderAwardPendingResourceTestCase,
)
from openprocurement.tender.open.tests.open_tendering.ua.base import (
    BaseTenderOpenTenderingUAContentWebTest,
    test_tender_open_tendering_ua_bids,
    test_tender_open_tendering_ua_criteria,
    test_tender_open_tendering_ua_data,
    test_tender_open_tendering_ua_features_data,
)
from openprocurement.tender.open.tests.open_tendering.ua.bid_blanks import (
    bid_activate_with_invalid_evidence_document_type,
    bid_evidence_document_type,
    bid_evidence_document_version,
    bid_statement_evidence_document_type,
    winner_evidence_document_type,
    winner_evidence_forbidden_after_contract_signed,
)


class TenderBidResourceTestMixin:
    test_create_tender_biddder_invalid = snitch(create_tender_biddder_invalid)
    test_create_tender_bidder = snitch(create_tender_bidder)
    test_create_tender_bidder_with_selfQualified = snitch(create_tender_bidder_with_selfQualified)
    test_patch_tender_bidder = snitch(patch_tender_bidder)
    test_patch_tender_draft_bidder = snitch(patch_tender_draft_bidder)
    test_get_tender_bidder = snitch(get_tender_bidder)
    test_delete_tender_bidder = snitch(delete_tender_bidder)
    test_get_tender_tenderers = snitch(get_tender_tenderers)
    test_bid_Administrator_change = snitch(bid_Administrator_change)
    test_bids_activation_on_tender_documents = snitch(bids_activation_on_tender_documents)
    test_create_tender_bid_no_scale_invalid = snitch(create_tender_bid_no_scale_invalid)
    test_bid_proposal_doc = snitch(bid_proposal_doc)
    test_patch_pending_bid = snitch(patch_pending_bid)


class TenderBidRequirementResponseTestMixin:
    test_create_bid_requirement_response = snitch(create_bid_requirement_response)
    test_patch_bid_requirement_response = snitch(patch_bid_requirement_response)
    test_get_bid_requirement_response = snitch(get_bid_requirement_response)
    test_patch_bid_with_responses = snitch(patch_bid_with_responses)

    initial_criteria = test_tender_open_tendering_ua_criteria

    def setUp(self):
        super().setUp()
        response = self.app.get("/tenders/{}/criteria".format(self.tender_id))
        criteria = response.json["data"]

        boolean_requirement_criteria = []
        for criterion in criteria:
            if criterion["source"] in ("tenderer", "winner"):
                if criterion["requirementGroups"][0]["requirements"][0]["dataType"] == "boolean":
                    boolean_requirement_criteria.append(criterion)

        requirement = boolean_requirement_criteria[0]["requirementGroups"][0]["requirements"][0]
        self.requirement_id = requirement["id"]
        self.requirement_title = requirement["title"]
        requirement = boolean_requirement_criteria[1]["requirementGroups"][0]["requirements"][0]
        self.requirement_2_id = requirement["id"]
        self.requirement_2_title = requirement["title"]


class TenderBidRequirementResponseEvidenceTestMixin:
    test_create_bid_requirement_response_evidence = snitch(create_bid_requirement_response_evidence)
    test_patch_bid_requirement_response_evidence = snitch(patch_bid_requirement_response_evidence)
    test_get_bid_requirement_response_evidence = snitch(get_bid_requirement_response_evidence)
    test_bid_activate = snitch(bid_activate)
    test_bid_activate_with_cancelled_tenderer_criterion = snitch(bid_activate_with_cancelled_tenderer_criterion)
    test_bid_evidence_document_version = snitch(bid_evidence_document_version)
    test_bid_activate_with_invalid_evidence_document_type = snitch(bid_activate_with_invalid_evidence_document_type)
    test_bid_evidence_document_type = snitch(bid_evidence_document_type)
    test_bid_statement_evidence_document_type = snitch(bid_statement_evidence_document_type)

    initial_criteria = test_tender_open_tendering_ua_criteria

    def setUp(self):
        super().setUp()
        response = self.app.get("/tenders/{}/criteria".format(self.tender_id))
        criteria = response.json["data"]
        requirement = criteria[0]["requirementGroups"][0]["requirements"][0]
        self.requirement_id = requirement["id"]

        request_path = f"/tenders/{self.tender_id}/bids/{self.bid_id}/requirement_responses?acc_token={self.bid_token}"

        rrs = set_bid_responses(criteria)
        rr_data = rrs[0]

        response = self.app.post_json(request_path, {"data": rr_data})
        self.assertEqual(response.status, "201 Created")
        self.assertEqual(response.content_type, "application/json")
        self.rr_id = response.json["data"][0]["id"]

        response = self.app.post_json(
            "/tenders/{}/bids/{}/documents?acc_token={}".format(self.tender_id, self.bid_id, self.bid_token),
            {
                "data": {
                    "title": "name.doc",
                    "url": self.generate_docservice_url(),
                    "hash": "md5:" + "0" * 32,
                    "format": "application/msword",
                    "documentType": "qualificationDocuments",
                }
            },
        )
        self.assertEqual(response.status, "201 Created")
        self.assertEqual(response.content_type, "application/json")
        self.doc_id = response.json["data"]["id"]


class CreateBidMixin:
    base_bid_status = "pending"

    def setUp(self):
        super().setUp()
        response = self.app.get(f"/tenders/{self.tender_id}")
        tender = response.json["data"]

        bid_data = deepcopy(test_tender_open_tendering_ua_bids[0])
        set_bid_lotvalues(bid_data, self.initial_lots)
        bid_data["status"] = self.base_bid_status
        set_bid_items(self, bid_data)

        # Create bid
        response = self.app.post_json(
            "/tenders/{}/bids".format(self.tender_id),
            {"data": bid_data},
        )
        bid = response.json["data"]
        self.bid_id = bid["id"]
        self.bid_token = response.json["access"]["token"]


class TenderBidResourceTest(BaseTenderOpenTenderingUAContentWebTest, TenderBidResourceTestMixin):
    initial_data = test_tender_open_tendering_ua_data
    initial_status = "active.tendering"
    test_bids_data = test_tender_open_tendering_ua_bids
    author_data = test_tender_below_author
    initial_lots = test_tender_below_lots

    test_draft1_bid = snitch(draft1_bid)
    test_draft2_bids = snitch(draft2_bids)
    test_bids_related_product = snitch(bids_related_product)

    def setUp(self):
        super().setUp()
        response = self.app.get(f"/tenders/{self.tender_id}")
        self.tender_lots = response.json["data"]["lots"]
        self.test_bids_data = []
        for bid in test_tender_open_tendering_ua_bids:
            bid_data = deepcopy(bid)
            set_bid_lotvalues(bid_data, self.tender_lots)
            self.test_bids_data.append(bid_data)


test_tender_data_decimal = deepcopy(test_tender_open_tendering_ua_data)
test_tender_data_decimal["value"]["amount"] = 319400.52
test_tender_lots_decimal = deepcopy(test_tender_below_lots)
test_tender_lots_decimal[0]["value"] = test_tender_data_decimal["value"]
test_tender_lots_decimal[0]["minimalStep"] = {"amount": 3194.0, "currency": "UAH"}  # (1% of the value)


class TenderBidDecimalResourceTest(BaseTenderOpenTenderingUAContentWebTest):
    initial_data = test_tender_data_decimal
    initial_lots = test_tender_lots_decimal
    initial_status = "active.tendering"
    test_bids_data = test_tender_open_tendering_ua_bids
    author_data = test_tender_below_author

    test_patch_tender_bidder_decimal_problem = snitch(patch_tender_bidder_decimal_problem)


class Tender2LotBidResourceTest(BaseTenderOpenTenderingUAContentWebTest):
    initial_data = test_tender_open_tendering_ua_data
    test_bids_data = test_tender_open_tendering_ua_bids
    initial_lots = 2 * test_tender_below_lots
    initial_status = "active.tendering"

    test_patch_tender_with_bids_lots_none = snitch(patch_tender_with_bids_lots_none)
    test_create_bid_after_removing_lot = snitch(create_bid_after_removing_lot)
    test_post_tender_with_exceeded_lot_values = snitch(post_tender_bid_with_exceeded_lot_values)
    test_patch_tender_with_exceeded_lot_values = snitch(patch_tender_bid_with_exceeded_lot_values)


class TenderBidFeaturesResourceTest(BaseTenderOpenTenderingUAContentWebTest):
    initial_data = test_tender_open_tendering_ua_features_data
    initial_status = "active.tendering"
    test_bids_data = test_tender_open_tendering_ua_bids

    test_features_bidder = snitch(features_bidder)
    test_features_bidder_invalid = snitch(features_bidder_invalid)


class TenderBidDocumentResourceTestMixin:
    test_create_tender_bidder_document_json = snitch(create_tender_bidder_document_json)
    test_put_tender_bidder_document_json = snitch(put_tender_bidder_document_json)
    test_patch_tender_bidder_document_json = snitch(patch_tender_bidder_document_json)
    test_create_tender_bidder_document_nopending_json = snitch(create_tender_bidder_document_nopending_json)
    test_tender_bidder_confidential_document = snitch(tender_bidder_confidential_document)


class TenderBidDocumentResourceTest(
    CreateBidMixin, TenderBidDocumentResourceTestMixin, BaseTenderOpenTenderingUAContentWebTest
):
    initial_status = "active.tendering"
    test_bids_data = test_tender_open_tendering_ua_bids
    author_data = test_tender_below_author
    initial_lots = test_tender_below_lots
    # the bid of the competitor: it's submitted earlier with the same value, it wins the award
    initial_bids = test_tender_open_tendering_ua_bids[:1]

    test_not_found = snitch(not_found)


class TenderBidActivateDocumentTest(CreateBidMixin, BaseTenderOpenTenderingUAContentWebTest):
    initial_status = "active.tendering"
    test_bids_data = test_tender_open_tendering_ua_bids
    author_data = test_tender_below_author
    initial_lots = test_tender_below_lots
    base_bid_status = "draft"
    test_doc_date_modified = snitch(doc_date_modified)


class TenderBidderBatchDocumentResourceTest(BaseTenderOpenTenderingUAContentWebTest):
    initial_status = "active.tendering"
    test_bids_data = test_tender_open_tendering_ua_bids
    bid_data_wo_docs = {
        "tenderers": [test_tender_below_supplier],
        "value": {"amount": 500},
        "selfEligible": True,
        "documents": [],
    }

    create_tender_bid_with_document_invalid = snitch(create_tender_bid_with_document_invalid)
    create_tender_bid_with_document = snitch(create_tender_bid_with_document)
    create_tender_bid_with_documents = snitch(create_tender_bid_with_documents)


class TenderBidRequirementResponseResourceTest(
    TenderBidRequirementResponseTestMixin,
    CreateBidMixin,
    BaseTenderOpenTenderingUAContentWebTest,
):
    initial_data = test_tender_open_tendering_ua_data
    base_bid_status = "draft"
    initial_status = "active.tendering"
    initial_lots = test_tender_below_lots


class TenderBidRequirementResponseEvidenceResourceTest(
    TenderBidRequirementResponseEvidenceTestMixin,
    CreateBidMixin,
    BaseTenderOpenTenderingUAContentWebTest,
):
    initial_data = test_tender_open_tendering_ua_data
    base_bid_status = "draft"
    initial_status = "active.tendering"
    initial_lots = test_tender_below_lots

    test_bid_invalidation_after_requirement_put = snitch(bid_invalidation_after_requirement_put)


@patch(
    "openprocurement.tender.core.procedure.state.award.AWARD_NOTICE_DOC_REQUIRED_FROM",
    calculate_date(get_now(), timedelta(days=1)),
)
class TenderBidWinnerEvidenceTest(TenderAwardActiveResourceTestCase):
    initial_criteria = test_tender_open_tendering_ua_criteria

    test_winner_evidence_document_type = snitch(winner_evidence_document_type)


@patch(
    "openprocurement.tender.core.procedure.state.award.AWARD_NOTICE_DOC_REQUIRED_FROM",
    calculate_date(get_now(), timedelta(days=1)),
)
class Tender2LotBidWinnerEvidenceTest(TenderAwardActiveResourceTestCase):
    initial_criteria = test_tender_open_tendering_ua_criteria
    initial_lots = 2 * test_tender_below_lots

    test_winner_evidence_forbidden_after_contract_signed = snitch(winner_evidence_forbidden_after_contract_signed)


class TenderBidDuringQualification(TenderAwardPendingResourceTestCase):
    test_patch_bid_during_qualification_forbidden = snitch(patch_bid_during_qualification_forbidden)
    test_patch_bid_during_qualification_with_24h_milestone = snitch(patch_bid_during_qualification_with_24h_milestone)


def suite():
    suite = unittest.TestSuite()
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderBidDocumentResourceTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderBidFeaturesResourceTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderBidResourceTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderBidRequirementResponseResourceTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderBidRequirementResponseEvidenceResourceTest))
    return suite


if __name__ == "__main__":
    unittest.main(defaultTest="suite")
