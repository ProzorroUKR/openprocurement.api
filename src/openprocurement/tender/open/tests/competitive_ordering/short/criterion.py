import unittest
from copy import deepcopy

from openprocurement.api.tests.base import snitch
from openprocurement.tender.open.tests.below_threshold.base import test_tender_below_lots
from openprocurement.tender.open.tests.competitive_ordering.short.base import (
    BaseTenderCOShortContentWebTest,
    test_tender_co_short_data,
    test_tender_co_short_required_criteria_ids,
)
from openprocurement.tender.open.tests.above_threshold_ua.criterion import TenderCriteriaBaseTestMixin
from openprocurement.tender.open.tests.above_threshold_ua.criterion_blanks import (
    activate_tender,
    create_criteria_rg,
    create_patch_delete_evidences_from_requirement,
    create_requirement_evidence_invalid,
    create_requirement_evidence_valid,
    create_rg_requirement_invalid,
    create_rg_requirement_valid,
    create_tender_criteria_invalid,
    create_tender_criteria_valid,
    delete_requirement_evidence,
    delete_tender_criteria,
    get_criteria_rg,
    get_requirement_evidence,
    get_rg_requirement,
    get_tender_criteria,
    lcc_criterion_invalid,
    lcc_criterion_valid,
    patch_criteria_rg,
    patch_requirement_evidence,
    patch_rg_requirement,
    patch_tender_criteria_invalid,
    patch_tender_criteria_valid,
    put_rg_requirement_invalid,
    put_rg_requirement_valid,
    validate_requirement_evidence_document,
)


class TenderCriteriaTestMixin:
    test_create_tender_criteria_valid = snitch(create_tender_criteria_valid)
    test_create_tender_criteria_invalid = snitch(create_tender_criteria_invalid)
    test_patch_tender_criteria_valid = snitch(patch_tender_criteria_valid)
    test_patch_tender_criteria_invalid = snitch(patch_tender_criteria_invalid)
    test_get_tender_criteria = snitch(get_tender_criteria)
    test_activate_tender = snitch(activate_tender)
    test_delete_tender_criteria = snitch(delete_tender_criteria)


class TenderCriteriaRGTestMixin(TenderCriteriaBaseTestMixin):
    test_create_criteria_rg_valid = snitch(create_criteria_rg)
    test_patch_criteria_rg = snitch(patch_criteria_rg)
    test_get_criteria_rg = snitch(get_criteria_rg)


class TenderCriteriaRGRequirementTestMixin(TenderCriteriaBaseTestMixin):
    # the requirements and the evidences of the criteria are changed in the draft tender
    initial_status = "draft"
    test_create_rg_requirement_valid = snitch(create_rg_requirement_valid)
    test_create_rg_requirement_invalid = snitch(create_rg_requirement_invalid)
    test_patch_rg_requirement = snitch(patch_rg_requirement)
    test_put_rg_requirement_valid = snitch(put_rg_requirement_valid)
    test_put_rg_requirement_invalid = snitch(put_rg_requirement_invalid)
    test_get_rg_requirement = snitch(get_rg_requirement)

    test_requirement_data = {
        "title": "Фізична особа, яка є учасником процедури закупівлі, ",
        "description": "?",
        "dataType": "boolean",
        "expectedValue": True,
    }
    allowed_put_statuses = ["active.tendering"]


class TenderCriteriaRGRequirementEvidenceTestMixin(TenderCriteriaBaseTestMixin):
    # the requirements and the evidences of the criteria are changed in the draft tender
    initial_status = "draft"
    test_create_requirement_evidence_valid = snitch(create_requirement_evidence_valid)
    test_create_requirement_evidence_invalid = snitch(create_requirement_evidence_invalid)
    test_patch_requirement_evidence = snitch(patch_requirement_evidence)
    test_get_requirement_evidence = snitch(get_requirement_evidence)
    test_delete_requirement_evidence = snitch(delete_requirement_evidence)
    test_validate_requirement_evidence_document = snitch(validate_requirement_evidence_document)
    test_create_patch_delete_evidences_from_requirement = snitch(create_patch_delete_evidences_from_requirement)

    test_evidence_data = {
        "title": "Документальне підтвердження",
        "description": "Довідка в довільній формі",
        "type": "document",
    }


class TenderCOCriteriaTest(TenderCriteriaTestMixin, BaseTenderCOShortContentWebTest):
    initial_data = test_tender_co_short_data
    initial_lots = test_tender_below_lots
    initial_status = "draft"

    required_criteria = test_tender_co_short_required_criteria_ids


class TenderCOCriteriaLccTest(BaseTenderCOShortContentWebTest):
    initial_data = test_tender_co_short_data
    initial_lots = test_tender_below_lots
    initial_status = "draft"

    def setUp(self):
        self.initial_data = deepcopy(self.initial_data)
        self.initial_data["awardCriteria"] = "lifeCycleCost"
        super().setUp()

    test_lcc_criterion_valid = snitch(lcc_criterion_valid)
    test_lcc_criterion_invalid = snitch(lcc_criterion_invalid)


class TenderCOCriteriaRGTest(TenderCriteriaRGTestMixin, BaseTenderCOShortContentWebTest):
    initial_data = test_tender_co_short_data
    test_lots_data = test_tender_below_lots


class TenderCOCriteriaRGRequirementTest(TenderCriteriaRGRequirementTestMixin, BaseTenderCOShortContentWebTest):
    initial_data = test_tender_co_short_data
    test_lots_data = test_tender_below_lots


class TenderCOCriteriaRGRequirementEvidenceTest(
    TenderCriteriaRGRequirementEvidenceTestMixin,
    BaseTenderCOShortContentWebTest,
):
    initial_data = test_tender_co_short_data
    test_lots_data = test_tender_below_lots


def suite():
    suite = unittest.TestSuite()
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderCOCriteriaTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderCOCriteriaRGTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderCOCriteriaRGRequirementTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderCOCriteriaRGRequirementEvidenceTest))
    return suite


if __name__ == "__main__":
    unittest.main(defaultTest="suite")
