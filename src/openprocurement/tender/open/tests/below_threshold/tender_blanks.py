import random
from copy import deepcopy
from datetime import timedelta
from unittest import mock
from uuid import uuid4

import pytest
from jsonschema import Draft4Validator

from openprocurement.api.constants import (
    DEFAULT_CONTRACT_TEMPLATE_KEY,
    GUARANTEE_ALLOWED_TENDER_TYPES,
    MILESTONE_CODES,
    MILESTONE_TITLES,
    RATIONALE_TYPES_DECREE_1178,
    RATIONALE_TYPES_LAW_922,
    RATIONALE_TYPES_LAW_4888,
    ROUTE_PREFIX,
    TENDERS_CONTRACT_CHANGE_BASED_ON_DECREE_1178,
    TZ,
    ProcurementMethodType,
)
from openprocurement.api.procedure.kind_details import get_kind_details_reference
from openprocurement.api.procedure.models.organization import (
    ProcuringEntityKind,
)
from openprocurement.api.procedure.utils import parse_date
from openprocurement.api.tests.base import (
    kind_details_errors,
    kind_details_mismatch,
    kind_details_required,
    test_signer_info,
    with_kind_details,
)
from openprocurement.api.utils import calculate_date, get_first_revision_date, get_now
from openprocurement.tender.core.constants import LAW_4888_PROCUREMENT_METHOD_TYPES_ENABLED
from openprocurement.tender.core.procedure.models.tender_base import MainProcurementCategory
from openprocurement.tender.core.tests.base import (
    ocds_release_schema,
    ocds_resolver,
    test_contract_guarantee_criteria,
    test_default_criteria,
    test_tender_guarantee_criteria,
)
from openprocurement.tender.core.tests.cancellation import (
    activate_cancellation_after_2020_04_19,
)
from openprocurement.tender.core.tests.criteria_utils import (
    add_criteria,
    build_missing_lot_criteria,
)
from openprocurement.tender.core.tests.rejection_reasons import (
    LAW_4888_TENDERS_FROM_PATH,
)
from openprocurement.tender.core.tests.utils import (
    activate_contract,
    change_auth,
    generate_criterion_responses,
    get_contract_data,
    set_bid_items,
    set_bid_lotvalues,
    set_tender_criteria,
    set_tender_lots,
    set_tender_periods,
)
from openprocurement.tender.core.utils import calculate_tender_full_date
from openprocurement.tender.open.tests.below_threshold.base import (
    test_tender_below_base_organization,
    test_tender_below_buyer,
    test_tender_below_cancellation,
    test_tender_below_claim,
    test_tender_below_data,
    test_tender_below_draft_claim,
    test_tender_below_funder,
    test_tender_below_supplier,
)


def listing(self):
    response = self.app.get("/tenders")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 0)

    tenders = []

    for i in range(3):
        response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
        self.assertEqual(response.status, "201 Created")
        self.assertEqual(response.content_type, "application/json")
        response = self.set_initial_status(response.json)
        tenders.append(response.json["data"])

    ids = ",".join([i["id"] for i in tenders])

    while True:
        response = self.app.get("/tenders")
        self.assertTrue(ids.startswith(",".join([i["id"] for i in response.json["data"]])))
        if len(response.json["data"]) == 3:
            break

    self.assertEqual(len(response.json["data"]), 3)
    self.assertEqual(set(response.json["data"][0]), {"id", "dateModified"})
    self.assertEqual({i["id"] for i in response.json["data"]}, {i["id"] for i in tenders})
    self.assertEqual({i["dateModified"] for i in response.json["data"]}, {i["dateModified"] for i in tenders})
    self.assertEqual([i["dateModified"] for i in response.json["data"]], sorted([i["dateModified"] for i in tenders]))

    response = self.app.get("/tenders?limit=1")
    self.assertEqual(response.status, "200 OK")
    self.assertNotIn("prev_page", response.json)
    self.assertEqual(len(response.json["data"]), 1)
    offset = response.json["next_page"]["offset"]

    response = self.app.get(f"/tenders?offset={offset}")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 2)

    response = self.app.get("/tenders?limit=2")
    self.assertEqual(response.status, "200 OK")
    self.assertNotIn("prev_page", response.json)
    self.assertEqual(len(response.json["data"]), 2)

    response = self.app.get(response.json["next_page"]["path"].replace(ROUTE_PREFIX, ""))
    self.assertEqual(response.status, "200 OK")
    self.assertIn("descending=1", response.json["prev_page"]["uri"])
    self.assertEqual(len(response.json["data"]), 1)

    response = self.app.get(response.json["next_page"]["path"].replace(ROUTE_PREFIX, ""))
    self.assertEqual(response.status, "200 OK")
    self.assertIn("descending=1", response.json["prev_page"]["uri"])
    self.assertEqual(len(response.json["data"]), 0)

    response = self.app.get("/tenders", params=[("opt_fields", "status")])
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 3)
    self.assertEqual(set(response.json["data"][0]), {"id", "dateModified", "status"})
    self.assertIn("opt_fields=status", response.json["next_page"]["uri"])

    response = self.app.get("/tenders", params=[("opt_fields", "status,enquiryPeriod")])
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 3)
    self.assertEqual(set(response.json["data"][0]), {"id", "dateModified", "status"})
    self.assertIn("opt_fields=status", response.json["next_page"]["uri"])

    response = self.app.get("/tenders?descending=1")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(len(response.json["data"]), 3)
    self.assertEqual(set(response.json["data"][0]), {"id", "dateModified"})
    self.assertEqual({i["id"] for i in response.json["data"]}, {i["id"] for i in tenders})
    self.assertEqual(
        [i["dateModified"] for i in response.json["data"]], sorted([i["dateModified"] for i in tenders], reverse=True)
    )

    response = self.app.get("/tenders?descending=1&limit=2")
    self.assertEqual(response.status, "200 OK")
    self.assertNotIn("descending=1", response.json["prev_page"]["uri"])
    self.assertEqual(len(response.json["data"]), 2)

    response = self.app.get(response.json["next_page"]["path"].replace(ROUTE_PREFIX, ""))
    self.assertEqual(response.status, "200 OK")
    self.assertNotIn("descending=1", response.json["prev_page"]["uri"])
    self.assertEqual(len(response.json["data"]), 1)

    response = self.app.get(response.json["next_page"]["path"].replace(ROUTE_PREFIX, ""))
    self.assertEqual(response.status, "200 OK")
    self.assertNotIn("descending=1", response.json["prev_page"]["uri"])
    self.assertEqual(len(response.json["data"]), 0)

    test_tender_data2 = self.initial_data.copy()
    test_tender_data2["mode"] = "test"
    response = self.app.post_json("/tenders", {"data": test_tender_data2, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    tender_id = response.json["data"]["id"]
    tender_token = response.json["access"]["token"]
    add_criteria(self, tender_id, tender_token)
    self.add_contract_proforma_doc(tender_id, tender_token)
    self.add_sign_doc(tender_id, tender_token)
    self.app.patch_json(
        f"/tenders/{tender_id}?acc_token={tender_token}", {"data": {"status": self.primary_tender_status}}
    )

    response = self.app.get("/tenders?mode=test")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 1)

    response = self.app.get("/tenders?mode=_all_")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 4)

    for i in range(6):
        offset = get_now().timestamp()
        response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
        self.assertEqual(response.status, "201 Created")
        self.assertEqual(response.content_type, "application/json")
        response = self.set_initial_status(response.json)
        tenders.append(response.json["data"])

    response = self.app.get("/tenders?descending=1&limit=9")
    self.assertEqual(response.status, "200 OK")

    ids = [i["id"] for i in response.json["data"]]
    latest_ids = ids[:3]
    middle_ids = ids[3:6]
    earliest_ids = ids[6:]

    response = self.app.get("/tenders?descending=1&limit=3")
    self.assertEqual(response.status, "200 OK")
    self.assertListEqual([i["id"] for i in response.json["data"]], latest_ids)

    response = self.app.get(response.json["next_page"]["path"].replace(ROUTE_PREFIX, ""))
    self.assertEqual(response.status, "200 OK")
    self.assertListEqual([i["id"] for i in response.json["data"]], middle_ids)

    response = self.app.get(response.json["next_page"]["path"].replace(ROUTE_PREFIX, ""))
    self.assertEqual(response.status, "200 OK")
    self.assertListEqual([i["id"] for i in response.json["data"]], earliest_ids)

    response = self.app.get(response.json["prev_page"]["path"].replace(ROUTE_PREFIX, ""))
    self.assertEqual(response.status, "200 OK")
    self.assertListEqual([i["id"] for i in response.json["data"]], list(reversed(middle_ids)))

    response = self.app.get(response.json["next_page"]["path"].replace(ROUTE_PREFIX, ""))
    self.assertEqual(response.status, "200 OK")
    self.assertListEqual([i["id"] for i in response.json["data"]], list(reversed(latest_ids)))

    response = self.app.get(response.json["prev_page"]["path"].replace(ROUTE_PREFIX, ""))
    self.assertEqual(response.status, "200 OK")
    self.assertListEqual([i["id"] for i in response.json["data"]], middle_ids)


def listing_changes(self):
    response = self.app.get("/tenders?feed=changes")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 0)

    tenders = []

    for i in range(3):
        response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
        self.assertEqual(response.status, "201 Created")
        self.assertEqual(response.content_type, "application/json")
        response = self.set_initial_status(response.json)
        tenders.append(response.json["data"])

    ids = ",".join([i["id"] for i in tenders])

    response = self.app.get("/tenders?feed=changes")
    self.assertTrue(ids.startswith(",".join([i["id"] for i in response.json["data"]])))

    self.assertEqual(",".join([i["id"] for i in response.json["data"]]), ids)
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 3)
    self.assertEqual(set(response.json["data"][0]), {"id", "dateModified"})
    self.assertEqual({i["id"] for i in response.json["data"]}, {i["id"] for i in tenders})
    self.assertEqual({i["dateModified"] for i in response.json["data"]}, {i["dateModified"] for i in tenders})
    self.assertEqual([i["dateModified"] for i in response.json["data"]], sorted([i["dateModified"] for i in tenders]))

    response = self.app.get("/tenders?feed=changes&limit=2")
    self.assertEqual(response.status, "200 OK")
    self.assertNotIn("prev_page", response.json)
    self.assertEqual(len(response.json["data"]), 2)

    response = self.app.get(response.json["next_page"]["path"].replace(ROUTE_PREFIX, ""))
    self.assertEqual(response.status, "200 OK")
    self.assertIn("descending=1", response.json["prev_page"]["uri"])
    self.assertEqual(len(response.json["data"]), 1)

    response = self.app.get(response.json["next_page"]["path"].replace(ROUTE_PREFIX, ""))
    self.assertEqual(response.status, "200 OK")
    self.assertIn("descending=1", response.json["prev_page"]["uri"])
    self.assertEqual(len(response.json["data"]), 0)

    response = self.app.get("/tenders?feed=changes", params=[("opt_fields", "status")])
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 3)
    self.assertEqual(set(response.json["data"][0]), {"id", "dateModified", "status"})
    self.assertIn("opt_fields=status", response.json["next_page"]["uri"])

    response = self.app.get("/tenders?feed=changes", params=[("opt_fields", "status,enquiryPeriod")])
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 3)
    self.assertEqual(set(response.json["data"][0]), {"id", "dateModified", "status"})
    self.assertIn("opt_fields=status", response.json["next_page"]["uri"])

    response = self.app.get("/tenders?feed=changes", params=[("opt_fields", "public_modified")])
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 3)
    self.assertEqual(set(response.json["data"][0]), {"id", "dateModified", "public_modified"})
    self.assertIn("opt_fields=public_modified", response.json["next_page"]["uri"])

    response = self.app.get("/tenders?feed=changes&descending=1")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(len(response.json["data"]), 3)
    self.assertEqual(set(response.json["data"][0]), {"id", "dateModified"})
    self.assertEqual({i["id"] for i in response.json["data"]}, {i["id"] for i in tenders})
    self.assertEqual(
        [i["dateModified"] for i in response.json["data"]], sorted([i["dateModified"] for i in tenders], reverse=True)
    )

    response = self.app.get("/tenders?feed=changes&descending=1&limit=2")
    self.assertEqual(response.status, "200 OK")
    self.assertNotIn("descending=1", response.json["prev_page"]["uri"])
    self.assertEqual(len(response.json["data"]), 2)

    response = self.app.get(response.json["next_page"]["path"].replace(ROUTE_PREFIX, ""))
    self.assertEqual(response.status, "200 OK")
    self.assertNotIn("descending=1", response.json["prev_page"]["uri"])
    self.assertEqual(len(response.json["data"]), 1)

    response = self.app.get(response.json["next_page"]["path"].replace(ROUTE_PREFIX, ""))
    self.assertEqual(response.status, "200 OK")
    self.assertNotIn("descending=1", response.json["prev_page"]["uri"])
    self.assertEqual(len(response.json["data"]), 0)

    test_tender_data2 = self.initial_data.copy()
    test_tender_data2["mode"] = "test"
    response = self.app.post_json("/tenders", {"data": test_tender_data2, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    response = self.set_initial_status(response.json)

    while True:
        response = self.app.get("/tenders?feed=changes&mode=test")
        self.assertEqual(response.status, "200 OK")
        if len(response.json["data"]) == 1:
            break
    self.assertEqual(len(response.json["data"]), 1)

    response = self.app.get("/tenders?feed=changes&mode=_all_")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 4)


def listing_draft(self):
    response = self.app.get("/tenders")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 0)

    tenders = []
    data = self.initial_data.copy()
    data.update({"status": "draft"})

    for i in range(3):
        response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
        self.assertEqual(response.status, "201 Created")
        self.assertEqual(response.content_type, "application/json")
        response = self.set_initial_status(response.json)
        tenders.append(response.json["data"])
        response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
        self.assertEqual(response.status, "201 Created")
        self.assertEqual(response.content_type, "application/json")

    ids = ",".join([i["id"] for i in tenders])

    while True:
        response = self.app.get("/tenders")
        self.assertTrue(ids.startswith(",".join([i["id"] for i in response.json["data"]])))
        if len(response.json["data"]) == 3:
            break

    self.assertEqual(len(response.json["data"]), 3)
    self.assertEqual(set(response.json["data"][0]), {"id", "dateModified"})
    self.assertEqual({i["id"] for i in response.json["data"]}, {i["id"] for i in tenders})
    self.assertEqual({i["dateModified"] for i in response.json["data"]}, {i["dateModified"] for i in tenders})
    self.assertEqual([i["dateModified"] for i in response.json["data"]], sorted([i["dateModified"] for i in tenders]))


@mock.patch(
    "openprocurement.tender.core.procedure.utils.RELEASE_2020_04_19", calculate_date(get_now(), timedelta(days=365))
)
def create_tender_invalid(self):
    request_path = "/tenders"
    # TODO: spent a hour trying find out why this does not work after refactoring
    # response = self.app.post(request_path, "data", status=415)
    # self.assertEqual(response.status, "415 Unsupported Media Type")
    # self.assertEqual(response.content_type, "application/json")
    # self.assertEqual(response.json["status"], "error")
    # self.assertEqual(
    #     response.json["errors"],
    #     [
    #         {
    #             "description": "Content-Type header should be one of ['application/json']",
    #             "location": "header",
    #             "name": "Content-Type",
    #         }
    #     ],
    # )

    response = self.app.post(request_path, "data", content_type="application/json", status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [{"description": "Expecting value: line 1 column 1 (char 0)", "location": "body", "name": "data"}],
    )

    response = self.app.post_json(request_path, "data", status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"], [{"description": "Data not available", "location": "body", "name": "data"}]
    )

    response = self.app.post_json(request_path, {"not_data": {}}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"], [{"description": "Data not available", "location": "body", "name": "data"}]
    )

    response = self.app.post_json(request_path, {"data": []}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"], [{"description": "Data not available", "location": "body", "name": "data"}]
    )

    response = self.app.post_json(request_path, {"data": {"invalid_field": "invalid_value"}}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"], [{"description": "Rogue field", "location": "body", "name": "invalid_field"}]
    )

    response = self.app.post_json(request_path, {"data": {"value": "invalid_value"}}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": ["Please use a mapping for this field or PostEstimatedValue instance instead of str."],
                "location": "body",
                "name": "value",
            }
        ],
    )

    response = self.app.post_json(request_path, {"data": {"procurementMethod": "invalid_value"}}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")

    self.assertIn(
        {
            "description": ["Value must be one of ['open', 'selective', 'limited']."],
            "location": "body",
            "name": "procurementMethod",
        },
        response.json["errors"],
    )

    self.assertIn(
        {"description": ["This field is required."], "location": "body", "name": "tenderPeriod"},
        response.json["errors"],
    )

    self.assertIn(
        {"description": ["This field is required."], "location": "body", "name": "value"}, response.json["errors"]
    )

    data = deepcopy(self.initial_data)
    del data["enquiryPeriod"]
    response = self.app.post_json(request_path, {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [{"description": ["This field is required."], "location": "body", "name": "enquiryPeriod"}],
    )

    # procedure is allowed only for the procedures that have procedureExtensionScheme in standards
    data = deepcopy(self.initial_data)
    data["procedure"] = {"euPublished": False}
    response = self.app.post_json(request_path, {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [{"description": ["Rogue field."], "location": "body", "name": "procedure"}],
    )

    response = self.app.post_json(request_path, {"data": {"enquiryPeriod": {"endDate": "invalid_value"}}}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": {"endDate": ["Could not parse invalid_value. Should be ISO8601."]},
                "location": "body",
                "name": "enquiryPeriod",
            }
        ],
    )

    response = self.app.post_json(
        request_path, {"data": {"enquiryPeriod": {"endDate": "9999-12-31T23:59:59.999999"}}}, status=422
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [{"description": {"endDate": ["date value out of range"]}, "location": "body", "name": "enquiryPeriod"}],
    )

    data = self.initial_data["tenderPeriod"]
    self.initial_data["tenderPeriod"] = {"startDate": "2014-10-31T00:00:00", "endDate": "2014-10-01T00:00:00"}
    response = self.app.post_json(request_path, {"data": self.initial_data, "config": self.initial_config}, status=422)
    self.initial_data["tenderPeriod"] = data
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": {"startDate": ["period should begin before its end"]},
                "location": "body",
                "name": "tenderPeriod",
            }
        ],
    )

    data = self.initial_data["tenderPeriod"]
    self.initial_data["tenderPeriod"] = {"startDate": "2014-10-31T00:00:00", "endDate": "2015-10-01T00:00:00"}
    response = self.app.post_json(request_path, {"data": self.initial_data, "config": self.initial_config}, status=422)
    self.initial_data["tenderPeriod"] = data
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": ["period should begin after enquiryPeriod"],
                "location": "body",
                "name": "tenderPeriod",
            }
        ],
    )

    now = get_now()
    self.initial_data["awardPeriod"] = {"startDate": now.isoformat(), "endDate": now.isoformat()}
    response = self.app.post_json(request_path, {"data": self.initial_data, "config": self.initial_config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [{"description": ["period should begin after tenderPeriod"], "location": "body", "name": "awardPeriod"}],
    )

    self.initial_data["auctionPeriod"] = {
        "startDate": calculate_date(now, timedelta(days=14)).isoformat(),
        "endDate": calculate_date(now, timedelta(days=14)).isoformat(),
    }
    response = self.app.post_json(request_path, {"data": self.initial_data, "config": self.initial_config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [{"description": ["period should begin after auctionPeriod"], "location": "body", "name": "awardPeriod"}],
    )
    del self.initial_data["awardPeriod"]
    del self.initial_data["auctionPeriod"]

    data = {"amount": 15, "currency": "UAH"}
    self.initial_data["minimalStep"] = {"amount": "100.0", "valueAddedTaxIncluded": True}
    response = self.app.post_json(request_path, {"data": self.initial_data, "config": self.initial_config}, status=422)
    self.initial_data["minimalStep"] = data
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": "Tender minimal step valueAddedTaxIncluded should be identical to tender valueAddedTaxIncluded",
                "location": "body",
                "name": "minimalStep.valueAddedTaxIncluded",
            }
        ],
    )

    data = self.initial_data["minimalStep"]
    self.initial_data["minimalStep"] = {"amount": "100.0", "currency": "USD"}
    response = self.app.post_json(request_path, {"data": self.initial_data, "config": self.initial_config}, status=422)
    self.initial_data["minimalStep"] = data
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": "Tender minimal step currency should be identical to tender currency",
                "location": "body",
                "name": "minimalStep.currency",
            }
        ],
    )

    data = self.initial_data["items"][0].pop("additionalClassifications")
    cpv_code = self.initial_data["items"][0]["classification"]["id"]
    self.initial_data["items"][0]["classification"]["id"] = "99999999-9"

    response = self.app.post_json(request_path, {"data": self.initial_data, "config": self.initial_config}, status=201)
    self.initial_data["items"][0]["additionalClassifications"] = data
    self.initial_data["items"][0]["classification"]["id"] = cpv_code
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.status, "201 Created")

    data = self.initial_data["items"][0]["additionalClassifications"][0]["scheme"]
    self.initial_data["items"][0]["additionalClassifications"][0]["scheme"] = "Не ДКПП"
    cpv_code = self.initial_data["items"][0]["classification"]["id"]
    self.initial_data["items"][0]["classification"]["id"] = "99999999-9"
    response = self.app.post_json(request_path, {"data": self.initial_data, "config": self.initial_config}, status=422)
    self.initial_data["items"][0]["additionalClassifications"][0]["scheme"] = data
    self.initial_data["items"][0]["classification"]["id"] = cpv_code
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": [
                    {
                        "additionalClassifications": [
                            "One of additional classifications should be one of [ДК003, ДК015, ДК018, specialNorms]."
                        ]
                    }
                ],
                "location": "body",
                "name": "items",
            }
        ],
    )

    data = self.initial_data["procuringEntity"]["contactPoint"]["telephone"]
    del self.initial_data["procuringEntity"]["contactPoint"]["telephone"]
    response = self.app.post_json(request_path, {"data": self.initial_data, "config": self.initial_config}, status=422)
    self.initial_data["procuringEntity"]["contactPoint"]["telephone"] = data
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": {"contactPoint": {"email": ["telephone or email should be present"]}},
                "location": "body",
                "name": "procuringEntity",
            }
        ],
    )
    correct_phone = self.initial_data["procuringEntity"]["contactPoint"]["telephone"]
    self.initial_data["procuringEntity"]["contactPoint"]["telephone"] = "++223"
    response = self.app.post_json(request_path, {"data": self.initial_data, "config": self.initial_config}, status=422)
    self.initial_data["procuringEntity"]["contactPoint"]["telephone"] = correct_phone
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": {"contactPoint": {"telephone": ["wrong telephone format (could be missed +)"]}},
                "location": "body",
                "name": "procuringEntity",
            }
        ],
    )

    data = self.initial_data["items"][0].copy()
    classification = data["classification"].copy()
    classification["id"] = "19212310-1"
    data["classification"] = classification
    item = deepcopy(self.initial_data["items"][0])
    self.initial_data["items"] = [item, data]
    response = self.app.post_json(request_path, {"data": self.initial_data, "config": self.initial_config}, status=422)
    self.initial_data["items"] = self.initial_data["items"][:1]
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [{"description": ["CPV class of items (1921, 4461) should be identical"], "location": "body", "name": "items"}],
    )

    cpv = self.initial_data["items"][0]["classification"]["id"]
    self.initial_data["items"][0]["classification"]["id"] = "160173000-1"
    response = self.app.post_json(request_path, {"data": self.initial_data, "config": self.initial_config}, status=422)
    self.initial_data["items"][0]["classification"]["id"] = cpv
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertIn("classification", response.json["errors"][0]["description"][0])
    self.assertIn("id", response.json["errors"][0]["description"][0]["classification"])
    self.assertIn("Value must be one of", response.json["errors"][0]["description"][0]["classification"]["id"][0])

    cpv = self.initial_data["items"][0]["classification"]["id"]
    self.initial_data["items"][0]["classification"]["id"] = "00000000-0"
    response = self.app.post_json(request_path, {"data": self.initial_data, "config": self.initial_config}, status=422)
    self.initial_data["items"][0]["classification"]["id"] = cpv
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertIn("classification", response.json["errors"][0]["description"][0])
    self.assertIn("id", response.json["errors"][0]["description"][0]["classification"])
    self.assertIn("Value must be one of", response.json["errors"][0]["description"][0]["classification"]["id"][0])

    procuringEntity = self.initial_data["procuringEntity"]
    data = self.initial_data["procuringEntity"].copy()
    data["kind"] = "bla"
    self.initial_data["procuringEntity"] = data
    response = self.app.post_json(request_path, {"data": self.initial_data, "config": self.initial_config}, status=422)
    self.initial_data["procuringEntity"] = procuringEntity
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "procuringEntity",
                "description": {
                    "kind": [
                        "Value must be one of ['authority', 'central', 'defense', 'general', 'other', 'social', 'special']."
                    ]
                },
            }
        ],
    )
    data = deepcopy(self.initial_data)
    config = deepcopy(self.initial_config)
    config.pop("hasAuction", None)
    response = self.app.post_json(
        request_path,
        {"data": data, "config": config},
        status=422,
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "config.hasAuction", "description": "This field is required."}],
    )
    data = deepcopy(self.initial_data)
    config = deepcopy(self.initial_config)
    config["nonExistantConfig"] = True
    response = self.app.post_json(
        request_path,
        {"data": data, "config": config},
        status=422,
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "config",
                "description": "Additional properties are not allowed ('nonExistantConfig' was unexpected)",
            }
        ],
    )


def create_tender_invalid_config(self):
    request_path = "/tenders"
    config = deepcopy(self.initial_config)
    config.update({"minBidsNumber": 0})
    response = self.app.post_json(
        request_path,
        {
            "data": self.initial_data,
            "config": config,
        },
        status=422,
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [{"description": "0 is less than the minimum of 1", "location": "body", "name": "config.minBidsNumber"}],
    )
    config.update({"minBidsNumber": 10})
    response = self.app.post_json(
        request_path,
        {
            "data": self.initial_data,
            "config": config,
        },
        status=422,
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [{"description": "10 is greater than the maximum of 1", "location": "body", "name": "config.minBidsNumber"}],
    )


@mock.patch("openprocurement.tender.core.procedure.utils.RELEASE_2020_04_19", get_now() - timedelta(days=1))
def validate_enquiry_period(self):
    data = deepcopy(self.initial_data)
    data.pop("procurementMethodDetails", None)

    request_path = "/tenders"
    now = get_now()

    valid_start_date = now + timedelta(hours=1)
    valid_end_date = calculate_tender_full_date(
        valid_start_date,
        timedelta(days=3),
        tender=data,
        working_days=True,
    ).isoformat()
    invalid_end_date = calculate_tender_full_date(
        valid_start_date,
        timedelta(days=2),
        tender=data,
        working_days=True,
    ).isoformat()
    tender_valid_end_date = calculate_tender_full_date(
        valid_start_date,
        timedelta(days=8),
        tender=data,
        working_days=True,
    ).isoformat()

    valid_start_date = valid_start_date.isoformat()

    data["enquiryPeriod"] = {
        "startDate": valid_start_date,
        "endDate": invalid_end_date,
    }

    response = self.app.post_json(request_path, {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": ["the enquiryPeriod cannot end earlier than 3 full business days after the start"],
                "location": "body",
                "name": "enquiryPeriod",
            }
        ],
    )

    data["enquiryPeriod"] = {
        "startDate": valid_start_date,
        "endDate": valid_end_date,
    }
    data["tenderPeriod"] = {
        "endDate": tender_valid_end_date,
    }

    response = self.app.post_json(request_path, {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    tender = response.json["data"]
    token = response.json["access"]["token"]

    period = tender["enquiryPeriod"]
    period["endDate"] = invalid_end_date
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], token), {"data": {"enquiryPeriod": period}}, status=422
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": ["the enquiryPeriod cannot end earlier than 3 full business days after the start"],
                "location": "body",
                "name": "enquiryPeriod",
            }
        ],
    )

    period["endDate"] = valid_end_date
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], token),
        {"data": {"enquiryPeriod": period}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(tender["enquiryPeriod"]["endDate"], valid_end_date)


@mock.patch("openprocurement.tender.core.procedure.utils.RELEASE_2020_04_19", get_now() - timedelta(days=1))
def validate_tender_period(self):
    data = deepcopy(self.initial_data)
    now = get_now()

    enquiry_start_date = now + timedelta(hours=1)
    enquiry_end_date = calculate_tender_full_date(enquiry_start_date, timedelta(days=3), tender=data, working_days=True)

    valid_start_date = enquiry_end_date + timedelta(hours=1)
    valid_end_date = calculate_tender_full_date(
        valid_start_date,
        timedelta(days=2),
        tender=data,
        working_days=True,
    ).isoformat()
    invalid_end_date = calculate_tender_full_date(
        valid_start_date,
        timedelta(days=1),
        tender=data,
        working_days=True,
    ).isoformat()

    enquiry_start_date = enquiry_start_date.isoformat()
    enquiry_end_date = enquiry_end_date.isoformat()
    valid_start_date = valid_start_date.isoformat()

    request_path = "/tenders"
    data["tenderPeriod"] = {
        "startDate": valid_start_date,
        "endDate": invalid_end_date,
    }
    data["enquiryPeriod"] = {
        "startDate": enquiry_start_date,
        "endDate": enquiry_end_date,
    }

    response = self.app.post_json(request_path, {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": ["tenderPeriod must be at least 2 full business days long"],
                "location": "body",
                "name": "tenderPeriod",
            }
        ],
    )

    data["tenderPeriod"] = {
        "startDate": valid_start_date,
        "endDate": valid_end_date,
    }
    data["enquiryPeriod"] = {
        "startDate": enquiry_start_date,
        "endDate": enquiry_end_date,
    }
    response = self.app.post_json(request_path, {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    tender = response.json["data"]
    token = response.json["access"]["token"]

    period = tender["tenderPeriod"]
    period["endDate"] = invalid_end_date
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], token), {"data": {"tenderPeriod": period}}, status=422
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": ["tenderPeriod must be at least 2 full business days long"],
                "location": "body",
                "name": "tenderPeriod",
            }
        ],
    )

    period["endDate"] = valid_end_date
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], token),
        {"data": {"tenderPeriod": period}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")

    tender = response.json["data"]
    self.assertEqual(tender["tenderPeriod"]["endDate"], valid_end_date)


def create_tender_with_inn(self):
    request_path = "/tenders"

    addit_classif = [
        {"scheme": "INN", "id": "17.21.1", "description": "папір і картон гофровані, паперова й картонна тара"},
        {"scheme": "INN", "id": "17.21.1", "description": "папір і картон гофровані, паперова й картонна тара"},
    ]
    data = self.initial_data["items"][0]["classification"]["id"]
    self.initial_data["items"][0]["classification"]["id"] = "33600000-6"
    orig_addit_classif = self.initial_data["items"][0]["additionalClassifications"]
    self.initial_data["items"][0]["additionalClassifications"] = addit_classif

    response = self.app.post_json(request_path, {"data": self.initial_data, "config": self.initial_config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "items",
                "description": [
                    "Item with classification.id=33600000-6 have to contain "
                    "exactly one additionalClassifications with scheme=INN"
                ],
            }
        ],
    )

    self.initial_data["items"][0]["additionalClassifications"] = orig_addit_classif
    self.initial_data["items"][0]["classification"]["id"] = data

    addit_classif = [
        {"scheme": "INN", "id": "17.21.1", "description": "папір і картон гофровані, паперова й картонна тара"},
        {"scheme": "INN", "id": "17.21.1", "description": "папір і картон гофровані, паперова й картонна тара"},
    ]
    data = self.initial_data["items"][0]["classification"]["id"]
    self.initial_data["items"][0]["classification"]["id"] = "33611000-6"
    orig_addit_classif = self.initial_data["items"][0]["additionalClassifications"]
    self.initial_data["items"][0]["additionalClassifications"] = addit_classif

    response = self.app.post_json(request_path, {"data": self.initial_data, "config": self.initial_config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "items",
                "description": [
                    "Item with classification.id that starts with 336 and contains "
                    "additionalClassification objects have to contain no more than "
                    "one additionalClassifications with scheme=INN"
                ],
            }
        ],
    )

    self.initial_data["items"][0]["additionalClassifications"] = orig_addit_classif
    self.initial_data["items"][0]["classification"]["id"] = data

    addit_classif = [
        {"scheme": "INN", "id": "17.21.1", "description": "папір і картон гофровані, паперова й картонна тара"}
    ]
    data = self.initial_data["items"][0]["classification"]["id"]
    self.initial_data["items"][0]["classification"]["id"] = "33611000-6"
    if self.agreement_id:
        agreement = self.mongodb.agreements.get(self.agreement_id)
        agreement["classification"] = {"id": "33611000-6", "scheme": "ДК021"}
        if "items" in agreement:
            agreement["items"] = self.initial_data["items"]
        self.mongodb.agreements.save(agreement)
    orig_addit_classif = self.initial_data["items"][0]["additionalClassifications"]
    self.initial_data["items"][0]["additionalClassifications"] = addit_classif
    response = self.app.post_json(request_path, {"data": self.initial_data, "config": self.initial_config})
    self.initial_data["items"][0]["additionalClassifications"] = orig_addit_classif
    self.initial_data["items"][0]["classification"]["id"] = data
    self.assertEqual(response.status, "201 Created")

    addit_classif = [
        {"scheme": "NotINN", "id": "17.21.1", "description": "папір і картон гофровані, паперова й картонна тара"},
        {"scheme": "NotINN", "id": "17.21.1", "description": "папір і картон гофровані, паперова й картонна тара"},
    ]
    data = self.initial_data["items"][0]["classification"]["id"]
    self.initial_data["items"][0]["classification"]["id"] = "33652000-5"
    if self.agreement_id:
        agreement = self.mongodb.agreements.get(self.agreement_id)
        agreement["classification"] = {"id": "33652000-5", "scheme": "ДК021"}
        if "items" in agreement:
            agreement["items"] = self.initial_data["items"]
        self.mongodb.agreements.save(agreement)
    orig_addit_classif = self.initial_data["items"][0]["additionalClassifications"]
    self.initial_data["items"][0]["additionalClassifications"] = addit_classif
    response = self.app.post_json(request_path, {"data": self.initial_data, "config": self.initial_config})
    self.initial_data["items"][0]["additionalClassifications"] = orig_addit_classif
    self.initial_data["items"][0]["classification"]["id"] = data
    self.assertEqual(response.status, "201 Created")


def create_tender_with_estimated_value(self):
    data = deepcopy(self.initial_data)
    config = deepcopy(self.initial_config)

    # To ensure that tender has estimated value
    config["hasValueEstimation"] = True

    # Minimal step validation if hasAuction is True
    lot_min_step = data["lots"][0].pop("minimalStep")
    response = self.app.post_json("/tenders", {"data": data, "config": config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": ["This field is required."],
                "location": "body",
                "name": "minimalStep",
            }
        ],
    )
    data["lots"][0]["minimalStep"] = lot_min_step

    # Tender amount validation
    tender_value_amount = data["value"].pop("amount")
    response = self.app.post_json("/tenders", {"data": data, "config": config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": "This field is required",
                "location": "body",
                "name": "value.amount",
            }
        ],
    )
    data["value"]["amount"] = tender_value_amount

    # Lot amount validation
    lot_value_amount = data["lots"][0]["value"].pop("amount")
    response = self.app.post_json("/tenders", {"data": data, "config": config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(
        response.json["errors"],
        [{"description": "This field is required", "location": "body", "name": "lots.value.amount"}],
    )
    data["lots"][0]["value"]["amount"] = lot_value_amount

    # Set lot minimal step 0
    data["lots"][0]["value"]["amount"] = 0
    response = self.app.post_json("/tenders", {"data": data, "config": config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": "Minimal step value should be less than lot value",
                "location": "body",
                "name": "lots",
            }
        ],
    )
    data["lots"][0]["value"]["amount"] = lot_value_amount

    # Set lot minimal step amount too high
    data["lots"][0]["minimalStep"]["amount"] = 50
    response = self.app.post_json("/tenders", {"data": data, "config": config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": "Minimal step value must be between 0.5% and 3% of value (with 2 digits precision).",
                "location": "body",
                "name": "data",
            }
        ],
    )
    data["lots"][0]["minimalStep"]["amount"] = 15

    # Try to tender amount 0
    data["value"]["amount"] = 0
    response = self.app.post_json("/tenders", {"data": data, "config": config})
    self.assertEqual(response.status, "201 Created")

    # Check it was recalculated and set to sum of lots value
    self.assertEqual(
        response.json["data"]["value"]["amount"],
        sum(lot["value"]["amount"] for lot in data["lots"]),
    )


@mock.patch(
    "openprocurement.tender.core.procedure.validation.UNIT_PRICE_REQUIRED_FROM",
    calculate_date(get_now(), timedelta(days=1)),
)
@mock.patch(
    "openprocurement.tender.core.procedure.state.tender_details.TENDER_ITEMS_UNIT_VALUE_VALIDATION_FROM",
    calculate_date(get_now(), timedelta(days=1)),
)
def create_tender_with_required_unit(self):
    response = self.app.get("/tenders")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 0)
    tender_data = deepcopy(self.initial_data)

    _unit = tender_data["items"][0].pop("unit")
    _quantity = tender_data["items"][0].pop("quantity")
    response = self.app.post_json("/tenders", {"data": tender_data, "config": self.initial_config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": [
                    {
                        "unit": ["This field is required."],
                    }
                ],
                "location": "body",
                "name": "items",
            }
        ],
    )
    tender_data["items"][0]["quantity"] = _quantity
    response = self.app.post_json("/tenders", {"data": tender_data, "config": self.initial_config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(
        response.json["errors"],
        [{"description": [{"unit": ["This field is required."]}], "location": "body", "name": "items"}],
    )
    tender_data["items"][0]["unit"] = _unit
    response = self.app.post_json("/tenders", {"data": tender_data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertIn("quantity", response.json["data"]["items"][0])
    self.assertIn("unit", response.json["data"]["items"][0])

    _unit_code = tender_data["items"][0]["unit"].pop("code")
    response = self.app.post_json("/tenders", {"data": tender_data, "config": self.initial_config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(
        response.json["errors"],
        [{"description": [{"unit": {"code": ["This field is required."]}}], "location": "body", "name": "items"}],
    )
    tender_data["items"][0]["unit"]["code"] = _unit_code
    tender_data["items"][0]["unit"]["value"] = {
        "currency": "USD",  # should be ignored during serializable
        "valueAddedTaxIncluded": False,
    }
    response = self.app.post_json("/tenders", {"data": tender_data, "config": self.initial_config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": [{"unit": {"value": {"amount": ["This field is required."]}}}],
                "location": "body",
                "name": "items",
            }
        ],
    )
    tender_data["items"][0]["unit"]["value"]["amount"] = 100

    response = self.app.post_json("/tenders", {"data": tender_data, "config": self.initial_config})
    for item in response.json["data"]["items"]:
        self.assertEqual(item["unit"]["value"]["currency"], "UAH")
        self.assertEqual(item["unit"]["value"]["valueAddedTaxIncluded"], False)

    tender_data["items"][0]["unit"]["code"] = "unknown_code"
    response = self.app.post_json("/tenders", {"data": tender_data, "config": self.initial_config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": [{"unit": {"code": ["Code should be one of valid unit codes."]}}],
                "location": "body",
                "name": "items",
            }
        ],
    )

    tender_data["items"][0]["unit"]["code"] = "KGM"
    response = self.app.post_json("/tenders", {"data": tender_data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    resp = response.json["data"]
    self.assertEqual("KGM", resp["items"][0]["unit"]["code"])


def create_tender_generated(self):
    data = self.initial_data.copy()
    data.update({"id": "hash", "title": "$1000"})
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    response = self.set_initial_status(response.json)
    tender = response.json["data"]
    fields = [
        "procurementMethodType",
        "id",
        "date",
        "dateModified",
        "dateCreated",
        "tenderID",
        "status",
        "criteria",
        "enquiryPeriod",
        "tenderPeriod",
        "items",
        "value",
        "procuringEntity",
        "next_check",
        "procurementMethod",
        "awardCriteria",
        "submissionMethod",
        "title",
        "owner",
        "mainProcurementCategory",
        "milestones",
        "lots",
        "documents",
        "noticePublicationDate",
        "contractChangeRationaleTypes",
    ]
    if self.tender_for_funders:
        fields.append("funders")
    if "procurementMethodDetails" in tender:
        fields.append("procurementMethodDetails")
    self.assertEqual(set(tender), set(fields))
    self.assertNotEqual(data["id"], tender["id"])


def validate_procurement_entity_kind(self):
    self.app.authorization = ("Basic", ("broker", ""))

    data = deepcopy(self.initial_data)
    data.update({"status": "draft"})

    with mock.patch(
        "openprocurement.tender.core.procedure.state.tender.PROCUREMENT_ENTITY_KIND_VALIDATION_FROM",
        get_now() - timedelta(days=1),
    ):
        for kind in ProcuringEntityKind:
            resp_status = 201 if kind in self.allowed_proc_entity_kinds else 422
            data["procuringEntity"]["kind"] = kind
            extra_data = {}
            if kind == "central":
                extra_data["buyers"] = [
                    {
                        "id": uuid4().hex,
                        "name": "Державне управління справами",
                        "identifier": {"scheme": "UA-EDR", "id": "00037256", "uri": "http://www.dus.gov.ua/"},
                        "signerInfo": test_signer_info,
                    }
                ]
            response = self.app.post_json(
                "/tenders", {"data": {**data, **extra_data}, "config": self.initial_config}, status=resp_status
            )
            if resp_status == 201:
                self.assertEqual(response.status, "201 Created")
            else:
                self.assertRegex(
                    response.json["errors"][0]["description"],
                    rf"^Procedure publishing with method type (.+) is not allowed for procuringEntity\.kind {kind}$",
                )


def validate_procurement_entity_kind_patch(self):
    self.app.authorization = ("Basic", ("token", ""))

    data = deepcopy(self.initial_data)
    data.update({"status": "draft"})
    entity = deepcopy(data["procuringEntity"])
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=201)
    tender_id = response.json["data"]["id"]
    token = response.json["access"]["token"]

    with mock.patch(
        "openprocurement.tender.core.procedure.state.tender.PROCUREMENT_ENTITY_KIND_VALIDATION_FROM",
        get_now() - timedelta(days=1),
    ):
        for kind in ProcuringEntityKind:
            resp_status = 200 if kind in self.allowed_proc_entity_kinds else 422
            entity["kind"] = kind
            entity["name"] = f"new name for {kind}"
            response = self.app.patch_json(
                f"/tenders/{tender_id}?acc_token={token}",
                {"data": {"procuringEntity": entity}},
                status=resp_status,
            )
            if resp_status == 200:
                self.assertEqual(response.status, "200 OK")
            else:
                self.assertRegex(
                    response.json["errors"][0]["description"],
                    rf"^Procedure publishing with method type (.+) is not allowed for procuringEntity\.kind {kind}$",
                )


def validate_procuring_entity_identifier_edr_format_patch(self):
    """
    procuringEntity identifier with scheme UA-EDR is validated against the EDR regex masks,
    gated by the EDR_FORMAT_VALIDATION_FROM constant.
    """
    self.app.authorization = ("Basic", ("broker", ""))
    data = deepcopy(self.initial_data)
    data.update({"status": "draft"})
    entity = deepcopy(data["procuringEntity"])
    entity["identifier"] = {**entity["identifier"], "scheme": "UA-EDR", "id": "bad"}

    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=201)
    tender_id = response.json["data"]["id"]
    token = response.json["access"]["token"]

    with mock.patch(
        "openprocurement.api.procedure.models.identifier.EDR_FORMAT_VALIDATION_FROM",
        get_now() + timedelta(days=1),
    ):
        response = self.app.patch_json(
            f"/tenders/{tender_id}?acc_token={token}",
            {"data": {"procuringEntity": entity}},
        )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["procuringEntity"]["identifier"]["id"], "bad")

    with mock.patch(
        "openprocurement.api.procedure.models.identifier.EDR_FORMAT_VALIDATION_FROM",
        get_now() - timedelta(days=1),
    ):
        response = self.app.patch_json(
            f"/tenders/{tender_id}?acc_token={token}",
            {"data": {"procuringEntity": entity}},
            status=422,
        )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": {"identifier": {"id": ["Identifier id 'bad' has invalid format for scheme 'UA-EDR'"]}},
                "location": "body",
                "name": "procuringEntity",
            }
        ],
    )


def create_tender_draft(self):
    data = self.initial_data.copy()
    data.update({"status": "draft"})
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    tender = response.json["data"]
    token = response.json["access"]["token"]
    self.assertEqual(tender["status"], "draft")

    add_criteria(self, tender["id"], token)
    self.add_contract_proforma_doc(tender["id"], token)
    self.add_sign_doc(tender["id"], token)
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], token), {"data": {"status": self.primary_tender_status}}
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    tender = response.json["data"]
    self.assertEqual(tender["status"], self.primary_tender_status)

    response = self.app.get("/tenders/{}".format(tender["id"]))
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    tender = response.json["data"]
    self.assertEqual(tender["status"], self.primary_tender_status)


def create_tender_draft_without_items(self):
    data = deepcopy(self.initial_data)
    data.update({"status": "draft"})
    items = data.pop("items")
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    tender = response.json["data"]
    token = response.json["access"]["token"]
    self.assertEqual(tender["status"], "draft")
    self.assertNotIn("items", tender)

    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], token),
        {"data": {"status": self.primary_tender_status}},
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "items", "description": ["This field is required."]}],
    )

    response = self.app.patch_json("/tenders/{}?acc_token={}".format(tender["id"], token), {"data": {"items": items}})
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]["items"]), len(items))

    add_criteria(self, tender["id"], token)
    self.add_contract_proforma_doc(tender["id"], token)
    self.add_sign_doc(tender["id"], token)
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], token), {"data": {"status": self.primary_tender_status}}
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["status"], self.primary_tender_status)


def patch_tender_draft(self):
    data = self.initial_data.copy()
    data.update({"status": "draft"})
    is_cfaselectionua = data["procurementMethodType"] == "closeFrameworkAgreementSelectionUA"
    if is_cfaselectionua:
        data.update({"enquiryPeriod": {"endDate": calculate_date(get_now(), timedelta(days=1)).isoformat()}})

    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    tender = response.json["data"]
    token = response.json["access"]["token"]
    self.assertEqual(tender["status"], "draft")

    if not is_cfaselectionua:
        tender_period = tender["tenderPeriod"]
        tender_period["startDate"] = (parse_date(tender_period["startDate"]) + timedelta(days=1)).isoformat()
        tender_period["endDate"] = (parse_date(tender_period["endDate"]) + timedelta(days=1)).isoformat()
    else:
        tender_period = {
            "startDate": calculate_date(get_now(), timedelta(days=2)).isoformat(),
            "endDate": calculate_date(get_now(), timedelta(days=6)).isoformat(),
        }

    item = deepcopy(tender["items"][0])
    item.update(description="test item", quantity=20, id="0" * 32)
    tender_patch_data = {
        "items": [item],
        "features": [
            {
                "title": "test feature",
                "relatedItem": "0" * 32,
                "enum": [{"value": 0.1, "title": "test feature value"}],
            }
        ],
        "tenderPeriod": tender_period,
    }

    if self.agreement_id:
        agreement = self.mongodb.agreements.get(self.agreement_id)
        if "items" in agreement:
            agreement["items"] = [item]
        self.mongodb.agreements.save(agreement)

    response = self.app.patch_json("/tenders/{}?acc_token={}".format(tender["id"], token), {"data": tender_patch_data})

    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    tender = response.json["data"]
    self.assertIn("items", tender)
    self.assertEqual(len(tender["items"]), 1)
    self.assertEqual(tender["items"][0]["description"], "test item")

    if not is_cfaselectionua:
        self.assertEqual(tender["tenderPeriod"], tender_period)
        self.assertEqual(len(tender["features"]), 1)
        self.assertEqual(tender["features"][0]["title"], "test feature")
        self.assertEqual(tender["features"][0]["enum"][0]["value"], 0.1)


def tender_notice_documents(self):
    data = self.initial_data.copy()

    # try to add tender with two notice documents
    data.update(
        {
            "status": "draft",
            "documents": [
                {
                    "id": "e4d7216f28dc4a1cbf18c5e4ee2cd1c5",
                    "title": "sign.p7s",
                    "url": self.generate_docservice_url(),
                    "hash": "md5:" + "0" * 32,
                    "format": "application/msword",
                    "documentType": "notice",
                },
                {
                    "title": "notice.p7s",
                    "url": self.generate_docservice_url(),
                    "hash": "md5:" + "0" * 32,
                    "format": "application/msword",
                    "documentType": "notice",
                },
            ],
        }
    )
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(response.json["errors"][0]["description"], "notice document in tender should be only one")

    data["documents"] = [
        {
            "id": "e4d7216f28dc4a1cbf18c5e4ee2cd1c5",
            "title": "sign.p7s",
            "url": self.generate_docservice_url(),
            "hash": "md5:" + "0" * 32,
            "format": "application/msword",
            "documentType": "notice",
        },
    ]
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    tender = response.json["data"]
    token = response.json["access"]["token"]

    # try to patch documents and add another notice document
    invalid_data_patch = {
        "documents": [
            {
                "id": "e4d7216f28dc4a1cbf18c5e4ee2cd1c5",
                "title": "sign.p7s",
                "url": self.generate_docservice_url(),
                "hash": "md5:" + "0" * 32,
                "format": "application/msword",
                "documentType": "notice",
            },
            {
                "title": "notice.p7s",
                "url": self.generate_docservice_url(),
                "hash": "md5:" + "0" * 32,
                "format": "application/msword",
                "documentType": "notice",
            },
        ],
    }

    response = self.app.patch_json(
        f"/tenders/{tender['id']}?acc_token={token}",
        {"data": invalid_data_patch},
        status=422,
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.json["errors"][0]["description"], "notice document in tender should be only one")


def create_tender_central(self):
    data = deepcopy(self.initial_data)

    buyer = deepcopy(test_tender_below_buyer)
    buyer["id"] = uuid4().hex

    data["procuringEntity"]["kind"] = "central"
    data["buyers"] = [buyer]

    for item in data["items"]:
        item["relatedBuyer"] = data["buyers"][0]["id"]

    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")


def create_tender_central_invalid(self):
    data = deepcopy(self.initial_data)

    with change_auth(self.app, ("Basic", ("broker13", ""))):
        response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")

    buyer = deepcopy(test_tender_below_buyer)
    buyer["id"] = uuid4().hex

    data["procuringEntity"]["kind"] = "central"
    data["buyers"] = [buyer]

    for item in data["items"]:
        item["relatedBuyer"] = data["buyers"][0]["id"]

    with change_auth(self.app, ("Basic", ("broker13", ""))):
        response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=403)
    self.assertEqual(response.status, "403 Forbidden")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(
        response.json["errors"][0]["description"], "Broker Accreditation level does not permit tender creation"
    )


def create_tender(self):
    response = self.app.get("/tenders")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 0)

    response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    tender = response.json["data"]

    response = self.app.get("/tenders/{}".format(tender["id"]))
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(set(response.json["data"]), set(tender))
    self.assertEqual(response.json["data"], tender)

    response = self.app.post_json(
        "/tenders?opt_jsonp=callback",
        {
            "data": self.initial_data,
            "config": self.initial_config,
        },
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/javascript")
    self.assertIn('callback({"', response.body.decode())

    response = self.app.post_json(
        "/tenders?opt_pretty=1",
        {
            "data": self.initial_data,
            "config": self.initial_config,
        },
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    self.assertIn('{\n    "', response.body.decode())

    response = self.app.post_json(
        "/tenders",
        {
            "data": self.initial_data,
            "config": self.initial_config,
            "options": {"pretty": True},
        },
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    self.assertIn('{\n    "', response.body.decode())

    tender_data = deepcopy(self.initial_data)
    tender_data["guarantee"] = {"amount": 100500, "currency": "USD"}
    response = self.app.post_json("/tenders", {"data": tender_data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    data = response.json["data"]
    self.assertIn("guarantee", data)
    self.assertEqual(data["guarantee"]["amount"], 100500)
    self.assertEqual(data["guarantee"]["currency"], "USD")

    data = deepcopy(self.initial_data)
    del data["items"][0]["deliveryAddress"]["postalCode"]
    del data["items"][0]["deliveryAddress"]["locality"]
    del data["items"][0]["deliveryAddress"]["streetAddress"]
    del data["items"][0]["deliveryAddress"]["region"]
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    self.assertNotIn("postalCode", response.json["data"]["items"][0]["deliveryAddress"])
    self.assertNotIn("locality", response.json["data"]["items"][0]["deliveryAddress"])
    self.assertNotIn("streetAddress", response.json["data"]["items"][0]["deliveryAddress"])
    self.assertNotIn("region", response.json["data"]["items"][0]["deliveryAddress"])

    data = deepcopy(self.initial_data)
    data["items"] = [data["items"][0]]
    data["items"][0]["classification"]["id"] = "33600000-6"

    additional_classification_0 = {
        "scheme": "INN",
        "id": "sodium oxybate",
        "description": "папір і картон гофровані, паперова й картонна тара",
    }
    data["items"][0]["additionalClassifications"] = [additional_classification_0]

    if self.agreement_id:
        agreement = self.mongodb.agreements.get(self.agreement_id)
        agreement["classification"] = {"id": "33600000-6", "scheme": "ДК021"}
        if "items" in agreement:
            agreement["items"] = data["items"]
        self.mongodb.agreements.save(agreement)

    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.json["data"]["items"][0]["classification"]["id"], "33600000-6")
    self.assertEqual(response.json["data"]["items"][0]["classification"]["scheme"], "ДК021")
    self.assertEqual(response.json["data"]["items"][0]["additionalClassifications"][0], additional_classification_0)

    additional_classification_1 = {
        "scheme": "ATC",
        "id": "A02AF",
        "description": "папір і картон гофровані, паперова й картонна тара",
    }
    data["items"][0]["additionalClassifications"].append(additional_classification_1)
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.json["data"]["items"][0]["classification"]["id"], "33600000-6")
    self.assertEqual(response.json["data"]["items"][0]["classification"]["scheme"], "ДК021")
    self.assertEqual(
        response.json["data"]["items"][0]["additionalClassifications"],
        [additional_classification_0, additional_classification_1],
    )

    initial_data = deepcopy(self.initial_data)
    initial_data["items"][0]["classification"]["id"] = "99999999-9"
    additional_classification = initial_data["items"][0].pop("additionalClassifications")
    additional_classification[0]["scheme"] = "specialNorms"

    if self.agreement_id:
        agreement = self.mongodb.agreements.get(self.agreement_id)
        agreement["classification"] = {"id": "99999999-9", "scheme": "ДК021"}
        if "items" in agreement:
            agreement["items"] = initial_data["items"]
        self.mongodb.agreements.save(agreement)

    response = self.app.post_json("/tenders", {"data": initial_data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    tender = response.json["data"]
    self.assertEqual(tender["items"][0]["classification"]["id"], "99999999-9")
    self.assertNotIn("additionalClassifications", tender["items"][0])

    initial_data["items"][0]["additionalClassifications"] = additional_classification
    response = self.app.post_json("/tenders", {"data": initial_data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    tender = response.json["data"]
    self.assertEqual(tender["items"][0]["classification"]["id"], "99999999-9")
    self.assertEqual(tender["items"][0]["additionalClassifications"], additional_classification)


def tender_funders(self):
    tender_data = deepcopy(self.initial_data)
    tender_data["funders"] = [deepcopy(test_tender_below_funder)]
    response = self.app.post_json("/tenders", {"data": tender_data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    self.assertIn("funders", response.json["data"])
    self.assertEqual(response.json["data"]["funders"][0]["identifier"]["id"], "44000")
    self.assertEqual(response.json["data"]["funders"][0]["identifier"]["scheme"], "XM-DAC")
    tender = response.json["data"]
    token = response.json["access"]["token"]

    # Funders may share the same identifier (e.g. several programs of one donor)
    tender_data["funders"].append(deepcopy(test_tender_below_funder))
    response = self.app.post_json("/tenders", {"data": tender_data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(len(response.json["data"]["funders"]), 2)
    self.assertEqual(response.json["data"]["funders"][1]["identifier"]["id"], "44000")
    self.assertEqual(response.json["data"]["funders"][1]["identifier"]["scheme"], "XM-DAC")

    tender_data["funders"][0]["identifier"]["id"] = "some id"
    response = self.app.post_json("/tenders", {"data": tender_data, "config": self.initial_config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": ["Funder identifier should be one of the values allowed"],
                "location": "body",
                "name": "funders",
            }
        ],
    )

    # Can't test different funders for now 'cause we have only one funder in list
    # tender_data['funders'][0]['identifier']['id'] = '11111111'
    # response = self.app.post_json('/tenders', {'data': tender_data})
    # self.assertEqual(response.status, '201 Created')
    # self.assertEqual(response.content_type, 'application/json')
    # self.assertIn('funders', response.json['data'])
    # self.assertEqual(len(response.json['data']['funders']), 2)
    # tender = response.json['data']
    # token = response.json['access']['token']

    # response = self.app.patch_json('/tenders/{}?acc_token={}'.format(tender['id'], token), {'data': {'funders': [{
    #     "identifier": {'id': '22222222'}}, {}]}})
    # self.assertEqual(response.status, '200 OK')
    # self.assertIn('funders', response.json['data'])
    # self.assertEqual(len(response.json['data']['funders']), 2)
    # self.assertEqual(response.json['data']['funders'][0]['identifier']['id'], '22222222')

    response = self.app.patch_json("/tenders/{}?acc_token={}".format(tender["id"], token), {"data": {"funders": None}})
    self.assertEqual(response.status, "200 OK")
    self.assertNotIn("funders", response.json["data"])


def tender_funders_same_identifier(self):
    # A donor organization may finance several programs, so two funders are
    # allowed to share the same identifier (scheme + id); they differ only in
    # contactPoint here.
    tender_data = deepcopy(self.initial_data)
    tender_data["funders"] = [
        {
            "name": "Міністерство розвитку, громадських робіт і державного управління Румунії",
            "name_en": "Ministry of Development, Public Works and Administration of Romania",
            "address": {
                "countryName": "Румунія",
                "locality": "Бухарест",
                "postalCode": "050706",
                "region": "Валахія",
                "streetAddress": "Bld.Libertatii nr. 16, Sector 5, Bucharest",
            },
            "identifier": {
                "id": "26369185",
                "scheme": "RO-CUI",
                "legalName_en": "Ministry of Development, Public Works and Administration of Romania",
                "legalName": "Міністерство розвитку, громадських робіт і державного управління Румунії",
            },
            "contactPoint": {
                "email": "info@mdlpa.gov.ro",
                "faxNumber": "+40372111332",
                "telephone": "+40372111332",
                "url": "https://www.mdlpa.ro/",
                "name_en": "Iulia Hertzog",
                "name": "Юлія Герцог",
            },
        },
        {
            "name": "Міністерство розвитку, громадських робіт і державного управління Румунії",
            "name_en": "Ministry of Development, Public Works and Administration of Romania",
            "address": {
                "countryName": "Румунія",
                "locality": "Бухарест",
                "postalCode": "050706",
                "region": "Валахія",
                "streetAddress": "Bld.Libertatii nr. 16, Sector 5, Bucharest",
            },
            "identifier": {
                "id": "26369185",
                "scheme": "RO-CUI",
                "legalName_en": "Ministry of Development, Public Works and Administration of Romania",
                "legalName": "Міністерство розвитку, громадських робіт і державного управління Румунії",
            },
            "contactPoint": {
                "email": "blacksea-cbc@mdlpa.gov.ro",
                "faxNumber": "+40372111323",
                "telephone": "+40372111323",
                "url": "https://www.mdlpa.ro/",
                "name_en": "Iulia Hertzog",
                "name": "Юлія Герцог",
            },
        },
    ]
    response = self.app.post_json("/tenders", {"data": tender_data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    funders = response.json["data"]["funders"]
    self.assertEqual(len(funders), 2)
    self.assertEqual(funders[0]["identifier"]["scheme"], "RO-CUI")
    self.assertEqual(funders[0]["identifier"]["id"], "26369185")
    self.assertEqual(funders[1]["identifier"]["scheme"], "RO-CUI")
    self.assertEqual(funders[1]["identifier"]["id"], "26369185")
    self.assertNotEqual(funders[0]["contactPoint"]["email"], funders[1]["contactPoint"]["email"])


def tender_fields(self):
    response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    tender = self.set_initial_status(response.json).json["data"]
    fields = {
        "id",
        "dateModified",
        "dateCreated",
        "criteria",
        "tenderID",
        "date",
        "status",
        "procurementMethod",
        "awardCriteria",
        "submissionMethod",
        "next_check",
        "owner",
        "documents",
        "noticePublicationDate",
        "contractChangeRationaleTypes",
    }
    self.assertEqual(
        set(tender) - set(self.initial_data),
        fields,
    )
    self.assertIn(tender["id"], response.headers["Location"])


def tender_inspector(self):
    tender_data = deepcopy(self.initial_data)
    organization = deepcopy(test_tender_below_base_organization)
    funder_organization = deepcopy(test_tender_below_funder)

    tender_data["inspector"] = organization
    response = self.app.post_json("/tenders", {"data": tender_data, "config": self.initial_config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "inspector", "description": ["Inspector couldn't exist without funders"]}],
    )

    tender_data["funders"] = [funder_organization]
    response = self.app.post_json("/tenders", {"data": tender_data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    self.assertIn("funders", response.json["data"])
    self.assertIn("inspector", response.json["data"])

    response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    self.assertNotIn("funders", response.json["data"])
    tender_id = response.json["data"]["id"]
    tender_token = response.json["access"]["token"]

    response = self.app.patch_json(
        f"/tenders/{tender_id}?acc_token={tender_token}",
        {"data": {"inspector": organization}},
        status=422,
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "inspector", "description": ["Inspector couldn't exist without funders"]}],
    )

    response = self.app.patch_json(
        f"/tenders/{tender_id}?acc_token={tender_token}",
        {"data": {"funders": [funder_organization], "inspector": organization}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertIn("funders", response.json["data"])
    self.assertIn("inspector", response.json["data"])


def tender_items_float_quantity(self):
    data = deepcopy(self.initial_data)
    quantity = 5.4999999
    data["items"][0]["quantity"] = quantity
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    tender = response.json["data"]
    self.assertEqual(tender["items"][0]["quantity"], quantity)


def tender_items_zero_quantity(self):
    data = deepcopy(self.initial_data)
    quantity = 0
    item = data["items"][0]
    item["quantity"] = quantity
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "items",
                "description": "At least one item should be with not empty quantity for each lot",
            }
        ],
    )
    # add second item than in first one update quantity to 0
    item_2 = deepcopy(item)
    item_2["quantity"] = 5
    data["items"].append(item_2)
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    tender = response.json["data"]
    self.assertEqual(tender["items"][0]["quantity"], quantity)


def tender_items_negative_quantity(self):
    data = deepcopy(self.initial_data)
    quantity = -1
    data["items"][0]["quantity"] = quantity
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": [{"quantity": ["Float value should be greater than 0."]}],
                "location": "body",
                "name": "items",
            }
        ],
    )


def get_tender(self):
    response = self.app.get("/tenders")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 0)

    response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    tender = response.json["data"]

    response = self.app.get("/tenders/{}".format(tender["id"]))
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"], tender)

    response = self.app.get("/tenders/{}?opt_jsonp=callback".format(tender["id"]))
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/javascript")
    self.assertIn('callback({"data": {"', response.body.decode())

    response = self.app.get("/tenders/{}?opt_pretty=1".format(tender["id"]))
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertIn('{\n    "data": {\n        "', response.body.decode())

    response = self.app.get(f"/tenders/{tender['id']}?opt_fields=public_modified")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertIn("public_modified", response.json["data"])

    response = self.app.get(f"/tenders/{tender['id']}?opt_fields=owner_token")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertNotIn("owner_token", response.json["data"])

    response = self.app.get(f"/tenders/{tender['id']}?opt_schema=ocds")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")

    validator = Draft4Validator(ocds_release_schema, resolver=ocds_resolver)
    errors = list(validator.iter_errors(response.json))
    self.assertFalse(errors, "\n".join(f"{'.'.join(str(p) for p in e.absolute_path)}: {e.message}" for e in errors))


def tender_features_invalid(self):
    data = self.initial_data.copy()
    item = data["items"][0].copy()
    item["id"] = "1"
    data["items"] = [item, item.copy()]
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [{"description": ["Items should be unique by fields: id"], "location": "body", "name": "items"}],
    )
    data["items"][0]["id"] = "0"
    for enum in ({}, {"enum": None}):
        data["features"] = [{"code": "OCDS-123454-POSTPONEMENT", "title": "Відстрочка платежу", **enum}]
        response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
        self.assertEqual(response.status, "422 Unprocessable Entity")
        self.assertEqual(
            response.json["errors"],
            [
                {
                    "description": [{"enum": ["Please provide at least 1 item."]}],
                    "location": "body",
                    "name": "features",
                }
            ],
        )
    data["features"] = [
        {
            "code": "OCDS-123454-AIR-INTAKE",
            "featureOf": "lot",
            "title": "Потужність всмоктування",
            "enum": [{"value": 0.1, "title": "До 1000 Вт"}, {"value": 0.15, "title": "Більше 1000 Вт"}],
        }
    ]
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": [{"relatedItem": ["This field is required."]}],
                "location": "body",
                "name": "features",
            }
        ],
    )
    data["features"][0]["relatedItem"] = "2"
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": [{"relatedItem": ["relatedItem should be one of lots"]}],
                "location": "body",
                "name": "features",
            }
        ],
    )
    data["features"][0]["featureOf"] = "item"
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": [{"relatedItem": ["relatedItem should be one of items"]}],
                "location": "body",
                "name": "features",
            }
        ],
    )
    data["features"][0]["relatedItem"] = "1"
    data["features"][0]["enum"][0]["value"] = 0.5
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": [{"enum": [{"value": ["Float value should be less than 0.3."]}]}],
                "location": "body",
                "name": "features",
            }
        ],
    )
    data["features"][0]["enum"][0]["value"] = 0.15
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": [{"enum": ["Items should be unique by fields: value"]}],
                "location": "body",
                "name": "features",
            }
        ],
    )
    data["features"][0]["enum"][0]["value"] = 0.1
    data["features"].append(data["features"][0].copy())
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": ["Items should be unique by fields: code"],
                "location": "body",
                "name": "features",
            }
        ],
    )
    data["features"][1]["code"] = "OCDS-123454-YEARS"
    data["features"][1]["enum"][0]["value"] = 0.2
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    if self.initial_lots:
        self.assertEqual(
            response.json["errors"],
            [
                {
                    "description": ["Sum of max value of all features for lot should be less then or equal to 30%"],
                    "location": "body",
                    "name": "features",
                }
            ],
        )
    else:
        self.assertEqual(
            response.json["errors"],
            [
                {
                    "description": ["Sum of max value of all features should be less then or equal to 30%"],
                    "location": "body",
                    "name": "features",
                }
            ],
        )


def tender_features(self):
    data = self.initial_data.copy()
    data["procuringEntity"]["contactPoint"]["faxNumber"] = "+0440000000"
    item = data["items"][0].copy()
    item["id"] = "1"
    data["items"] = [item]
    data["features"] = [
        {
            "code": "OCDS-123454-AIR-INTAKE",
            "featureOf": "item",
            "relatedItem": "1",
            "title": "Потужність всмоктування",
            "title_en": "Air Intake",
            "description": "Ефективна потужність всмоктування пилососа, в ватах (аероватах)",
            "enum": [{"value": 0.05, "title": "До 1000 Вт"}, {"value": 0.1, "title": "Більше 1000 Вт"}],
        },
        {
            "code": "OCDS-123454-YEARS",
            "featureOf": "tenderer",
            "title": "Років на ринку",
            "title_en": "Years trading",
            "description": "Кількість років, які організація учасник працює на ринку",
            "enum": [{"value": 0.05, "title": "До 3 років"}, {"value": 0.1, "title": "Більше 3 років"}],
        },
        {
            "code": "OCDS-123454-POSTPONEMENT",
            "featureOf": "tenderer",
            "title": "Відстрочка платежу",
            "title_en": "Postponement of payment",
            "description": "Термін відстрочки платежу",
            "enum": [{"value": 0.05, "title": "До 90 днів"}, {"value": 0.1, "title": "Більше 90 днів"}],
        },
    ]
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    tender = response.json["data"]
    token = response.json["access"]["token"]
    self.assertEqual(tender["features"], data["features"])

    features = tender["features"]
    features[0]["featureOf"] = "tenderer"
    features[0]["relatedItem"] = None
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], token),
        {"data": {"features": features}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertIn("features", response.json["data"])
    self.assertNotIn("relatedItem", response.json["data"]["features"][0])

    response = self.app.patch_json("/tenders/{}?acc_token={}".format(tender["id"], token), {"data": {"features": None}})
    self.assertEqual(response.status, "200 OK")
    self.assertNotIn("features", response.json["data"])


def patch_tender_jsonpatch(self):  # TODO: delete this ?
    response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    tender = response.json["data"]
    token = response.json["access"]["token"]

    item = tender["items"][0]
    item["additionalClassifications"] = [
        {"scheme": "ДКПП", "id": "{}".format(i), "description": "description #{}".format(i)}
        for i in random.sample(list(range(30)), 25)
    ]

    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], token),
        {"data": {"items": [item]}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")

    item["additionalClassifications"] = [
        {"scheme": "ДКПП", "id": "{}".format(i), "description": "description #{}".format(i)}
        for i in random.sample(list(range(30)), 20)
    ]
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], token),
        {"data": {"items": [item]}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")


def patch_tender(self):
    data = self.initial_data.copy()
    data["procuringEntity"]["contactPoint"]["faxNumber"] = "+0440000000"
    response = self.app.get("/tenders")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 0)

    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    owner_token = response.json["access"]["token"]
    response = self.set_initial_status(response.json)
    tender = response.json["data"]
    item_id = tender["items"][0]["id"]
    dateModified = tender.pop("dateModified")

    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], owner_token), {"data": {"status": "cancelled"}}, status=422
    )
    self.assertEqual(response.json["errors"][0]["location"], "body")
    self.assertEqual(response.json["errors"][0]["name"], "status")
    self.assertIn("Value must be one of", response.json["errors"][0]["description"][0])
    self.assertNotIn("cancelled", response.json["errors"][0]["description"][0])

    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], owner_token), {"data": {"plans": []}}, status=422
    )
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "plans", "description": "Rogue field"}],
    )

    pq_entity = deepcopy(tender["procuringEntity"])
    pq_entity["kind"] = "defense"
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], owner_token),
        {"data": {"procuringEntity": pq_entity}},
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "procuringEntity",
                "description": "Can't change procuringEntity.kind in a public tender",
            }
        ],
    )

    pq_entity = deepcopy(tender["procuringEntity"])
    pq_entity["contactPoint"]["faxNumber"] = None
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], owner_token),
        {"data": {"procuringEntity": pq_entity}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertNotIn("faxNumber", response.json["data"]["procuringEntity"]["contactPoint"])

    pq_entity = deepcopy(tender["procuringEntity"])
    pq_entity["contactPoint"]["faxNumber"] = "+0440000000"
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], owner_token),
        {"data": {"procuringEntity": pq_entity}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertIn("startDate", response.json["data"]["tenderPeriod"])

    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], owner_token), {"data": {"procurementMethodRationale": "Open"}}
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    new_tender = response.json["data"]
    new_dateModified = new_tender.pop("dateModified")
    tender["procurementMethodRationale"] = "Open"
    self.assertEqual(tender, new_tender)
    self.assertNotEqual(dateModified, new_dateModified)

    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], owner_token),
        {"data": {"dateModified": new_dateModified}},
        status=422,
    )
    self.assertEqual(
        response.json["errors"], [{"location": "body", "name": "dateModified", "description": "Rogue field"}]
    )

    revisions = self.mongodb.tenders.get(tender["id"]).get("revisions")
    self.assertEqual(revisions[-1]["changes"][0]["op"], "remove")
    self.assertEqual(revisions[-1]["changes"][0]["path"], "/procurementMethodRationale")

    item = deepcopy(data["items"][0])
    item["id"] = item_id
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], owner_token),
        {
            "data": {"items": [item]},
        },
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")

    item = deepcopy(data["items"][0])
    item["id"] = item_id
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], owner_token),
        {"data": {"items": [{**item, "id": item_id}, {**item, "id": uuid4().hex}]}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    item0 = response.json["data"]["items"][0]
    item1 = response.json["data"]["items"][1]
    self.assertNotEqual(item0.pop("id"), item1.pop("id"))
    self.assertEqual(item0, item1)

    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], owner_token), {"data": {"items": [{**item0, "id": item_id}]}}
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(len(response.json["data"]["items"]), 1)

    date_modified = response.json["data"]["dateModified"]
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], owner_token),
        {
            "data": {
                "enquiryPeriod": {
                    "startDate": calculate_tender_full_date(
                        parse_date(date_modified), -timedelta(3), tender=None, working_days=True
                    ).isoformat(),
                    "endDate": date_modified,
                }
            }
        },
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    new_tender = response.json["data"]
    self.assertIn("startDate", new_tender["enquiryPeriod"])
    self.assertIn("clarificationsUntil", new_tender["enquiryPeriod"])

    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], owner_token),
        {"data": {"guarantee": {"amount": 12, "valueAddedTaxIncluded": True}}},
        status=422,
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(
        response.json["errors"][0],
        {"description": {"valueAddedTaxIncluded": "Rogue field"}, "location": "body", "name": "guarantee"},
    )

    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], owner_token),
        {"data": {"guarantee": {"amount": 12, "currency": "UAH"}}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertIn("guarantee", response.json["data"])
    self.assertEqual(response.json["data"]["guarantee"]["amount"], 12)
    self.assertEqual(response.json["data"]["guarantee"]["currency"], "UAH")

    patch_guarantee = deepcopy(response.json["data"]["guarantee"])
    patch_guarantee["currency"] = "USD"
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], owner_token), {"data": {"guarantee": patch_guarantee}}
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["guarantee"]["currency"], "USD")

    # response = self.app.patch_json('/tenders/{}'.format(tender['id']), {'data': {'status': 'active.auction'}})
    # self.assertEqual(response.status, '200 OK')

    # response = self.app.get('/tenders/{}'.format(tender['id']))
    # self.assertEqual(response.status, '200 OK')
    # self.assertEqual(response.content_type, 'application/json')
    # self.assertIn('auctionUrl', response.json['data'])

    tender_data = self.mongodb.tenders.get(tender["id"])
    tender_data["status"] = "complete"
    self.mongodb.tenders.save(tender_data)

    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], owner_token), {"data": {"status": "active.auction"}}, status=403
    )
    self.assertEqual(response.status, "403 Forbidden")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["errors"][0]["description"], "Can't update tender in current (complete) status")


def required_field_deletion(self):
    response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    tender = response.json["data"]
    token = response.json["access"]["token"]

    period = tender["enquiryPeriod"]
    period["startDate"] = None
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], token),
        {"data": {"enquiryPeriod": period}},
        status=422,
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": {"startDate": ["This field cannot be deleted"]},
                "location": "body",
                "name": "enquiryPeriod",
            }
        ],
    )

    period = tender["tenderPeriod"]
    period["startDate"] = None
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], token),
        {"data": {"tenderPeriod": period}},
    )
    result = response.json["data"]
    self.assertEqual(result["tenderPeriod"]["startDate"], tender["enquiryPeriod"]["endDate"])


def dateModified_tender(self):
    response = self.app.get("/tenders")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 0)

    response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    tender = response.json["data"]
    token = response.json["access"]["token"]
    dateModified = tender["dateModified"]

    response = self.app.get("/tenders/{}".format(tender["id"]))
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"]["dateModified"], dateModified)

    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], token), {"data": {"procurementMethodRationale": "Open"}}
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertNotEqual(response.json["data"]["dateModified"], dateModified)
    tender = response.json["data"]
    dateModified = tender["dateModified"]

    response = self.app.get("/tenders/{}".format(tender["id"]))
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"], tender)
    self.assertEqual(response.json["data"]["dateModified"], dateModified)


def tender_not_found(self):
    response = self.app.get("/tenders")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 0)

    response = self.app.get("/tenders/some_id", status=404)
    self.assertEqual(response.status, "404 Not Found")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(response.json["errors"], [{"description": "Not Found", "location": "url", "name": "tender_id"}])

    response = self.app.patch_json("/tenders/some_id", {"data": {}}, status=404)
    self.assertEqual(response.status, "404 Not Found")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(response.json["errors"], [{"description": "Not Found", "location": "url", "name": "tender_id"}])


def guarantee(self):
    data = deepcopy(self.initial_data)
    data["status"] = "draft"
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertNotIn("guarantee", response.json["data"])
    tender = response.json["data"]
    token = response.json["access"]["token"]

    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], token),
        {"data": {"guarantee": {"amount": 55, "currency": "UAH"}}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertIn("guarantee", response.json["data"])
    self.assertEqual(response.json["data"]["guarantee"]["amount"], 55)
    self.assertEqual(response.json["data"]["guarantee"]["currency"], "UAH")

    with mock.patch(
        "openprocurement.tender.core.procedure.state.tender_details.CRITERION_REQUIREMENT_STATUSES_FROM",
        get_now() - timedelta(days=1),
    ):
        if data["procurementMethodType"] in GUARANTEE_ALLOWED_TENDER_TYPES:
            test_tender_guarantee_criteria_modified = deepcopy(test_tender_guarantee_criteria)
            # FIXME: hack, should be lot criteria, rewrite for lot
            test_tender_guarantee_criteria_modified[0]["relatesTo"] = "tender"
            # (a copy: the criteria of the test data are shared)
            criteria = deepcopy(getattr(self, "default_criteria", None) or test_default_criteria)
            set_tender_criteria(criteria, tender["lots"], tender["items"])
            self.set_criteria_evidences_doc(criteria, tender["id"], token)
            self.app.post_json(
                "/tenders/{}/criteria?acc_token={}".format(tender["id"], token),
                {
                    "data": criteria,
                },
                status=201,
            )
            self.add_contract_proforma_doc(tender["id"], token)
            self.add_sign_doc(tender["id"], token)

            try:
                self.app.patch_json(
                    "/tenders/{}?acc_token={}".format(tender["id"], token),
                    {"data": {"status": "active.tendering"}},
                )
            except Exception:
                self.app.patch_json(
                    "/tenders/{}?acc_token={}".format(tender["id"], token),
                    {"data": {"status": "active.enquiries"}},
                )

    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], token),
        {"data": {"guarantee": {"amount": 55, "currency": "USD"}}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["guarantee"]["currency"], "USD")

    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], token),
        {"data": {"guarantee": {"amount": 100500, "currency": "USD"}}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertIn("guarantee", response.json["data"])
    self.assertEqual(response.json["data"]["guarantee"]["amount"], 100500)
    self.assertEqual(response.json["data"]["guarantee"]["currency"], "USD")

    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], token), {"data": {"guarantee": None}}
    )
    self.assertEqual(response.status, "200 OK")

    # WTF ???
    # self.assertIn("guarantee", response.json["data"])
    # self.assertEqual(response.json["data"]["guarantee"]["amount"], 100500)
    # self.assertEqual(response.json["data"]["guarantee"]["currency"], "USD")
    self.assertNotIn("guarantee", response.json["data"])

    data["guarantee"] = {"amount": 100, "currency": "USD"}
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertIn("guarantee", response.json["data"])
    self.assertEqual(response.json["data"]["guarantee"]["amount"], 100)
    self.assertEqual(response.json["data"]["guarantee"]["currency"], "USD")

    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], token),
        {"data": {"guarantee": {"valueAddedTaxIncluded": True, "amount": 100500, "currency": "USD"}}},
        status=422,
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(
        response.json["errors"][0],
        {"description": {"valueAddedTaxIncluded": "Rogue field"}, "location": "body", "name": "guarantee"},
    )


def tender_time_offset(self):
    # the tender is created in its virtual clock: the input periods are validated against real now + time_offset
    time_offset = timedelta(days=10)
    data = deepcopy(self.initial_data)
    data["procurementMethodDetails"] = f"quick, accelerator=1440, time_offset={int(time_offset.total_seconds())}"
    for period_name in ("enquiryPeriod", "tenderPeriod"):
        data[period_name]["endDate"] = (parse_date(data[period_name]["endDate"]) + time_offset).isoformat()
    real_now = get_now()
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    tender = response.json["data"]
    owner_token = response.json["access"]["token"]
    self.assertGreaterEqual(parse_date(tender["date"]), real_now + time_offset)
    self.assertGreaterEqual(parse_date(tender["enquiryPeriod"]["startDate"]), real_now + time_offset)
    # the root dateModified stays real (clients track the updates by it)
    self.assertLess(parse_date(tender["dateModified"]), real_now + time_offset)

    # the owner moves the clock forward in any status, the tender patch rules aren't applied
    self.tender_id = tender["id"]
    self.tender_token = owner_token
    self.set_status("active.auction")
    response = self.check_chronograph()  # set_status doesn't calculate next_check
    tender = response.json["data"]
    self.assertEqual(tender["status"], "active.auction")
    next_check = parse_date(tender["next_check"])

    response = self.app.patch_json(
        f"/tenders/{tender['id']}?acc_token={owner_token}",
        {"data": {"procurementMethodDetails": "time_offset=1728000, accelerator=1440, quick"}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(
        response.json["data"]["procurementMethodDetails"],
        "time_offset=1728000, accelerator=1440, quick",
    )
    self.assertEqual(response.json["data"]["status"], "active.auction")
    self.assertEqual(response.json["data"]["enquiryPeriod"], tender["enquiryPeriod"])
    self.assertEqual(response.json["data"]["tenderPeriod"], tender["tenderPeriod"])

    response = self.app.get(f"/tenders/{tender['id']}")
    self.assertEqual(response.json["data"]["procurementMethodDetails"], "time_offset=1728000, accelerator=1440, quick")
    # next_check is real (the chronograph service doesn't know the tender clock): it comes earlier by the delta
    self.assertEqual(
        parse_date(response.json["data"]["next_check"]),
        next_check - timedelta(seconds=1728000 - 864000),
    )

    # the clock can't be moved back
    response = self.app.patch_json(
        f"/tenders/{tender['id']}?acc_token={owner_token}",
        {"data": {"procurementMethodDetails": "quick, accelerator=1440, time_offset=864000"}},
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "procurementMethodDetails", "description": "time_offset can't be decreased"}],
    )

    # only the owner moves the clock
    response = self.app.patch_json(
        f"/tenders/{tender['id']}",
        {"data": {"procurementMethodDetails": "quick, accelerator=1440, time_offset=2592000"}},
        status=403,
    )
    self.assertEqual(response.status, "403 Forbidden")

    # other changes of procurementMethodDetails go the usual way (not allowed in active.auction)
    response = self.app.patch_json(
        f"/tenders/{tender['id']}?acc_token={owner_token}",
        {"data": {"procurementMethodDetails": "quick, accelerator=720, time_offset=2592000"}},
        status=403,
    )
    self.assertEqual(response.status, "403 Forbidden")

    # the tender is created at most 2 years ahead
    data = deepcopy(self.initial_data)
    data["procurementMethodDetails"] = "quick, accelerator=1440, time_offset=63072001"
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "procurementMethodDetails",
                "description": "time_offset can't be more than 63072000 (730 days) at the creation",
            }
        ],
    )

    # a negative time_offset starts the tender in the past: the input periods are validated in its clock
    time_offset = -timedelta(days=30)
    data = deepcopy(self.initial_data)
    set_tender_periods(data)  # from now: the time of the test has gone on with the tender above
    data["procurementMethodDetails"] = f"quick, accelerator=1440, time_offset={int(time_offset.total_seconds())}"
    for period_name in ("enquiryPeriod", "tenderPeriod"):
        for date_name in ("startDate", "endDate"):
            if data[period_name].get(date_name):
                data[period_name][date_name] = (parse_date(data[period_name][date_name]) + time_offset).isoformat()
    real_now = get_now()
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    tender = response.json["data"]
    owner_token = response.json["access"]["token"]
    self.assertGreaterEqual(parse_date(tender["date"]), real_now + time_offset)
    self.assertLess(parse_date(tender["date"]), real_now)
    self.assertLess(parse_date(tender["enquiryPeriod"]["endDate"]), real_now)
    # the root dateModified stays real
    self.assertGreaterEqual(parse_date(tender["dateModified"]), real_now)
    # dateCreated, tenderID and the revisions are real too: the tender isn't taken for an old one
    self.assertGreaterEqual(parse_date(tender["dateCreated"]), real_now)
    self.assertEqual(tender["tenderID"][3:13], parse_date(tender["dateCreated"]).date().isoformat())
    revision = self.mongodb.tenders.get(tender["id"])["revisions"][0]
    self.assertGreaterEqual(parse_date(revision["date"]), real_now)
    self.assertEqual(revision["time_offset"], int(time_offset.total_seconds()))
    # the tender creation date for the business rules is in the tender clock
    tender_created = get_first_revision_date(self.mongodb.tenders.get(tender["id"]))
    self.assertGreaterEqual(tender_created, real_now + time_offset)
    self.assertLess(tender_created, real_now)

    self.tender_id = tender["id"]
    self.tender_token = owner_token
    self.add_contract_proforma_doc(tender["id"], owner_token)
    self.add_sign_doc(tender["id"], owner_token)
    response = self.app.patch_json(
        f"/tenders/{tender['id']}?acc_token={owner_token}",
        {"data": {"status": "active.enquiries"}},
    )
    self.assertEqual(response.json["data"]["status"], "active.enquiries")
    tender = self.check_chronograph().json["data"]
    # next_check is real: the events of the tender in the past come later
    self.assertEqual(
        parse_date(tender["next_check"]),
        parse_date(tender["enquiryPeriod"]["endDate"]) - time_offset,
    )

    # the clock is moved forward from the past (to the real time too)
    response = self.app.post_json(
        f"/tenders/{tender['id']}/time_offset?acc_token={owner_token}",
        {"data": {"time_offset": -86400}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["time_offset"], -86400)
    response = self.app.post_json(
        f"/tenders/{tender['id']}/time_offset?acc_token={owner_token}",
        {"data": {"time_offset": 0}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["time_offset"], 0)
    response = self.app.get(f"/tenders/{tender['id']}")
    self.assertEqual(response.json["data"]["procurementMethodDetails"], "quick, accelerator=1440")

    # but not back to the past
    response = self.app.post_json(
        f"/tenders/{tender['id']}/time_offset?acc_token={owner_token}",
        {"data": {"time_offset": -60}},
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "time_offset", "description": "time_offset can't be decreased"}],
    )


def tender_time_offset_endpoint(self):
    data = deepcopy(self.initial_data)
    data["procurementMethodDetails"] = "quick, accelerator=1440"

    # procurementMethodDetails is the sandbox only field
    with mock.patch("openprocurement.tender.core.procedure.models.tender_base.SANDBOX_MODE", False):
        response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "procurementMethodDetails", "description": ["Rogue field"]}],
    )

    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    tender = response.json["data"]
    owner_token = response.json["access"]["token"]

    # the virtual clock is the sandbox only feature
    with mock.patch("openprocurement.api.procedure.state.time_offset.SANDBOX_MODE", False):
        error = [
            {"location": "body", "name": "data", "description": "Tender time offset is available only in the sandbox"}
        ]
        response = self.app.get(f"/tenders/{tender['id']}/time_offset", status=403)
        self.assertEqual(response.json["errors"], error)
        response = self.app.post_json(
            f"/tenders/{tender['id']}/time_offset?acc_token={owner_token}",
            {"data": {"time_offset": 3600}},
            status=403,
        )
        self.assertEqual(response.json["errors"], error)

    self.tender_id = tender["id"]
    self.tender_token = owner_token
    self.set_status("active.tendering")
    tender = self.check_chronograph().json["data"]  # set_status doesn't calculate next_check
    self.assertEqual(tender["status"], "active.tendering")
    next_check = parse_date(tender["next_check"])

    real_now = get_now()
    response = self.app.get(f"/tenders/{tender['id']}/time_offset")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["time_offset"], 0)
    self.assertGreaterEqual(parse_date(response.json["data"]["now"]), real_now)

    # the offset in seconds
    response = self.app.post_json(
        f"/tenders/{tender['id']}/time_offset?acc_token={owner_token}",
        {"data": {"time_offset": 3600}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["time_offset"], 3600)
    self.assertGreaterEqual(parse_date(response.json["data"]["now"]), real_now + timedelta(hours=1))

    response = self.app.get(f"/tenders/{tender['id']}")
    self.assertEqual(response.json["data"]["procurementMethodDetails"], "quick, accelerator=1440, time_offset=3600")
    # the billing gets the virtual clock of the tender: its dates are shifted from the real time
    with change_auth(self.app, ("Basic", ("administrator", ""))):
        billing_response = self.app.get(f"/tenders/{tender['id']}/billing")
    billing_tender = billing_response.json["data"]
    self.assertEqual(billing_tender["procurementMethodDetails"], "quick, accelerator=1440, time_offset=3600")
    # next_check is real: it comes earlier by the offset
    self.assertEqual(parse_date(response.json["data"]["next_check"]), next_check - timedelta(hours=1))
    # the root dateModified stays real (clients track the updates by it)
    self.assertGreaterEqual(parse_date(response.json["data"]["dateModified"]), real_now)
    self.assertLess(parse_date(response.json["data"]["dateModified"]), real_now + timedelta(hours=1))
    self.assertEqual(response.json["data"]["tenderPeriod"], tender["tenderPeriod"])

    # the date the tender should live at: the offset is calculated from the real time
    target = get_now() + timedelta(days=2)
    response = self.app.post_json(
        f"/tenders/{tender['id']}/time_offset?acc_token={owner_token}",
        {"data": {"now": target.isoformat()}},
    )
    self.assertEqual(response.status, "200 OK")
    time_offset = response.json["data"]["time_offset"]
    self.assertGreaterEqual(time_offset, 2 * 24 * 3600)
    self.assertLess(time_offset, 2 * 24 * 3600 + 60)
    self.assertGreaterEqual(parse_date(response.json["data"]["now"]), target)

    response = self.app.get(f"/tenders/{tender['id']}")
    self.assertEqual(
        response.json["data"]["procurementMethodDetails"],
        f"quick, accelerator=1440, time_offset={time_offset}",
    )

    # the clock can't be moved back
    response = self.app.post_json(
        f"/tenders/{tender['id']}/time_offset?acc_token={owner_token}",
        {"data": {"now": get_now().isoformat()}},
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "now", "description": "time_offset can't be decreased"}],
    )
    response = self.app.post_json(
        f"/tenders/{tender['id']}/time_offset?acc_token={owner_token}",
        {"data": {"time_offset": 3600}},
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "time_offset", "description": "time_offset can't be decreased"}],
    )

    # one of time_offset and now
    response = self.app.post_json(
        f"/tenders/{tender['id']}/time_offset?acc_token={owner_token}",
        {"data": {}},
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "time_offset", "description": ["time_offset or now is required"]}],
    )
    response = self.app.post_json(
        f"/tenders/{tender['id']}/time_offset?acc_token={owner_token}",
        {"data": {"time_offset": 2592000, "now": target.isoformat()}},
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "now", "description": ["time_offset and now can't be used together"]}],
    )

    # only the owner moves the clock
    response = self.app.post_json(
        f"/tenders/{tender['id']}/time_offset",
        {"data": {"time_offset": 2592000}},
        status=403,
    )
    self.assertEqual(response.status, "403 Forbidden")


def patch_not_author(self):
    data = dict(self.initial_data)
    data["documents"] = [
        {  # pass documents with the tender post request
            "title": "name.doc",
            "url": self.generate_docservice_url(),
            "hash": "md5:" + "0" * 32,
            "format": "application/msword",
        }
    ]
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    tender = response.json["data"]
    owner_token = response.json["access"]["token"]

    document = tender["documents"][0]
    self.assertEqual(document["author"], "tender_owner")  # TODO: add author here

    response = self.app.patch_json(
        "/tenders/{}/documents/{}?acc_token={}".format(tender["id"], document["id"], owner_token),
        {"data": {"description": "document description"}},
    )
    self.assertEqual("document description", response.json["data"]["description"])

    with change_auth(self.app, ("Basic", ("bot", "bot"))):
        self.app.patch_json(
            "/tenders/{}/documents/{}".format(tender["id"], document["id"]),
            {"data": {"description": "bot description"}},
            status=403,
        )

    response = self.app.post_json(
        "/tenders/{}/documents?acc_token={}".format(tender["id"], owner_token),
        {
            "data": {
                "title": "name.doc",
                "url": self.generate_docservice_url(),
                "hash": "md5:" + "0" * 32,
                "format": "application/msword",
            }
        },
    )
    self.assertEqual(response.json["data"]["author"], "tender_owner")

    with change_auth(self.app, ("Basic", ("bot", "bot"))):
        response = self.app.post_json(
            "/tenders/{}/documents".format(tender["id"]),
            {
                "data": {
                    "title": "name.doc",
                    "url": self.generate_docservice_url(),
                    "hash": "md5:" + "0" * 32,
                    "format": "application/msword",
                }
            },
        )
        self.assertEqual(response.status, "201 Created")
        self.assertEqual(response.json["data"]["author"], "bots")
        doc_id = response.json["data"]["id"]
        self.assertIn(doc_id, response.headers["Location"])

    response = self.app.patch_json(
        "/tenders/{}/documents/{}?acc_token={}".format(tender["id"], doc_id, owner_token),
        {"data": {"description": "document description"}},
        status=403,
    )
    self.assertEqual(response.status, "403 Forbidden")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["errors"][0]["description"], "Can update document only author")


# TenderProcessTest


def invalid_tender_conditions(self):
    self.app.authorization = ("Basic", ("broker", ""))
    # empty tenders listing
    response = self.app.get("/tenders")
    self.assertEqual(response.json["data"], [])
    # create tender
    response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
    tender_id = self.tender_id = response.json["data"]["id"]
    owner_token = self.tender_token = response.json["access"]["token"]
    # switch to active.tendering
    self.set_status(self.primary_tender_status)

    # cancellation
    cancellation = deepcopy(test_tender_below_cancellation)
    cancellation.update({"reason": "invalid conditions", "status": "active"})
    response = self.app.post_json(
        "/tenders/{}/cancellations?acc_token={}".format(tender_id, owner_token),
        {"data": cancellation},
    )
    cancellation_id = response.json["data"]["id"]

    activate_cancellation_after_2020_04_19(self, cancellation_id)

    # check status
    response = self.app.get("/tenders/{}".format(self.tender_id))
    self.assertEqual(response.json["data"]["status"], "cancelled")


def one_valid_bid_tender(self):
    self.app.authorization = ("Basic", ("broker", ""))
    # empty tenders listing
    response = self.app.get("/tenders")
    self.assertEqual(response.json["data"], [])
    # create tender
    response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
    tender_id = self.tender_id = response.json["data"]["id"]
    owner_token = self.tender_token = response.json["access"]["token"]
    # switch to active.tendering
    self.set_status("active.tendering")
    # create bid
    self.app.authorization = ("Basic", ("broker", ""))
    bid_data = {"tenderers": [test_tender_below_supplier], "value": {"amount": 500}}
    _, bid_token = self.create_bid(self.tender_id, bid_data)
    # the tender period ends: the lot with one bid goes to the qualification without the auction
    self.set_status("active.tendering", startend="end")
    response = self.check_chronograph()
    self.assertEqual(response.json["data"]["status"], "active.qualification")
    self.assertNotIn("startDate", response.json["data"]["lots"][0].get("auctionPeriod", {}))
    # get awards
    self.app.authorization = ("Basic", ("broker", ""))
    response = self.app.get("/tenders/{}/awards?acc_token={}".format(tender_id, owner_token))
    # get pending award
    award_id = [i["id"] for i in response.json["data"] if i["status"] == "pending"][0]
    award_date = [i["date"] for i in response.json["data"] if i["status"] == "pending"][0]
    # set award as active
    self.add_sign_doc(self.tender_id, self.tender_token, docs_url=f"/awards/{award_id}/documents")
    response = self.app.patch_json(
        "/tenders/{}/awards/{}?acc_token={}".format(tender_id, award_id, owner_token),
        {"data": {"status": "active", "qualified": True}},
    )
    self.assertNotEqual(response.json["data"]["date"], award_date)

    # get contract id
    contract = get_contract_data(self, tender_id)
    contract_id = contract["id"]
    contract_value = deepcopy(contract["value"])
    # after the stand still period
    self.travel_to(parse_date(response.json["data"]["complaintPeriod"]["endDate"]) + timedelta(seconds=1))
    # sign contract
    self.app.authorization = ("Basic", ("broker", ""))
    contract_value["valueAddedTaxIncluded"] = False
    activate_contract(self, tender_id, contract_id, owner_token, bid_token)
    # check status
    self.app.authorization = ("Basic", ("broker", ""))
    response = self.app.get("/tenders/{}".format(tender_id))
    self.assertEqual(response.json["data"]["status"], "complete")


def one_invalid_bid_tender(self):
    self.app.authorization = ("Basic", ("broker", ""))
    # empty tenders listing
    response = self.app.get("/tenders")
    self.assertEqual(response.json["data"], [])
    # create tender
    response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
    tender_id = self.tender_id = response.json["data"]["id"]
    owner_token = self.tender_token = response.json["access"]["token"]
    # switch to active.tendering
    self.set_status("active.tendering")
    # create bid
    self.app.authorization = ("Basic", ("broker", ""))
    bid_data = {"tenderers": [test_tender_below_supplier], "value": {"amount": 500}}
    self.create_bid(self.tender_id, bid_data)
    # switch to active.qualification
    self.set_status("active.tendering", startend="end")
    response = self.check_chronograph()
    # get awards
    self.app.authorization = ("Basic", ("broker", ""))
    response = self.app.get("/tenders/{}/awards?acc_token={}".format(tender_id, owner_token))
    # get pending award
    award_id = [i["id"] for i in response.json["data"] if i["status"] == "pending"][0]
    # set award as unsuccessful
    self.app.patch_json(
        "/tenders/{}/awards/{}?acc_token={}".format(tender_id, award_id, owner_token),
        {"data": self.get_rejection_data({"status": "unsuccessful", "qualified": False})},
    )
    # time travel
    self.end_awards_complaint_periods(self.tender_id)
    # set tender status after stand slill period
    response = self.check_chronograph()
    # check status
    self.app.authorization = ("Basic", ("broker", ""))
    response = self.app.get("/tenders/{}".format(tender_id))
    self.assertEqual(response.json["data"]["status"], "unsuccessful")


def first_bid_tender(self):
    self.app.authorization = ("Basic", ("broker", ""))
    # empty tenders listing
    response = self.app.get("/tenders")
    self.assertEqual(response.json["data"], [])
    # create tender
    response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
    tender_id = self.tender_id = response.json["data"]["id"]
    owner_token = self.tender_token = response.json["access"]["token"]
    # switch to active.tendering
    self.set_status("active.tendering")
    # create bid
    self.app.authorization = ("Basic", ("broker", ""))
    bid_data = {"tenderers": [test_tender_below_supplier], "value": {"amount": 450}}
    bid, bid_token = self.create_bid(self.tender_id, bid_data)
    bid_id = bid["id"]
    # create second bid
    self.app.authorization = ("Basic", ("broker", ""))
    bid_data = {"tenderers": [test_tender_below_supplier], "value": {"amount": 475}}
    set_bid_items(self, bid_data)
    _, bid2_token = self.create_bid(self.tender_id, bid_data)
    # switch to active.auction
    self.set_status("active.auction")

    # get auction info
    self.app.authorization = ("Basic", ("auction", ""))
    response = self.app.get("/tenders/{}/auction".format(tender_id))
    auction_bids_data = response.json["data"]["bids"]
    lot_id = response.json["data"]["lots"][0]["id"]
    # posting auction urls
    self.app.patch_json(
        "/tenders/{}/auction/{}".format(self.tender_id, lot_id),
        {
            "data": {
                "lots": [{"id": lot_id, "auctionUrl": "https://tender.auction.url"}],
                "bids": [
                    {
                        "id": i["id"],
                        "lotValues": [
                            {"participationUrl": "https://tender.auction.url/for_bid/{}".format(i["id"])}
                            for _ in i["lotValues"]
                        ],
                    }
                    for i in auction_bids_data
                ],
            }
        },
    )
    # view bid participationUrl
    self.app.authorization = ("Basic", ("broker", ""))
    response = self.app.get("/tenders/{}/bids/{}?acc_token={}".format(tender_id, bid_id, bid_token))
    self.assertEqual(
        response.json["data"]["lotValues"][0]["participationUrl"],
        "https://tender.auction.url/for_bid/{}".format(bid_id),
    )

    # posting auction results
    self.app.authorization = ("Basic", ("auction", ""))
    self.app.post_json(
        "/tenders/{}/auction/{}".format(self.tender_id, lot_id),
        {
            "data": {
                "bids": [
                    {"id": b["id"], "lotValues": [{"value": v["value"]} for v in b["lotValues"]]}
                    for b in auction_bids_data
                ]
            }
        },
    )
    # get awards
    self.app.authorization = ("Basic", ("broker", ""))
    response = self.app.get("/tenders/{}/awards?acc_token={}".format(tender_id, owner_token))
    # get pending award
    award_id = [i["id"] for i in response.json["data"] if i["status"] == "pending"][0]
    # set award as unsuccessful
    self.app.patch_json(
        "/tenders/{}/awards/{}?acc_token={}".format(tender_id, award_id, owner_token),
        {"data": self.get_rejection_data({"status": "unsuccessful", "qualified": False})},
    )
    # get awards
    self.app.authorization = ("Basic", ("broker", ""))
    response = self.app.get("/tenders/{}/awards?acc_token={}".format(tender_id, owner_token))
    # get pending award
    award2_id = [i["id"] for i in response.json["data"] if i["status"] == "pending"][0]
    self.assertNotEqual(award_id, award2_id)
    # create first award complaint
    self.app.authorization = ("Basic", ("broker", ""))
    response = self.app.post_json(
        "/tenders/{}/awards/{}/complaints?acc_token={}".format(tender_id, award_id, bid_token),
        {"data": test_tender_below_claim},
    )
    complaint_id = response.json["data"]["id"]
    complaint_owner_token = response.json["access"]["token"]
    # create first award complaint #2
    self.app.post_json(
        "/tenders/{}/awards/{}/complaints?acc_token={}".format(tender_id, award_id, bid_token),
        {"data": test_tender_below_draft_claim},
    )
    # answering claim
    self.app.patch_json(
        "/tenders/{}/awards/{}/complaints/{}?acc_token={}".format(tender_id, award_id, complaint_id, owner_token),
        {"data": {"status": "answered", "resolutionType": "resolved", "resolution": "resolution text " * 2}},
    )
    # satisfying resolution
    self.app.patch_json(
        "/tenders/{}/awards/{}/complaints/{}?acc_token={}".format(
            tender_id, award_id, complaint_id, complaint_owner_token
        ),
        {"data": {"satisfied": True, "status": "resolved"}},
    )
    # get awards
    self.app.authorization = ("Basic", ("broker", ""))
    response = self.app.get("/tenders/{}/awards?acc_token={}".format(tender_id, owner_token))
    # get pending award
    award_id = [i["id"] for i in response.json["data"] if i["status"] == "pending"][0]
    # set award as active
    self.app.patch_json(
        "/tenders/{}/awards/{}?acc_token={}".format(tender_id, award_id, owner_token),
        {"data": {"status": "active", "qualified": True}},
    )
    # get contract id
    contract = get_contract_data(self, tender_id)
    contract_id = contract["id"]
    contract_value = deepcopy(contract["value"])
    # after stand slill period
    self.app.authorization = ("Basic", ("chronograph", ""))
    self.set_status("active.awarded", startend="end")
    # sign contract
    self.app.authorization = ("Basic", ("broker", ""))
    contract_value["valueAddedTaxIncluded"] = False
    activate_contract(self, tender_id, contract_id, owner_token, bid2_token)
    # check status
    self.app.authorization = ("Basic", ("broker", ""))
    response = self.app.get("/tenders/{}".format(tender_id))
    self.assertEqual(response.json["data"]["status"], "complete")


def lost_contract_for_active_award(self):
    self.app.authorization = ("Basic", ("broker", ""))
    # create tender
    response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
    tender_id = self.tender_id = response.json["data"]["id"]
    owner_token = self.tender_token = response.json["access"]["token"]

    items = response.json["data"]["items"]
    second_item = deepcopy(items[0])
    second_item["id"] = uuid4().hex
    second_item["description"] = "телевізори"
    second_item["quantity"] = 0
    items.append(second_item)
    self.app.patch_json(f"/tenders/{tender_id}?acc_token={owner_token}", {"data": {"items": items}})
    # switch to active.tendering
    self.set_status("active.tendering")
    # create bid
    self.app.authorization = ("Basic", ("broker", ""))
    bid_data = {"tenderers": [test_tender_below_supplier], "value": {"amount": 500}}
    set_bid_items(self, bid_data, items)
    print(bid_data)
    _, bid_token = self.create_bid(self.tender_id, bid_data)
    # switch to active.qualification
    self.set_status("active.tendering", startend="end")
    response = self.check_chronograph()
    # get awards
    self.app.authorization = ("Basic", ("broker", ""))
    response = self.app.get("/tenders/{}/awards?acc_token={}".format(tender_id, owner_token))
    # get pending award
    award_id = [i["id"] for i in response.json["data"] if i["status"] == "pending"][0]
    # set award as active
    self.app.patch_json(
        "/tenders/{}/awards/{}?acc_token={}".format(tender_id, award_id, owner_token),
        {"data": {"status": "active", "qualified": True}},
    )
    # TBH, doesn't look like a case
    # lost contract
    # tender = self.mongodb.tenders.get(tender_id)
    # del tender["contracts"]
    # self.mongodb.tenders.save(tender)
    # # check tender
    # response = self.app.get("/tenders/{}".format(tender_id))
    # self.assertEqual(response.json["data"]["status"], "active.awarded")
    # self.assertNotIn("contracts", response.json["data"])
    # self.assertIn("next_check", response.json["data"])
    # create lost contract
    response = self.check_chronograph()
    self.assertEqual(response.json["data"]["status"], "active.awarded")
    self.assertIn("contracts", response.json["data"])
    self.assertNotIn("next_check", response.json["data"])
    contract = get_contract_data(self, tender_id)
    contract_id = contract["id"]
    contract_value = deepcopy(contract["value"])
    # time travel
    self.end_awards_complaint_periods(self.tender_id)
    # sign contract
    self.app.authorization = ("Basic", ("broker", ""))
    activate_contract(self, tender_id, contract_id, owner_token, bid_token)
    # check status
    self.app.authorization = ("Basic", ("broker", ""))
    response = self.app.get("/tenders/{}".format(tender_id))
    self.assertEqual(response.json["data"]["status"], "complete")

    response = self.app.get("/contracts/{}".format(contract_id))
    self.assertEqual(len(response.json["data"]["items"]), 1)  # item with quantity 0 not in contract


def tender_with_main_procurement_category(self):
    data = deepcopy(self.initial_data)

    # test fail creation
    data["mainProcurementCategory"] = "whiskey,tango,foxtrot"
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "mainProcurementCategory",
                "description": ["Value must be one of ['goods', 'services', 'works']."],
            }
        ],
    )

    # test success creation
    data["mainProcurementCategory"] = "goods"
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertIn("mainProcurementCategory", response.json["data"])
    self.assertEqual(response.json["data"]["mainProcurementCategory"], "goods")

    tender = response.json["data"]
    token = self.tender_token = response.json["access"]["token"]
    self.tender_id = tender["id"]

    # test success update tender in active.enquiries status
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], token),
        {"data": {"mainProcurementCategory": "services"}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertIn("mainProcurementCategory", response.json["data"])
    self.assertEqual(response.json["data"]["mainProcurementCategory"], "services")

    # test fail mainProcurementCategory in active.tendering status
    self.set_status("active.tendering")
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], token),
        {"data": {"mainProcurementCategory": "works"}},
        status=403,
    )
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "data",
                "description": "Can't update tender in current (active.tendering) status",
            }
        ],
    )


def tender_finance_milestones(self):
    data = deepcopy(self.initial_data)

    # test creation
    data["milestones"] = [
        {
            "id": "a" * 32,
            "title": "signingTheContract",
            "type": "delivery",
            "duration": {"days": 2, "type": "calendar"},
            "sequenceNumber": 1,
            "code": "standard",
            "percentage": 100,
        },
        {
            "id": "b" * 32,
            "title": "signingTheContract",
            "code": "prepayment",
            "type": "financing",
            "duration": {"days": 2, "type": "calendar"},
            "sequenceNumber": 2,
            "percentage": 100,
        },
    ]
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    tender = response.json["data"]
    self.assertIn("milestones", tender)
    self.assertEqual(len(tender["milestones"]), 2)
    for milestone in tender["milestones"]:
        self.assertEqual(
            set(milestone.keys()), {"id", "code", "duration", "percentage", "type", "sequenceNumber", "title"}
        )
    self.assertEqual(data["milestones"][0]["id"], tender["milestones"][0]["id"])
    token = self.tender_token = response.json["access"]["token"]
    self.tender_id = tender["id"]

    # test success update tender in active.enquiries status
    new_title = "endDateOfTheReportingPeriod"
    patch_milestones = deepcopy(tender["milestones"])
    patch_milestones[1]["title"] = new_title
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], token), {"data": {"milestones": patch_milestones}}
    )
    self.assertEqual(response.status, "200 OK")
    self.assertIn("milestones", response.json["data"])
    milestones = response.json["data"]["milestones"]
    self.assertEqual(len(milestones), 2)
    self.assertEqual(milestones[0]["title"], tender["milestones"][0]["title"])
    self.assertEqual(milestones[1]["title"], new_title)

    # test fail update milestones in active.tendering status
    self.set_status("active.tendering")
    patch_milestones[0]["title"] = new_title
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], token),
        {"data": {"milestones": patch_milestones}},
        status=403,
    )
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "data",
                "description": "Can't update tender in current (active.tendering) status",
            }
        ],
    )


def tender_milestones_required(self):
    data = deepcopy(self.initial_data)
    data["milestones"] = []

    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "milestones",
                "description": ["Tender should contain at least one milestone"],
            }
        ],
    )


def tender_milestones_not_required(self):
    data = deepcopy(self.initial_data)
    data["milestones"] = []

    self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=201)


def patch_tender_lots_none(self):
    data = deepcopy(self.initial_data)

    set_tender_lots(data, self.test_lots_data)

    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.tender_id = response.json["data"]["id"]
    self.token_token = response.json["access"]["token"]

    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(self.tender_id, self.token_token), {"data": {"lots": [None]}}, status=422
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(
        response.json,
        {
            "status": "error",
            "errors": [{"location": "body", "name": "lots", "description": [["This field is required."]]}],
        },
    )


def tender_token_invalid(self):
    response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.tender_id = response.json["data"]["id"]

    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(self.tender_id, "fake token"), {"data": {}}, status=403
    )
    self.assertEqual(response.status, "403 Forbidden")
    self.assertEqual(response.json["errors"], [{"description": "Forbidden", "location": "url", "name": "permission"}])

    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(self.tender_id, "токен з кирилицею"), {"data": {}}, status=422
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "UnicodeEncodeError",
                "description": "'latin-1' codec can't encode characters in position 10-14: ordinal not in range(256)",
            }
        ],
    )


def tender_item_related_lot_validation(self):
    data = deepcopy(self.initial_data)
    del data["lots"]
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "milestones", "description": ["relatedLot should be one of the lots."]}],
    )

    for milestone in data["milestones"]:
        milestone.pop("relatedLot", None)
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "items",
                "description": [{"relatedLot": ["relatedLot should be one of lots"]}],
            }
        ],
    )


def tender_lot_minimalstep_validation(self):
    data = deepcopy(self.initial_data)
    # invalid minimalStep validated on lots level
    test_lots_data = deepcopy(self.test_lots_data)
    test_lots_data.append(
        {
            "title": "invalid lot title",
            "title_en": "invalid lot title en",
            "description": "invalid lot description",
            "value": {"amount": 500},
            "minimalStep": {"amount": 35},
        }
    )
    set_tender_lots(data, test_lots_data)
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": "Minimal step value must be between 0.5% and 3% of value (with 2 digits precision).",
                "location": "body",
                "name": "data",
            }
        ],
    )
    with mock.patch(
        "openprocurement.tender.core.procedure.state.tender_details.MINIMAL_STEP_VALIDATION_FROM",
        calculate_date(get_now(), timedelta(days=1)),
    ):
        response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=201)
        self.assertEqual(response.status, "201 Created")

    # valid minimalStep on lots level
    test_lots_data[1]["minimalStep"]["amount"] = 15
    set_tender_lots(data, test_lots_data)

    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.json["data"]["value"]["amount"], 1000.0)
    self.assertEqual(response.json["data"]["lots"][1]["minimalStep"]["amount"], 15.0)


def patch_tender_minimalstep_validation(self):
    data = deepcopy(self.initial_data)
    lots = deepcopy(self.test_lots_data)
    lots.append(
        {
            "title": "invalid lot title",
            "title_en": "invalid lot title en",
            "description": "invalid lot description",
            "value": {"amount": 500},
            "minimalStep": {"amount": 15},
        }
    )
    set_tender_lots(data, lots)

    # tender created before MINIMAL_STEP_VALIDATION_FROM
    with mock.patch(
        "openprocurement.tender.core.procedure.state.tender_details.MINIMAL_STEP_VALIDATION_FROM",
        calculate_date(get_now(), timedelta(days=1)),
    ):
        response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
        self.tender_id = response.json["data"]["id"]
        self.token_token = response.json["access"]["token"]

        lots = deepcopy(response.json["data"]["lots"])
        lots[0]["minimalStep"]["amount"] = 123
        for lot in lots:
            lot.pop("auctionPeriod", None)
        response = self.app.patch_json(
            "/tenders/{}?acc_token={}".format(self.tender_id, self.token_token), {"data": {"lots": lots}}, status=200
        )
        self.assertEqual(response.status, "200 OK")

    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.tender_id = response.json["data"]["id"]
    self.token_token = response.json["access"]["token"]

    lots[0]["minimalStep"]["amount"] = 123
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(self.tender_id, self.token_token), {"data": {"lots": lots}}, status=422
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": "Minimal step value must be between 0.5% and 3% of value (with 2 digits precision).",
                "location": "body",
                "name": "data",
            }
        ],
    )

    lots[0]["minimalStep"]["amount"] = 15
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(self.tender_id, self.token_token), {"data": {"lots": lots}}, status=200
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")


@mock.patch(
    "openprocurement.tender.core.procedure.state.tender_details.get_criteria_rules",
    mock.Mock(return_value={}),
)
def patch_item_with_zero_quantity(self):
    self.create_tender()
    response = self.app.get("/tenders/{}".format(self.tender_id))
    tender = response.json["data"]
    item = tender["items"][0]
    item["quantity"] = 0
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(self.tender_id, self.tender_token), {"data": {"items": [item]}}, status=422
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "items",
                "description": "At least one item should be with not empty quantity for each lot",
            }
        ],
    )
    # add second item than in first one update quantity to 0
    item_2 = deepcopy(item)
    item_2["quantity"] = 5
    item_2.pop("id")
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(self.tender_id, self.tender_token), {"data": {"items": [item, item_2]}}
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"]["items"][0]["quantity"], 0)
    item = response.json["data"]["items"][0]
    item["quantity"] = 5
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(self.tender_id, self.tender_token), {"data": {"items": [item]}}
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"]["items"][0]["quantity"], 5)
    criteria = deepcopy(test_default_criteria)
    criteria[0]["relatesTo"] = "item"
    criteria[0]["relatedItem"] = item["id"]
    set_tender_criteria(criteria, tender["lots"], tender["items"])
    add_criteria(self, criteria=criteria)
    item["quantity"] = 0
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(self.tender_id, self.tender_token), {"data": {"items": [item]}}, status=403
    )
    self.assertEqual(response.status, "403 Forbidden")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": "Can't set to 0 quantity of {} item while related criterion "
                "has active requirements".format(item["id"]),
                "location": "body",
                "name": "data",
            }
        ],
    )


def patch_items_related_buyer_id(self):
    # create tender with two buyers
    data = deepcopy(self.initial_data)
    test_buyer1 = deepcopy(test_tender_below_buyer)
    test_buyer2 = deepcopy(test_tender_below_buyer)
    test_buyer2["name"] = "Управління міжнародних справ"
    test_buyer2["identifier"]["id"] = "00055555"

    data["procuringEntity"]["kind"] = ProcuringEntityKind.CENTRAL
    data["status"] = "draft"
    data["buyers"] = [
        test_buyer1,
        test_buyer2,
    ]

    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"]["status"], "draft")

    tender = response.json["data"]

    tender_id = response.json["data"]["id"]
    tender_token = response.json["access"]["token"]

    buyer1_id = response.json["data"]["buyers"][0]["id"]
    buyer2_id = response.json["data"]["buyers"][1]["id"]

    self.assertEqual(len(response.json["data"]["buyers"]), 2)
    self.assertEqual(len(response.json["data"]["items"]), 1)

    if tender["procurementMethodType"] != "priceQuotation":
        add_criteria(self, tender_id, tender_token)

    patch_request_path = "/tenders/{}?acc_token={}".format(tender_id, tender_token)

    response = self.app.patch_json(patch_request_path, {"data": {"status": self.primary_tender_status}}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(
        response.json["errors"],
        [{"description": [{"relatedBuyer": ["This field is required."]}], "location": "body", "name": "items"}],
    )
    items = deepcopy(tender["items"])
    items[0]["relatedBuyer"] = buyer1_id
    response = self.app.patch_json(
        patch_request_path,
        {"data": {"items": items}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["items"][0]["relatedBuyer"], buyer1_id)

    self.add_contract_proforma_doc(tender_id, tender_token)
    self.add_sign_doc(tender_id, tender_token)

    response = self.app.patch_json(patch_request_path, {"data": {"status": self.primary_tender_status}})
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    tender = response.json["data"]
    self.assertEqual(tender["status"], self.primary_tender_status)

    if tender["procurementMethodType"] == "priceQuotation":
        return

    # adding new unassigned items
    second_item = deepcopy(self.initial_data["items"][0])
    second_item["id"] = uuid4().hex
    second_item["description"] = "телевізори"
    third_item = deepcopy(self.initial_data["items"][0])
    third_item["id"] = uuid4().hex
    third_item["description"] = "ноутбуки"

    if self.agreement_id:
        agreement = self.mongodb.agreements.get(self.agreement_id)
        if "items" in agreement:
            agreement["items"] = [items[0], second_item, third_item]
        self.mongodb.agreements.save(agreement)

    response = self.app.patch_json(
        patch_request_path, {"data": {"items": [items[0], second_item, third_item]}}, status=422
    )

    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertIn("errors", response.json)
    self.assertEqual(
        response.json["errors"],
        [{"description": [{"relatedBuyer": ["This field is required."]}], "location": "body", "name": "items"}],
    )

    # assign items
    second_item["relatedBuyer"] = buyer2_id
    third_item["relatedBuyer"] = buyer2_id

    response = self.app.patch_json(
        patch_request_path,
        {"data": {"items": [items[0], second_item, third_item]}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["items"][1]["relatedBuyer"], buyer2_id)
    self.assertEqual(response.json["data"]["items"][2]["relatedBuyer"], buyer2_id)

    self.assertEqual(response.json["data"]["items"][1]["description"], "телевізори")
    self.assertEqual(response.json["data"]["items"][2]["description"], "ноутбуки")
    self.assertEqual(len(response.json["data"]["items"]), 3)


def tender_with_guarantee_multilot(self):
    data = deepcopy(self.initial_data)
    data["status"] = "draft"
    lots = deepcopy(self.test_lots_data)
    lots.append(
        {
            "title": "invalid lot title",
            "title_en": "invalid lot title en",
            "description": "invalid lot description",
            "value": {"amount": 500},
            "minimalStep": {"amount": 15},
        }
    )
    set_tender_lots(data, lots)

    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    tender = response.json["data"]
    self.tender_id = response.json["data"]["id"]
    self.tender_token = response.json["access"]["token"]

    related_lot_id = response.json["data"]["lots"][0]["id"]

    # (a copy: the criteria of the test data are shared)
    criteria = deepcopy(getattr(self, "default_criteria", None) or test_default_criteria)
    criteria.extend(test_tender_guarantee_criteria)
    criteria = deepcopy(criteria)
    set_tender_criteria(criteria, tender["lots"], tender["items"])

    for criterion in criteria:
        if criterion["classification"]["id"] == "CRITERION.OTHER.BID.GUARANTEE":
            criterion["relatesTo"] = "lot"
            criterion["relatedItem"] = related_lot_id

    criteria.extend(build_missing_lot_criteria(criteria, tender["lots"]))

    self.set_criteria_evidences_doc(criteria)
    self.app.post_json(
        "/tenders/{}/criteria?acc_token={}".format(self.tender_id, self.tender_token),
        {
            "data": criteria,
        },
        status=201,
    )
    self.add_contract_proforma_doc(self.tender_id, self.tender_token)
    self.add_sign_doc(self.tender_id, self.tender_token)

    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(self.tender_id, self.tender_token),
        {"data": {"status": "active.tendering"}},
        status=403,
    )
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "data",
                "description": "Should be specified 'guarantee.amount' more than 0 to lot for CRITERION.OTHER.BID.GUARANTEE",
            }
        ],
    )

    self.app.patch_json(
        "/tenders/{}/lots/{}?acc_token={}".format(self.tender_id, related_lot_id, self.tender_token),
        {"data": {"guarantee": {"amount": 1, "currency": "UAH"}}},
        status=200,
    )
    self.app.patch_json(
        "/tenders/{}?acc_token={}".format(self.tender_id, self.tender_token),
        {"data": {"status": "active.tendering"}},
        status=200,
    )


def activate_bid_guarantee_multilot(self):
    data = deepcopy(self.initial_data)
    data["status"] = "draft"
    lots = deepcopy(self.test_lots_data)
    lots.append(
        {
            "title": "invalid lot title",
            "title_en": "invalid lot title en",
            "description": "invalid lot description",
            "value": {"amount": 500},
            "minimalStep": {"amount": 15},
            "guarantee": {"amount": 1, "currency": "UAH"},
        }
    )
    set_tender_lots(data, lots)

    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    tender = response.json["data"]
    self.tender_id = response.json["data"]["id"]
    bid_token = self.tender_token = response.json["access"]["token"]
    lots = response.json["data"]["lots"]

    related_lot_id = response.json["data"]["lots"][1]["id"]

    # (a copy: the criteria of the test data are shared)
    criteria = deepcopy(getattr(self, "default_criteria", None) or test_default_criteria)
    criteria.extend(test_tender_guarantee_criteria)
    criteria.extend(test_contract_guarantee_criteria)
    criteria = deepcopy(criteria)
    set_tender_criteria(criteria, tender["lots"], tender["items"])

    for criterion in criteria:
        if criterion["classification"]["id"] == "CRITERION.OTHER.BID.GUARANTEE":
            criterion["relatesTo"] = "lot"
            criterion["relatedItem"] = related_lot_id
        if criterion["classification"]["id"] == "CRITERION.OTHER.CONTRACT.GUARANTEE":
            criterion["relatesTo"] = "lot"
            criterion["relatedItem"] = related_lot_id

    criteria.extend(build_missing_lot_criteria(criteria, tender["lots"]))

    self.set_criteria_evidences_doc(criteria)
    self.app.post_json(
        "/tenders/{}/criteria?acc_token={}".format(self.tender_id, self.tender_token),
        {
            "data": criteria,
        },
        status=201,
    )
    self.add_contract_proforma_doc(self.tender_id, self.tender_token)
    self.add_sign_doc(self.tender_id, self.tender_token)
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(self.tender_id, self.tender_token),
        {"data": {"status": "active.tendering"}},
        status=200,
    )
    tender = response.json["data"]

    bid = deepcopy(self.test_bids_data)[0]
    set_bid_lotvalues(bid, lots)
    bid["status"] = "draft"  # (the responses are posted later)
    set_bid_items(self, bid, tender["items"])
    response = self.app.post_json("/tenders/{}/bids".format(self.tender_id), {"data": bid})
    bid_id = response.json["data"]["id"]
    bid_token = response.json["access"]["token"]

    response = self.app.get("/tenders/{}/criteria".format(self.tender_id))
    self.assertEqual(response.content_type, "application/json")
    criteria = response.json["data"]

    rrs = []
    lot_criteria = []
    winner_criteria = []
    for criterion in criteria:
        if criterion["source"] in ("tenderer", "winner") and criterion["relatesTo"] != "lot":
            rrs.extend(generate_criterion_responses(criterion))
        elif criterion["source"] == "tenderer" and criterion["relatesTo"] == "lot":
            lot_criteria.append(criterion)
        elif criterion["source"] == "winner" and criterion["relatesTo"] == "lot":
            winner_criteria.append(criterion)
    # the error reports the criteria in the tender order, not grouped by source
    unanswered_ids = [
        criterion["id"]
        for criterion in criteria
        if criterion["source"] in ("tenderer", "winner") and criterion["relatesTo"] == "lot"
    ]
    response = self.app.post_json(
        "/tenders/{}/bids/{}/requirement_responses?acc_token={}".format(self.tender_id, bid_id, bid_token),
        {"data": rrs},
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")

    response = self.app.patch_json(
        "/tenders/{}/bids/{}?acc_token={}".format(self.tender_id, bid_id, bid_token),
        {"data": {"status": "pending"}},
        status=422,
    )
    self.assertIn("errors", response.json)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": [
                    "Responses are required for all criteria with source tenderer/winner, "
                    f"failed for criteria {', '.join(unanswered_ids)}"
                ],
                "location": "body",
                "name": "requirementResponses",
            }
        ],
    )

    for criterion in lot_criteria:
        self.app.post_json(
            "/tenders/{}/bids/{}/requirement_responses?acc_token={}".format(self.tender_id, bid_id, bid_token),
            {"data": generate_criterion_responses(criterion)},
            status=201,
        )

    response = self.app.patch_json(
        "/tenders/{}/bids/{}?acc_token={}".format(self.tender_id, bid_id, bid_token),
        {"data": {"status": "pending"}},
        status=422,
    )
    self.assertIn("errors", response.json)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": [
                    "Responses are required for all criteria with source tenderer/winner, "
                    f"failed for criteria {', '.join(criterion['id'] for criterion in winner_criteria)}"
                ],
                "location": "body",
                "name": "requirementResponses",
            }
        ],
    )

    for criterion in winner_criteria:
        self.app.post_json(
            "/tenders/{}/bids/{}/requirement_responses?acc_token={}".format(self.tender_id, bid_id, bid_token),
            {"data": generate_criterion_responses(criterion)},
            status=201,
        )
    self.app.patch_json(
        "/tenders/{}/bids/{}?acc_token={}".format(self.tender_id, bid_id, bid_token),
        {"data": {"status": "pending"}},
        status=200,
    )


def patch_enquiry_tender_periods(self):
    self.create_tender()

    resp = self.app.get(f"/tenders/{self.tender_id}")
    tender = resp.json["data"]

    self.assertEqual(tender["status"], "active.enquiries")
    enq_p = tender["enquiryPeriod"]
    tender_p = tender["tenderPeriod"]

    # check enquiryPeriod:endDate>= enquiryPeriod.startDate + 3 робочі дні
    end_data = calculate_tender_full_date(
        parse_date(enq_p["startDate"], TZ),
        timedelta(days=2),
        tender=tender,
        working_days=True,
    )
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(self.tender_id, self.tender_token),
        {
            "data": {
                "enquiryPeriod": {
                    "startDate": enq_p["startDate"],
                    "endDate": end_data.isoformat(),
                }
            }
        },
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "enquiryPeriod",
                "description": ["the enquiryPeriod cannot end earlier than 3 full business days after the start"],
            }
        ],
    )

    # check tenderPeriod:startDate більше ніж enquiryPeriod:endDate
    end_data = calculate_tender_full_date(
        parse_date(enq_p["startDate"], TZ), timedelta(days=10), tender=tender, working_days=True
    )
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(self.tender_id, self.tender_token),
        {
            "data": {
                "enquiryPeriod": {
                    "startDate": enq_p["startDate"],
                    "endDate": end_data.isoformat(),
                }
            }
        },
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "tenderPeriod", "description": ["period should begin after enquiryPeriod"]}],
    )

    # tenderPeriod:endDate>= tenderPeriod.startDate + 2 робочі дні
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(self.tender_id, self.tender_token),
        {
            "data": {
                "enquiryPeriod": {
                    "startDate": enq_p["startDate"],
                    "endDate": end_data.isoformat(),
                },
                "tenderPeriod": {
                    "startDate": end_data.isoformat(),
                    "endDate": end_data.isoformat(),
                },
            }
        },
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "tenderPeriod",
                "description": ["tenderPeriod must be at least 2 full business days long"],
            }
        ],
    )

    # all fine
    tender_end = calculate_tender_full_date(end_data, timedelta(days=2), tender=tender, working_days=True)
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(self.tender_id, self.tender_token),
        {
            "status": "active.tendering",
            "data": {
                "enquiryPeriod": {
                    "startDate": enq_p["startDate"],
                    "endDate": end_data.isoformat(),
                },
                "tenderPeriod": {
                    "startDate": end_data.isoformat(),
                    "endDate": tender_end.isoformat(),
                },
            },
        },
        status=200,
    )


@mock.patch(
    "openprocurement.tender.core.procedure.state.tender_details.RELATED_LOT_REQUIRED_FROM",
    calculate_date(get_now(), timedelta(days=1)),
)
def tender_created_before_related_lot_is_required(self):
    data = deepcopy(test_tender_below_data)
    set_tender_periods(data)
    data["status"] = "draft"
    data["minimalStep"] = {"amount": 15}  # minimalStep is required for hasAuction True and if tender doesn't have lots
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.tender_id = response.json["data"]["id"]
    self.tender_token = response.json["access"]["token"]
    self.add_contract_proforma_doc(self.tender_id, self.tender_token)
    self.add_sign_doc(self.tender_id, self.tender_token)

    # successfully patch tender without lot
    response = self.app.patch_json(
        f"/tenders/{self.tender_id}?acc_token={self.tender_token}", {"data": {"status": "active.enquiries"}}, status=200
    )
    self.assertEqual(response.json["data"]["status"], "active.enquiries")


@mock.patch(
    "openprocurement.tender.core.procedure.state.tender_details.RELATED_LOT_REQUIRED_FROM",
    get_now() - timedelta(days=1),
)
def tender_created_after_related_lot_is_required(self):
    data = deepcopy(test_tender_below_data)
    set_tender_periods(data)
    data["status"] = "draft"
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.tender_id = response.json["data"]["id"]
    self.tender_token = response.json["access"]["token"]
    self.add_contract_proforma_doc(self.tender_id, self.tender_token)
    self.add_sign_doc(self.tender_id, self.tender_token)

    # forbid to patch tender without lot
    response = self.app.patch_json(
        f"/tenders/{self.tender_id}?acc_token={self.tender_token}", {"data": {"status": "active.enquiries"}}, status=422
    )
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "item.relatedLot", "description": "This field is required"}],
    )

    lots = deepcopy(self.test_lots_data)
    lots.append(
        {
            "title": "invalid lot title",
            "title_en": "invalid lot title en",
            "description": "invalid lot description",
            "value": {"amount": 500},
            "minimalStep": {"amount": 15},
        }
    )
    set_tender_lots(data, lots)
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.tender_id = response.json["data"]["id"]
    self.tender_token = response.json["access"]["token"]
    self.add_contract_proforma_doc(self.tender_id, self.tender_token)
    self.add_sign_doc(self.tender_id, self.tender_token)

    # successfully patch tender with lot
    response = self.app.patch_json(
        f"/tenders/{self.tender_id}?acc_token={self.tender_token}", {"data": {"status": "active.enquiries"}}, status=200
    )
    self.assertEqual(response.json["data"]["status"], "active.enquiries")


def tender_financing_milestones(self):
    lot_id = self.initial_lots[0]["id"]
    data = deepcopy(self.initial_data)
    data["milestones"] = [
        {
            "title": "signingTheContract",
            "type": "delivery",
            "duration": {"days": 2, "type": "calendar"},
            "sequenceNumber": 1,
            "code": "standard",
            "percentage": 100,
            "relatedLot": lot_id,
        },
        {
            "title": "signingTheContract",
            "code": "prepayment",
            "type": "financing",
            "duration": {"days": 2, "type": "calendar"},
            "sequenceNumber": 2,
            "percentage": 100,
            "relatedLot": lot_id,
        },
    ]
    percentage = data["milestones"][-1].pop("percentage", None)
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "milestones", "description": [{"percentage": ["This field is required."]}]}],
    )

    data["milestones"][-1]["percentage"] = percentage
    data["milestones"][-1]["duration"]["days"] = 1500
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "milestones",
                "description": [{"duration": ["days shouldn't be more than 1000 for financing milestone"]}],
            }
        ],
    )

    data["milestones"][-1]["duration"]["days"] = 1000
    data["milestones"][-1]["code"] = "standard"
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "milestones",
                "description": [{"code": [f"Value must be one of {MILESTONE_CODES['financing']}"]}],
            }
        ],
    )

    data["milestones"][-1]["code"] = "postpayment"
    data["milestones"][-1]["title"] = "afterPostPayment"
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "milestones",
                "description": [{"title": [f"Value must be one of {MILESTONE_TITLES['financing']}"]}],
            }
        ],
    )
    data["milestones"][-1]["title"] = "signingTheContract"
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")


def tender_delivery_milestones(self):
    lot_id = self.initial_lots[0]["id"]
    data = deepcopy(self.initial_data)
    data["milestones"] = [
        {
            "title": "signingTheContract",
            "code": "prepayment",
            "type": "financing",
            "duration": {"days": 2, "type": "calendar"},
            "sequenceNumber": 1,
            "percentage": 100,
            "relatedLot": lot_id,
        },
        {
            "title": "signingTheContract",
            "type": "delivery",
            "duration": {"days": 2, "type": "calendar"},
            "sequenceNumber": 2,
            "code": "standard",
            "percentage": 100,
            "relatedLot": lot_id,
        },
    ]

    data["milestones"][-1]["duration"]["days"] = 1500
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "milestones",
                "description": [{"duration": ["days shouldn't be more than 1000 for delivery milestone"]}],
            }
        ],
    )

    data["milestones"][-1]["duration"]["days"] = 1000
    data["milestones"][-1]["code"] = "postpayment"

    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "milestones",
                "description": [
                    {
                        "code": [f"Value must be one of {MILESTONE_CODES['delivery']}"],
                    }
                ],
            }
        ],
    )

    data["milestones"][-1]["code"] = "standard"
    data["milestones"][-1]["title"] = "executionOfWorks"
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "milestones",
                "description": [{"title": [f"Value must be one of {MILESTONE_TITLES['delivery']}"]}],
            }
        ],
    )
    data["milestones"][-1]["title"] = "signingTheContract"
    del data["milestones"][-1]["relatedLot"]
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "milestones",
                "description": [
                    {
                        "relatedLot": "Related lot must be set in all milestones or all milestones should be related to tender"
                    }
                ],
            }
        ],
    )
    data["milestones"][-1]["relatedLot"] = lot_id
    del data["milestones"][-1]["percentage"]
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "milestones", "description": [{"percentage": ["This field is required."]}]}],
    )
    data["milestones"][-1]["percentage"] = 10
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "milestones",
                "description": f"Sum of the delivery milestone percentages 10.0 is not equal 100 for lot {lot_id}.",
            }
        ],
    )
    data["milestones"][-1]["percentage"] = 100
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    tender_id = response.json["data"]["id"]
    tender_token = response.json["access"]["token"]

    # try to patch incorrect milestone code
    data["milestones"][-1]["code"] = "postpayment"
    response = self.app.patch_json(
        f"/tenders/{tender_id}?acc_token={tender_token}",
        {"data": {"milestones": data["milestones"]}},
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "milestones",
                "description": [
                    {
                        "code": [f"Value must be one of {MILESTONE_CODES['delivery']}"],
                    }
                ],
            }
        ],
    )


def tender_milestones_duration_type(self):
    data = deepcopy(self.initial_data)
    data["milestones"] = [
        {
            "title": "signingTheContract",
            "type": "delivery",
            "duration": {"days": 2, "type": "calendar"},
            "sequenceNumber": 1,
            "code": "standard",
            "percentage": 100,
        },
        {
            "title": "signingTheContract",
            "code": "prepayment",
            "type": "financing",
            "duration": {"days": 2, "type": "banking"},
            "sequenceNumber": 2,
            "percentage": 100,
        },
    ]
    expected_errors = [
        {
            "location": "body",
            "name": "milestones",
            "description": [{"duration": {"type": ["Value must be one of ['working', 'calendar']."]}}],
        }
    ]

    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(response.json["errors"], expected_errors)

    data["milestones"][-1]["duration"]["type"] = "unknown"
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "milestones",
                "description": [{"duration": {"type": ["Value must be one of ['working', 'calendar']."]}}],
            }
        ],
    )

    data["milestones"][-1]["duration"]["type"] = "working"
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    tender = response.json["data"]
    token = self.tender_token = response.json["access"]["token"]
    self.tender_id = tender["id"]

    patch_milestones = deepcopy(tender["milestones"])
    patch_milestones[-1]["duration"]["type"] = "banking"
    response = self.app.patch_json(
        f"/tenders/{tender['id']}?acc_token={token}",
        {"data": {"milestones": patch_milestones}},
        status=422,
    )
    self.assertEqual(response.json["errors"], expected_errors)

    stored_tender = self.mongodb.tenders.get(tender["id"])
    stored_tender["milestones"][-1]["duration"]["type"] = "banking"
    self.mongodb.tenders.save(stored_tender)

    patch_milestones = deepcopy(stored_tender["milestones"])
    patch_milestones[-1]["description"] = "milestone description"
    response = self.app.patch_json(
        f"/tenders/{tender['id']}?acc_token={token}",
        {"data": {"milestones": patch_milestones}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["milestones"][-1]["description"], "milestone description")
    self.assertEqual(response.json["data"]["milestones"][-1]["duration"]["type"], "banking")

    patch_milestones[-1]["duration"]["days"] = 3
    response = self.app.patch_json(
        f"/tenders/{tender['id']}?acc_token={token}",
        {"data": {"milestones": patch_milestones}},
        status=422,
    )
    self.assertEqual(response.json["errors"], expected_errors)

    # stored banking duration can't be copied to another existing milestone
    patch_milestones = deepcopy(stored_tender["milestones"])
    patch_milestones[0]["duration"] = deepcopy(patch_milestones[-1]["duration"])
    response = self.app.patch_json(
        f"/tenders/{tender['id']}?acc_token={token}",
        {"data": {"milestones": patch_milestones}},
        status=422,
    )
    self.assertEqual(response.json["errors"], expected_errors)

    # stored banking duration can't be used for a new milestone
    patch_milestones = deepcopy(stored_tender["milestones"])
    patch_milestones[-1]["percentage"] = 50
    patch_milestones.append(
        {
            "title": "deliveryOfGoods",
            "code": "postpayment",
            "type": "financing",
            "duration": deepcopy(patch_milestones[-1]["duration"]),
            "sequenceNumber": 3,
            "percentage": 50,
        }
    )
    response = self.app.patch_json(
        f"/tenders/{tender['id']}?acc_token={token}",
        {"data": {"milestones": patch_milestones}},
        status=422,
    )
    self.assertEqual(response.json["errors"], expected_errors)

    patch_milestones = deepcopy(stored_tender["milestones"])
    patch_milestones[-1]["duration"]["days"] = 3
    patch_milestones[-1]["duration"]["type"] = "calendar"
    response = self.app.patch_json(
        f"/tenders/{tender['id']}?acc_token={token}",
        {"data": {"milestones": patch_milestones}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["milestones"][-1]["duration"], {"days": 3, "type": "calendar"})


def tender_milestones_sequence_number(self):
    data = deepcopy(self.initial_data)
    lot = deepcopy(self.initial_lots[0])
    lot["id"] = uuid4().hex
    data["lots"].append(lot)
    data["items"][0]["relatedLot"] = lot["id"]
    data["milestones"] = [
        {
            "title": "signingTheContract",
            "type": "delivery",
            "duration": {"days": 2, "type": "calendar"},
            "sequenceNumber": 1,
            "code": "standard",
            "percentage": 100,
            "relatedLot": self.initial_lots[0]["id"],
        },
        {
            "title": "signingTheContract",
            "code": "prepayment",
            "type": "financing",
            "duration": {"days": 2, "type": "calendar"},
            "sequenceNumber": 1,
            "percentage": 100,
            "relatedLot": lot["id"],
        },
        {
            "title": "signingTheContract",
            "code": "prepayment",
            "type": "financing",
            "duration": {"days": 2, "type": "calendar"},
            "sequenceNumber": 2,
            "percentage": 100,
            "relatedLot": lot["id"],
        },
    ]
    data["milestones"][-1]["sequenceNumber"] = 1
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "milestones",
                "description": [
                    {
                        "sequenceNumber": "Field should contain incrementing sequence numbers starting from 1 for tender/lot separately"
                    }
                ],
            }
        ],
    )
    data["milestones"][-1]["sequenceNumber"] = 2
    del data["milestones"][-1]["relatedLot"]
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "milestones",
                "description": [
                    {
                        "relatedLot": "Related lot must be set in all milestones or all milestones should be related to tender"
                    }
                ],
            }
        ],
    )
    data["milestones"] = [
        {
            "title": "signingTheContract",
            "code": "prepayment",
            "type": "financing",
            "duration": {"days": 2, "type": "calendar"},
            "sequenceNumber": 1,
            "percentage": 45.55,
            "relatedLot": self.initial_lots[0]["id"],
        },
        {
            "title": "signingTheContract",
            "type": "delivery",
            "duration": {"days": 2, "type": "calendar"},
            "sequenceNumber": 2,
            "code": "standard",
            "percentage": 10,
            "relatedLot": self.initial_lots[0]["id"],
        },
        {
            "title": "signingTheContract",
            "type": "delivery",
            "duration": {"days": 2, "type": "calendar"},
            "sequenceNumber": 3,
            "code": "standard",
            "percentage": 90,
            "relatedLot": self.initial_lots[0]["id"],
        },
        {
            "title": "signingTheContract",
            "type": "delivery",
            "duration": {"days": 2, "type": "calendar"},
            "sequenceNumber": 1,
            "code": "standard",
            "percentage": 100,
            "relatedLot": lot["id"],
        },
        {
            "title": "deliveryOfGoods",
            "code": "postpayment",
            "type": "financing",
            "duration": {"days": 999, "type": "calendar"},
            "sequenceNumber": 2,
            "percentage": 100,
            "relatedLot": lot["id"],
        },
        {
            "title": "deliveryOfGoods",
            "code": "postpayment",
            "type": "financing",
            "duration": {"days": 999, "type": "calendar"},
            "sequenceNumber": 4,
            "percentage": 54.45,
            "relatedLot": self.initial_lots[0]["id"],
        },
    ]
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")


def check_notice_doc_during_activation(self):
    data = deepcopy(test_tender_below_data)
    set_tender_periods(data)
    data["status"] = "draft"
    lots = deepcopy(self.test_lots_data)
    set_tender_lots(data, lots)
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.tender_id = response.json["data"]["id"]
    self.tender_token = response.json["access"]["token"]
    self.assertNotIn("noticePublicationDate", response.json["data"])

    self.add_contract_proforma_doc(self.tender_id, self.tender_token)

    request_path = f"/tenders/{self.tender_id}?acc_token={self.tender_token}"
    response = self.app.patch_json(
        request_path,
        {"data": {"status": "active.enquiries"}},
        status=422,
    )
    self.assertEqual(
        response.json["errors"][0]["description"], "Document with type 'notice' and format pkcs7-signature is required"
    )

    # let's add sign doc
    response = self.app.post_json(
        f"/tenders/{self.tender_id}/documents?acc_token={self.tender_token}",
        {
            "data": {
                "title": "sign.p7s",
                "url": self.generate_docservice_url(),
                "hash": "md5:" + "0" * 32,
                "format": "application/pdf",
                "documentType": "notice",
            }
        },
    )
    doc_id = response.json["data"]["id"]

    # put document title
    self.app.put_json(
        f"/tenders/{self.tender_id}/documents/{doc_id}?acc_token={self.tender_token}",
        {
            "data": {
                "title": "new.txt",
                "url": self.generate_docservice_url(),
                "hash": "md5:" + "0" * 32,
                "format": "application/pdf",
                "documentType": "notice",
            }
        },
    )

    # try to activate tender
    response = self.app.patch_json(
        request_path,
        {"data": {"status": "active.enquiries"}},
        status=422,
    )
    self.assertEqual(
        response.json["errors"][0]["description"], "Document with type 'notice' and format pkcs7-signature is required"
    )
    # patch title
    response = self.app.patch_json(
        f"/tenders/{self.tender_id}/documents/{doc_id}?acc_token={self.tender_token}",
        {"data": {"title": "sign-2.p7s"}},
    )

    response = self.app.patch_json(
        request_path,
        {"data": {"status": "active.enquiries"}},
    )

    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertIn("noticePublicationDate", response.json["data"])
    self.assertEqual(response.json["data"]["status"], "active.enquiries")


def check_minimal_step_during_activation(self):
    data = deepcopy(test_tender_below_data)
    set_tender_periods(data)
    data["status"] = "draft"
    data["minimalStep"] = {"amount": 15, "currency": "UAH"}
    # if tender doesn't have lots it is allowed to add minimalStep
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.tender_id = response.json["data"]["id"]
    self.tender_token = response.json["access"]["token"]

    # add separately lots
    response = self.app.post_json(
        f"/tenders/{self.tender_id}/lots?acc_token={self.tender_token}", {"data": self.initial_lots[0]}
    )
    lot_id = response.json["data"]["id"]

    request_path = f"/tenders/{self.tender_id}?acc_token={self.tender_token}"
    items = data["items"]
    for item in items:
        item["relatedLot"] = lot_id
    self.app.patch_json(
        request_path,
        {"data": {"items": items}},
    )

    self.add_contract_proforma_doc(self.tender_id, self.tender_token)

    # as lots were added, than during activation minimalStep already is rogue field for tender
    response = self.app.patch_json(
        request_path,
        {"data": {"status": "active.enquiries"}},
        status=422,
    )
    self.assertEqual(
        response.json["errors"][0],
        {"location": "body", "name": "minimalStep", "description": ["Rogue field."]},
    )

    response = self.app.patch_json(
        request_path,
        {"data": {"minimalStep": None}},
    )
    self.assertNotIn("minimalStep", response.json["data"])
    self.assertIn("minimalStep", response.json["data"]["lots"][0])

    self.add_sign_doc(self.tender_id, self.tender_token)
    response = self.app.patch_json(
        request_path,
        {"data": {"status": "active.enquiries"}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertIn("noticePublicationDate", response.json["data"])
    self.assertEqual(response.json["data"]["status"], "active.enquiries")


@mock.patch(
    "openprocurement.tender.core.procedure.utils.CONTRACT_TEMPLATES",
    {
        "0322": {
            "templates": [
                {
                    "title": "Зернові культури, картопля, овочі, фрукти та горіхи",
                    "name": "03220000.0001.01",
                    "active": True,
                },
                {
                    "title": "Відповідь на питання закупівлі, Всесвіту і взагалі",
                    "name": "THE.ANSWER.TO.THE.QUESTION.0001.01",
                    "active": True,
                },
            ],
        },
        "03222": {
            "templates": [
                {
                    "title": "Фрукти і горіхи",
                    "name": "03222000.0001.01",
                    "active": True,
                },
            ],
        },
        "032222": {
            "templates": [],
        },
        "42": {
            "templates": [
                {
                    "title": "Відповідь на питання закупівлі, Всесвіту і взагалі",
                    "name": "THE.ANSWER.TO.THE.QUESTION.0001.01",
                    "active": True,
                },
            ],
        },
        "0931": {
            "templates": [],
        },
        DEFAULT_CONTRACT_TEMPLATE_KEY: {
            "templates": [
                {
                    "title": "Загальний шаблон",
                    "name": "00000000.0001.01",
                    "active": False,
                },
                {
                    "title": "Загальний шаблон",
                    "name": "00000000.0002.01",
                    "active": True,
                },
                {
                    "title": "Загальний шаблон",
                    "name": "00000000.0003.01",
                    "active": True,
                },
            ],
        },
    },
)
def contract_template_name_set(self):
    def prepare_tender_state(classification_ids, template_name=None):
        """Prepare tender state for testing"""
        tender = self.mongodb.tenders.get(self.tender_id)

        # Update tender items classifications
        item = deepcopy(tender["items"][0])
        tender["items"] = []
        for classification_id in classification_ids:
            item = deepcopy(item)
            item["id"] = uuid4().hex
            item["classification"]["id"] = classification_id
            tender["items"].append(item)

        # Update agreement classification
        if getattr(self, "agreement_id"):
            agreement = self.mongodb.agreements.get(self.agreement_id)
            if agreement:
                if agreement.get("items"):
                    item = deepcopy(agreement["items"][0])
                    agreement["items"] = []
                    # (the items of the tender are the ones of the agreement)
                    for tender_item in tender["items"]:
                        item = deepcopy(item)
                        item["id"] = tender_item["id"]
                        item["classification"]["id"] = tender_item["classification"]["id"]
                        agreement["items"].append(item)
                if agreement.get("classification"):
                    agreement["classification"]["id"] = classification_ids[0]
                self.mongodb.agreements.save(agreement)

        # Handle contract template
        if template_name is not None:
            tender["contractTemplateName"] = template_name
            tender["procuringEntity"]["signerInfo"] = test_signer_info
            tender["procuringEntity"]["contract_owner"] = "broker"
        else:
            tender.pop("contractTemplateName", None)
            tender["procuringEntity"].pop("signerInfo", None)
            tender["procuringEntity"].pop("contract_owner", None)

        # Handle documents, remove contractProforma
        for doc in tender.get("documents", []):
            if doc.get("documentType") == "contractProforma":
                tender["documents"].remove(doc)

        # Clean criteria
        tender.pop("criteria", None)

        self.mongodb.tenders.save(tender)

        criteria_status_map = {
            "closeFrameworkAgreementSelectionUA": ("draft", "active.enquiries"),
            "requestForProposal": ("draft", "active.enquiries"),
            "belowThreshold": ("draft", "active.enquiries"),
            "negotiation": [],
            "negotiation.quick": [],
            "aboveThresholdUA.defense": [],
        }
        default_criteria_statuses = ("draft", "active.tendering")
        criteria_statuses = criteria_status_map.get(pmt, default_criteria_statuses)

        if criteria_statuses and tender["status"] in criteria_statuses:
            # (a copy: the criteria of the test data are shared)
            criteria = deepcopy(getattr(self, "default_criteria", None) or test_default_criteria)
            set_tender_criteria(criteria, tender.get("lots", []), tender.get("items", []))
            self.set_criteria_evidences_doc(criteria)
            self.app.post_json(
                f"/tenders/{self.tender_id}/criteria?acc_token={self.tender_token}",
                {"data": criteria},
                status=201,
            )

    def test_no_template(classification_ids):
        # Disallowed set contractTemplateName for classification that has 0 templates
        response = self.app.patch_json(
            f"/tenders/{self.tender_id}?acc_token={self.tender_token}",
            {"data": {"contractTemplateName": "invalid_contract_template_name"}},
            status=422,
        )
        self.assertIn(
            f"contractTemplateName is not allowed for current classifications {', '.join(classification_ids)}",
            response.json["errors"][0]["description"],
        )

    def test_after_contract_proforma():
        # Disallowed set contractTemplateName if exist document with documentType contractProforma

        if pmt == "closeFrameworkAgreementSelectionUA" and status == "active.tendering":
            return

        response = self.app.post_json(
            f"/tenders/{self.tender_id}/documents?acc_token={self.tender_token}",
            {
                "data": {  # pass documents with the tender post request
                    "title": "name.doc",
                    "url": self.generate_docservice_url(),
                    "hash": "md5:" + "0" * 32,
                    "format": "application/msword",
                    "documentType": "contractProforma",
                }
            },
        )
        doc_id = response.json["data"]["id"]

        response = self.app.patch_json(
            f"/tenders/{self.tender_id}?acc_token={self.tender_token}",
            {"data": {"contractTemplateName": "invalid_contract_template_name"}},
            status=422,
        )
        self.assertEqual(
            response.json["errors"],
            [
                {
                    "location": "body",
                    "name": "contractTemplateName",
                    "description": "Cannot use both contractTemplateName and contractProforma document simultaneously",
                }
            ],
        )

        response = self.app.patch_json(
            f"/tenders/{self.tender_id}/documents/{doc_id}?acc_token={self.tender_token}",
            {"data": {"documentType": "tenderNotice"}},
        )
        self.assertEqual(response.status, "200 OK")

    def test_set_invalid_value(template_name, allowed_template_names, classification_ids):
        # Set invalid contractTemplateName value from standards and not default classification
        response = self.app.patch_json(
            f"/tenders/{self.tender_id}?acc_token={self.tender_token}",
            {"data": {"contractTemplateName": template_name}},
            status=422,
        )
        self.assertEqual(response.json["errors"][0]["name"], "contractTemplateName")
        self.assertIn(
            f"Incorrect contractTemplateName {template_name} "
            f"for current classifications {', '.join(classification_ids)}, "
            f"use one of {', '.join(allowed_template_names)}",
            response.json["errors"][0]["description"],
        )

    def test_contract_proforma():
        if pmt == "closeFrameworkAgreementSelectionUA" and status == "active.tendering":
            return

        response = self.app.post_json(
            f"/tenders/{self.tender_id}/documents?acc_token={self.tender_token}",
            {
                "data": {  # pass documents with the tender post request
                    "title": "name.doc",
                    "url": self.generate_docservice_url(),
                    "hash": "md5:" + "0" * 32,
                    "format": "application/msword",
                    "documentType": "contractProforma",
                }
            },
            status=422,
        )
        self.assertEqual(
            response.json["errors"],
            [
                {
                    "location": "body",
                    "name": "data",
                    "description": "Cannot use both contractTemplateName and contractProforma document simultaneously",
                }
            ],
        )

    def test_set_valid_value(template_name, extra=None):
        # Set valid value success

        response = self.app.get(f"/tenders/{self.tender_id}")
        procuring_entity = response.json["data"]["procuringEntity"]
        procuring_entity["signerInfo"] = test_signer_info
        procuring_entity["contract_owner"] = "broker"
        data = {
            "contractTemplateName": template_name,
            "procuringEntity": procuring_entity,
        }

        if not (pmt == "closeFrameworkAgreementSelectionUA" and status == "active.tendering"):
            data.update(extra or {})

        should_validate_items_classifications_prefix_mock_str = (
            "openprocurement.tender.core.procedure.state.tender_details."
            "TenderDetailsMixin.items_classifications_prefix_check"
        )

        with mock.patch(should_validate_items_classifications_prefix_mock_str, False):
            response = self.app.patch_json(
                f"/tenders/{self.tender_id}?acc_token={self.tender_token}",
                {"data": data},
            )
            self.assertEqual(response.status, "200 OK")

        for key, value in data.items():
            self.assertEqual(response.json["data"][key], value)

    def test_set_valid_value_only(template_name, extra=None):
        # Set valid value success (only contractTemplateName)

        response = self.app.get(f"/tenders/{self.tender_id}")
        data = {
            "contractTemplateName": template_name,
        }

        if not (pmt == "closeFrameworkAgreementSelectionUA" and status == "active.tendering"):
            data.update(extra or {})

        should_validate_items_classifications_prefix_mock_str = (
            "openprocurement.tender.core.procedure.state.tender_details."
            "TenderDetailsMixin.items_classifications_prefix_check"
        )

        with mock.patch(should_validate_items_classifications_prefix_mock_str, False):
            response = self.app.patch_json(
                f"/tenders/{self.tender_id}?acc_token={self.tender_token}",
                {"data": data},
            )
            self.assertEqual(response.status, "200 OK")

        for key, value in data.items():
            self.assertEqual(response.json["data"][key], value)

    def test_not_required():
        response = self.app.get(f"/tenders/{self.tender_id}")
        procuring_entity = response.json["data"]["procuringEntity"]
        procuring_entity.pop("signerInfo", None)
        procuring_entity.pop("contract_owner", None)
        response = self.app.patch_json(
            f"/tenders/{self.tender_id}?acc_token={self.tender_token}",
            {
                "data": {
                    "contractTemplateName": None,
                    "procuringEntity": procuring_entity,
                }
            },
        )
        self.assertEqual(response.status, "200 OK")
        self.assertNotIn("contractTemplateName", response.json["data"])

    def test_required(extra=None):
        response = self.app.get(f"/tenders/{self.tender_id}")
        procuring_entity = response.json["data"]["procuringEntity"]
        procuring_entity.pop("signerInfo", None)
        procuring_entity.pop("contract_owner", None)
        data = {
            "contractTemplateName": None,
            "procuringEntity": procuring_entity,
        }
        data.update(extra or {})
        response = self.app.patch_json(
            f"/tenders/{self.tender_id}?acc_token={self.tender_token}",
            {"data": data},
            status=422,
        )
        self.assertEqual(
            response.json["errors"],
            [
                {
                    "location": "body",
                    "name": "contractTemplateName",
                    "description": "Either contractTemplateName or contractProforma document is required",
                }
            ],
        )

    def test_forbidden_for_works_and_services(pmt):
        for category in (MainProcurementCategory.WORKS, MainProcurementCategory.SERVICES):
            if pmt == ProcurementMethodType.CLOSE_FRAMEWORK_AGREEMENT_UA and category == MainProcurementCategory.WORKS:
                continue
            response = self.app.patch_json(
                f"/tenders/{self.tender_id}?acc_token={self.tender_token}",
                {
                    "data": {
                        "contractTemplateName": "00000000.0003.01",
                        "mainProcurementCategory": category,
                    }
                },
                status=422,
            )
            self.assertEqual(
                response.json["errors"],
                [
                    {
                        "location": "body",
                        "name": "contractTemplateName",
                        "description": "Rogue field",
                    }
                ],
            )

    data = deepcopy(self.initial_data)
    data["status"] = "draft"
    pmt = data["procurementMethodType"]

    # Statuses where contractTemplateName is alowed to add, remove, change
    default_statuses = ("draft", "active.tendering")
    status_map = {
        "closeFrameworkAgreementSelectionUA": ("draft",),
        "requestForProposal": ("draft", "active.enquiries"),
        "belowThreshold": ("draft", "active.enquiries"),
        "negotiation": ("draft", "active"),
        "negotiation.quick": ("draft", "active"),
        "priceQuotation": ("draft",),
    }
    statuses = status_map.get(pmt, default_statuses)

    # Statuses where contractTemplateName is only allowed to change,
    # since procuringEntiy (signerInfo, contract_owner) is not allowed to change
    change_only_status_map = {
        "closeFrameworkAgreementSelectionUA": ("active.enquiries", "active.tendering"),
        "requestForProposal": ("active.tendering",),
    }
    change_only_statuses = change_only_status_map.get(pmt, ())

    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.tender_id = response.json["data"]["id"]
    self.tender_token = response.json["access"]["token"]

    required_for_pmts = (
        "priceQuotation",
        "belowThreshold",
        "aboveThreshold",
        "aboveThresholdUA",
        "aboveThresholdEU",
        "simple.defense",
        "competitiveOrdering",
        "openTendering",
    )

    # Test activation
    if pmt in required_for_pmts:
        # Test general template
        prepare_tender_state(
            template_name=None,
            classification_ids=["44617100-9"],
        )
        test_required(
            extra={"status": self.primary_tender_status},
        )

        # Test no template
        prepare_tender_state(
            template_name=None,
            classification_ids=["09310000-5"],
        )
        test_required(
            extra={"status": self.primary_tender_status},
        )

    # Test procedure for every allowed statuses
    for status in statuses:
        self.set_status(status)

        if status == "draft":
            prepare_tender_state(
                template_name="00000000.0002.01",
                classification_ids=["44617100-9"],
            )
            test_not_required()

            prepare_tender_state(
                template_name=None,
                classification_ids=["44617100-9"],
            )
            test_after_contract_proforma()
            test_forbidden_for_works_and_services(pmt)
        else:
            if pmt in required_for_pmts:
                prepare_tender_state(
                    template_name="00000000.0002.01",
                    classification_ids=["44617100-9"],
                )
                test_required()
            else:
                prepare_tender_state(
                    template_name="00000000.0002.01",
                    classification_ids=["44617100-9"],
                )
                test_not_required()

                prepare_tender_state(
                    template_name=None,
                    classification_ids=["44617100-9"],
                )
                test_after_contract_proforma()
                test_forbidden_for_works_and_services(pmt)

        # Test general template
        prepare_tender_state(
            template_name=None,
            classification_ids=["44617100-9"],
        )
        test_set_invalid_value(
            template_name="invalid_contract_template_name",
            allowed_template_names=["00000000.0002.01", "00000000.0003.01"],
            classification_ids=["44617100-9"],
        )

        # Test inactive template
        prepare_tender_state(
            template_name=None,
            classification_ids=["44617100-9"],
        )
        test_set_invalid_value(
            template_name="00000000.0001.01",  # inactive
            allowed_template_names=["00000000.0002.01", "00000000.0003.01"],
            classification_ids=["44617100-9"],
        )
        # If it's already set, it's allowed to keep it
        prepare_tender_state(
            template_name="00000000.0001.01",  # inactive
            classification_ids=["44617100-9"],
        )
        test_set_valid_value(
            template_name="00000000.0001.01",  # inactive
            extra={"title": uuid4().hex},  # we need to change something to trigger update
        )

        # Test specific template
        prepare_tender_state(
            template_name=None,
            classification_ids=["03221000-6"],
        )
        test_set_invalid_value(
            template_name="invalid_contract_template_name",
            allowed_template_names=["03220000.0001.01"],
            classification_ids=["03221000-6"],
        )
        test_set_invalid_value(
            template_name="00000000.0003.01",
            allowed_template_names=["03220000.0001.01"],
            classification_ids=["03221000-6"],
        )
        test_set_valid_value(
            template_name="03220000.0001.01",
        )

        # Test post contract proforma document forbidden
        prepare_tender_state(
            template_name="03220000.0001.01",
            classification_ids=["03221000-6"],
        )
        test_contract_proforma()

        # Test no template
        prepare_tender_state(
            template_name=None,
            classification_ids=["09310000-5"],
        )
        test_no_template(
            classification_ids=["09310000-5"],
        )

        # Test no template (multiple matching prefixes)
        prepare_tender_state(
            template_name=None,
            classification_ids=["03222200-5"],
        )
        test_no_template(
            classification_ids=["03222200-5"],
        )

        # Test detailed
        # Example:
        # 03221113-1 (0322)
        # 03222111-4 (03222)
        # 03222111-4 (03222)
        # Allowed template names:
        # 03220000.0001.01
        prepare_tender_state(
            template_name=None,
            classification_ids=["03221113-1", "03222111-4", "03222111-4"],
        )
        test_set_valid_value(
            template_name="03220000.0001.01",
        )
        test_set_invalid_value(
            template_name="03222000.0001.01",
            allowed_template_names=["03220000.0001.01"],
            classification_ids=["03221113-1", "03222111-4"],
        )
        # Example:
        # 03221113-1 (0322)
        # Allowed template names:
        # 03220000.0001.01
        prepare_tender_state(
            template_name=None,
            classification_ids=["03221113-1"],
        )
        test_set_valid_value(
            template_name="03220000.0001.01",
        )
        test_set_invalid_value(
            template_name="03222000.0001.01",
            allowed_template_names=["03220000.0001.01"],
            classification_ids=["03221113-1"],
        )
        # Example:
        # 03222111-4 (03222)
        # Allowed template names:
        # 03220000.0001.01
        # 03222000.0001.01
        prepare_tender_state(
            template_name=None,
            classification_ids=["03222111-4"],
        )
        test_set_valid_value(
            template_name="03220000.0001.01",
        )
        test_set_valid_value(
            template_name="03222000.0001.01",
        )

        validate_classification_prefixes_disabled_pmts = ("requestForProposal",)

        if pmt in validate_classification_prefixes_disabled_pmts:
            # Example:
            # 03222111-4 (03222)
            # 42111111-4 (42)
            # Allowed template names:
            # THE.ANSWER.TO.THE.QUESTION.0001.01
            prepare_tender_state(
                template_name=None,
                classification_ids=["03222111-4", "42112100-8"],
            )
            test_set_valid_value(
                template_name="THE.ANSWER.TO.THE.QUESTION.0001.01",
            )
            test_set_invalid_value(
                template_name="03222000.0001.01",
                allowed_template_names=["THE.ANSWER.TO.THE.QUESTION.0001.01"],
                classification_ids=["03222111-4", "42112100-8"],
            )

    for status in change_only_statuses:
        self.set_status(status)

        prepare_tender_state(
            template_name="00000000.0002.01",
            classification_ids=["44617100-9"],
        )
        test_set_valid_value_only(
            template_name="00000000.0003.01",
        )


def set_procuring_entity_signer_info(self):
    if "contractTemplateName" not in self.initial_data:
        pytest.skip("contractTemplateName is not set in the initial data")
    tender_data = deepcopy(self.initial_data)
    tender_data["contractTemplateName"] = "00000000.0002.01"
    tender_data["procuringEntity"].pop("signerInfo", None)

    response = self.app.post_json("/tenders", {"data": tender_data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "procuringEntity",
                "description": {"signerInfo": "This field is required."},
            }
        ],
    )

    tender_data.pop("contractTemplateName", None)

    response = self.app.post_json("/tenders", {"data": tender_data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertNotIn("signerInfo", response.json["data"]["procuringEntity"])
    tender_id = response.json["data"]["id"]
    tender_token = response.json["access"]["token"]

    response = self.app.patch_json(
        f"/tenders/{tender_id}?acc_token={tender_token}",
        {
            "data": {
                "contractTemplateName": "00000000.0002.01",
            }
        },
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "procuringEntity",
                "description": {"signerInfo": "This field is required."},
            }
        ],
    )

    tender_data["procuringEntity"]["signerInfo"] = test_signer_info
    tender_data["procuringEntity"]["contract_owner"] = "broker"

    response = self.app.patch_json(
        f"/tenders/{tender_id}?acc_token={tender_token}",
        {
            "data": {
                "contractTemplateName": "00000000.0002.01",
                "procuringEntity": tender_data["procuringEntity"],
            }
        },
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["procuringEntity"]["signerInfo"], test_signer_info)


def set_buyers_signer_info(self):
    if "contractTemplateName" not in self.initial_data:
        pytest.skip("contractTemplateName is not set in the initial data")
    tender_data = deepcopy(self.initial_data)
    tender_data["contractTemplateName"] = "00000000.0002.01"
    tender_data["procuringEntity"].pop("signerInfo", None)

    buyer = deepcopy(test_tender_below_buyer)
    buyer["id"] = uuid4().hex
    buyer.pop("signerInfo", None)

    tender_data["procuringEntity"]["kind"] = ProcuringEntityKind.CENTRAL
    tender_data["buyers"] = [buyer]
    tender_data["items"][0]["relatedBuyer"] = buyer["id"]

    response = self.app.post_json("/tenders", {"data": tender_data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "buyers.0",
                "description": {"signerInfo": "This field is required."},
            }
        ],
    )

    tender_data.pop("contractTemplateName", None)

    response = self.app.post_json("/tenders", {"data": tender_data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertNotIn("signerInfo", response.json["data"]["procuringEntity"])
    tender_id = response.json["data"]["id"]
    tender_token = response.json["access"]["token"]

    response = self.app.patch_json(
        f"/tenders/{tender_id}?acc_token={tender_token}",
        {
            "data": {
                "contractTemplateName": "00000000.0002.01",
            }
        },
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "buyers.0",
                "description": {"signerInfo": "This field is required."},
            }
        ],
    )

    tender_data["buyers"][0]["signerInfo"] = test_signer_info
    tender_data["buyers"][0]["contract_owner"] = "broker"

    response = self.app.patch_json(
        f"/tenders/{tender_id}?acc_token={tender_token}",
        {
            "data": {
                "contractTemplateName": "00000000.0002.01",
                "buyers": tender_data["buyers"],
            }
        },
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["buyers"][0]["signerInfo"], test_signer_info)


def set_procuring_entity_contract_owner(self):
    if "contractTemplateName" not in self.initial_data:
        pytest.skip("contractTemplateName is not set in the initial data")
    tender_data = deepcopy(self.initial_data)
    tender_data["procuringEntity"]["signerInfo"] = test_signer_info
    tender_data["procuringEntity"]["contract_owner"] = "test"

    response = self.app.post_json("/tenders", {"data": tender_data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "procuringEntity",
                "description": {"contract_owner": "could be set only along with contractTemplateName"},
            }
        ],
    )

    tender_data["contractTemplateName"] = "00000000.0002.01"

    response = self.app.post_json("/tenders", {"data": tender_data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "procuringEntity",
                "description": {"contract_owner": "should be one of brokers with level 6"},
            }
        ],
    )

    tender_data["procuringEntity"].pop("contract_owner")
    with mock.patch(
        "openprocurement.tender.core.procedure.validation.CONTRACT_OWNER_REQUIRED_FROM", get_now() - timedelta(days=1)
    ):
        response = self.app.post_json("/tenders", {"data": tender_data, "config": self.initial_config}, status=422)
        self.assertEqual(
            response.json["errors"],
            [
                {
                    "location": "body",
                    "name": "procuringEntity",
                    "description": {"contract_owner": "This field is required."},
                }
            ],
        )

    tender_data["procuringEntity"]["contract_owner"] = "broker"
    response = self.app.post_json("/tenders", {"data": tender_data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.json["data"]["procuringEntity"]["contract_owner"], "broker")

    buyer = deepcopy(test_tender_below_buyer)
    buyer["id"] = uuid4().hex
    buyer["contract_owner"] = "broker"
    buyer["signerInfo"] = test_signer_info

    tender_data["procuringEntity"]["kind"] = ProcuringEntityKind.CENTRAL
    tender_data["buyers"] = [buyer]
    tender_data["items"][0]["relatedBuyer"] = buyer["id"]
    response = self.app.post_json("/tenders", {"data": tender_data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.json["data"]["buyers"][0]["contract_owner"], "broker")


def set_procuring_entity_contract_owner_required_by_edrpou(self):
    if "contractTemplateName" not in self.initial_data:
        pytest.skip("contractTemplateName is not set in the initial data")

    tender_data = deepcopy(self.initial_data)
    tender_data["contractTemplateName"] = "00000000.0002.01"
    tender_data["procuringEntity"]["signerInfo"] = test_signer_info
    tender_data["procuringEntity"]["identifier"]["id"] = "12345678"

    with (
        mock.patch(
            "openprocurement.tender.core.procedure.validation.CONTRACT_OWNER_REQUIRED_FROM",
            calculate_date(get_now(), timedelta(days=1)),
        ),
        mock.patch(
            "openprocurement.tender.core.procedure.validation.CONTRACT_OWNER_REQUIRED_FROM_BY_EDRPOU",
            {"12345678": get_now() - timedelta(days=1)},
        ),
    ):
        response = self.app.post_json("/tenders", {"data": tender_data, "config": self.initial_config}, status=422)
        self.assertEqual(
            response.json["errors"],
            [
                {
                    "location": "body",
                    "name": "procuringEntity",
                    "description": {"contract_owner": "This field is required."},
                }
            ],
        )


def set_buyers_contract_owner_required_by_edrpou(self):
    if ProcuringEntityKind.CENTRAL not in self.allowed_proc_entity_kinds:
        pytest.skip("ProcuringEntityKind.CENTRAL is not allowed for this procurement method type")
    if "contractTemplateName" not in self.initial_data:
        pytest.skip("contractTemplateName is not set in the initial data")

    tender_data = deepcopy(self.initial_data)
    tender_data["contractTemplateName"] = "00000000.0002.01"
    tender_data["procuringEntity"]["kind"] = ProcuringEntityKind.CENTRAL

    buyer = deepcopy(test_tender_below_buyer)
    buyer["id"] = uuid4().hex
    buyer["signerInfo"] = test_signer_info
    buyer["identifier"]["id"] = "12345678"
    buyer.pop("contract_owner", None)

    tender_data["buyers"] = [buyer]
    tender_data["items"][0]["relatedBuyer"] = buyer["id"]

    with (
        mock.patch(
            "openprocurement.tender.core.procedure.validation.CONTRACT_OWNER_REQUIRED_FROM",
            calculate_date(get_now(), timedelta(days=1)),
        ),
        mock.patch(
            "openprocurement.tender.core.procedure.validation.CONTRACT_OWNER_REQUIRED_FROM_BY_EDRPOU",
            {"12345678": get_now() - timedelta(days=1)},
        ),
    ):
        response = self.app.post_json("/tenders", {"data": tender_data, "config": self.initial_config}, status=422)
        self.assertEqual(
            response.json["errors"],
            [
                {
                    "location": "body",
                    "name": "buyers.0",
                    "description": {"contract_owner": "This field is required."},
                }
            ],
        )
        tender_data["buyers"][0]["contract_owner"] = "broker"
        response = self.app.post_json("/tenders", {"data": tender_data, "config": self.initial_config})
        self.assertEqual(response.status, "201 Created")
        self.assertEqual(response.json["data"]["buyers"][0]["contract_owner"], "broker")


def set_buyers_contract_owner_consistent(self):
    if ProcuringEntityKind.CENTRAL not in self.allowed_proc_entity_kinds:
        pytest.skip("ProcuringEntityKind.CENTRAL is not allowed for this procurement method type")
    if "contractTemplateName" not in self.initial_data:
        pytest.skip("contractTemplateName is not set in the initial data")

    tender_data = deepcopy(self.initial_data)
    tender_data["contractTemplateName"] = "00000000.0002.01"
    tender_data["procuringEntity"]["kind"] = ProcuringEntityKind.CENTRAL

    buyer_1 = deepcopy(test_tender_below_buyer)
    buyer_1["id"] = uuid4().hex
    buyer_1["signerInfo"] = test_signer_info
    buyer_1["contract_owner"] = "broker"

    buyer_2 = deepcopy(test_tender_below_buyer)
    buyer_2["id"] = uuid4().hex
    buyer_2["signerInfo"] = test_signer_info
    buyer_2.pop("contract_owner", None)

    tender_data["buyers"] = [buyer_1, buyer_2]
    tender_data["items"][0]["relatedBuyer"] = buyer_1["id"]

    response = self.app.post_json("/tenders", {"data": tender_data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "buyers.1",
                "description": {"contract_owner": "should be set for all buyers when set on any buyer"},
            }
        ],
    )

    tender_data["buyers"][1]["contract_owner"] = "broker"
    response = self.app.post_json("/tenders", {"data": tender_data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.json["data"]["buyers"][0]["contract_owner"], "broker")
    self.assertEqual(response.json["data"]["buyers"][1]["contract_owner"], "broker")


def tender_contract_change_rationale_types(self):
    request_path = "/tenders"
    response = self.app.post_json(request_path, {"data": self.initial_data, "config": self.initial_config})
    tender = response.json["data"]
    procurement_method_type = tender["procurementMethodType"]
    self.assertIn("contractChangeRationaleTypes", tender)
    self.assertEqual(tender["contractChangeRationaleTypes"], RATIONALE_TYPES_LAW_4888)

    with mock.patch(LAW_4888_TENDERS_FROM_PATH, calculate_date(get_now(), timedelta(days=1))):
        response = self.app.post_json(request_path, {"data": self.initial_data, "config": self.initial_config})
        if procurement_method_type in LAW_4888_PROCUREMENT_METHOD_TYPES_ENABLED:
            rationale_types = RATIONALE_TYPES_LAW_4888
        elif procurement_method_type in TENDERS_CONTRACT_CHANGE_BASED_ON_DECREE_1178:
            rationale_types = RATIONALE_TYPES_DECREE_1178
        else:
            rationale_types = RATIONALE_TYPES_LAW_922
        self.assertEqual(response.json["data"]["contractChangeRationaleTypes"], rationale_types)

    with mock.patch(
        "openprocurement.tender.core.procedure.state.tender_details.CONTRACT_CHANGE_RATIONALE_TYPES_SET_FROM",
        calculate_date(get_now(), timedelta(days=1)),
    ):
        response = self.app.post_json(request_path, {"data": self.initial_data, "config": self.initial_config})
        self.assertNotIn("contractChangeRationaleTypes", response.json["data"])


def block_switch_to_pre_qualification(self):
    # belowThreshold has no prequalification at all (config.hasPrequalification is always False)
    response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.json["config"]["hasPrequalification"], False)
    token = self.tender_token = response.json["access"]["token"]
    self.tender_id = response.json["data"]["id"]
    self.set_status("active.enquiries")

    response = self.app.patch_json(
        f"/tenders/{self.tender_id}?acc_token={token}",
        {"data": {"status": "active.pre-qualification"}},
        status=403,
    )
    self.assertEqual(response.status, "403 Forbidden")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "data",
                "description": "Can't switch to 'active.pre-qualification' from active.enquiries",
            }
        ],
    )

    response = self.app.get(f"/tenders/{self.tender_id}")
    self.assertEqual(response.json["data"]["status"], "active.enquiries")


def create_tender_remove_field(self):
    data = deepcopy(self.initial_data)
    data["procurementMethodRationale"] = None
    data["funders"] = []

    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    tender = response.json["data"]
    self.assertNotIn("procurementMethodRationale", tender)
    self.assertNotIn("funders", tender)

    tender_doc = self.mongodb.tenders.get(tender["id"])
    self.assertNotIn("procurementMethodRationale", tender_doc)
    self.assertNotIn("funders", tender_doc)


def patch_tender_remove_field(self):
    data = deepcopy(self.initial_data)
    data["procurementMethodRationale"] = "rationale"
    data["funders"] = [deepcopy(test_tender_below_funder)]

    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    tender = response.json["data"]
    token = response.json["access"]["token"]
    self.assertEqual(tender["procurementMethodRationale"], "rationale")
    self.assertEqual(len(tender["funders"]), 1)

    response = self.app.patch_json(
        f"/tenders/{tender['id']}?acc_token={token}",
        {"data": {"procurementMethodRationale": None, "funders": []}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    tender = response.json["data"]
    self.assertNotIn("procurementMethodRationale", tender)
    self.assertNotIn("funders", tender)

    tender_doc = self.mongodb.tenders.get(tender["id"])
    self.assertNotIn("procurementMethodRationale", tender_doc)
    self.assertNotIn("funders", tender_doc)


def create_tender_accelerated(self):
    # the accelerated tender (the sandbox procurementMethodDetails): the durations are divided by the accelerator,
    # the minimal periods of minutes are valid (the days become minutes, the working days are ignored)
    now = get_now()
    data = deepcopy(self.initial_data)
    data["enquiryPeriod"] = {"startDate": now.isoformat(), "endDate": (now + timedelta(minutes=10)).isoformat()}
    data["tenderPeriod"] = {
        "startDate": (now + timedelta(minutes=10)).isoformat(),
        "endDate": (now + timedelta(minutes=20)).isoformat(),
    }

    # without the accelerator the periods are too short
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "enquiryPeriod",
                "description": ["the enquiryPeriod cannot end earlier than 3 full business days after the start"],
            }
        ],
    )
    data["enquiryPeriod"]["endDate"] = calculate_tender_full_date(
        now, timedelta(days=3), tender={}, working_days=True
    ).isoformat()
    data["tenderPeriod"] = {
        "startDate": data["enquiryPeriod"]["endDate"],
        "endDate": (parse_date(data["enquiryPeriod"]["endDate"]) + timedelta(minutes=10)).isoformat(),
    }
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "tenderPeriod",
                "description": ["tenderPeriod must be at least 2 full business days long"],
            }
        ],
    )

    data["enquiryPeriod"]["endDate"] = (now + timedelta(minutes=10)).isoformat()
    data["tenderPeriod"] = {
        "startDate": (now + timedelta(minutes=10)).isoformat(),
        "endDate": (now + timedelta(minutes=20)).isoformat(),
    }
    data["procurementMethodDetails"] = "quick, accelerator=1440"
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    tender = response.json["data"]
    self.assertEqual(tender["enquiryPeriod"]["endDate"], data["enquiryPeriod"]["endDate"])
    self.assertEqual(tender["tenderPeriod"]["endDate"], data["tenderPeriod"]["endDate"])


# CS-22928 procuringEntity.kindDetails / buyers[].kindDetails


def _post_kind_details_tender(self, procuring_entity, status=201, **extra):
    """creates a draft tender with the procuringEntity (and the extra fields)"""
    data = deepcopy(self.initial_data)
    data["status"] = "draft"
    data["procuringEntity"] = procuring_entity
    data.update(extra)
    return self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=status)


def _patch_kind_details_procuring_entity(self, tender, procuring_entity, status=200):
    return self.app.patch_json(
        f"/tenders/{tender['data']['id']}?acc_token={tender['access']['token']}",
        {"data": {"procuringEntity": procuring_entity}},
        status=status,
    )


def _create_public_kind_details_tender(self, data):
    """tender in active.enquiries"""
    # periods are refreshed as setUp does: they may be outdated in a long test run
    self.initial_data = deepcopy(data)
    set_tender_periods(self.initial_data)
    self.create_tender()
    return {"data": {"id": self.tender_id}, "access": {"token": self.tender_token}}


def create_tender_kind_details(self):
    entity = deepcopy(self.initial_data["procuringEntity"])
    kind = entity["kind"]
    reference = get_kind_details_reference(kind)

    with kind_details_required():
        response = _post_kind_details_tender(self, entity, status=422)
        self.assertEqual(response.json["errors"], kind_details_errors({"kindDetails": ["This field is required."]}))

        entity["kindDetails"] = {"title_en": reference["title_en"]}
        response = _post_kind_details_tender(self, entity, status=422)
        self.assertEqual(
            response.json["errors"],
            kind_details_errors({"kindDetails": {"title": ["This field is required."]}}),
        )

        entity["kindDetails"] = {"title": "Інша назва", "title_en": reference["title_en"]}
        response = _post_kind_details_tender(self, entity, status=422)
        self.assertEqual(
            response.json["errors"],
            kind_details_errors({"kindDetails": kind_details_mismatch(kind, "title")}),
        )

        entity["kindDetails"] = {"title": reference["title"], "title_en": "Other title"}
        response = _post_kind_details_tender(self, entity, status=422)
        self.assertEqual(
            response.json["errors"],
            kind_details_errors({"kindDetails": kind_details_mismatch(kind, "title_en")}),
        )

        # title_en isn't required for the tender not published in English
        entity["kindDetails"] = {"title": reference["title"]}
        response = _post_kind_details_tender(self, entity)
        self.assertEqual(response.json["data"]["procuringEntity"]["kind"], kind)
        self.assertEqual(response.json["data"]["procuringEntity"]["kindDetails"], {"title": reference["title"]})

        entity["kindDetails"] = reference
        response = _post_kind_details_tender(self, entity)
        self.assertEqual(response.json["data"]["procuringEntity"]["kindDetails"], reference)


def create_tender_kind_details_not_required(self):
    # before the release kindDetails is optional, but if passed it should match the dictionary
    entity = deepcopy(self.initial_data["procuringEntity"])
    response = _post_kind_details_tender(self, entity)
    self.assertNotIn("kindDetails", response.json["data"]["procuringEntity"])

    entity["kindDetails"] = {"title": "Інша назва"}
    response = _post_kind_details_tender(self, entity, status=422)
    self.assertEqual(
        response.json["errors"],
        kind_details_errors({"kindDetails": kind_details_mismatch(entity["kind"], "title")}),
    )


def create_tender_buyers_kind_details(self):
    entity = deepcopy(self.initial_data["procuringEntity"])
    entity["kind"] = "central"
    entity["kindDetails"] = get_kind_details_reference("central")
    buyer = deepcopy(test_tender_below_buyer)
    buyer["id"] = uuid4().hex
    buyer.pop("kindDetails", None)
    items = deepcopy(self.initial_data["items"])
    for item in items:
        item["relatedBuyer"] = buyer["id"]

    with kind_details_required():
        response = _post_kind_details_tender(self, entity, status=422, buyers=[buyer], items=items)
        self.assertEqual(
            response.json["errors"],
            kind_details_errors([{"kindDetails": ["This field is required."]}], name="buyers"),
        )

        buyer["kindDetails"] = get_kind_details_reference("special")
        response = _post_kind_details_tender(self, entity, status=422, buyers=[buyer], items=items)
        self.assertEqual(
            response.json["errors"],
            kind_details_errors(
                [{"kindDetails": kind_details_mismatch(buyer["kind"], "title", "title_en")}],
                name="buyers",
            ),
        )

        buyer["kindDetails"] = get_kind_details_reference(buyer["kind"])
        response = _post_kind_details_tender(self, entity, buyers=[buyer], items=items)
        self.assertEqual(response.json["data"]["buyers"][0]["kindDetails"], buyer["kindDetails"])


def patch_draft_tender_kind_details(self):
    entity = deepcopy(self.initial_data["procuringEntity"])
    entity["kindDetails"] = get_kind_details_reference(entity["kind"])
    new_kind = "special" if entity["kind"] != "special" else "general"

    with kind_details_required():
        tender = _post_kind_details_tender(self, entity).json

        # kind is changed without kindDetails
        entity["kind"] = new_kind
        response = _patch_kind_details_procuring_entity(self, tender, entity, status=422)
        self.assertEqual(
            response.json["errors"],
            kind_details_errors({"kindDetails": kind_details_mismatch(new_kind, "title", "title_en")}),
        )

        # kind is changed together with kindDetails (draft only)
        entity["kindDetails"] = get_kind_details_reference(new_kind)
        response = _patch_kind_details_procuring_entity(self, tender, entity)
        self.assertEqual(response.json["data"]["procuringEntity"]["kind"], new_kind)
        self.assertEqual(response.json["data"]["procuringEntity"]["kindDetails"], entity["kindDetails"])

        # patch of other fields doesn't touch kindDetails
        entity["name"] = "Нова назва замовника"
        response = _patch_kind_details_procuring_entity(self, tender, entity)
        self.assertEqual(response.json["data"]["procuringEntity"]["kindDetails"], entity["kindDetails"])


def patch_tender_created_before_kind_details_required(self):
    # the tender created before the release has only kind
    entity = deepcopy(self.initial_data["procuringEntity"])
    tender = _post_kind_details_tender(self, entity).json
    self.assertNotIn("kindDetails", tender["data"]["procuringEntity"])

    with kind_details_required(since=get_now()):
        # kindDetails isn't required on patch of such tender
        entity["name"] = "Нова назва замовника"
        entity["kind"] = "special" if entity["kind"] != "special" else "general"
        response = _patch_kind_details_procuring_entity(self, tender, entity)
        self.assertEqual(response.json["data"]["procuringEntity"]["kind"], entity["kind"])
        self.assertNotIn("kindDetails", response.json["data"]["procuringEntity"])

        # but it is required for a new one
        response = _post_kind_details_tender(self, entity, status=422)
        self.assertEqual(response.json["errors"], kind_details_errors({"kindDetails": ["This field is required."]}))


def patch_public_tender_kind_details(self):
    data = with_kind_details(self.initial_data)
    entity = deepcopy(data["procuringEntity"])

    with kind_details_required():
        tender = _create_public_kind_details_tender(self, data)

        new_entity = deepcopy(entity)
        new_entity["kindDetails"] = {"title": entity["kindDetails"]["title"]}
        response = _patch_kind_details_procuring_entity(self, tender, new_entity, status=422)
        self.assertEqual(
            response.json["errors"],
            kind_details_errors("Can't change procuringEntity.kindDetails in a public tender"),
        )

        new_kind = "special" if entity["kind"] != "special" else "general"
        new_entity = deepcopy(entity)
        new_entity["kind"] = new_kind
        new_entity["kindDetails"] = get_kind_details_reference(new_kind)
        response = _patch_kind_details_procuring_entity(self, tender, new_entity, status=422)
        self.assertEqual(
            response.json["errors"],
            kind_details_errors("Can't change procuringEntity.kind in a public tender"),
        )


def patch_public_tender_created_before_kind_details_required(self):
    # kindDetails can't be added to a public tender that has only kind
    data = deepcopy(self.initial_data)
    entity = deepcopy(data["procuringEntity"])
    tender = _create_public_kind_details_tender(self, data)

    entity["kindDetails"] = get_kind_details_reference(entity["kind"])
    response = _patch_kind_details_procuring_entity(self, tender, entity, status=422)
    self.assertEqual(
        response.json["errors"],
        kind_details_errors("Can't change procuringEntity.kindDetails in a public tender"),
    )
