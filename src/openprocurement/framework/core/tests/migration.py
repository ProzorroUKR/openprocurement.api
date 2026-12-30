from openprocurement.api.tests.base import (  # pylint: disable=unused-import
    app,
    singleton_app,
)
from openprocurement.api.tests.migration import create_collection_migration_test

test_0010_rename_cfaua_agreement_type = create_collection_migration_test(
    "openprocurement.framework.core.migrations.0010_rename_cfaua_agreement_type.Migration"
)

test_0011_migrate_milestones_to_cfaua_agreements = create_collection_migration_test(
    "openprocurement.framework.core.migrations.0011_migrate_milestones_to_cfaua_agreements.Migration"
)

test_0012_rename_dps_submission_type = create_collection_migration_test(
    "openprocurement.framework.core.migrations.0012_rename_dps_submission_type.Migration"
)

test_0013_rename_dps_qualification_type = create_collection_migration_test(
    "openprocurement.framework.core.migrations.0013_rename_dps_qualification_type.Migration"
)

test_0014_rename_dps_agreement_type = create_collection_migration_test(
    "openprocurement.framework.core.migrations.0014_rename_dps_agreement_type.Migration"
)

test_0015_rename_dps_framework_type = create_collection_migration_test(
    "openprocurement.framework.core.migrations.0015_rename_dps_framework_type.Migration"
)

test_0016_add_framework_config_has_marketplace = create_collection_migration_test(
    "openprocurement.framework.core.migrations.0016_add_framework_config_has_marketplace.Migration"
)
