import unittest
from copy import deepcopy

from openprocurement.api.tests.base import snitch
from openprocurement.framework.core.tests.base import test_documents
from openprocurement.framework.defensepurchasingsystem.tests.document_blanks import (
    create_framework_document,
    create_framework_document_forbidden,
    create_framework_document_json_bulk,
    get_document_by_id,
    get_documents_list,
    not_found,
)
from openprocurement.framework.dynamicpurchasingsystem.tests.base import (
    FrameworkContentWebTest,
    test_framework_dps_data,
)


class DocumentGetTest(FrameworkContentWebTest):
    initial_data = deepcopy(test_framework_dps_data)

    def setUp(self):
        self.initial_data["documents"] = deepcopy(test_documents)
        for document in self.initial_data["documents"]:
            document["url"] = self.generate_docservice_url()
        super().setUp()

    test_get_documents_list = snitch(get_documents_list)
    test_get_document_by_id = snitch(get_document_by_id)


class DocumentsCreateTest(FrameworkContentWebTest):
    initial_auth = ("Basic", ("broker", ""))

    test_create_framework_document_forbidden = snitch(create_framework_document_forbidden)
    test_create_framework_document = snitch(create_framework_document)
    test_create_framework_document_json_bulk = snitch(create_framework_document_json_bulk)
    test_not_found = snitch(not_found)


def suite():
    suite_ = unittest.TestSuite()
    suite_.addTest(unittest.TestLoader().loadTestsFromTestCase(DocumentGetTest))
    suite_.addTest(unittest.TestLoader().loadTestsFromTestCase(DocumentsCreateTest))
    return suite_


if __name__ == "__main__":
    unittest.main(defaultTest="suite")
