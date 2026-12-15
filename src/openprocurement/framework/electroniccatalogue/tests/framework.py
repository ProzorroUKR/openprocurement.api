import unittest

from openprocurement.api.constants import KIND_FRAMEWORK_TYPE_MAPPING
from openprocurement.api.tests.base import snitch
from openprocurement.framework.defensepurchasingsystem.tests.framework_blanks import (
    additional_classifications_deletion,
    complete_status,
    create_framework_draft,
    create_framework_draft_invalid,
    create_framework_draft_url_validation,
    date_framework,
    dateModified_framework,
    framework_fields,
    framework_not_found,
    framework_token_invalid,
    get_framework,
    listing,
    listing_changes,
    listing_draft,
    modify_framework_period,
    patch_framework_active,
    patch_framework_draft,
    patch_framework_draft_to_active,
    patch_framework_draft_to_active_invalid,
    periods_deletion,
    unsuccessful_status,
    validate_procurement_entity_kind,
    validate_procurement_entity_kind_patch,
)
from openprocurement.framework.electroniccatalogue.tests.base import (
    BaseFrameworkWebTest,
    test_framework_electronic_catalogue_config,
    test_framework_electronic_catalogue_data,
)
from openprocurement.framework.electroniccatalogue.tests.framework_blanks import (
    accreditation_level,
    cpb_standard_status,
    create_framework_draft_invalid_kind,
)


class FrameworkResourceTest(BaseFrameworkWebTest):
    initial_data = test_framework_electronic_catalogue_data
    initial_config = test_framework_electronic_catalogue_config
    initial_auth = ("Basic", ("broker", ""))
    allowed_proc_entity_kinds = KIND_FRAMEWORK_TYPE_MAPPING["electronicCatalogue"]

    min_submissions_number = 1
    min_submissions_number_days = 20
    min_submissions_number_working_days = True

    test_listing_changes = snitch(listing_changes)
    test_listing_draft = snitch(listing_draft)
    test_listing = snitch(listing)
    test_create_framework_draft = snitch(create_framework_draft)
    test_cpb_standard_status = snitch(cpb_standard_status)
    test_accreditation_level = snitch(accreditation_level)
    test_create_framework_draft_invalid = snitch(create_framework_draft_invalid)
    test_create_framework_draft_invalid_kind = snitch(create_framework_draft_invalid_kind)
    test_create_framework_draft_url_validation = snitch(create_framework_draft_url_validation)
    test_patch_framework_draft = snitch(patch_framework_draft)
    test_patch_framework_draft_to_active = snitch(patch_framework_draft_to_active)
    test_patch_framework_draft_to_active_invalid = snitch(patch_framework_draft_to_active_invalid)
    test_patch_framework_active = snitch(patch_framework_active)
    test_get_framework = snitch(get_framework)
    test_unsuccessful_status = snitch(unsuccessful_status)
    test_complete_status = snitch(complete_status)

    test_date_framework = snitch(date_framework)
    test_dateModified_framework = snitch(dateModified_framework)
    test_periods_deletion = snitch(periods_deletion)
    test_additional_classifications_deletion = snitch(additional_classifications_deletion)
    test_framework_not_found = snitch(framework_not_found)
    test_framework_token_invalid = snitch(framework_token_invalid)
    test_framework_fields = snitch(framework_fields)
    test_modify_framework_period = snitch(modify_framework_period)
    test_validate_procurement_entity_kind = snitch(validate_procurement_entity_kind)
    test_validate_procurement_entity_kind_patch = snitch(validate_procurement_entity_kind_patch)


def suite():
    suite = unittest.TestSuite()
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(FrameworkResourceTest))
    return suite


if __name__ == "__main__":
    unittest.main(defaultTest="suite")
