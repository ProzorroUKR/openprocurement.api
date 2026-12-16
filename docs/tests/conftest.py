from datetime import timedelta

import pytest
from dateutil.parser import parse

import openprocurement.api.database as db_module
from openprocurement.api import dictionaries
from openprocurement.api.procedure import kind_details
from openprocurement.api.tests.mock import mock_dictionaries_api_get
from openprocurement.framework.core.procedure.state import framework
from openprocurement.tender.core.procedure import utils as tender_utils
from openprocurement.tender.core.procedure import validation as tender_validation
from openprocurement.tender.core.procedure.state import tender
from tests.base.constants import MOCK_DATETIME

# -------------------------------------------------
# ATTENTION! ACHTUNG!
# Avoid patching constants for docs tests globally.
# It's important to keep it as clean as possible.
# So docs show real latest API functionality.
# -------------------------------------------------


@pytest.fixture(autouse=True)
def save_mode_partial_strict(monkeypatch):
    # the default mode (not the SAVE_MODE env of the run): the order of the fields of the documents is the same
    # as with the replacement of the whole document, so the http files don't change
    monkeypatch.setattr(db_module, "SAVE_MODE", db_module.SAVE_MODE_PARTIAL_STRICT)


@pytest.fixture(autouse=True)
def patch_tender_procurement_entity_kind_validation_from_constant(monkeypatch):
    monkeypatch.setattr(
        framework, "PROCUREMENT_ENTITY_KIND_VALIDATION_FROM", parse(MOCK_DATETIME) + timedelta(days=365)
    )
    monkeypatch.setattr(tender, "PROCUREMENT_ENTITY_KIND_VALIDATION_FROM", parse(MOCK_DATETIME) + timedelta(days=365))


@pytest.fixture(autouse=True)
def patch_kind_details_required_from_constant(monkeypatch):
    # CS-22928: the docs data has only procuringEntity.kind,
    # kindDetails is shown in docs/source/tendering/basic-actions/kind-details.rst (the test enables the constant)
    monkeypatch.setattr(kind_details, "KIND_DETAILS_REQUIRED_FROM", parse(MOCK_DATETIME) + timedelta(days=365))


@pytest.fixture(autouse=True)
def patch_law_4888_procurement_method_types_constants(monkeypatch):
    monkeypatch.setattr(tender_validation, "LAW_4888_PROCUREMENT_METHOD_TYPES_ENABLED", [])
    monkeypatch.setattr(tender_validation, "LAW_4888_PROCUREMENT_METHOD_TYPES_DISABLED", [])


@pytest.fixture(autouse=True)
def patch_law_4888_tenders_from_constant(monkeypatch):
    monkeypatch.setattr(tender_utils, "LAW_4888_TENDERS_FROM", parse(MOCK_DATETIME) + timedelta(days=365))


@pytest.fixture(autouse=True)
def disable_feed_watermark(monkeypatch):
    """
    Disable the feed watermark delay for tests.
    Without this, freshly created documents are filtered out of the forward feed
    (public_modified < NOW - FEED_WATERMARK_SECONDS), causing feed listing tests to fail.
    """
    import openprocurement.api.database as db_module

    monkeypatch.setattr(db_module, "FEED_WATERMARK_SECONDS", 0)


@pytest.fixture(autouse=True)
def mock_dictionaries_api(monkeypatch):
    """
    Not a patch of a constant: it keeps the docs tests off the network (and their output the same every run).
    The dictionaries of ProZorro Dictionaries API (КПК) are taken from
    `openprocurement.api.tests.mock.MOCK_DICTIONARIES`.
    """
    monkeypatch.setattr(dictionaries._session, "get", mock_dictionaries_api_get)
    dictionaries.get_kpk.cache_clear()
    yield
    dictionaries.get_kpk.cache_clear()
