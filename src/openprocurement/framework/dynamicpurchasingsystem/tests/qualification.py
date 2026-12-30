import unittest

from openprocurement.api.tests.base import snitch
from openprocurement.framework.defensepurchasingsystem.tests.qualification_blanks import (
    qualification_not_found,
)
from openprocurement.framework.dynamicpurchasingsystem.tests.base import (
    BaseSubmissionContentWebTest,
    test_submission_data,
)
from openprocurement.framework.dynamicpurchasingsystem.tests.qualification_blanks import (
    ask_question_about_competitor_inclusion,
    ask_question_about_inaction,
    ask_question_about_own_rejection,
    cancel_pending_qualification,
    cancel_qualification_decision,
    cancel_qualification_decision_after_contract,
    complaint_period_without_decision,
    complete_submission_after_complaint_period,
    complete_submission_with_unanswered_question,
    extend_qualification_period,
    extend_qualification_period_invalid,
    extend_qualification_period_twice,
    framework_active_after_last_decision,
    qualification_period,
)


class QualificationResourceTest(BaseSubmissionContentWebTest):
    initial_auth = ("Basic", ("broker", ""))
    initial_submission_data = test_submission_data

    test_qualification_period = snitch(qualification_period)
    test_extend_qualification_period = snitch(extend_qualification_period)
    test_extend_qualification_period_twice = snitch(extend_qualification_period_twice)
    test_extend_qualification_period_invalid = snitch(extend_qualification_period_invalid)
    test_complete_submission_after_complaint_period = snitch(complete_submission_after_complaint_period)
    test_complaint_period_without_decision = snitch(complaint_period_without_decision)
    test_framework_active_after_last_decision = snitch(framework_active_after_last_decision)
    test_cancel_qualification_decision = snitch(cancel_qualification_decision)
    test_cancel_qualification_decision_after_contract = snitch(cancel_qualification_decision_after_contract)
    test_cancel_pending_qualification = snitch(cancel_pending_qualification)
    test_ask_question_about_own_rejection = snitch(ask_question_about_own_rejection)
    test_ask_question_about_competitor_inclusion = snitch(ask_question_about_competitor_inclusion)
    test_ask_question_about_inaction = snitch(ask_question_about_inaction)
    test_complete_submission_with_unanswered_question = snitch(complete_submission_with_unanswered_question)

    test_qualification_not_found = snitch(qualification_not_found)


def suite():
    suite_ = unittest.TestSuite()
    suite_.addTest(unittest.TestLoader().loadTestsFromTestCase(QualificationResourceTest))
    return suite_


if __name__ == "__main__":
    unittest.main(defaultTest="suite")
