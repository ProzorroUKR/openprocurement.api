import unittest
from datetime import datetime, timedelta
from unittest import mock

from openprocurement.api.constants import TZ
from openprocurement.api.context import set_request_now
from openprocurement.api.procedure.errors import DataValidationError
from openprocurement.tender.core.procedure.models.organization import (
    ProcuringEntity,
    Supplier,
)

ADDRESS = {"countryName": "Україна"}
CONTACT_POINT = {"name": "Іван Іванов", "email": "ivanov@example.com"}

GATE = TZ.localize(datetime(2024, 1, 1))
OLD_TENDER = {"revisions": [{"date": (GATE - timedelta(days=1)).isoformat()}]}
NEW_TENDER = {"revisions": [{"date": (GATE + timedelta(days=1)).isoformat()}]}


class OrganizationIdentifierFormatTestMixin:
    model = None
    extra_fields = {}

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
        return {
            "name": "ТОВ Тест",
            "identifier": {"scheme": "UA-EDR", "id": identifier_id},
            "address": ADDRESS,
            "contactPoint": CONTACT_POINT,
            **self.extra_fields,
        }

    def test_valid_format_passes(self):
        self.model.validate_data(self._data("12345678"), context={"root": NEW_TENDER})

    def test_invalid_format_rejected_when_root_new(self):
        with self.assertRaises(DataValidationError) as e:
            self.model.validate_data(self._data("bad"), context={"root": NEW_TENDER})
        self.assertEqual(
            e.exception.messages,
            {"identifier": {"id": ["Identifier id 'bad' has invalid format for scheme 'UA-EDR'"]}},
        )

    def test_invalid_format_not_rejected_when_root_old(self):
        self.model.validate_data(self._data("bad"), context={"root": OLD_TENDER})

    def test_invalid_format_rejected_without_context(self):
        # no root object (e.g. POST of a brand-new tender): falls back to "now" vs the gate
        with self.assertRaises(DataValidationError):
            self.model.validate_data(self._data("bad"))


class ProcuringEntityIdentifierFormatTest(OrganizationIdentifierFormatTestMixin, unittest.TestCase):
    model = ProcuringEntity
    extra_fields = {"kind": "general"}


class SupplierIdentifierFormatTest(OrganizationIdentifierFormatTestMixin, unittest.TestCase):
    """Covers both bid.tenderers and award.suppliers: they share the same `Supplier` model"""

    model = Supplier
    extra_fields = {"scale": "sme"}
