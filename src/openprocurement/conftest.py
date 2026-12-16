import os

# the tests run in the sandbox mode (once, not in both modes): the sandbox only features (procurementMethodDetails,
# the virtual clock) are tested as they are, the regular mode behaviour is tested by patching SANDBOX_MODE.
# Set before openprocurement.api.constants is imported
os.environ["SANDBOX_MODE"] = "1"

from datetime import timedelta

import pytest
from freezegun import api as freezegun_api

import openprocurement.api.database as db_module
from openprocurement.api import dictionaries
from openprocurement.api.procedure import kind_details
from openprocurement.api.tests.mock import mock_dictionaries_api_get
from openprocurement.api.utils import get_now
from openprocurement.framework.core.procedure.state import framework
from openprocurement.tender.core.procedure import utils as tender_utils
from openprocurement.tender.core.procedure import validation as tender_validation
from openprocurement.tender.core.procedure.state import tender
from openprocurement.tender.core.tests import class_cache
from openprocurement.tender.core.tests.base import BaseWebTest

# the tests of a class start from the snapshot of setUp of the first of them (see class_cache)
class_cache.install(BaseWebTest)


def get_module_attributes_hash(module):
    """
    freezegun_api._get_module_attributes_hash: the key of the datetime attributes freezegun caches for a module.
    freezegun hashes dir() of every imported module on every start (the time travel of every test);
    the number of the attributes of a module changes when it gets new ones (the imports)
    """
    try:
        return f"{id(module)}-{len(vars(module))}"
    except TypeError:
        return original_get_module_attributes_hash(module)


original_get_module_attributes_hash = freezegun_api._get_module_attributes_hash  # pylint: disable=protected-access
freezegun_api._get_module_attributes_hash = get_module_attributes_hash  # pylint: disable=protected-access


@pytest.fixture(autouse=True)
def patch_kind_details_required_from_constant(monkeypatch):
    """
    Function patches constant:
    - openprocurement.api.procedure.kind_details.KIND_DETAILS_REQUIRED_FROM
    in order to not require kindDetails in the tests data (tenders, plans, frameworks),
    a year ahead: the objects created in the virtual clock (time_offset) are dated in the future;
    kindDetails tests enable it with mock.patch
    """
    monkeypatch.setattr(kind_details, "KIND_DETAILS_REQUIRED_FROM", get_now() + timedelta(days=365))


@pytest.fixture(autouse=True)
def patch_law_4888_procurement_method_types_constants(monkeypatch):
    """
    Function patches constants:
    - openprocurement.tender.core.procedure.validation.LAW_4888_PROCUREMENT_METHOD_TYPES_ENABLED
    - openprocurement.tender.core.procedure.validation.LAW_4888_PROCUREMENT_METHOD_TYPES_DISABLED
    in order to disable validation function regardless of LAW_4888_TENDERS_FROM
    """
    monkeypatch.setattr(tender_validation, "LAW_4888_PROCUREMENT_METHOD_TYPES_ENABLED", [])
    monkeypatch.setattr(tender_validation, "LAW_4888_PROCUREMENT_METHOD_TYPES_DISABLED", [])


@pytest.fixture(autouse=True)
def patch_law_4888_tenders_from_constant(monkeypatch):
    """
    Function patches constant:
    - openprocurement.tender.core.procedure.utils.LAW_4888_TENDERS_FROM
    in order to keep is_law_4888_tender true for LAW_4888_PROCUREMENT_METHOD_TYPES_ENABLED only,
    not for every tender created by now. It is a different binding than the one of the module above,
    so the creation of the law 4888 procedures is not affected
    """
    monkeypatch.setattr(tender_utils, "LAW_4888_TENDERS_FROM", get_now() + timedelta(days=365))


@pytest.fixture(autouse=True)
def patch_tender_procurement_entity_kind_validation_from_constant(monkeypatch):
    """
    Function patches constants:
    - openprocurement.tender.core.procedure.state.tender.PROCUREMENT_ENTITY_KIND_VALIDATION_FROM constant
    - openprocurement.framework.core.procedure.state.framework.PROCUREMENT_ENTITY_KIND_VALIDATION_FROM constant
    in order to disable validation function
    """
    monkeypatch.setattr(framework, "PROCUREMENT_ENTITY_KIND_VALIDATION_FROM", get_now() + timedelta(days=1))
    monkeypatch.setattr(tender, "PROCUREMENT_ENTITY_KIND_VALIDATION_FROM", get_now() + timedelta(days=1))


@pytest.fixture(autouse=True)
def disable_feed_watermark(monkeypatch):
    """
    Disable the feed watermark delay for tests.
    Without this, freshly created documents are filtered out of the forward feed
    (public_modified < NOW - FEED_WATERMARK_SECONDS), causing feed listing tests to fail.

    When FEED_WATERMARK_SECONDS=0, the $expr filter is skipped entirely in list()
    (not just made a no-op), so this fixture is safe even for MongoDB versions
    that don't support $$NOW in find/$expr.
    """
    monkeypatch.setattr(db_module, "FEED_WATERMARK_SECONDS", 0)


@pytest.fixture(autouse=True)
def save_mode_partial(monkeypatch):
    """
    The tests save only the changed fields of the documents (even with the new or the removed fields):
    the fewer writes, the faster tests. The order of the fields isn't checked by the tests, unlike the docs.
    """
    monkeypatch.setattr(db_module, "SAVE_MODE", db_module.SAVE_MODE_PARTIAL)


@pytest.fixture(autouse=True)
def mock_dictionaries_api(monkeypatch):
    """
    Keep the tests off the network: the dictionaries of ProZorro Dictionaries API (КПК)
    are taken from `openprocurement.api.tests.mock.MOCK_DICTIONARIES`.
    The cache of the dictionaries is dropped, so a test doesn't get the data of another one.
    """
    monkeypatch.setattr(dictionaries._session, "get", mock_dictionaries_api_get)
    dictionaries.get_kpk.cache_clear()
    yield
    dictionaries.get_kpk.cache_clear()
