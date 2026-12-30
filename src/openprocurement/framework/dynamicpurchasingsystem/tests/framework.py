import unittest

from openprocurement.api.tests.base import snitch
from openprocurement.framework.dynamicpurchasingsystem.tests.base import (
    BaseFrameworkWebTest,
)
from openprocurement.framework.defensepurchasingsystem.tests.framework_blanks import (
    create_framework_draft_url_validation,
    date_framework,
    dateModified_framework,
    framework_not_found,
    framework_token_invalid,
    get_framework,
    listing,
    listing_changes,
    listing_draft,
)
from openprocurement.framework.dynamicpurchasingsystem.tests.framework_blanks import (
    create_framework_draft,
    create_framework_with_invalid_data,
    patch_framework_to_not_allowed_status,
    patch_published_framework,
    patch_published_framework_with_long_qualification_period,
    patch_published_framework_without_extension,
    publish_framework,
    publish_framework_with_invalid_data,
    publish_framework_without_profiled_item,
)


class FrameworkResourceTest(BaseFrameworkWebTest):
    initial_auth = ("Basic", ("broker", ""))

    test_create_framework_draft = snitch(create_framework_draft)
    test_create_framework_with_invalid_data = snitch(create_framework_with_invalid_data)
    test_publish_framework = snitch(publish_framework)
    test_publish_framework_with_invalid_data = snitch(publish_framework_with_invalid_data)
    test_publish_framework_without_profiled_item = snitch(publish_framework_without_profiled_item)
    test_patch_framework_to_not_allowed_status = snitch(patch_framework_to_not_allowed_status)
    test_patch_published_framework = snitch(patch_published_framework)
    test_patch_published_framework_without_extension = snitch(patch_published_framework_without_extension)
    test_patch_published_framework_with_long_qualification_period = snitch(
        patch_published_framework_with_long_qualification_period
    )

    test_listing = snitch(listing)
    test_listing_changes = snitch(listing_changes)
    test_listing_draft = snitch(listing_draft)
    test_get_framework = snitch(get_framework)
    test_framework_not_found = snitch(framework_not_found)
    test_framework_token_invalid = snitch(framework_token_invalid)
    test_date_framework = snitch(date_framework)
    test_dateModified_framework = snitch(dateModified_framework)
    test_create_framework_draft_url_validation = snitch(create_framework_draft_url_validation)


def suite():
    suite_ = unittest.TestSuite()
    suite_.addTest(unittest.TestLoader().loadTestsFromTestCase(FrameworkResourceTest))
    return suite_


if __name__ == "__main__":
    unittest.main(defaultTest="suite")
