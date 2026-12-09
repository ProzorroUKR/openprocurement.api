import unittest
from copy import deepcopy

from openprocurement.api.tests.base import snitch
from openprocurement.tender.open.tests.below_threshold.base import test_tender_below_lots
from openprocurement.tender.cfaua.tests.base import (
    BaseTenderContentWebTest,
    test_tender_cfaua_data,
    test_tender_cfaua_required_criteria_ids,
)
from openprocurement.tender.cfaua.tests.criterion_blanks import (
    activate_tender_with_invalid_requirement_groups_after_law_4888,
    criteria_evidence_rules_after_law_4888,
    criteria_evidence_rules_before_law_4888,
)
from openprocurement.tender.open.tests.above_threshold_ua.criterion import (
    TenderCriteriaRGRequirementEvidenceTestMixin,
    TenderCriteriaRGRequirementTestMixin,
    TenderCriteriaRGTestMixin,
    TenderCriteriaTestMixin,
)

tender_data = deepcopy(test_tender_cfaua_data)
tender_data["status"] = "draft"


class TenderCriteriaTest(TenderCriteriaTestMixin, BaseTenderContentWebTest):
    initial_status = "draft"
    initial_data = tender_data
    test_lots_data = test_tender_below_lots

    required_criteria = test_tender_cfaua_required_criteria_ids
    selection_criteria_required = True


class TenderCriteriaRGTest(TenderCriteriaRGTestMixin, BaseTenderContentWebTest):
    initial_data = test_tender_cfaua_data
    test_lots_data = test_tender_below_lots


class TenderCriteriaRGRequirementTest(TenderCriteriaRGRequirementTestMixin, BaseTenderContentWebTest):
    initial_data = test_tender_cfaua_data
    test_lots_data = test_tender_below_lots


class TenderCriteriaRGRequirementEvidenceTest(
    TenderCriteriaRGRequirementEvidenceTestMixin,
    BaseTenderContentWebTest,
):
    initial_data = test_tender_cfaua_data
    test_lots_data = test_tender_below_lots


class TenderCriteriaLaw4888Test(BaseTenderContentWebTest):
    """closeFrameworkAgreementUA is not a law 4888 procedure, so its criteria rules
    are switched by the date the tender has been created at"""

    initial_status = "draft"
    initial_data = tender_data
    test_lots_data = test_tender_below_lots
    should_add_criteria_doc = True
    required_criteria = test_tender_cfaua_required_criteria_ids

    test_criteria_evidence_rules_before_law_4888 = snitch(criteria_evidence_rules_before_law_4888)
    test_criteria_evidence_rules_after_law_4888 = snitch(criteria_evidence_rules_after_law_4888)
    test_activate_tender_with_invalid_requirement_groups_after_law_4888 = snitch(
        activate_tender_with_invalid_requirement_groups_after_law_4888
    )


def suite():
    suite = unittest.TestSuite()
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderCriteriaTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderCriteriaLaw4888Test))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderCriteriaRGTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderCriteriaRGRequirementTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderCriteriaRGRequirementEvidenceTest))
    return suite


if __name__ == "__main__":
    unittest.main(defaultTest="suite")
