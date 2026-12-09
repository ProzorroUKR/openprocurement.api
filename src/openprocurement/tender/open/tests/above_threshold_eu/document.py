import unittest

from openprocurement.tender.open.tests.below_threshold.document import (
    TenderDocumentResourceTestMixin,
)
from openprocurement.tender.open.tests.above_threshold_eu.base import BaseTenderContentWebTest


class TenderDocumentResourceTest(BaseTenderContentWebTest, TenderDocumentResourceTestMixin):
    initial_auth = ("Basic", ("broker", ""))
    should_add_contract_proforma_doc = False
    # the documents of the draft tender (the active one has the notice document already)
    initial_status = "draft"


def suite():
    suite = unittest.TestSuite()
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderDocumentResourceTest))
    return suite


if __name__ == "__main__":
    unittest.main(defaultTest="suite")
