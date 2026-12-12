import json
import unittest
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timedelta
from unittest.mock import MagicMock, call, patch
from uuid import uuid4

from pyramid.exceptions import URLDecodeError

from openprocurement.api.constants import (
    CAUSE_TO_RATIONALE_TYPES_MAPPING_ALL,
    TZ,
)
from openprocurement.api.context import (
    get_request_now,
    get_request_real_now,
    set_request,
    set_request_now,
    set_request_time_offset,
)
from openprocurement.api.procedure.models.organization import ProcuringEntityKind
from openprocurement.api.procedure.utils import parse_date
from openprocurement.api.utils import (
    calculate_date,
    get_first_revision_date,
    get_now,
    get_revision_date,
)
from openprocurement.contracting.core.procedure.serializers.rationale_types import (
    get_change_rationale_types_reference,
)
from openprocurement.tender.core.procedure.utils import (
    extract_tender_doc,
    extract_tender_id,
    generate_tender_id,
    get_contract_template_names_for_classification_ids,
)
from openprocurement.api.time_offset import (
    get_agreement_time_offset,
    get_details_tokens_without_time_offset,
    set_details_time_offset,
)
from openprocurement.tender.core.utils import (
    calculate_tender_date,
    calculate_tender_full_date,
    get_tender_accelerator,
    get_tender_time_offset,
)
from openprocurement.tender.open.procedure.utils import get_open_tendering_variant


class TestUtilsBase(unittest.TestCase):
    def setUp(self):
        self.tender_data = {
            "id": "ae50ea25bb1349898600ab380ee74e57",
            "dateModified": "2016-04-18T11:26:10.320970+03:00",
            "status": "draft",
            "tenderID": "UA-2016-04-18-000003",
        }
        self.lots = [
            {
                "id": "11111111111111111111111111111111",
                "title": "Earth",
                "value": {"amount": 500000},
                "minimalStep": {"amount": 1000},
            },
            {
                "id": "22222222222222222222222222222222",
                "title": "Mars",
                "value": {"amount": 600000},
                "minimalStep": {"amount": 2000},
            },
        ]
        self.items = [{"description": "Some item", "relatedLot": "11111111111111111111111111111111"}]


class TestUtils(TestUtilsBase):
    def setUp(self):
        self.tender_data = {
            "id": "ae50ea25bb1349898600ab380ee74e57",
            "dateModified": "2016-04-18T11:26:10.320970+03:00",
            "status": "draft",
            "tenderID": "UA-2016-04-18-000003",
        }
        self.lots = [
            {
                "id": "11111111111111111111111111111111",
                "title": "Earth",
                "value": {"amount": 500000},
                "minimalStep": {"amount": 1000},
            },
            {
                "id": "22222222222222222222222222222222",
                "title": "Mars",
                "value": {"amount": 600000},
                "minimalStep": {"amount": 2000},
            },
        ]
        self.items = [{"description": "Some item", "relatedLot": "11111111111111111111111111111111"}]

    def test_generate_tender_id(self):
        set_request_now()
        ctime = datetime.now(TZ)
        request = MagicMock()
        request.registry.mongodb.get_next_sequence_value.return_value = 99

        tender_id = generate_tender_id(request)
        tid = "UA-{:04}-{:02}-{:02}-{:06}-a".format(ctime.year, ctime.month, ctime.day, 99)
        self.assertEqual(tid, tender_id)

    @patch("openprocurement.tender.core.procedure.utils.urllib.parse.unquote")
    @patch("openprocurement.tender.core.procedure.utils.error_handler")
    def test_extract_tender_id(self, mocked_error_handler, mocked_unquote):
        mocked_error_handler.return_value = Exception("Oops.")
        mocked_unquote.side_effect = [
            KeyError("Missing 'PATH_INFO'"),
            UnicodeDecodeError("UTF-8", b"obj", 1, 10, "Hm..."),
            "/",
            "/api/2.3/tenders/{}".format(self.tender_data["id"]),
        ]
        request = MagicMock()
        request.environ = {"PATH_INFO": "/"}

        # Test with KeyError
        self.assertIs(extract_tender_id(request), None)

        # Test with UnicodeDecodeError
        with self.assertRaises(URLDecodeError) as e:
            extract_tender_id(request)
        self.assertEqual(e.exception.encoding, "UTF-8")
        self.assertEqual(e.exception.object, b"obj")
        self.assertEqual(e.exception.start, 1)
        self.assertEqual(e.exception.end, 10)
        self.assertEqual(e.exception.reason, "Hm...")
        self.assertIsInstance(e.exception, URLDecodeError)

        # Test with path '/'
        self.assertIs(extract_tender_id(request), None)

    @patch("openprocurement.tender.core.procedure.utils.extract_tender_id")
    def test_extract_tender_doc(self, mocked_extract_tender_id):
        tender_data = deepcopy(self.tender_data)
        mocked_extract_tender_id.return_value = tender_data["id"]
        tender_data["doc_type"] = "Tender"
        request = MagicMock()
        request.registry.db = MagicMock()

        # Test with extract_tender_adapter raise HTTP 404
        request.registry.mongodb.tenders.get.return_value = None
        with self.assertRaises(Exception):
            extract_tender_doc(request)
        self.assertEqual(request.errors.status, 404)
        request.errors.add.assert_has_calls([call("url", "tender_id", "Not Found")])

        # Test with extract_tender_adapter return Tender object
        request.registry.mongodb.tenders.get.return_value = tender_data
        doc = extract_tender_doc(request)
        self.assertEqual(doc, tender_data)


class TestCalculateTenderBusinessDate(TestUtilsBase):
    def test_working_days(self):
        date_obj = parse_date("2020-11-07T12:00:00+02:00")
        delta_obj = timedelta(days=7)

        business_date = calculate_tender_full_date(date_obj, delta_obj, tender={}, working_days=True)
        self.assertEqual(business_date.isoformat(), "2020-11-18T00:00:00+02:00")

    def test_working_days_backwards(self):
        date_obj = parse_date("2020-11-19T12:00:00+02:00")
        delta_obj = -timedelta(days=7)

        business_date = calculate_tender_full_date(date_obj, delta_obj, tender={}, working_days=True)
        self.assertEqual(business_date.isoformat(), "2020-11-10T00:00:00+02:00")

    def test_calendar_days(self):
        date_obj = parse_date("2020-11-07T12:00:00+02:00")
        delta_obj = timedelta(days=7)

        business_date = calculate_tender_full_date(date_obj, delta_obj, tender={}, working_days=False)
        self.assertEqual(business_date.isoformat(), "2020-11-15T00:00:00+02:00")

    def test_calendar_days_backwards(self):
        date_obj = parse_date("2020-11-15T12:00:00+02:00")
        delta_obj = -timedelta(days=7)

        business_date = calculate_tender_full_date(date_obj, delta_obj, tender={}, working_days=False)
        self.assertEqual(business_date.isoformat(), "2020-11-08T00:00:00+02:00")

    def test_working_days_dst_transition(self):
        date_obj = parse_date("2021-03-10T12:00:00+02:00")
        delta_obj = timedelta(days=30)

        business_date = calculate_tender_full_date(date_obj, delta_obj, tender={}, working_days=True)
        self.assertEqual(business_date.isoformat(), "2021-04-22T00:00:00+03:00")

    def test_working_days_dst_transition_backwards(self):
        date_obj = parse_date("2021-04-21T12:00:00+03:00")
        delta_obj = -timedelta(days=30)

        business_date = calculate_tender_full_date(date_obj, delta_obj, tender={}, working_days=True)
        self.assertEqual(business_date.isoformat(), "2021-03-10T00:00:00+02:00")

    def test_calendar_dst_transition(self):
        date_obj = parse_date("2021-03-10T12:00:00+02:00")
        delta_obj = timedelta(days=30)

        business_date = calculate_tender_full_date(date_obj, delta_obj, tender={}, working_days=False)
        self.assertEqual(business_date.isoformat(), "2021-04-10T00:00:00+03:00")

    def test_calendar_dst_transition_backwards(self):
        date_obj = parse_date("2021-04-10T12:00:00+03:00")
        delta_obj = -timedelta(days=30)

        business_date = calculate_tender_full_date(date_obj, delta_obj, tender={}, working_days=False)
        self.assertEqual(business_date.isoformat(), "2021-03-11T00:00:00+02:00")

    def test_calendar_dst_transition_backwards_from_midnight(self):
        date_obj = parse_date("2021-04-10T00:00:00+03:00")
        delta_obj = -timedelta(days=30)

        business_date = calculate_tender_full_date(date_obj, delta_obj, tender={}, working_days=False)
        self.assertEqual(business_date.isoformat(), "2021-03-11T00:00:00+02:00")

    def test_with_accelerator(self):
        date_obj = datetime(2021, 10, 7)
        delta_obj = timedelta(days=7)

        # Test with accelerator = 1440
        context = {"procurementMethodDetails": "quick, accelerator=1440", "procurementMethodType": "negotiation"}
        business_date = calculate_tender_full_date(date_obj, delta_obj, tender=context, working_days=True)
        self.assertEqual(business_date, datetime(2021, 10, 7, 0, 7))

    def test_calculate_tender_date_with_accelerator(self):
        date_obj = parse_date("2021-10-07T12:00:00+03:00")

        # the accelerator divides the duration, the working days and the calendar are ignored
        tender = {"procurementMethodDetails": "quick, accelerator=1440"}
        self.assertEqual(
            calculate_tender_date(date_obj, timedelta(days=7), tender=tender, working_days=True),
            parse_date("2021-10-07T12:07:00+03:00"),
        )
        self.assertEqual(
            calculate_tender_date(date_obj, -timedelta(days=2), tender=tender),
            parse_date("2021-10-07T11:58:00+03:00"),
        )
        tender = {"procurementMethodDetails": "quick, accelerator=720"}
        self.assertEqual(
            calculate_tender_date(date_obj, timedelta(days=1), tender=tender),
            parse_date("2021-10-07T12:02:00+03:00"),
        )

        # without the accelerator the duration is real
        for tender in ({}, {"procurementMethodDetails": "quick"}, None):
            self.assertEqual(
                calculate_tender_date(date_obj, timedelta(days=7), tender=tender),
                parse_date("2021-10-14T12:00:00+03:00"),
            )

    def test_get_tender_accelerator(self):
        self.assertIsNone(get_tender_accelerator(None))
        self.assertIsNone(get_tender_accelerator({}))
        self.assertIsNone(get_tender_accelerator({"procurementMethodDetails": None}))
        self.assertIsNone(get_tender_accelerator({"procurementMethodDetails": "quick"}))
        self.assertIsNone(get_tender_accelerator({"procurementMethodDetails": "quick, time_offset=3600"}))
        self.assertEqual(get_tender_accelerator({"procurementMethodDetails": "quick, accelerator=1440"}), 1440)
        # the only token
        self.assertEqual(get_tender_accelerator({"procurementMethodDetails": "accelerator=1440"}), 1440)
        # not a part of another token
        self.assertIsNone(get_tender_accelerator({"procurementMethodDetails": "quick, no_accelerator=1440"}))
        # among the other tokens (in any order)
        self.assertEqual(
            get_tender_accelerator({"procurementMethodDetails": "quick, accelerator=720, time_offset=3600"}),
            720,
        )
        self.assertEqual(
            get_tender_accelerator({"procurementMethodDetails": "time_offset=3600, accelerator=60, quick"}),
            60,
        )

    def test_change_rationale_types_reference_tender_created(self):
        mapping = CAUSE_TO_RATIONALE_TYPES_MAPPING_ALL
        tender = {
            "procurementMethodType": "aboveThreshold",
            "causeDetails": {"scheme": "DECREE1178"},
            "dateCreated": "2026-12-02T04:00:00+02:00",
            "revisions": [{"date": "2022-10-11T12:00:00+03:00"}],
        }
        # the tender creation date is the first revision date (the tender clock in sandbox), not dateCreated
        self.assertIs(get_change_rationale_types_reference(tender, mapping), mapping["LAW922"])

        tender["revisions"] = [{"date": "2022-10-12T12:00:00+03:00"}]
        self.assertIs(get_change_rationale_types_reference(tender, mapping), mapping["DECREE1178"])

        # a tender being created (no revisions)
        del tender["revisions"]
        self.assertIs(get_change_rationale_types_reference(tender, mapping), mapping["DECREE1178"])

    def test_revision_date_time_offset(self):
        # the revisions are dated by the real time, the date in the object clock adds the time_offset of the revision
        revision = {"date": "2026-12-02T04:00:00+02:00"}
        self.assertEqual(get_revision_date(revision).isoformat(), "2026-12-02T04:00:00+02:00")

        revision["time_offset"] = -int(timedelta(days=94).total_seconds())
        # the UTC offset of the shifted date (DST)
        self.assertEqual(get_revision_date(revision).isoformat(), "2026-08-30T05:00:00+03:00")
        self.assertEqual(
            get_first_revision_date({"revisions": [revision, {"date": "2026-12-03T00:00:00+02:00"}]}),
            get_revision_date(revision),
        )
        self.assertIsNone(get_first_revision_date({}))

    def test_tender_time_offset(self):
        # the shifted "now" gets the UTC offset of its date (DST): the dates are compared as iso strings
        request = MagicMock()
        set_request(request)
        set_request_now(TZ.localize(datetime(2026, 12, 2, 4, 0)))
        for time_offset, expected in (
            (timedelta(days=-94), "2026-08-30T05:00:00+03:00"),
            (timedelta(days=150), "2027-05-01T05:00:00+03:00"),
            (timedelta(days=10), "2026-12-12T04:00:00+02:00"),
        ):
            set_request_time_offset(time_offset)
            self.assertEqual(get_request_now().isoformat(), expected)
            self.assertEqual(get_request_now() - get_request_real_now(), time_offset)
        set_request_time_offset(None)

        self.assertIsNone(get_tender_time_offset(None))
        self.assertIsNone(get_tender_time_offset({}))
        self.assertIsNone(get_tender_time_offset({"procurementMethodDetails": "quick, accelerator=1440"}))
        self.assertIsNone(get_tender_time_offset({"procurementMethodDetails": "time_offset=0"}))
        self.assertIsNone(get_tender_time_offset({"procurementMethodDetails": "quick, my_time_offset=60"}))
        # a negative offset: the tender lives in the past
        self.assertEqual(
            get_tender_time_offset({"procurementMethodDetails": "quick, time_offset=-60"}),
            timedelta(seconds=-60),
        )
        self.assertIsNone(get_tender_time_offset({"procurementMethodDetails": "time_offset=--60"}))
        self.assertEqual(
            get_tender_time_offset({"procurementMethodDetails": "time_offset=86400"}),
            timedelta(days=1),
        )
        self.assertEqual(
            get_tender_time_offset({"procurementMethodDetails": "quick, accelerator=1440, time_offset=90"}),
            timedelta(seconds=90),
        )
        self.assertEqual(
            get_details_tokens_without_time_offset("quick,  time_offset=90,accelerator=1440"),
            {"quick", "accelerator=1440"},
        )
        self.assertEqual(
            set_details_time_offset("quick, time_offset=90, accelerator=1440", 3600),
            "quick, accelerator=1440, time_offset=3600",
        )
        self.assertEqual(set_details_time_offset("quick, time_offset=90", 0), "quick")
        self.assertEqual(set_details_time_offset(None, 60), "time_offset=60")
        # the agreement of a framework has a copy of frameworkDetails (the sandbox only)
        framework_agreement = {"frameworkID": "f" * 32, "frameworkDetails": "quick, time_offset=60"}
        self.assertEqual(
            get_agreement_time_offset(None, framework_agreement),
            timedelta(seconds=60),
        )
        self.assertIsNone(get_agreement_time_offset(None, {"frameworkID": "f" * 32}))


def suite():
    suite = unittest.TestSuite()
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(TestUtils))
    return suite


if __name__ == "__main__":
    unittest.main(defaultTest="suite")


@contextmanager
def change_auth(app, auth):
    authorization = app.authorization
    app.authorization = auth
    yield app
    app.authorization = authorization


# the periods of the test tenders by procurementMethodType: the tender period ends `tender` days after its creation;
# for the procedures with enquiries the enquiry period lasts `enquiry` full days and the tender period `tender` full
# days after it
TEST_TENDER_PERIODS = {
    "belowThreshold": {"enquiry": 9, "tender": 10},
    "requestForProposal": {"enquiry": 9, "tender": 10},
    "aboveThreshold": {"tender": 16},
    "aboveThresholdUA": {"tender": 16},
    "aboveThresholdUA.defense": {"tender": 16},
    "simple.defense": {"tender": 16},
    "aboveThresholdEU": {"tender": 31},
    "esco": {"tender": 31},
    "closeFrameworkAgreementUA": {"tender": 31},
    "competitiveDialogueUA": {"tender": 31},
    "competitiveDialogueEU": {"tender": 31},
    "competitiveDialogueEU.stage2": {"tender": 31},
    "competitiveDialogueUA.stage2": {"tender": 16},
    "competitiveOrdering": {"tender": 8},
    "complexAsset.arma": {"tender": 29},
    "simpleAsset.arma": {"tender": 17},
    "priceQuotation": {"tender": 14},
    # openTendering: the minimal tender period depends on the UA/EU variant (procedure.euPublished)
    "openTendering.UA": {"tender": 16},
    "openTendering.EU": {"tender": 31},
}


def set_tender_periods(data, start=None):
    """
    Sets the periods of test tender data counted from `start` (default: now).

    The test data is built when the test modules are imported, a tender is created later (BaseCoreWebTest.setUp
    calls this again on its copy of initial_data): if a test run crosses midnight, a period of "minimal duration +
    1 day" counted from the import time becomes a few minutes short (the API counts full days from the next
    midnight). The dates are DST-aware.
    """
    procurement_method_type = data.get("procurementMethodType")
    periods = TEST_TENDER_PERIODS.get(procurement_method_type)
    if variant := get_open_tendering_variant(data):
        periods = TEST_TENDER_PERIODS.get(f"{procurement_method_type}.{variant}", periods)
    if not periods:
        return
    start = start or get_now()
    if enquiry_days := periods.get("enquiry"):
        enquiry_end = calculate_tender_full_date(start, timedelta(days=enquiry_days), tender=data)
        data["enquiryPeriod"] = {"endDate": enquiry_end.isoformat()}
        tender_end = calculate_tender_full_date(enquiry_end, timedelta(days=periods["tender"]), tender=data)
        data["tenderPeriod"] = {"endDate": tender_end.isoformat()}
    else:
        tender_end = calculate_date(start, timedelta(days=periods["tender"]))
        # a new dict: test data of several procedures may share the nested period dicts (shallow copies)
        data["tenderPeriod"] = {**(data.get("tenderPeriod") or {}), "endDate": tender_end.isoformat()}


def set_tender_lots(tender, lots):
    tender["lots"] = []
    for lot in lots:
        lot = deepcopy(lot)
        lot["id"] = uuid4().hex
        tender["lots"].append(lot)
    for i, item in enumerate(tender["items"]):
        item["relatedLot"] = tender["lots"][i % len(tender["lots"])]["id"]
    for i, milestone in enumerate(tender.get("milestones", [])):
        milestone["relatedLot"] = tender["lots"][0]["id"]
    return tender


def fill_criterion(criterion):
    """
    Fill tender criterion dummies from standards with missing data
    """
    # customizable relatesTo
    if criterion.get("relatesTo") == "":
        criterion["relatesTo"] = "tender"

    # fill missing data
    for group in criterion["requirementGroups"]:
        for req in group["requirements"]:
            # customizable title
            if req["title"] == "":
                req["title"] = "Текст заповнений користувачем"
            # customizable dataType
            if req["dataType"] == "":
                req["dataType"] = "string"
                if not req.get("expectedValues"):
                    req["expectedValues"] = ["Очікуване значення"]
                if not req.get("expectedMinItems"):
                    req["expectedMinItems"] = 1
            # customizable eligibleEvidences
            for ee in req.get("eligibleEvidences", []):
                if ee["title"] == "":
                    ee["title"] = "Документальне підтвердження"


def set_tender_criteria(criteria, lots, items):
    """
    Set tender criteria relatedItem for lot and item
    """
    for i, criterion in enumerate(criteria):
        # fill missing data
        fill_criterion(criterion)

        # set relatedItem for lot
        if criterion.get("relatesTo") == "lot":
            if lots:
                lot = lots[i % len(lots)]
                if not lot.get("id"):
                    lot["id"] = uuid4().hex
                criterion["relatedItem"] = lot["id"]
            else:
                # In case on deprecated no-lot tender
                criterion["relatesTo"] = "tender"

        # set relatedItem for item
        if criterion.get("relatesTo") == "item":
            if items:
                item = items[i % len(items)]
                if not item.get("id"):
                    item["id"] = uuid4().hex
                criterion["relatedItem"] = item["id"]
            else:
                raise ValueError("Items are required for item-related criterion")

    return criteria


def has_document_evidence(data):
    """
    Whether the criterion tree (criteria, requirement groups, requirements or evidences) has an evidence
    of the `document` type, the one needing a document of the tender to reference
    """
    if isinstance(data, list):
        return any(has_document_evidence(item) for item in data)
    if isinstance(data, dict):
        if data.get("type", "statement") == "document":
            return True
        return any(
            has_document_evidence(data[key])
            for key in ("requirementGroups", "requirements", "eligibleEvidences")
            if key in data
        )
    return False


def drop_document_evidences(criteria):
    """
    Drop the evidences of the `document` type: they need a document of the tender to reference,
    so they can't be posted by a caller that has no way to upload one
    """
    for criterion in criteria:
        for requirement_group in criterion.get("requirementGroups") or []:
            for requirement in requirement_group.get("requirements") or []:
                evidences = [
                    evidence
                    for evidence in requirement.get("eligibleEvidences") or []
                    if evidence.get("type", "statement") != "document"
                ]
                if evidences:
                    requirement["eligibleEvidences"] = evidences
                else:
                    requirement.pop("eligibleEvidences", None)
    return criteria


def set_criteria_evidences_document(data, document_id):
    """
    Set title and relatedDocument of the document evidences (required by the law 4888 tenders).
    Accepts any level of the criterion tree: criteria, requirement groups, requirements or evidences
    """
    if isinstance(data, list):
        for item in data:
            set_criteria_evidences_document(item, document_id)
    elif isinstance(data, dict):
        if data.get("type", "statement") == "document":
            data["relatedDocument"] = {"id": document_id}
            if not data.get("title"):
                data["title"] = "Документальне підтвердження"
        for key in ("requirementGroups", "requirements", "eligibleEvidences"):
            if key in data:
                set_criteria_evidences_document(data[key], document_id)
    return data


def set_bid_requirement_responses(self, bid, tender_doc):
    if (
        "requirementResponses" not in bid
        and bid.get("status") != "draft"
        and tender_doc.get("criteria")
        # (the tender tests: the real status flow)
        and hasattr(self, "status_flow")
    ):
        # the responses of the submitted bid to the criteria of the tender (e.g. the ones required to activate it),
        # a draft bid responds later
        # (from the db: no extra request is recorded in docs; the db decimals are the json numbers)
        criteria = json.loads(json.dumps(tender_doc["criteria"], default=float))
        responses = set_bid_responses(criteria)
        if responses:
            bid["requirementResponses"] = responses


def set_bid_items(self, bid, items=None, tender_id=None):
    if not tender_id:
        tender_id = self.tender_id

    if not items:
        response = self.app.get(f"/tenders/{tender_id}")
        tender = response.json["data"]
        items = tender["items"]
    elif any(not item.get("unit") for item in items):
        # bid item unit should match tender item unit,
        # read tender from db so no extra request is recorded in docs
        tender = self.mongodb.tenders.get(tender_id)
        tender_items_by_id = {i["id"]: i for i in tender.get("items", [])}
        for item in items:
            tender_item = tender_items_by_id.get(item.get("id"))
            if not item.get("unit") and tender_item and tender_item.get("unit"):
                item["unit"] = deepcopy(tender_item["unit"])

    tender_doc = self.mongodb.tenders.get(tender_id)
    if "lotValues" not in bid and getattr(self, "lots_required", False):
        # the bid of a tender with lots: its value is the value of every lot
        lots = [lot for lot in tender_doc.get("lots", []) if lot.get("status") == "active"]
        if lots:
            set_bid_lotvalues(bid, lots)
    set_bid_requirement_responses(self, bid, tender_doc)

    value = bid.get("value")
    lot_values = bid.get("lotValues") or []

    # group lot values by related lot
    lot_values_by_related_lot = {}
    if lot_values:
        for lot_value in lot_values:
            related_lot_id = lot_value.get("relatedLot")
            lot_values_by_related_lot[related_lot_id] = lot_value.get("value")
    else:
        lot_values_by_related_lot[None] = value

    # filter items if related lot if related lot is not exists in tender items
    filtered_items = []
    for item in items:
        if not item.get("relatedLot") or item.get("relatedLot") in lot_values_by_related_lot:
            filtered_items.append(deepcopy(item))
    items = filtered_items

    # fill related lot for items if not set
    if lot_values:
        for item in items:
            item["relatedLot"] = item.get("relatedLot") or lot_values[0].get("relatedLot")

    # group items by related lot
    items_by_related_lot = {}
    for item in items:
        related_lot_id = item.get("relatedLot")
        items_by_related_lot.setdefault(related_lot_id, []).append(item)

    # update bid items units
    for related_lot_id, lot_items in items_by_related_lot.items():
        value = lot_values_by_related_lot.get(related_lot_id)
        set_items_unit(lot_items, value)

    # update bid items
    for item in items:
        # set product
        if self.bid_item_product_required:
            if item.get("category") or item.get("profile"):
                item["product"] = uuid4().hex

        # remove tender item stuff
        item.pop("deliveryAddress", None)
        item.pop("deliveryDate", None)
        item.pop("category", None)
        item.pop("classification", None)
        item.pop("additionalClassifications", None)
        item.pop("profile", None)
        item.pop("category", None)
        item.pop("relatedBuyer", None)

    # set bid items
    if items:
        bid["items"] = items

    return bid


def set_items_unit(items, value):
    items = items or []

    total_quantity = 0
    for item in items:
        item["quantity"] = item.get("quantity", 4.0)
        total_quantity += item["quantity"]

    items_with_amount = []
    for item in items:
        # set unit
        item["unit"] = item.get("unit", {})
        item["unit"]["name"] = item["unit"].get("name", "кг")
        item["unit"]["code"] = item["unit"].get("code", "KGM")

        # get data from bid value if set
        currency = (value or {}).get("currency", "UAH")
        amount = (value or {}).get("amount", 0)

        if not amount:
            continue

        # set unit value
        item["unit"]["value"] = item.get("unit", {}).get("value", {})
        item["unit"]["value"]["currency"] = currency  # from bid value or default
        item["unit"]["value"]["valueAddedTaxIncluded"] = False  # always false

        # set unit value amount
        if item["quantity"] == 0:
            item["unit"]["value"]["amount"] = 0
        elif total_quantity:
            item["unit"]["value"]["amount"] = amount / total_quantity
            items_with_amount.append(item)

    # adjust last item's unit value amount to compensate float precision loss
    # so the sum of (quantity * unit_value_amount) exactly equals the total amount
    if items_with_amount and (value or {}).get("amount"):
        amount = value["amount"]
        running_total = 0
        for item in items_with_amount[:-1]:
            running_total += item["quantity"] * item["unit"]["value"]["amount"]
        last_item = items_with_amount[-1]
        if last_item["quantity"]:
            last_item["unit"]["value"]["amount"] = (amount - running_total) / last_item["quantity"]


def generate_req_response(req):
    response = {
        "requirement": {
            "id": req["id"],
        },
    }
    if "expectedValue" in req:
        response["value"] = req["expectedValue"]
    elif "expectedValues" in req:
        if "expectedMinItems" in req:
            response["values"] = req["expectedValues"][: req["expectedMinItems"]]
        elif "expectedMaxItems" in req:
            response["values"] = req["expectedValues"][: req["expectedMaxItems"]]
        else:
            response["values"] = req["expectedValues"]
    elif "minValue" in req:
        response["value"] = req["minValue"]
    elif "maxValue" in req:
        response["value"] = req["maxValue"]
    elif req["dataType"] == "boolean":
        response["value"] = True
    elif req["dataType"] == "string":
        response["value"] = "test"
    elif req["dataType"] == "number":
        response["value"] = 1
    elif req["dataType"] == "integer":
        response["value"] = 1
    return response


def generate_criterion_responses(criterion):
    rrs = []
    for req in criterion["requirementGroups"][0]["requirements"]:
        response = generate_req_response(req)
        rrs.append(response)
    return rrs


def set_bid_responses(criteria):
    rrs = []
    for criterion in criteria:
        if criterion["source"] in ("tenderer", "winner"):
            rrs.extend(generate_criterion_responses(criterion))
    return rrs


def generate_product_responses(criteria):
    rrs = []
    for criterion in criteria:
        if criterion["source"] not in ("tenderer", "winner"):
            continue

        for req in criterion["requirementGroups"][0]["requirements"]:
            resp = generate_req_response({**req, "id": req.get("id", "")})
            product_rr = {"requirement": req["title"]}
            if "values" in resp:
                product_rr["values"] = resp["values"]
            elif "value" in resp:
                product_rr["value"] = resp["value"]
            rrs.append(product_rr)
    return rrs


def set_bid_lotvalues(bid, lots):
    try:
        value = bid.pop("value", None) or bid["lotValues"][0]["value"]
    except KeyError:
        bid["lotValues"] = [{"relatedLot": lot["id"]} for lot in lots]
    else:
        bid["lotValues"] = [{"value": value, "relatedLot": lot["id"]} for lot in lots]
    return bid


def set_tender_multi_buyers(_test_tender_data, _test_item, _test_buyer):
    _tender_data = deepcopy(_test_tender_data)

    # create 3 items
    test_item1 = deepcopy(_test_item)
    test_item1["description"] = "телевізори"

    test_item2 = deepcopy(_test_item)
    test_item2["description"] = "портфелі"
    test_item2.pop("id", None)

    test_item3 = deepcopy(_test_item)
    test_item3["description"] = "столи"
    test_item3.pop("id", None)

    _tender_data["items"] = [test_item1, test_item2, test_item2]
    _tender_data["procuringEntity"]["kind"] = ProcuringEntityKind.CENTRAL

    # create 2 buyers
    buyer1_id = uuid4().hex
    buyer2_id = uuid4().hex

    _test_buyer_1 = deepcopy(_test_buyer)
    _test_buyer_1["id"] = buyer1_id

    _test_buyer_2 = deepcopy(_test_buyer)
    _test_buyer_2["id"] = buyer2_id
    _test_buyer_2["identifier"]["id"] = "00037254"

    _tender_data["buyers"] = [
        _test_buyer_1,
        _test_buyer_2,
    ]
    # assign items to buyers
    _tender_data["items"][0]["relatedBuyer"] = buyer1_id
    _tender_data["items"][1]["relatedBuyer"] = buyer2_id
    _tender_data["items"][2]["relatedBuyer"] = buyer2_id

    return _tender_data


def get_contract_data(self, tender_id):
    response = self.app.get(f"/tenders/{tender_id}")
    contract = response.json["data"]["contracts"][-1]
    contract_id = contract["id"]
    response = self.app.get(f"/contracts/{contract_id}")
    contract = response.json["data"]

    return contract


def patch_contract(self, tender_id, tender_token, contract_id, data):
    self.app.patch_json(
        f"/tenders/{tender_id}/contracts/{contract_id}?acc_token={tender_token}",
        {"data": data},
    )
    # self.app.patch_json(f"/contracts/{contract_id}?acc_token={tender_token}", {"data": {}})
    #
    # self.app.patch_json(
    #     f"/contracts/{contract_id}?acc_token={tender_token}",
    #     {"data": data},
    # )


def activate_contract(self, tender_id, contract_id, tender_token, bid_token):
    response = self.app.get(f"/tenders/{tender_id}")
    tender_type = response.json["data"]["procurementMethodType"]
    test_signer_info = {
        "name": "Test Testovich",
        "telephone": "+380950000000",
        "email": "example@email.com",
        "iban": "1" * 15,
        "authorizedBy": "статут",
        "position": "Генеральний директор",
    }
    response = self.app.put_json(
        f"/contracts/{contract_id}/suppliers/signer_info?acc_token={bid_token}",
        {"data": test_signer_info},
    )
    self.assertEqual(response.status, "200 OK")

    response = self.app.put_json(
        f"/contracts/{contract_id}/buyer/signer_info?acc_token={tender_token}",
        {"data": test_signer_info},
    )
    self.assertEqual(response.status, "200 OK")

    response = self.app.get(f"/contracts/{contract_id}")
    contract = response.json["data"]

    value = deepcopy(contract.get("value", {}))
    items = deepcopy(contract.get("items"))
    set_items_unit(items, value)

    response = self.app.patch_json(
        f"/contracts/{contract_id}?acc_token={tender_token}",
        {
            "data": {
                "status": "active",
                "contractNumber": "123",
                "period": {
                    "startDate": "2023-03-18T18:47:47.155143+02:00",
                    "endDate": "2023-05-18T18:47:47.155143+02:00",
                },
                "items": items,
            }
        },
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["status"], "active")

    return response.json["data"]


def get_contract_template_name(tender=None):
    classification_ids = [item["classification"]["id"] for item in tender["items"]]
    contract_template_names = get_contract_template_names_for_classification_ids(classification_ids)

    if not contract_template_names:
        return

    return list(contract_template_names)[0]
