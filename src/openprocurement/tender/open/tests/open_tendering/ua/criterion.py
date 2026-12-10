import unittest
from copy import deepcopy

from openprocurement.api.tests.base import snitch
from openprocurement.tender.core.tests.base import (
    test_article_20_criteria,
)
from openprocurement.tender.core.tests.utils import set_tender_criteria
from openprocurement.tender.open.tests.above_threshold_ua.criterion_blanks import (  # RequirementGroup; Requirement; Evidence
    activate_tender,
    activate_tender_with_tech_item,
    create_criteria_rg,
    create_patch_delete_evidences_from_requirement,
    create_requirement_evidence_invalid,
    create_requirement_evidence_valid,
    create_rg_requirement_invalid,
    create_rg_requirement_valid,
    create_tender_criteria_invalid,
    create_tender_criteria_valid,
    criterion_from_market_category,
    criterion_from_market_category_expected_items_narrowing,
    criterion_from_market_profile,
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
    put_rg_requirement_valid_value_change,
    tech_feature_criterion,
    validate_requirement_evidence_document,
    validate_rg_requirement_data_schema,
    validate_rg_requirement_expected_items_not_zero,
    validate_rg_requirement_strict_rules,
)
from openprocurement.tender.open.tests.below_threshold.base import test_tender_below_lots
from openprocurement.tender.open.tests.open_tendering.ua.base import (
    BaseTenderOpenTenderingUAContentWebTest,
    test_tender_open_tendering_ua_data,
    test_tender_open_tendering_ua_required_criteria_ids,
)
from openprocurement.tender.open.tests.open_tendering.ua.criterion_blanks import (
    activate_tender_with_cancelled_selection_criterion_requirements,
    activate_tender_with_empty_requirement_group,
    activate_tender_with_invalid_criterion_requirement_groups,
    activate_tender_with_selection_criteria_per_lot,
    criterion_evidence_document_type,
    criterion_evidence_title_required,
    criterion_from_market_category_value_range,
    criterion_standards_fields,
)


class TenderCriteriaBaseTestMixin:
    required_criteria = []
    exclusion_criteria_classification_id = None
    other_criteria_classification_id = None

    def setUp(self):
        super().setUp()
        tender = self.get_tender().json["data"]

        # the criteria of the procedure (Law 4888)
        criteria_data = deepcopy(self.default_criteria)
        # the criteria the tender has already (e.g. the ones required to activate it) aren't posted again
        existing = {c["classification"]["id"] for c in tender.get("criteria", [])}
        criteria_data = [
            c
            for c in criteria_data
            if c["classification"]["id"] not in self.required_criteria and c["classification"]["id"] not in existing
        ]
        set_tender_criteria(
            criteria_data,
            tender.get("lots", []),
            tender.get("items", []),
        )

        for criterion in criteria_data:
            for rg in criterion["requirementGroups"]:
                for req in rg["requirements"]:
                    req.pop("eligibleEvidences", None)

        if criteria_data:
            self.app.post_json(
                "/tenders/{}/criteria?acc_token={}".format(self.tender_id, self.tender_token),
                {"data": criteria_data},
            )
        response = self.get_tender()
        criteria = response.json["data"]["criteria"]
        for criterion in criteria:
            if criterion["classification"]["id"].startswith("CRITERION.OTHER.BID.VALIDITY_PERIOD"):
                self.other_criteria_classification_id = criterion["classification"]["id"]
                self.criteria_id = criterion["id"]
                self.rg_id = criterion["requirementGroups"][0]["id"]
                self.requirement_id = criterion["requirementGroups"][0]["requirements"][0]["id"]
            if criterion["classification"]["id"].startswith("CRITERION.EXCLUSION.CONVICTIONS.CORRUPTION"):
                self.exclusion_criteria_classification_id = criterion["classification"]["id"]
                self.exclusion_criteria_id = criterion["id"]
                self.exclusion_rg_id = criterion["requirementGroups"][0]["id"]
                self.exclusion_requirement_id = criterion["requirementGroups"][0]["requirements"][0]["id"]


class TenderCriteriaTestMixin:
    test_create_tender_criteria_valid = snitch(create_tender_criteria_valid)
    test_create_tender_criteria_invalid = snitch(create_tender_criteria_invalid)
    test_patch_tender_criteria_valid = snitch(patch_tender_criteria_valid)
    test_patch_tender_criteria_invalid = snitch(patch_tender_criteria_invalid)
    test_get_tender_criteria = snitch(get_tender_criteria)
    test_activate_tender = snitch(activate_tender)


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
    test_put_rg_requirement_valid_value_change = snitch(put_rg_requirement_valid_value_change)
    test_put_rg_requirement_invalid = snitch(put_rg_requirement_invalid)
    test_get_rg_requirement = snitch(get_rg_requirement)
    test_validate_rg_requirement_strict_rules = snitch(validate_rg_requirement_strict_rules)
    test_validate_rg_requirement_data_schema = snitch(validate_rg_requirement_data_schema)
    test_validate_rg_requirement_expected_items_not_zero = snitch(validate_rg_requirement_expected_items_not_zero)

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

    def setUp(self):
        super().setUp()
        self.test_evidence_data = self.set_criteria_evidences_doc(
            deepcopy(self.test_evidence_data), classification_id=self.other_criteria_classification_id
        )


class TenderSelectionCriteriaPerLotTestMixin:
    initial_lots = 2 * test_tender_below_lots
    initial_status = "draft"

    test_activate_tender_with_selection_criteria_per_lot = snitch(activate_tender_with_selection_criteria_per_lot)
    test_activate_tender_with_cancelled_selection_criterion_requirements = snitch(
        activate_tender_with_cancelled_selection_criterion_requirements
    )


class TenderCriteriaLccTestMixin:
    test_lcc_criterion_valid = snitch(lcc_criterion_valid)
    test_lcc_criterion_invalid = snitch(lcc_criterion_invalid)


class TenderTechFeatureCriteriaTestMixin:
    test_tech_feature_criterion = snitch(tech_feature_criterion)
    test_criterion_from_market_profile = snitch(criterion_from_market_profile)
    test_criterion_from_market_category = snitch(criterion_from_market_category)
    test_criterion_from_market_category_expected_items_narrowing = snitch(
        criterion_from_market_category_expected_items_narrowing
    )
    test_criterion_from_market_category_value_range = snitch(criterion_from_market_category_value_range)
    test_delete_tender_criteria = snitch(delete_tender_criteria)


class TenderOpenTenderingUACriteriaTest(
    TenderCriteriaTestMixin,
    TenderCriteriaLccTestMixin,
    TenderTechFeatureCriteriaTestMixin,
    BaseTenderOpenTenderingUAContentWebTest,
):
    initial_data = test_tender_open_tendering_ua_data
    initial_lots = test_tender_below_lots
    initial_status = "draft"

    required_criteria = test_tender_open_tendering_ua_required_criteria_ids
    selection_criteria_required = True
    selection_criteria_label = "article 20"
    selection_criteria_data = test_article_20_criteria

    test_activate_tender_with_tech_item = snitch(activate_tender_with_tech_item)
    test_criterion_evidence_title_required = snitch(criterion_evidence_title_required)
    test_criterion_evidence_document_type = snitch(criterion_evidence_document_type)
    test_criterion_standards_fields = snitch(criterion_standards_fields)
    test_activate_tender_with_invalid_criterion_requirement_groups = snitch(
        activate_tender_with_invalid_criterion_requirement_groups
    )
    test_activate_tender_with_empty_requirement_group = snitch(activate_tender_with_empty_requirement_group)


class TenderOpenTenderingUASelectionCriteriaPerLotTest(
    TenderSelectionCriteriaPerLotTestMixin, BaseTenderOpenTenderingUAContentWebTest
):
    initial_data = test_tender_open_tendering_ua_data


class TenderOpenTenderingUACriteriaRGTest(TenderCriteriaRGTestMixin, BaseTenderOpenTenderingUAContentWebTest):
    initial_data = test_tender_open_tendering_ua_data
    test_lots_data = test_tender_below_lots


class TenderOpenTenderingUACriteriaRGRequirementTest(
    TenderCriteriaRGRequirementTestMixin, BaseTenderOpenTenderingUAContentWebTest
):
    initial_data = test_tender_open_tendering_ua_data
    test_lots_data = test_tender_below_lots


class TenderOpenTenderingUACriteriaRGRequirementEvidenceTest(
    TenderCriteriaRGRequirementEvidenceTestMixin,
    BaseTenderOpenTenderingUAContentWebTest,
):
    initial_data = test_tender_open_tendering_ua_data
    test_lots_data = test_tender_below_lots


def suite():
    suite = unittest.TestSuite()
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderOpenTenderingUACriteriaTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderOpenTenderingUASelectionCriteriaPerLotTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderOpenTenderingUACriteriaRGTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TenderOpenTenderingUACriteriaRGRequirementTest))
    suite.addTest(
        unittest.defaultTestLoader.loadTestsFromTestCase(TenderOpenTenderingUACriteriaRGRequirementEvidenceTest)
    )
    return suite


if __name__ == "__main__":
    unittest.main(defaultTest="suite")
