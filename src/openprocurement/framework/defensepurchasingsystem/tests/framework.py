import unittest

from openprocurement.api.constants import KIND_FRAMEWORK_TYPE_MAPPING, FrameworkType
from openprocurement.api.tests.base import snitch
from openprocurement.framework.defensepurchasingsystem.tests.base import (
    BaseApiWebTest,
    BaseFrameworkWebTest,
    test_framework_defense_data,
)
from openprocurement.framework.defensepurchasingsystem.tests.framework_blanks import (
    framework_time_offset,
    accreditation_level,
    additional_classifications_deletion,
    complete_status,
    create_framework_config_restricted,
    create_framework_draft,
    create_framework_draft_invalid,
    create_framework_draft_invalid_kind,
    create_framework_draft_url_validation,
    create_framework_items,
    create_framework_items_required,
    create_framework_kind_details,
    create_framework_remove_field,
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
    patch_draft_framework_kind_details,
    patch_framework_active,
    patch_framework_created_before_kind_details_required,
    patch_framework_draft,
    patch_framework_draft_to_active,
    patch_framework_draft_to_active_invalid,
    patch_framework_remove_field,
    periods_deletion,
    simple_add_framework,
    unsuccessful_status,
    validate_procurement_entity_kind,
    validate_procurement_entity_kind_patch,
)


class FrameworkTest(BaseApiWebTest):
    initial_data = test_framework_defense_data

    test_simple_add_framework = snitch(simple_add_framework)


class FrameworkResourceTest(BaseFrameworkWebTest):
    initial_data = test_framework_defense_data
    initial_auth = ("Basic", ("broker", ""))
    allowed_proc_entity_kinds = KIND_FRAMEWORK_TYPE_MAPPING[FrameworkType.DEFENSE_PURCHASING_SYSTEM]

    min_submissions_number = 3
    min_submissions_number_days = 15
    min_submissions_number_working_days = False
    min_qualification_duration = 365

    test_listing_changes = snitch(listing_changes)
    test_framework_time_offset = snitch(framework_time_offset)
    test_listing_draft = snitch(listing_draft)
    test_listing = snitch(listing)
    test_create_framework_draft = snitch(create_framework_draft)
    test_create_framework_config_restricted = snitch(create_framework_config_restricted)
    test_create_framework_items = snitch(create_framework_items)
    test_create_framework_items_required = snitch(create_framework_items_required)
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
    test_create_framework_remove_field = snitch(create_framework_remove_field)
    test_patch_framework_remove_field = snitch(patch_framework_remove_field)
    test_framework_not_found = snitch(framework_not_found)
    test_framework_token_invalid = snitch(framework_token_invalid)
    test_framework_fields = snitch(framework_fields)
    test_modify_framework_period = snitch(modify_framework_period)
    test_validate_procurement_entity_kind = snitch(validate_procurement_entity_kind)
    test_validate_procurement_entity_kind_patch = snitch(validate_procurement_entity_kind_patch)
    test_create_framework_kind_details = snitch(create_framework_kind_details)
    test_patch_draft_framework_kind_details = snitch(patch_draft_framework_kind_details)
    test_patch_framework_created_before_kind_details_required = snitch(
        patch_framework_created_before_kind_details_required
    )


def suite():
    suite = unittest.TestSuite()
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(FrameworkTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(FrameworkResourceTest))
    return suite


if __name__ == "__main__":
    unittest.main(defaultTest="suite")
