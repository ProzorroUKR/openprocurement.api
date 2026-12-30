from openprocurement.api.constants import SANDBOX_MODE
from openprocurement.api.constants_env import LAW_4888_TENDERS_FROM
from openprocurement.api.context import get_request, get_request_now
from openprocurement.api.utils import raise_operation_error
from openprocurement.framework.core.constants import (
    LAW_4888_FRAMEWORK_TYPES_ENABLED,
)


def validate_framework_type_allowed_by_law_4888(framework_type):
    if SANDBOX_MODE:
        return
    if framework_type in LAW_4888_FRAMEWORK_TYPES_ENABLED and get_request_now() < LAW_4888_TENDERS_FROM:
        raise_operation_error(
            get_request(),
            f"Forbidden to create framework with frameworkType {framework_type}",
            name="frameworkType",
        )
