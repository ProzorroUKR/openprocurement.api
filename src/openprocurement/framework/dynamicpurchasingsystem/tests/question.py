import unittest

from openprocurement.api.tests.base import snitch
from openprocurement.framework.defensepurchasingsystem.tests.question_blanks import (
    create_question_invalid,
)
from openprocurement.framework.dynamicpurchasingsystem.tests.base import (
    FrameworkContentWebTest,
)


class QuestionResourceTest(FrameworkContentWebTest):
    initial_auth = ("Basic", ("broker", ""))

    test_create_question_invalid = snitch(create_question_invalid)


def suite():
    suite_ = unittest.TestSuite()
    suite_.addTest(unittest.TestLoader().loadTestsFromTestCase(QuestionResourceTest))
    return suite_


if __name__ == "__main__":
    unittest.main(defaultTest="suite")
