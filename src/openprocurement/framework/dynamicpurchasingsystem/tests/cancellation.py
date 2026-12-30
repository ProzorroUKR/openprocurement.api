import unittest

from openprocurement.api.tests.base import snitch
from openprocurement.framework.dynamicpurchasingsystem.tests.base import (
    BaseSubmissionContentWebTest,
    test_submission_data,
)
from openprocurement.framework.dynamicpurchasingsystem.tests.cancellation_blanks import (
    add_cancellation_document,
    ask_and_answer_cancellation_question,
    ask_cancellation_question_in_draft,
    auto_cancellation_reason,
    cancel_framework_in_qualification,
    cancel_framework_in_tendering,
    complete_submission_of_cancelled_framework,
    create_cancellation_draft,
    create_cancellation_in_active_framework,
    create_cancellation_with_invalid_data,
    create_second_pending_cancellation,
    patch_applied_cancellation,
    patch_cancellation_to_pending,
    patch_draft_cancellation_reason,
    patch_draft_cancellation_to_unsuccessful,
    patch_pending_cancellation_to_unsuccessful,
    pending_cancellation_blocks_changes,
    pending_cancellation_blocks_framework_patch,
    pending_cancellation_blocks_last_decision,
    pending_cancellation_blocks_tendering_end,
)


class CancellationResourceTest(BaseSubmissionContentWebTest):
    initial_auth = ("Basic", ("broker", ""))
    initial_submission_data = test_submission_data

    test_create_cancellation_draft = snitch(create_cancellation_draft)
    test_patch_cancellation_to_pending = snitch(patch_cancellation_to_pending)
    test_patch_draft_cancellation_to_unsuccessful = snitch(patch_draft_cancellation_to_unsuccessful)
    test_patch_draft_cancellation_reason = snitch(patch_draft_cancellation_reason)
    test_patch_pending_cancellation_to_unsuccessful = snitch(patch_pending_cancellation_to_unsuccessful)
    test_patch_applied_cancellation = snitch(patch_applied_cancellation)
    test_create_second_pending_cancellation = snitch(create_second_pending_cancellation)
    test_create_cancellation_with_invalid_data = snitch(create_cancellation_with_invalid_data)
    test_create_cancellation_in_active_framework = snitch(create_cancellation_in_active_framework)
    test_cancel_framework_in_tendering = snitch(cancel_framework_in_tendering)
    test_cancel_framework_in_qualification = snitch(cancel_framework_in_qualification)
    test_auto_cancellation_reason = snitch(auto_cancellation_reason)
    test_pending_cancellation_blocks_framework_patch = snitch(pending_cancellation_blocks_framework_patch)
    test_pending_cancellation_blocks_changes = snitch(pending_cancellation_blocks_changes)
    test_pending_cancellation_blocks_tendering_end = snitch(pending_cancellation_blocks_tendering_end)
    test_pending_cancellation_blocks_last_decision = snitch(pending_cancellation_blocks_last_decision)
    test_complete_submission_of_cancelled_framework = snitch(complete_submission_of_cancelled_framework)
    test_add_cancellation_document = snitch(add_cancellation_document)
    test_ask_and_answer_cancellation_question = snitch(ask_and_answer_cancellation_question)
    test_ask_cancellation_question_in_draft = snitch(ask_cancellation_question_in_draft)


def suite():
    suite_ = unittest.TestSuite()
    suite_.addTest(unittest.TestLoader().loadTestsFromTestCase(CancellationResourceTest))
    return suite_


if __name__ == "__main__":
    unittest.main(defaultTest="suite")
