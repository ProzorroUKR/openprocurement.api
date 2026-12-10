import unittest
from unittest.mock import ANY

from openprocurement.api.constants import PROCURING_ENTITY_KIND_DICTIONARY
from openprocurement.api.procedure.kind_details import (
    get_buyers_kind_details_errors,
    get_kind_details_errors,
    get_kind_details_reference,
)
from openprocurement.api.procedure.models.organization import ProcuringEntityKind
from openprocurement.contracting.core.procedure.models.organization import (
    Buyer as ContractBuyer,
)
from openprocurement.framework.cfaua.procedure.models.organization import (
    ProcuringEntity as CFAUAAgreementProcuringEntity,
)
from openprocurement.framework.core.procedure.models.organization import (
    PatchProcuringEntity as FrameworkPatchProcuringEntity,
)
from openprocurement.framework.core.procedure.models.organization import (
    ProcuringEntity as FrameworkProcuringEntity,
)
from openprocurement.framework.electroniccatalogue.procedure.models.organization import (
    CentralProcuringEntity,
)
from openprocurement.planning.api.procedure.models.organization import (
    BuyerOrganization as PlanBuyer,
)
from openprocurement.planning.api.procedure.models.organization import (
    ProcuringEntity as PlanProcuringEntity,
)
from openprocurement.tender.core.procedure.models.organization import (
    Buyer as TenderBuyer,
)
from openprocurement.tender.core.procedure.models.organization import (
    ProcuringEntity as TenderProcuringEntity,
)

REQUIRED = ["This field is required."]


def kind_details(kind, title_en=True):
    reference = get_kind_details_reference(kind)
    if title_en:
        return reference
    return {"title": reference["title"]}


class KindDetailsReferenceTest(unittest.TestCase):
    def test_every_kind_has_titles(self):
        for kind in ProcuringEntityKind:
            reference = get_kind_details_reference(kind)
            self.assertTrue(reference["title"], kind)
            self.assertTrue(reference["title_en"], kind)

    def test_reference_from_dictionary(self):
        self.assertEqual(
            get_kind_details_reference("general"),
            {
                "title": PROCURING_ENTITY_KIND_DICTIONARY["general"].get("title")
                or PROCURING_ENTITY_KIND_DICTIONARY["general"]["title_uk"],
                "title_en": PROCURING_ENTITY_KIND_DICTIONARY["general"]["title_en"],
            },
        )

    def test_unknown_kind(self):
        self.assertIsNone(get_kind_details_reference("unknown"))


class KindDetailsErrorsTest(unittest.TestCase):
    def test_no_organization(self):
        self.assertEqual(get_kind_details_errors(None, required=True), {})

    def test_required(self):
        self.assertEqual(get_kind_details_errors({"kind": "general"}, required=True), {"kindDetails": REQUIRED})

    def test_not_required(self):
        # objects created before the release keep only kind
        self.assertEqual(get_kind_details_errors({"kind": "general"}), {})

    def test_not_required_without_kind(self):
        self.assertEqual(get_kind_details_errors({"name": "buyer"}, required=True), {})

    def test_kind_required_with_kind_details(self):
        self.assertEqual(
            get_kind_details_errors({"kindDetails": kind_details("general")}),
            {"kind": REQUIRED},
        )

    def test_valid(self):
        for kind in ProcuringEntityKind:
            self.assertEqual(
                get_kind_details_errors({"kind": kind, "kindDetails": kind_details(kind)}, required=True),
                {},
            )
            # title_en is optional
            self.assertEqual(
                get_kind_details_errors({"kind": kind, "kindDetails": kind_details(kind, title_en=False)}),
                {},
            )

    def test_title_mismatch(self):
        organization = {"kind": "special", "kindDetails": kind_details("general")}
        special = get_kind_details_reference("special")
        self.assertEqual(
            get_kind_details_errors(organization),
            {
                "kindDetails": {
                    "title": [f"Value must be '{special['title']}' for kind 'special'."],
                    "title_en": [f"Value must be '{special['title_en']}' for kind 'special'."],
                }
            },
        )

    def test_title_en_mismatch(self):
        organization = {"kind": "general", "kindDetails": {**kind_details("general"), "title_en": "Other"}}
        general = get_kind_details_reference("general")
        self.assertEqual(
            get_kind_details_errors(organization),
            {"kindDetails": {"title_en": [f"Value must be '{general['title_en']}' for kind 'general'."]}},
        )

    def test_title_none(self):
        # title is required (the model doesn't let it be omitted), None doesn't match the dictionary
        organization = {
            "kind": "general",
            "kindDetails": {"title": None, "title_en": kind_details("general")["title_en"]},
        }
        general = get_kind_details_reference("general")
        self.assertEqual(
            get_kind_details_errors(organization),
            {"kindDetails": {"title": [f"Value must be '{general['title']}' for kind 'general'."]}},
        )

    def test_title_en_none(self):
        # title_en is optional (required for the tenders published in English by required_multilingual_fields)
        organization = {"kind": "general", "kindDetails": {"title": kind_details("general")["title"], "title_en": None}}
        self.assertEqual(get_kind_details_errors(organization), {})

    def test_unchanged_is_not_matched_with_dictionary(self):
        # stored objects stay valid after the dictionary update
        organization = {"kind": "general", "kindDetails": {"title": "Стара назва", "title_en": "Old title"}}
        self.assertEqual(get_kind_details_errors(organization, before=organization), {})

    def test_kind_change_is_matched_with_dictionary(self):
        before = {"kind": "general", "kindDetails": kind_details("general")}
        after = {**before, "kind": "special"}
        self.assertIn("kindDetails", get_kind_details_errors(after, before=before))

        after = {"kind": "special", "kindDetails": kind_details("special")}
        self.assertEqual(get_kind_details_errors(after, before=before), {})

    def test_buyers(self):
        buyers = [
            {"id": "1", "kind": "general", "kindDetails": kind_details("general")},
            {"id": "2", "kind": "general"},
            {"id": "3", "kind": "general", "kindDetails": kind_details("special")},
        ]
        self.assertEqual(get_buyers_kind_details_errors(buyers), [{}, {}, {"kindDetails": ANY}])
        self.assertEqual(
            get_buyers_kind_details_errors(buyers, required=True),
            [{}, {"kindDetails": REQUIRED}, {"kindDetails": ANY}],
        )
        # the unchanged buyer (matched by id) isn't checked with the dictionary
        self.assertEqual(get_buyers_kind_details_errors(buyers, before_buyers=buyers), [])
        self.assertEqual(get_buyers_kind_details_errors(None, required=True), [])


class KindDetailsModelsTest(unittest.TestCase):
    """every organization model with kind accepts kindDetails"""

    def test_models_have_kind_details(self):
        models = (
            TenderProcuringEntity,
            TenderBuyer,
            PlanProcuringEntity,
            PlanBuyer,
            FrameworkProcuringEntity,
            FrameworkPatchProcuringEntity,
            CentralProcuringEntity,
            # agreement (cfaua) gets the tender procuringEntity, contract buyer gets the tender procuringEntity / buyer
            CFAUAAgreementProcuringEntity,
            ContractBuyer,
        )
        for model in models:
            self.assertIn("kind", model.model_fields, model)
            self.assertIn("kindDetails", model.model_fields, model)
