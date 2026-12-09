import unittest

from openprocurement.api.tests.base import snitch
from openprocurement.tender.arma.tests.complex_asset.base import (
    BaseTenderContentWebTest,
    test_tender_arma_bids,
    test_tender_arma_lots,
)
from openprocurement.tender.arma.tests.complex_asset.document_blanks import (
    create_acceptance_report_document_pre_qualification,
)
from openprocurement.tender.open.tests.below_threshold.document import (
    TenderDocumentResourceTestMixin,
)


class TenderDocumentResourceTest(BaseTenderContentWebTest, TenderDocumentResourceTestMixin):
    # the documents of the draft tender (the active one has the notice document already)
    initial_status = "draft"
    initial_auth = ("Basic", ("broker", ""))
    should_add_contract_proforma_doc = False


class TenderDraftDocumentResourceTest(TenderDocumentResourceTest):
    initial_status = "draft"
    initial_auth = ("Basic", ("broker", ""))


class TenderPreQualificationDocumentResourceTest(BaseTenderContentWebTest):
    initial_status = "active.pre-qualification"
    initial_bids = test_tender_arma_bids
    initial_lots = test_tender_arma_lots
    initial_auth = ("Basic", ("broker", ""))

    test_create_acceptance_report_document = snitch(create_acceptance_report_document_pre_qualification)


def suite():
    suite = unittest.TestSuite()
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderDocumentResourceTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderDraftDocumentResourceTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderPreQualificationDocumentResourceTest))
    return suite


if __name__ == "__main__":
    unittest.main(defaultTest="suite")
