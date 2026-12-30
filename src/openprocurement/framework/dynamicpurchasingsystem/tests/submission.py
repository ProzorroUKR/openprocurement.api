import unittest
from copy import deepcopy

from openprocurement.api.tests.base import snitch
from openprocurement.framework.core.tests.base import test_documents
from openprocurement.framework.defensepurchasingsystem.tests.submission_blanks import (
    confidential_submission_document,
    create_submission_after_period_ends,
    create_submission_document_forbidden,
    create_submission_document_json_bulk,
    create_submission_documents,
    create_submission_draft_invalid,
    dateModified_submission,
    document_not_found,
    get_document_by_id,
    get_documents_list,
    get_submission,
    listing_changes,
    listing_draft,
    submission_not_found,
    submission_token_invalid,
)
from openprocurement.framework.dynamicpurchasingsystem.tests.base import (
    BaseSubmissionContentWebTest,
    SubmissionContentWebTest,
    test_submission_data,
)
from openprocurement.framework.dynamicpurchasingsystem.tests.submission_blanks import (
    activate_submission_before_chronograph,
    cancel_framework_without_enough_submissions,
    cancel_framework_without_submissions,
    disclose_submissions,
    invalid_submission_after_tendering,
    invalidate_submissions_on_framework_change,
    submit_late_submission,
    submit_late_submission_of_disclosed_tenderer,
    submit_second_submission_of_tenderer,
    submit_submission,
    submit_submission_in_cancelled_framework,
    submit_submission_in_draft_framework,
)


class SubmissionResourceTest(BaseSubmissionContentWebTest):
    initial_auth = ("Basic", ("broker", ""))
    initial_submission_data = test_submission_data

    test_submit_submission = snitch(submit_submission)
    test_submit_second_submission_of_tenderer = snitch(submit_second_submission_of_tenderer)
    test_submit_submission_in_draft_framework = snitch(submit_submission_in_draft_framework)
    test_invalidate_submissions_on_framework_change = snitch(invalidate_submissions_on_framework_change)
    test_invalid_submission_after_tendering = snitch(invalid_submission_after_tendering)
    test_disclose_submissions = snitch(disclose_submissions)
    test_cancel_framework_without_enough_submissions = snitch(cancel_framework_without_enough_submissions)
    test_cancel_framework_without_submissions = snitch(cancel_framework_without_submissions)
    test_submit_late_submission = snitch(submit_late_submission)
    test_submit_late_submission_of_disclosed_tenderer = snitch(submit_late_submission_of_disclosed_tenderer)
    test_activate_submission_before_chronograph = snitch(activate_submission_before_chronograph)
    test_submit_submission_in_cancelled_framework = snitch(submit_submission_in_cancelled_framework)

    test_listing_draft = snitch(listing_draft)
    test_listing_changes = snitch(listing_changes)
    test_create_submission_draft_invalid = snitch(create_submission_draft_invalid)
    test_create_submission_after_period_ends = snitch(create_submission_after_period_ends)
    test_get_submission = snitch(get_submission)
    test_dateModified_submission = snitch(dateModified_submission)
    test_submission_not_found = snitch(submission_not_found)
    test_submission_token_invalid = snitch(submission_token_invalid)


class SubmissionDocumentGetTest(SubmissionContentWebTest):
    initial_submission_data = deepcopy(test_submission_data)

    def setUp(self):
        self.initial_submission_data["documents"] = deepcopy(test_documents)
        for document in self.initial_submission_data["documents"]:
            document["url"] = self.generate_docservice_url()
        super().setUp()

    test_get_documents_list = snitch(get_documents_list)
    test_get_document_by_id = snitch(get_document_by_id)


class SubmissionDocumentsCreateTest(SubmissionContentWebTest):
    initial_auth = ("Basic", ("broker", ""))
    initial_submission_data = test_submission_data
    docservice = True

    test_create_submission_document_forbidden = snitch(create_submission_document_forbidden)
    test_create_submission_documents = snitch(create_submission_documents)
    test_create_submission_document_json_bulk = snitch(create_submission_document_json_bulk)
    test_document_not_found = snitch(document_not_found)
    test_confidential_submission_document = snitch(confidential_submission_document)


def suite():
    suite_ = unittest.TestSuite()
    suite_.addTest(unittest.TestLoader().loadTestsFromTestCase(SubmissionResourceTest))
    suite_.addTest(unittest.TestLoader().loadTestsFromTestCase(SubmissionDocumentGetTest))
    suite_.addTest(unittest.TestLoader().loadTestsFromTestCase(SubmissionDocumentsCreateTest))
    return suite_


if __name__ == "__main__":
    unittest.main(defaultTest="suite")
