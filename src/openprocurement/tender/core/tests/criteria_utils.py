from copy import deepcopy

from webtest import TestApp

from openprocurement.tender.core.constants import (
    CRITERION_LOCALIZATION,
    CRITERION_TECHNICAL_FEATURES,
)
from openprocurement.tender.core.procedure.utils import is_law_4888_tender
from openprocurement.tender.core.tests.base import (
    test_article_20_criteria,
    test_default_criteria,
)
from openprocurement.tender.core.tests.utils import (
    set_bid_responses,
    set_tender_criteria,
)

TENDERS_WITHOUT_CRITERIA = [
    "aboveThresholdUA.defense",
    "reporting",
    "negotiation",
    "negotiation.quick",
]


def build_selection_criteria(self, tender):
    if not getattr(self, "selection_criteria_required", False) or not is_law_4888_tender(tender):
        return []
    selection_criteria = deepcopy(getattr(self, "selection_criteria_data", test_article_20_criteria)[:1])
    set_tender_criteria(selection_criteria, tender.get("lots", []), tender.get("items", []))
    selection_criteria.extend(build_missing_lot_criteria(selection_criteria, tender.get("lots") or []))
    return selection_criteria


def build_missing_lot_criteria(criteria, lots):
    """
    Every lot gets its own copy of the criteria related to a lot: the law 4888 tenders are checked
    for the required criteria of every lot, not of the tender as a whole.
    The CRITERION.OTHER ones (the guarantee, the localization) aren't required of a lot: a test relates
    them to the lot it needs, so they aren't copied to the rest of the lots
    """
    lot_criteria = [
        criterion
        for criterion in criteria
        if criterion.get("relatesTo") == "lot" and not criterion["classification"]["id"].startswith("CRITERION.OTHER")
    ]
    missing = []
    for classification_id in {criterion["classification"]["id"] for criterion in lot_criteria}:
        of_classification = [
            criterion for criterion in lot_criteria if criterion["classification"]["id"] == classification_id
        ]
        covered_lot_ids = {criterion.get("relatedItem") for criterion in of_classification}
        for lot in lots:
            if lot["id"] not in covered_lot_ids:
                criterion = deepcopy(of_classification[0])
                criterion["relatedItem"] = lot["id"]
                missing.append(criterion)
    return missing


def add_criteria(self, tender_id=None, tender_token=None, criteria=None):
    app = self.app
    if not tender_id:
        tender_id = self.tender_id
    if not tender_token:
        tender_token = self.tender_token

    response = app.get("/tenders/{}".format(tender_id))
    tender = response.json["data"]

    if tender["procurementMethodType"] in TENDERS_WITHOUT_CRITERIA:
        return

    if not criteria:
        criteria = getattr(self, "default_criteria", None) or test_default_criteria

    # (a copy: the criteria of the test data are shared)
    criteria = set_tender_criteria(
        deepcopy(criteria),
        tender.get("lots", []),
        tender.get("items", []),
    )

    def should_keep_criterion(criterion):
        for item in tender["items"]:
            if criterion.get("relatesTo") == "item" and item["id"] == criterion.get("relatedItem"):
                # Skip localization criteria for items without category
                if criterion["classification"]["id"] == CRITERION_LOCALIZATION and not item.get("category"):
                    return False

                # Skip technical features criteria for items without profile and category
                if (
                    criterion["classification"]["id"] == CRITERION_TECHNICAL_FEATURES
                    and not item.get("profile")
                    and not item.get("category")
                ):
                    return False

        return True

    # Filter the criteria
    criteria = list(filter(should_keep_criterion, criteria))

    if is_law_4888_tender(tender):
        # every lot has its own lot criteria (the ones the tender has already are filtered out below)
        criteria.extend(build_missing_lot_criteria(criteria, tender.get("lots") or []))

    # the criteria the tender already has (e.g. the ones required to activate it) aren't added again
    def criterion_key(criterion):
        return criterion["classification"]["id"], criterion.get("relatesTo"), criterion.get("relatedItem")

    existing = {criterion_key(criterion) for criterion in tender.get("criteria", [])}
    criteria = [criterion for criterion in criteria if criterion_key(criterion) not in existing]
    if not criteria:
        return

    self.set_criteria_evidences_doc(criteria, tender_id, tender_token)

    response = app.post_json(
        "/tenders/{}/criteria?acc_token={}".format(tender_id, tender_token),
        {"data": criteria},
    )

    assert response.status == "201 Created"


def generate_responses(self, tender_id=None):
    app = self if isinstance(self, TestApp) else self.app
    if not tender_id:
        tender_id = self.tender_id
    response = app.get("/tenders/{}".format(tender_id))
    tender = response.json["data"]

    if tender["procurementMethodType"] in TENDERS_WITHOUT_CRITERIA:
        return

    return set_bid_responses(tender.get("criteria", []))
