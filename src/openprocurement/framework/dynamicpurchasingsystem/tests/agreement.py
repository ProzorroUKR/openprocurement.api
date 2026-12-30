import unittest

from openprocurement.api.tests.base import snitch
from openprocurement.framework.defensepurchasingsystem.tests.agreement_blanks import (
    agreement_kind_details,
    search_by_classification_injection,
)
from openprocurement.framework.dynamicpurchasingsystem.tests.base import (
    BaseSubmissionContentWebTest,
    test_submission_data,
)
from openprocurement.framework.dynamicpurchasingsystem.tests.qualification_blanks import (
    disclose_submissions,
)


class AgreementContentWebTest(BaseSubmissionContentWebTest):
    initial_auth = ("Basic", ("broker", ""))
    initial_submission_data = test_submission_data

    def setUp(self):
        super().setUp()
        self.activate_qualification(disclose_submissions(self)[0])
        self.agreement_id = self.get_framework().json["data"]["agreementID"]


class AgreementResourceTest(AgreementContentWebTest):
    test_agreement_kind_details = snitch(agreement_kind_details)
    test_search_by_classification_injection = snitch(search_by_classification_injection)


def suite():
    suite_ = unittest.TestSuite()
    suite_.addTest(unittest.TestLoader().loadTestsFromTestCase(AgreementResourceTest))
    return suite_


if __name__ == "__main__":
    unittest.main(defaultTest="suite")
