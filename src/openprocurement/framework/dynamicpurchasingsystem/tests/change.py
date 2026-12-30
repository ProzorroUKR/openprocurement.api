import unittest

from openprocurement.api.tests.base import snitch
from openprocurement.framework.dynamicpurchasingsystem.tests.base import (
    BaseSubmissionContentWebTest,
    test_submission_data,
)
from openprocurement.framework.dynamicpurchasingsystem.tests.change_blanks import (
    activate_prolongation_change,
    add_categories_change,
    add_change_document,
    answer_change_question_by_not_owner,
    ask_and_answer_change_question,
    ask_change_question_after_activation,
    cancel_pending_change,
    cancel_pending_change_on_framework_complete,
    create_change_before_framework_active,
    create_change_in_active_qualification,
    create_change_with_invalid_items,
    create_change_with_invalid_rationale,
    create_prolongation_change,
    create_prolongation_change_out_of_bounds,
    create_several_pending_changes,
    patch_activated_change,
    remove_categories_change,
)


class ChangeResourceTest(BaseSubmissionContentWebTest):
    initial_auth = ("Basic", ("broker", ""))
    initial_submission_data = test_submission_data

    test_create_prolongation_change = snitch(create_prolongation_change)
    test_create_prolongation_change_out_of_bounds = snitch(create_prolongation_change_out_of_bounds)
    test_activate_prolongation_change = snitch(activate_prolongation_change)
    test_add_categories_change = snitch(add_categories_change)
    test_add_change_document = snitch(add_change_document)
    test_remove_categories_change = snitch(remove_categories_change)
    test_create_change_with_invalid_items = snitch(create_change_with_invalid_items)
    test_create_change_before_framework_active = snitch(create_change_before_framework_active)
    test_create_change_in_active_qualification = snitch(create_change_in_active_qualification)
    test_create_change_with_invalid_rationale = snitch(create_change_with_invalid_rationale)
    test_create_several_pending_changes = snitch(create_several_pending_changes)
    test_cancel_pending_change = snitch(cancel_pending_change)
    test_patch_activated_change = snitch(patch_activated_change)
    test_cancel_pending_change_on_framework_complete = snitch(cancel_pending_change_on_framework_complete)
    test_ask_and_answer_change_question = snitch(ask_and_answer_change_question)
    test_ask_change_question_after_activation = snitch(ask_change_question_after_activation)
    test_answer_change_question_by_not_owner = snitch(answer_change_question_by_not_owner)


def suite():
    suite_ = unittest.TestSuite()
    suite_.addTest(unittest.TestLoader().loadTestsFromTestCase(ChangeResourceTest))
    return suite_


if __name__ == "__main__":
    unittest.main(defaultTest="suite")
