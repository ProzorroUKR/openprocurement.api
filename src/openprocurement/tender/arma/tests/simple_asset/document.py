import unittest

from openprocurement.tender.arma.tests.simple_asset.base import (
    BaseTenderSimpleAssetContentWebTest,
)
from openprocurement.tender.open.tests.below_threshold.document import (
    TenderDocumentResourceTestMixin,
)


class TenderDocumentResourceTest(BaseTenderSimpleAssetContentWebTest, TenderDocumentResourceTestMixin):
    # the documents of the draft tender (the active one has the notice document already)
    initial_status = "draft"
    initial_auth = ("Basic", ("broker", ""))
    should_add_contract_proforma_doc = False


def suite():
    suite = unittest.TestSuite()
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderDocumentResourceTest))
    return suite


if __name__ == "__main__":
    unittest.main(defaultTest="suite")
