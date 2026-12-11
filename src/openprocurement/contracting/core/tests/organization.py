import unittest
from datetime import datetime, timedelta
from unittest import mock

from openprocurement.api.constants import TZ
from openprocurement.api.context import set_request_now
from openprocurement.api.procedure.errors import DataValidationError
from openprocurement.contracting.core.procedure.models.organization import (
    Buyer,
    Supplier,
)

GATE = TZ.localize(datetime(2024, 1, 1))
OLD_TENDER = {"revisions": [{"date": (GATE - timedelta(days=1)).isoformat()}]}
NEW_TENDER = {"revisions": [{"date": (GATE + timedelta(days=1)).isoformat()}]}


class OrganizationIdentifierFormatTestMixin:
    """
    Contract suppliers/buyer are gated by the contract's related TENDER creation date, not their
    own (see `ContractState.validate_contract_patch_request` and `prepare_contracts_added`,
    which pass `context={"root": tender}`, never the contract itself).
    """

    model = None

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # (the patch of the class: see class_cache)
        patcher = mock.patch("openprocurement.api.procedure.models.identifier.EDR_FORMAT_VALIDATION_FROM", GATE)
        patcher.start()
        cls.addClassCleanup(patcher.stop)

    def setUp(self):
        set_request_now(GATE + timedelta(days=1))

    def _data(self, identifier_id):
        return {"name": "ТОВ Тест", "identifier": {"scheme": "UA-EDR", "id": identifier_id}}

    def test_valid_format_passes(self):
        self.model.validate_data(self._data("12345678"), context={"root": NEW_TENDER})

    def test_invalid_format_rejected_when_tender_new(self):
        with self.assertRaises(DataValidationError) as e:
            self.model.validate_data(self._data("bad"), context={"root": NEW_TENDER})
        self.assertEqual(
            e.exception.messages,
            {"identifier": {"id": ["Identifier id 'bad' has invalid format for scheme 'UA-EDR'"]}},
        )

    def test_invalid_format_not_rejected_when_tender_old(self):
        self.model.validate_data(self._data("bad"), context={"root": OLD_TENDER})


class SupplierIdentifierFormatTest(OrganizationIdentifierFormatTestMixin, unittest.TestCase):
    model = Supplier


class BuyerIdentifierFormatTest(OrganizationIdentifierFormatTestMixin, unittest.TestCase):
    model = Buyer
