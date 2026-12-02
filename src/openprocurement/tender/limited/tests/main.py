import unittest

from openprocurement.tender.limited.tests import (
    award,
    cancellation,
    contract,
    document,
    negotiated_without_prior_notice,
    tender,
)


def suite():
    suite = unittest.TestSuite()
    suite.addTest(tender.suite())
    suite.addTest(award.suite())
    suite.addTest(document.suite())
    suite.addTest(contract.suite())
    suite.addTest(cancellation.suite())
    suite.addTest(negotiated_without_prior_notice.suite())
    return suite


if __name__ == "__main__":
    unittest.main(defaultTest="suite")
