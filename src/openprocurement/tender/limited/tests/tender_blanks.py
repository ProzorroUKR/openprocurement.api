from copy import deepcopy
from datetime import timedelta
from unittest import mock
from unittest.mock import Mock
from uuid import uuid4

from openprocurement.api.constants import (
    RATIONALE_TYPES_DECREE_1178,
    RATIONALE_TYPES_LAW_922,
    ROUTE_PREFIX,
    TENDER_CAUSE,
    TENDER_CAUSE_NEGOTIATION,
    TENDER_CAUSE_NEGOTIATION_QUICK,
    TENDER_CAUSE_REPORTING,
)
from openprocurement.api.constants_env import (
    NEW_NEGOTIATION_CAUSES_FROM,
    RELEASE_2020_04_19,
)
from openprocurement.api.utils import calculate_date, get_now
from openprocurement.tender.open.tests.below_threshold.base import (
    test_tender_below_cancellation,
    test_tender_below_supplier,
)
from openprocurement.tender.core.tests.cancellation import (
    activate_cancellation_after_2020_04_19,
)
from openprocurement.tender.core.tests.mock import patch_market_product, patch_market_category
from openprocurement.tender.core.tests.utils import activate_contract
from openprocurement.tender.limited.constants import (
    LIMITED_COMMON_VALUE_AMOUNT_THRESHOLD,
    cause_choices,
    cause_choices_new,
    cause_choices_quick,
    cause_choices_quick_new,
)
from openprocurement.tender.limited.tests.base import test_lots, test_other_supplier


def create_tender_accreditation(self):
    for broker in ["broker1", "broker3"]:
        self.app.authorization = ("Basic", (broker, ""))
        response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
        self.assertEqual(response.status, "201 Created")
        self.assertEqual(response.content_type, "application/json")

    for broker in ["broker2", "broker4"]:
        self.app.authorization = ("Basic", (broker, ""))
        response = self.app.post_json(
            "/tenders", {"data": self.initial_data, "config": self.initial_config}, status=403
        )
        self.assertEqual(response.status, "403 Forbidden")
        self.assertEqual(response.content_type, "application/json")
        self.assertEqual(
            response.json["errors"][0]["description"], "Broker Accreditation level does not permit tender creation"
        )

    self.app.authorization = ("Basic", ("broker1t", ""))
    response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config}, status=403)
    self.assertEqual(response.status, "403 Forbidden")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(
        response.json["errors"][0]["description"], "Broker Accreditation level does not permit tender creation"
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

    response = self.app.get("/tenders")
    self.assertTrue(ids.startswith(",".join([i["id"] for i in response.json["data"]])))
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

    response = self.app.get("/tenders", params=[("opt_fields", "status")])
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
    self.set_initial_status(response.json)

    while True:
        response = self.app.get("/tenders?mode=test")
        self.assertEqual(response.status, "200 OK")
        if len(response.json["data"]) == 1:
            break
    self.assertEqual(len(response.json["data"]), 1)

    response = self.app.get("/tenders?mode=_all_")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 4)


def tender_award_create(self):
    data = self.initial_data.copy()
    award_id = "1234" * 8
    data["awards"] = [
        {
            "suppliers": [test_tender_below_supplier],
            "subcontractingDetails": "Details",
            "status": "pending",
            "qualified": True,
            "id": award_id,
        }
    ]

    data["contracts"] = [{"title": "contract title", "description": "contract description", "awardID": award_id}]
    response = self.app.post_json("/tenders", {"data": data}, status=422)
    self.assertCountEqual(
        response.json["errors"],
        [
            {"location": "body", "name": "awards", "description": "Rogue field"},
            {"location": "body", "name": "contracts", "description": "Rogue field"},
        ],
    )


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

    while True:
        response = self.app.get("/tenders?feed=changes")
        self.assertTrue(ids.startswith(",".join([i["id"] for i in response.json["data"]])))
        if len(response.json["data"]) == 3:
            break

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
    self.set_initial_status(response.json)

    while True:
        response = self.app.get("/tenders?feed=changes&mode=test")
        self.assertEqual(response.status, "200 OK")
        if len(response.json["data"]) == 1:
            break
    self.assertEqual(len(response.json["data"]), 1)

    response = self.app.get("/tenders?feed=changes&mode=_all_")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 4)


def create_tender_invalid(self):
    request_path = "/tenders"

    response = self.app.post_json(
        request_path, {"data": {"procurementMethodType": "reporting", "invalid_field": "invalid_value"}}, status=422
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"], [{"description": "Rogue field", "location": "body", "name": "invalid_field"}]
    )

    response = self.app.post_json(
        request_path, {"data": {"procurementMethodType": "reporting", "value": "invalid_value"}}, status=422
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": ["Please use a mapping for this field or Value instance instead of str."],
                "location": "body",
                "name": "value",
            }
        ],
    )

    response = self.app.post_json(
        request_path, {"data": {"procurementMethodType": "reporting", "procurementMethod": "invalid_value"}}, status=422
    )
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

    data = deepcopy(self.initial_data)
    data["procurementMethod"] = "open"
    response = self.app.post_json(request_path, {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertIn(
        {
            "description": "procurementMethod should be limited",
            "location": "body",
            "name": "procurementMethod",
        },
        response.json["errors"],
    )

    data = self.initial_data["items"][0].pop("additionalClassifications")
    cpv_code = self.initial_data["items"][0]["classification"]["id"]
    self.initial_data["items"][0]["classification"]["id"] = "99999999-9"
    response = self.app.post_json(
        request_path,
        {
            "data": self.initial_data,
            "config": self.initial_config,
        },
        status=201,
    )
    self.initial_data["items"][0]["additionalClassifications"] = data
    self.initial_data["items"][0]["classification"]["id"] = cpv_code
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")

    data = self.initial_data["items"][0]["additionalClassifications"][0]["scheme"]
    self.initial_data["items"][0]["additionalClassifications"][0]["scheme"] = "Не ДКПП"
    cpv_code = self.initial_data["items"][0]["classification"]["id"]
    self.initial_data["items"][0]["classification"]["id"] = "99999999-9"
    response = self.app.post_json(request_path, {"data": self.initial_data}, status=422)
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
    response = self.app.post_json(request_path, {"data": self.initial_data}, status=422)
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
    response = self.app.post_json(request_path, {"data": self.initial_data}, status=422)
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
    tender_data = deepcopy(self.initial_data)
    tender_data["mainProcurementCategory"] = "goods"
    response = self.app.post_json(request_path, {"data": tender_data, "config": self.initial_config}, status=422)
    self.initial_data["items"] = self.initial_data["items"][:1]
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [{"description": ["CPV class of items (1921, 4461) should be identical"], "location": "body", "name": "items"}],
    )

    data = deepcopy(self.initial_data)
    del data["items"][0]["deliveryDate"]
    response = self.app.post_json(request_path, {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [{"description": [{"deliveryDate": ["This field is required."]}], "location": "body", "name": "items"}],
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
    config.update({"minBidsNumber": 2})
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
        [{"description": "2 is greater than the maximum of 1", "location": "body", "name": "config.minBidsNumber"}],
    )


def field_relatedLot(self):
    request_path = "/tenders"
    data = deepcopy(self.initial_data)
    data["items"][0]["relatedLot"] = uuid4().hex
    response = self.app.post_json(request_path, {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": [{"relatedLot": ["This option is not available"]}],
                "location": "body",
                "name": "items",
            }
        ],
    )


def create_tender_generated(self):
    data = self.initial_data.copy()
    data.update({"id": "hash"})
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    tender = response.json["data"]
    fields = [
        "id",
        "dateCreated",
        "dateModified",
        "tenderID",
        "status",
        "items",
        "value",
        "procuringEntity",
        "owner",
        "procurementMethod",
        "procurementMethodType",
        "title",
        "date",
        "mainProcurementCategory",
        "milestones",
        "procurementMethodRationale",
        "contractChangeRationaleTypes",
    ]
    if "lots" in self.initial_data:
        fields.append("lots")
    if "procurementMethodDetails" in self.initial_data:
        fields.append("procurementMethodDetails")
    if self.initial_data["procurementMethodType"] in ("negotiation", "negotiation.quick"):
        fields.append("causeDetails")
    self.assertEqual(set(tender), set(fields))
    self.assertNotEqual(data["id"], tender["id"])


def create_tender_draft(self):
    data = self.initial_data.copy()
    data.update({"status": "draft"})
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    tender = response.json["data"]
    owner_token = response.json["access"]["token"]
    self.assertEqual(tender["status"], "draft")

    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], owner_token), {"data": {"value": {"amount": 100}}}, status=403
    )
    self.assertEqual(response.status, "403 Forbidden")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [{"description": "Can't update tender in current (draft) status", "location": "body", "name": "data"}],
    )

    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], owner_token), {"data": {"status": "active"}}
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    tender = response.json["data"]
    self.assertEqual(tender["status"], "active")

    response = self.app.get("/tenders/{}".format(tender["id"]))
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    tender = response.json["data"]
    self.assertEqual(tender["status"], "active")


def create_tender(self):
    response = self.app.get("/tenders")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 0)

    response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    tender = response.json["data"]
    tender_set = set(tender)
    if "procurementMethodDetails" in tender_set:
        tender_set.remove("procurementMethodDetails")
    if "causeDescription" in tender_set:
        tender_set.remove("causeDescription")
    self.assertEqual(
        tender_set - set(self.initial_data),
        {
            "id",
            "date",
            "dateModified",
            "dateCreated",
            "owner",
            "tenderID",
            "status",
            "procurementMethod",
            "contractChangeRationaleTypes",
        },
    )
    self.assertIn(tender["id"], response.headers["Location"])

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

    response = self.app.post_json("/tenders?opt_pretty=1", {"data": self.initial_data, "config": self.initial_config})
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

    data = deepcopy(self.initial_data)
    del data["items"][0]["deliveryAddress"]["postalCode"]
    del data["items"][0]["deliveryAddress"]["locality"]
    del data["items"][0]["deliveryAddress"]["streetAddress"]
    del data["items"][0]["deliveryAddress"]["region"]
    response = self.app.post_json(
        "/tenders",
        {
            "data": data,
            "config": self.initial_config,
        },
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    self.assertNotIn("postalCode", response.json["data"]["items"][0]["deliveryAddress"])
    self.assertNotIn("locality", response.json["data"]["items"][0]["deliveryAddress"])
    self.assertNotIn("streetAddress", response.json["data"]["items"][0]["deliveryAddress"])
    self.assertNotIn("region", response.json["data"]["items"][0]["deliveryAddress"])

    initial_data = deepcopy(self.initial_data)
    initial_data["items"][0]["classification"]["id"] = "99999999-9"
    additional_classification = initial_data["items"][0].pop("additionalClassifications")
    additional_classification[0]["scheme"] = "specialNorms"

    response = self.app.post_json(
        "/tenders",
        {
            "data": initial_data,
            "config": self.initial_config,
        },
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    tender = response.json["data"]
    self.assertEqual(tender["items"][0]["classification"]["id"], "99999999-9")
    self.assertNotIn("additionalClassifications", tender["items"][0])

    initial_data["items"][0]["additionalClassifications"] = additional_classification
    response = self.app.post_json(
        "/tenders",
        {
            "data": initial_data,
            "config": self.initial_config,
        },
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    tender = response.json["data"]
    self.assertEqual(tender["items"][0]["classification"]["id"], "99999999-9")
    self.assertEqual(tender["items"][0]["additionalClassifications"], additional_classification)


def patch_tender(self):
    response = self.app.get("/tenders")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 0)

    response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    owner_token = response.json["access"]["token"]
    response = self.set_initial_status(response.json)
    tender = response.json["data"]
    item_id = tender["items"][0]["id"]
    dateModified = tender.pop("dateModified")

    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], owner_token),
        {"data": {"procurementMethodRationale": "Limited"}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    new_tender = response.json["data"]
    new_dateModified = new_tender.pop("dateModified")
    tender["procurementMethodRationale"] = "Limited"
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

    revisions = self.mongodb.tenders.get(tender["id"]).get("revisions")
    self.assertEqual(revisions[-1]["changes"][0]["op"], "replace")
    self.assertEqual(revisions[-1]["changes"][0]["path"], "/procurementMethodRationale")

    item = deepcopy(self.initial_data["items"][0])
    item["id"] = item_id
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], owner_token),
        {"data": {"items": [item]}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")

    item = deepcopy(self.initial_data["items"][0])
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
        "/tenders/{}?acc_token={}".format(tender["id"], owner_token),
        {"data": {"items": [item]}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(len(response.json["data"]["items"]), 1)

    item = deepcopy(self.initial_data["items"][0])
    item["id"] = item_id
    item["classification"] = {
        "scheme": "ДК021",
        "id": "55523100-3",
        "description": "Послуги з харчування у школах",
    }
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], owner_token),
        {"data": {"items": [item]}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")

    item = deepcopy(self.initial_data["items"][0])
    item["id"] = item_id
    item["additionalClassifications"] = [tender["items"][0]["additionalClassifications"][0] for i in range(3)]
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], owner_token),
        {"data": {"items": [item]}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")

    item = deepcopy(self.initial_data["items"][0])
    item["id"] = item_id
    item["additionalClassifications"] = tender["items"][0]["additionalClassifications"]
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], owner_token),
        {"data": {"items": [item]}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")

    # The following operations are performed for a proper transition to the "Complete" tender status

    award_data = {
        "suppliers": [test_tender_below_supplier],
        "status": "pending",
        "value": {"amount": 40, "currency": "UAH", "valueAddedTaxIncluded": False},
    }
    if tender.get("lots"):
        award_data["lotID"] = tender["lots"][0]["id"]
    response = self.app.post_json(
        "/tenders/{}/awards?acc_token={}".format(tender["id"], owner_token),
        {"data": award_data},
    )
    award_id = response.json["data"]["id"]
    self.add_sign_doc(tender["id"], owner_token, docs_url=f"/awards/{award_id}/documents")
    response = self.app.patch_json(
        "/tenders/{}/awards/{}?acc_token={}".format(tender["id"], award_id, owner_token),
        {"data": {"status": "active", "qualified": True}},
    )

    response = self.app.get("/tenders/{}/contracts".format(tender["id"]))
    contract_id = response.json["data"][0]["id"]

    save_tender = self.mongodb.tenders.get(tender["id"])
    for i in save_tender.get("awards", []):
        if i.get("complaintPeriod", {}):  # works for negotiation tender
            i["complaintPeriod"]["endDate"] = i["complaintPeriod"]["startDate"]
    self.mongodb.tenders.save(save_tender)

    activate_contract(self, tender["id"], contract_id, owner_token, owner_token)

    response = self.app.get("/tenders/{}".format(tender["id"]))
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["status"], "complete")

    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], owner_token), {"data": {"status": "active"}}, status=403
    )
    self.assertEqual(response.status, "403 Forbidden")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["errors"][0]["description"], "Can't update tender in current (complete) status")


def field_relatedLot_negotiation(self):
    request_path = "/tenders"
    data = deepcopy(self.initial_data)
    data["items"][0]["relatedLot"] = uuid4().hex
    response = self.app.post_json(request_path, {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": [{"relatedLot": ["relatedLot should be one of lots"]}],
                "location": "body",
                "name": "items",
            }
        ],
    )


def changing_tender_after_award(self):
    response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
    tender_id = self.tender_id = response.json["data"]["id"]
    owner_token = response.json["access"]["token"]
    self.set_initial_status(response.json)

    # create lot
    response = self.app.post_json(
        "/tenders/{}/lots?acc_token={}".format(tender_id, owner_token), {"data": self.test_lots_data[0]}
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    first_lot = response.json["data"]

    # create second lot
    response = self.app.post_json(
        "/tenders/{}/lots?acc_token={}".format(tender_id, owner_token), {"data": self.test_lots_data[0]}
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")

    # change tender
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender_id, owner_token), {"data": {"description": "New description"}}
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["description"], "New description")

    # first award
    response = self.app.post_json(
        "/tenders/{}/awards?acc_token={}".format(tender_id, owner_token),
        {
            "data": {
                "suppliers": [test_tender_below_supplier],
                "value": {"amount": 40, "currency": "UAH", "valueAddedTaxIncluded": False},
                "status": "pending",
                "lotID": first_lot["id"],
                "qualified": True,
            }
        },
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")

    # change tender
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender_id, owner_token),
        {"data": {"description": "New description new"}},
        status=403,
    )
    self.assertEqual(response.status, "403 Forbidden")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["errors"][0]["description"], "Can't update tender when there is at least one award.")


def initial_lot_date(self):
    # create tender were initial data has lots
    data = deepcopy(self.initial_data)
    data["lots"] = [self.initial_lots[0], self.test_lots_data[0]]
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    tender_id = self.tender_id = response.json["data"]["id"]
    owner_token = response.json["access"]["token"]

    # check if initial lots have date
    response = self.app.get("/tenders/{}".format(tender_id))
    lots = response.json["data"]["lots"]
    self.assertIn("date", lots[0])
    self.assertIn("date", lots[1])

    # create lot
    response = self.app.post_json(
        "/tenders/{}/lots?acc_token={}".format(tender_id, owner_token), {"data": self.test_lots_data[0]}
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")

    # check all lots has a initial date
    response = self.app.get("/tenders/{}".format(tender_id))
    lots = response.json["data"]["lots"]
    self.assertIn("date", lots[0])
    self.assertIn("date", lots[1])
    self.assertIn("date", lots[2])


def tender_status_change(self):
    # empty tenders listing
    response = self.app.get("/tenders")
    self.assertEqual(response.json["data"], [])
    # create tender
    response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
    tender_id = self.tender_id = response.json["data"]["id"]
    owner_token = response.json["access"]["token"]
    self.set_initial_status(response.json)

    self.app.authorization = ("Basic", ("chronograph", ""))
    response = self.app.patch_json("/tenders/{}".format(tender_id), {"data": {"status": "complete"}}, status=403)
    self.assertEqual(response.status, "403 Forbidden")

    self.app.authorization = ("Basic", ("broker", ""))
    response = self.app.patch_json("/tenders/{}".format(tender_id), {"data": {"status": "complete"}}, status=403)
    self.assertEqual(response.status, "403 Forbidden")
    # check status
    response = self.app.get("/tenders/{}".format(tender_id))
    self.assertEqual(response.json["data"]["status"], "active")

    # try to mark tender complete
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender_id, owner_token), {"data": {"status": "complete"}}, status=422
    )
    self.assertEqual(response.json["errors"][0]["name"], "status")

    # try to mark tender draft
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender_id, owner_token), {"data": {"status": "draft"}}, status=422
    )
    self.assertEqual(response.json["errors"][0]["name"], "status")


def tender_negotiation_status_change(self):
    # empty tenders listing
    response = self.app.get("/tenders")
    self.assertEqual(response.json["data"], [])
    # create tender
    response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
    tender_id = self.tender_id = response.json["data"]["id"]
    owner_token = response.json["access"]["token"]
    self.set_initial_status(response.json)

    self.app.authorization = ("Basic", ("broker", ""))
    response = self.app.patch_json("/tenders/{}".format(tender_id), {"data": {"status": "complete"}}, status=403)
    self.assertEqual(response.status, "403 Forbidden")
    # check status
    response = self.app.get("/tenders/{}".format(tender_id))
    self.assertEqual(response.json["data"]["status"], "active")

    # try to mark tender complete
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender_id, owner_token), {"data": {"status": "complete"}}, status=422
    )
    self.assertEqual(response.json["errors"][0]["name"], "status")

    # try to mark tender draft
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender_id, owner_token), {"data": {"status": "draft"}}, status=422
    )
    self.assertEqual(response.json["errors"][0]["name"], "status")


def single_award_tender(self):
    # empty tenders listing
    response = self.app.get("/tenders")
    self.assertEqual(response.json["data"], [])
    # create tender
    response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
    tender_id = self.tender_id = response.json["data"]["id"]
    owner_token = response.json["access"]["token"]
    tender_lots = response.json["data"].get("lots")
    self.set_initial_status(response.json)

    # get awards
    response = self.app.get("/tenders/{}/awards?acc_token={}".format(tender_id, owner_token))
    self.assertEqual(response.json["data"], [])

    # create award
    award_data = {}
    if tender_lots:
        award_data["lotID"] = tender_lots[0]["id"]
    response = self.app.post_json(
        "/tenders/{}/awards".format(tender_id),
        {"data": {"suppliers": [test_tender_below_supplier], "value": {"amount": 500}}},
        status=403,
    )
    self.assertEqual(response.status, "403 Forbidden")
    award_data.update({"suppliers": [test_tender_below_supplier], "value": {"amount": 500}})
    response = self.app.post_json(
        "/tenders/{}/awards?acc_token={}".format(tender_id, owner_token),
        {"data": award_data},
    )
    self.assertEqual(response.status, "201 Created")

    # get awards
    response = self.app.get("/tenders/{}/awards?acc_token={}".format(tender_id, owner_token))

    # get pending award
    award_id = [i["id"] for i in response.json["data"] if i["status"] == "pending"][0]

    # set award as active
    self.add_sign_doc(tender_id, owner_token, docs_url=f"/awards/{award_id}/documents")
    self.app.patch_json(
        "/tenders/{}/awards/{}?acc_token={}".format(tender_id, award_id, owner_token),
        {"data": {"status": "active", "qualified": True}},
    )

    # get contract id
    response = self.app.get("/tenders/{}".format(tender_id))
    contract = response.json["data"]["contracts"][-1]
    contract_id = contract["id"]

    # time travel
    tender = self.mongodb.tenders.get(tender_id)
    for i in tender.get("awards", []):
        if i.get("complaintPeriod", {}):  # reporting procedure does not have complaintPeriod
            i["complaintPeriod"]["endDate"] = i["complaintPeriod"]["startDate"]
    self.mongodb.tenders.save(tender)

    # sign contract
    activate_contract(self, tender_id, contract_id, owner_token, owner_token)
    # check status
    response = self.app.get("/tenders/{}".format(tender_id))
    self.assertEqual(response.json["data"]["status"], "complete")

    # create new tender
    response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
    tender_id = self.tender_id = response.json["data"]["id"]
    owner_token = response.json["access"]["token"]
    self.set_initial_status(response.json)

    # create award
    award_data.update({"suppliers": [test_tender_below_supplier], "qualified": True, "value": {"amount": 500}})
    response = self.app.post_json(
        "/tenders/{}/awards?acc_token={}".format(tender_id, owner_token),
        {"data": award_data},
    )
    self.assertEqual(response.status, "201 Created")

    # get awards
    response = self.app.get("/tenders/{}/awards?acc_token={}".format(tender_id, owner_token))
    self.assertEqual(len(response.json["data"]), 1)

    # get last award
    award_id = [i["id"] for i in response.json["data"] if i["status"] == "pending"][-1]

    # set award as active
    self.add_sign_doc(tender_id, owner_token, docs_url=f"/awards/{award_id}/documents")
    self.app.patch_json(
        "/tenders/{}/awards/{}?acc_token={}".format(tender_id, award_id, owner_token),
        {"data": {"status": "active", "qualified": True}},
    )

    # get contract id
    response = self.app.get("/tenders/{}".format(tender_id))
    contract = response.json["data"]["contracts"][-1]
    self.assertEqual(contract["awardID"], award_id)

    # time travel
    tender = self.mongodb.tenders.get(tender_id)
    for i in tender.get("awards", []):
        if i.get("complaintPeriod", {}):  # reporting procedure does not have complaintPeriod
            i["complaintPeriod"]["endDate"] = i["complaintPeriod"]["startDate"]
    self.mongodb.tenders.save(tender)

    # set award to cancelled
    response = self.app.patch_json(
        "/tenders/{}/awards/{}?acc_token={}".format(tender_id, award_id, owner_token), {"data": {"status": "cancelled"}}
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["status"], "cancelled")

    # tender status remains the same
    response = self.app.get("/tenders/{}".format(tender_id))
    self.assertEqual(response.json["data"]["status"], "active")


def multiple_awards_tender(self):
    # empty tenders listing
    response = self.app.get("/tenders")
    self.assertEqual(response.json["data"], [])
    # create tender
    response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
    tender_id = self.tender_id = response.json["data"]["id"]
    owner_token = response.json["access"]["token"]
    tender_lots = response.json["data"].get("lots")
    self.set_initial_status(response.json)

    # get awards
    response = self.app.get("/tenders/{}/awards?acc_token={}".format(tender_id, owner_token))
    self.assertEqual(response.json["data"], [])

    # create award
    award_data = {}
    if tender_lots:
        award_data["lotID"] = tender_lots[0]["id"]
    response = self.app.post_json(
        "/tenders/{}/awards".format(tender_id),
        {"data": {"suppliers": [test_tender_below_supplier], "qualified": True, "value": {"amount": 500}}},
        status=403,
    )
    self.assertEqual(response.status, "403 Forbidden")

    award_data.update({"suppliers": [test_tender_below_supplier], "qualified": True, "value": {"amount": 500}})
    response = self.app.post_json(
        "/tenders/{}/awards?acc_token={}".format(tender_id, owner_token),
        {"data": award_data},
    )
    self.assertEqual(response.status, "201 Created")
    award = response.json["data"]

    self.add_sign_doc(tender_id, owner_token, docs_url=f"/awards/{award['id']}/documents")
    response = self.app.patch_json(
        "/tenders/{}/awards/{}?acc_token={}".format(tender_id, award["id"], owner_token),
        {"data": {"status": "active", "qualified": True}},
    )
    self.assertEqual(response.status, "200 OK")

    award_data.update({"suppliers": [test_tender_below_supplier], "qualified": True, "value": {"amount": 501}})
    response = self.app.post_json(
        "/tenders/{}/awards?acc_token={}".format(tender_id, owner_token),
        {"data": award_data},
        status=403,
    )
    self.assertEqual(response.status, "403 Forbidden")
    self.assertEqual(
        response.json["errors"][0]["description"],
        f"Can't create new award{' on lot' if tender_lots else ''} while any (active) award exists",
    )

    response = self.app.patch_json(
        "/tenders/{}/awards/{}?acc_token={}".format(tender_id, award["id"], owner_token),
        {"data": {"status": "cancelled"}},
    )

    award_data.update({"suppliers": [test_tender_below_supplier], "qualified": True, "value": {"amount": 505}})
    response = self.app.post_json(
        "/tenders/{}/awards?acc_token={}".format(tender_id, owner_token),
        {"data": award_data},
    )
    self.assertEqual(response.status, "201 Created")

    # get awards
    response = self.app.get("/tenders/{}/awards?acc_token={}".format(tender_id, owner_token))
    self.assertEqual(len(response.json["data"]), 2)

    # get last award
    award_id = [i["id"] for i in response.json["data"] if i["status"] == "pending"][-1]

    # set award as active
    self.add_sign_doc(tender_id, owner_token, docs_url=f"/awards/{award_id}/documents")
    self.app.patch_json(
        "/tenders/{}/awards/{}?acc_token={}".format(tender_id, award_id, owner_token),
        {"data": {"status": "active", "qualified": True}},
    )

    # get contract id
    response = self.app.get("/tenders/{}".format(tender_id))
    contract = response.json["data"]["contracts"][-1]
    self.assertEqual(contract["awardID"], award_id)

    # time travel
    tender = self.mongodb.tenders.get(tender_id)
    for i in tender.get("awards", []):
        if i.get("complaintPeriod", {}):  # reporting procedure does not have complaintPeriod
            i["complaintPeriod"]["endDate"] = i["complaintPeriod"]["startDate"]
    self.mongodb.tenders.save(tender)

    activate_contract(self, tender_id, contract["id"], owner_token, owner_token)

    # check status
    response = self.app.get("/tenders/{}".format(tender_id))
    self.assertEqual(response.json["data"]["status"], "complete")


def tender_cancellation(self):
    # empty tenders listing
    response = self.app.get("/tenders")
    self.assertEqual(response.json["data"], [])
    # create tender
    response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
    tender_id = self.tender_id = response.json["data"]["id"]
    owner_token = self.tender_token = response.json["access"]["token"]
    response = self.set_initial_status(response.json)

    # create cancellation
    cancellation = deepcopy(test_tender_below_cancellation)
    cancellation.update({"reason": "invalid conditions", "status": "active"})
    response = self.app.post_json(
        "/tenders/{}/cancellations?acc_token={}".format(tender_id, owner_token),
        {"data": cancellation},
    )
    self.assertEqual(response.status, "201 Created")
    cacnellation_id = response.json["data"]["id"]
    if get_now() > RELEASE_2020_04_19:
        activate_cancellation_after_2020_04_19(self, cacnellation_id, tender_id, owner_token)

    response = self.app.get("/tenders/{}".format(tender_id))
    self.assertEqual(response.status, "200 OK")
    tender = response.json["data"]
    self.assertEqual(tender["status"], "cancelled")

    # create tender
    response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
    tender_id = self.tender_id = response.json["data"]["id"]
    owner_token = response.json["access"]["token"]
    response = self.set_initial_status(response.json)

    # create award
    award_data = {}
    if tender.get("lots"):
        award_data["lotID"] = tender["lots"][0]["id"]
    award_data.update({"suppliers": [test_tender_below_supplier], "qualified": True, "value": {"amount": 500}})
    response = self.app.post_json(
        "/tenders/{}/awards?acc_token={}".format(tender_id, owner_token),
        {"data": award_data},
    )
    self.assertEqual(response.status, "201 Created")

    # create cancellation
    cancellation = deepcopy(test_tender_below_cancellation)
    cancellation.update({"reason": "invalid conditions", "status": "active"})
    response = self.app.post_json(
        "/tenders/{}/cancellations?acc_token={}".format(tender_id, owner_token),
        {"data": cancellation},
    )
    self.assertEqual(response.status, "201 Created")
    cancellation_id = response.json["data"]["id"]
    if get_now() > RELEASE_2020_04_19:
        activate_cancellation_after_2020_04_19(self, cancellation_id, tender_id, owner_token)
    response = self.app.get("/tenders/{}".format(tender_id))
    self.assertEqual(response.status, "200 OK")
    tender = response.json["data"]
    self.assertEqual(tender["status"], "cancelled")

    # create tender
    response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
    tender_id = self.tender_id = self.tender_id = response.json["data"]["id"]
    owner_token = self.tender_token = response.json["access"]["token"]
    self.set_initial_status(response.json)

    # create award
    award_data.update({"suppliers": [test_tender_below_supplier], "qualified": True, "value": {"amount": 500}})
    response = self.app.post_json(
        "/tenders/{}/awards?acc_token={}".format(tender_id, owner_token),
        {"data": award_data},
    )
    self.assertEqual(response.status, "201 Created")
    # get awards
    response = self.app.get("/tenders/{}/awards?acc_token={}".format(tender_id, owner_token))
    self.assertEqual(len(response.json["data"]), 1)
    award = response.json["data"][0]
    self.assertEqual(award["status"], "pending")

    # set award as active
    self.add_sign_doc(tender_id, owner_token, docs_url=f"/awards/{award['id']}/documents")
    response = self.app.patch_json(
        "/tenders/{}/awards/{}?acc_token={}".format(tender_id, award["id"], owner_token),
        {"data": {"status": "active", "qualified": True}},
    )
    self.assertEqual(response.status, "200 OK")

    # get contract id
    response = self.app.get("/tenders/{}".format(tender_id))
    contract = response.json["data"]["contracts"][-1]

    self.set_all_awards_complaint_period_end()

    # create cancellation in stand still
    cancellation = deepcopy(test_tender_below_cancellation)
    cancellation.update({"reason": "invalid conditions", "status": "active"})
    response = self.app.post_json(
        "/tenders/{}/cancellations?acc_token={}".format(tender_id, owner_token),
        {"data": cancellation},
    )
    self.assertEqual(response.status, "201 Created")
    cancellation_id = response.json["data"]["id"]
    if get_now() > RELEASE_2020_04_19:
        activate_cancellation_after_2020_04_19(self, cancellation_id, tender_id, owner_token)

    response = self.app.get("/tenders/{}".format(tender_id))
    self.assertEqual(response.status, "200 OK")
    tender = response.json["data"]
    self.assertEqual(tender["status"], "cancelled")

    # create tender
    response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
    tender_id = self.tender_id = self.tender_id = response.json["data"]["id"]
    owner_token = self.tender_token = response.json["access"]["token"]
    response = self.set_initial_status(response.json)

    # create award
    award_data.update({"suppliers": [test_tender_below_supplier], "qualified": True, "value": {"amount": 500}})
    response = self.app.post_json(
        "/tenders/{}/awards?acc_token={}".format(tender_id, owner_token),
        {"data": award_data},
    )
    self.assertEqual(response.status, "201 Created")
    # get awards
    response = self.app.get("/tenders/{}/awards?acc_token={}".format(tender_id, owner_token))
    self.assertEqual(len(response.json["data"]), 1)
    award = response.json["data"][0]
    self.assertEqual(award["status"], "pending")

    # set award as active
    self.add_sign_doc(tender_id, owner_token, docs_url=f"/awards/{award['id']}/documents")
    response = self.app.patch_json(
        "/tenders/{}/awards/{}?acc_token={}".format(tender_id, award["id"], owner_token),
        {"data": {"status": "active", "qualified": True}},
    )
    self.assertEqual(response.status, "200 OK")

    # get contract id
    response = self.app.get("/tenders/{}".format(tender_id))
    contract = response.json["data"]["contracts"][-1]
    contract_id = contract["id"]

    tender = self.mongodb.tenders.get(tender_id)
    for i in tender.get("awards", []):
        if i.get("complaintPeriod", {}):  # works for negotiation tender
            i["complaintPeriod"]["endDate"] = i["complaintPeriod"]["startDate"]
    self.mongodb.tenders.save(tender)

    # sign contract
    self.set_status("complete")

    self.set_all_awards_complaint_period_end()

    # create cancellation
    cancellation = deepcopy(test_tender_below_cancellation)
    cancellation.update({"reason": "invalid conditions", "status": "active"})
    response = self.app.post_json(
        "/tenders/{}/cancellations?acc_token={}".format(tender_id, owner_token),
        {"data": cancellation},
        status=403,
    )
    self.assertEqual(response.status, "403 Forbidden")

    response = self.app.get("/tenders/{}".format(tender_id))
    self.assertEqual(response.status, "200 OK")
    tender = response.json["data"]
    self.assertEqual(tender["status"], "complete")


def tender_cause(self):
    data = deepcopy(self.initial_data)

    del data["causeDetails"]
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [{"description": "This field is required.", "location": "body", "name": "causeDetails"}],
    )

    data["causeDetails"] = {"code": "additionalPurchase", "scheme": "LAW922", "description": "test"}
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")

    tender_id = self.tender_id = response.json["data"]["id"]
    owner_token = response.json["access"]["token"]

    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender_id, owner_token),
        {"data": {"causeDetails": {"code": "defenseNeeds", "scheme": "LAW922", "description": "test"}}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["causeDetails"]["code"], "defenseNeeds")


def tender_cause_quick(self):
    data = deepcopy(self.initial_data)
    data.pop("cause", None)
    del data["causeDetails"]

    constant_target_1 = "openprocurement.tender.limited.procedure.state.tender_details.QUICK_CAUSE_REQUIRED_FROM"
    constant_target_2 = "openprocurement.tender.limited.procedure.state.tender_details.CAUSE_DETAILS_REQUIRED_FROM"

    with (
        mock.patch(constant_target_1, calculate_date(get_now(), timedelta(days=1))),
        mock.patch(constant_target_2, calculate_date(get_now(), timedelta(days=1))),
    ):
        response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})

    self.assertEqual(response.status, "201 Created")

    with mock.patch(constant_target_1, get_now() - timedelta(days=1)):
        response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)

    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [{"description": "This field is required.", "location": "body", "name": "causeDetails"}],
    )

    data["causeDetails"] = {"code": "tenderDecisionAppeal", "scheme": "LAW922", "description": "test"}

    with mock.patch(constant_target_1, get_now() - timedelta(days=1)):
        response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})

    self.assertEqual(response.status, "201 Created")


def tender_cause_choices(self):
    constant_target = "openprocurement.tender.limited.procedure.state.tender_details.CAUSE_DETAILS_REQUIRED_FROM"
    data = deepcopy(self.initial_data)

    data["cause"] = "unexisting value"
    with mock.patch(constant_target, calculate_date(get_now(), timedelta(days=1))):
        response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
        self.assertEqual(response.status, "422 Unprocessable Entity")
        self.assertEqual(response.content_type, "application/json")
        self.assertEqual(response.json["status"], "error")

    if get_now() > NEW_NEGOTIATION_CAUSES_FROM:
        cause_choices_map = {
            "negotiation": cause_choices_new,
            "negotiation.quick": cause_choices_quick_new,
        }
    else:
        cause_choices_map = {
            "negotiation": cause_choices,
            "negotiation.quick": cause_choices_quick,
        }

    choices = cause_choices_map.get(data["procurementMethodType"])

    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": ["Value must be one of ['{}'].".format("', '".join(choices))],
                "location": "body",
                "name": "cause",
            }
        ],
    )

    del data["cause"]
    data["causeDetails"] = {
        "code": "hematopoieticStemCells",
        "description": "test",
    }  # value from another dictionary
    cause_choices_map = {
        "negotiation": list(TENDER_CAUSE_NEGOTIATION.keys()),
        "negotiation.quick": list(TENDER_CAUSE_NEGOTIATION_QUICK.keys()),
    }
    choices = cause_choices_map.get(data["procurementMethodType"])
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": {"code": [f"Value must be one of {choices}."]},
                "location": "body",
                "name": "causeDetails",
            }
        ],
    )


def tender_cause_desc(self):
    data = deepcopy(self.initial_data)
    del data["causeDetails"]["description"]
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": {"description": ["This field is required."]},
                "location": "body",
                "name": "causeDetails",
            }
        ],
    )  # causeDetails.description is required

    data["causeDetails"]["description"] = "blue pine"
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.json["data"]["causeDetails"]["description"], "blue pine")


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
    token = response.json["access"]["token"]
    self.tender_id = tender["id"]

    # test success update tender in active status
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], token), {"data": {"mainProcurementCategory": "services"}}
    )
    self.assertEqual(response.status, "200 OK")
    self.assertIn("mainProcurementCategory", response.json["data"])
    self.assertEqual(response.json["data"]["mainProcurementCategory"], "services")


def tender_set_fund_organizations(self):
    data = deepcopy(self.initial_data)
    data["funders"] = [{"name": "Запишіть в тєтрадку"}]

    resp = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=201)
    result = resp.json["data"]
    self.assertEqual([{"name": "Запишіть в тєтрадку"}], result["funders"])


def tender_cause_reporting(self):
    constant_target = "openprocurement.tender.limited.procedure.state.tender_details.CAUSE_DETAILS_REQUIRED_FROM"
    data = deepcopy(self.initial_data)
    del data["procurementMethodRationale"]
    for category, value in LIMITED_COMMON_VALUE_AMOUNT_THRESHOLD.items():
        data["mainProcurementCategory"] = category
        data["value"]["amount"] = value
        with mock.patch(constant_target, calculate_date(get_now(), timedelta(days=1))):
            response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
            self.assertEqual(
                response.json["errors"],
                [
                    {"location": "body", "name": "cause", "description": "This field is required."},
                ],
            )
        response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
        self.assertEqual(
            response.json["errors"],
            [
                {"location": "body", "name": "causeDetails", "description": "This field is required."},
            ],
        )

    # try to add archived cause
    data["cause"] = "noCompetition"
    with mock.patch(constant_target, calculate_date(get_now(), timedelta(days=1))):
        response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
        self.assertEqual(
            response.json["errors"],
            [
                {
                    "location": "body",
                    "name": "cause",
                    "description": [f"Value must be one of ['{TENDER_CAUSE}']."],
                }
            ],
        )

    # causeDetails validations
    del data["cause"]
    data["causeDetails"] = {}
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "causeDetails",
                "description": {"code": ["This field is required."]},
            }
        ],
    )

    data["causeDetails"] = {
        "code": "noCompetition",
    }
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "causeDetails",
                "description": {"code": [f"Value must be one of {list(TENDER_CAUSE_REPORTING.keys())}."]},
            }
        ],
    )

    data["causeDetails"] = {
        "code": "energyCrisisRecovery0109",
        "scheme": "test",
    }

    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "causeDetails",
                "description": {"scheme": ["Value must be one of ['DECREE1178', 'LAW922', 'DECREE1275']."]},
            }
        ],
    )

    data["causeDetails"]["scheme"] = "LAW922"
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "causeDetails",
                "description": {"description": ["This field is required."]},
            }
        ],
    )

    # set both fields causeDetails and cause
    data["causeDetails"] = {
        "code": "criticalInfrastructure0109",
        "description": "cause description",
    }
    data["cause"] = "naturalGas"
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "cause", "description": "Rogue field."}],
    )

    with mock.patch(constant_target, calculate_date(get_now(), timedelta(days=1))):
        response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
        self.assertEqual(
            response.json["errors"],
            [
                {
                    "location": "body",
                    "name": "cause",
                    "description": "Fields should be equal: cause and causeDetails.code.",
                }
            ],
        )

    del data["cause"]
    data["causeDescription"] = "test"

    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "causeDescription", "description": "Rogue field."}],
    )
    with mock.patch(constant_target, calculate_date(get_now(), timedelta(days=1))):
        response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
        self.assertEqual(
            response.json["errors"],
            [
                {
                    "location": "body",
                    "name": "causeDescription",
                    "description": "Fields should be equal: causeDescription and causeDetails.description.",
                }
            ],
        )

        data["causeDescription"] = "cause description"
        response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
        self.assertEqual(response.status, "201 Created")
        tender_id = response.json["data"]["id"]
        owner_token = response.json["access"]["token"]

        response = self.app.patch_json(
            f"/tenders/{tender_id}?acc_token={owner_token}", {"data": {"causeDescription": None}}
        )
        self.assertNotIn("cause", response.json["data"])

    del data["causeDescription"]
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    tender_id = self.tender_id = response.json["data"]["id"]
    owner_token = response.json["access"]["token"]

    # patch cause in draft
    response = self.app.patch_json(
        f"/tenders/{tender_id}?acc_token={owner_token}",
        {"data": {"cause": "criticalInfrastructure", "causeDescription": "foo", "causeDescription_en": "bar"}},
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "cause", "description": "Rogue field."}],
    )

    response = self.app.patch_json(
        f"/tenders/{tender_id}?acc_token={owner_token}",
        {"data": {"causeDetails": {"code": "criticalInfrastructure0109", "scheme": "LAW922", "description": "foo"}}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(
        response.json["data"]["causeDetails"],
        {
            "code": "criticalInfrastructure0109",
            "scheme": "DECREE1178",
            "description": "foo",
            "title": "Абзац 2 підпункту 2 пункту 9²",
            "title_en": "Paragraph 2 of subparagraph 2 of paragraph 9²",
            "uri": "https://zakon.rada.gov.ua/laws/show/1178-2022-%D0%BF/ed20260901#n426",
        },
    )

    # patch cause in active status
    response = self.app.patch_json(f"/tenders/{tender_id}?acc_token={owner_token}", {"data": {"status": "active"}})
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"]["status"], "active")

    response = self.app.patch_json(
        f"/tenders/{tender_id}?acc_token={owner_token}",
        {"data": {"causeDetails": {"code": "legalAdvocacyServices", "scheme": "LAW922", "description": "foo"}}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["causeDetails"]["code"], "legalAdvocacyServices")

    # try to delete procurementMethodRationale in active tender without cause
    data = deepcopy(self.initial_data)
    data["value"]["amount"] = 200000
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    tender_id = self.tender_id = response.json["data"]["id"]
    owner_token = response.json["access"]["token"]

    response = self.app.patch_json(f"/tenders/{tender_id}?acc_token={owner_token}", {"data": {"status": "active"}})
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"]["status"], "active")

    with mock.patch(constant_target, calculate_date(get_now(), timedelta(days=1))):
        response = self.app.patch_json(
            f"/tenders/{tender_id}?acc_token={owner_token}",
            {"data": {"procurementMethodRationale": None}},
            status=422,
        )
        self.assertEqual(
            response.json["errors"],
            [
                {"location": "body", "name": "cause", "description": "This field is required."},
            ],
        )

    response = self.app.patch_json(
        f"/tenders/{tender_id}?acc_token={owner_token}",
        {"data": {"procurementMethodRationale": None}},
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [
            {"location": "body", "name": "causeDetails", "description": "This field is required."},
        ],
    )

    # for kind other cause is optional (doesn't matter what value amount tender has)
    data = deepcopy(self.initial_data)
    data["procuringEntity"]["kind"] = "other"
    del data["procurementMethodRationale"]
    data["value"]["amount"] = 2000000
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")


def reporting_contract_template_name_forbid(self):
    data = self.initial_data.copy()
    data["contractTemplateName"] = "contract_template_name"
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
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

    response = self.app.post_json("/tenders", {"data": self.initial_data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    tender_id = response.json["data"]["id"]
    tender_token = response.json["access"]["token"]

    response = self.app.patch_json(
        f"/tenders/{tender_id}?acc_token={tender_token}",
        {"data": {"contractTemplateName": "contract_template_name"}},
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


def tender_cause_change_rationale_types_update(self):
    data = deepcopy(self.initial_data)
    data["causeDetails"] = {
        "code": "hematopoieticStemCells",
        "scheme": "LAW922",
        "description": "test",
    }

    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"]["causeDetails"]["code"], "hematopoieticStemCells")
    self.assertEqual(response.json["data"]["causeDetails"]["scheme"], "LAW922")

    rationale_types = response.json["data"]["contractChangeRationaleTypes"]
    self.assertEqual(rationale_types.keys(), RATIONALE_TYPES_LAW_922.keys())

    rationale_type = rationale_types["durationExtension"]
    rationale_type_expected = RATIONALE_TYPES_LAW_922["durationExtension"]
    self.assertEqual(rationale_type.keys(), rationale_type_expected.keys())
    self.assertEqual(rationale_type["scheme"], "LAW922")
    self.assertEqual(rationale_type["uri"], rationale_type_expected["uri"])

    tender_id = self.tender_id = response.json["data"]["id"]
    owner_token = response.json["access"]["token"]

    update_data = {}
    update_data["causeDetails"] = {
        "code": "experimentalUnitNext0109",
        "scheme": "DECREE1178",
        "description": "test",
    }
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender_id, owner_token),
        {"data": update_data},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"]["causeDetails"]["code"], "experimentalUnitNext0109")
    self.assertEqual(response.json["data"]["causeDetails"]["scheme"], "DECREE1178")

    rationale_types = response.json["data"]["contractChangeRationaleTypes"]
    self.assertEqual(rationale_types.keys(), RATIONALE_TYPES_DECREE_1178.keys())

    rationale_type = rationale_types["durationExtension"]
    rationale_type_expected = RATIONALE_TYPES_DECREE_1178["durationExtension"]
    self.assertEqual(rationale_type.keys(), rationale_type_expected.keys())
    self.assertEqual(rationale_type["scheme"], "DECREE1178")
    self.assertEqual(rationale_type["uri"], rationale_type_expected["uri"])


def tender_items_related_product(self):
    data = self.initial_data.copy()
    related_product_id = "test"
    related_category_id = "foo"
    data["items"][0]["product"] = related_product_id

    response_404 = mock.Mock()
    response_404.status_code = 404

    with mock.patch(
        "requests.get",
        Mock(return_value=response_404),
    ):
        response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
        self.assertEqual(
            response.json["errors"],
            [{"location": "body", "name": "items", "description": [{"category": ["This field is required."]}]}],
        )
        data["items"][0]["category"] = related_category_id
        response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=404)
        self.assertEqual(response.status, "404 Not Found")
        self.assertEqual(
            response.json["errors"][0]["description"], f"Categories {related_category_id} not found in catalouges."
        )

    product = {"id": related_product_id, "relatedCategory": related_category_id}
    category = {
        "id": related_category_id,
        "classification": {"id": "33192230-3", "description": "Операційні столи", "scheme": "ДК021"},
        "status": "hidden",  # doesn't matter which status category has
    }
    with patch_market_product(product), patch_market_category(category):
        response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
        self.assertEqual(
            response.json["errors"],
            [
                {
                    "location": "body",
                    "name": "items",
                    "description": ["CPV group of items (446) should be identical to category CPV group (331)"],
                }
            ],
        )

        data["items"][0]["classification"]["id"] = "33192230-3"
        response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
        self.assertEqual(response.status, "201 Created")
        self.assertEqual(response.content_type, "application/json")
        self.assertEqual(response.json["data"]["items"][0]["product"], related_product_id)
        tender_id = response.json["data"]["id"]
        owner_token = response.json["access"]["token"]
        tender_items = response.json["data"]["items"]

        # patch classification
        tender_items[0]["classification"]["id"] = "09130000-9"
        response = self.app.patch_json(
            f"/tenders/{tender_id}?acc_token={owner_token}",
            {"data": {"items": tender_items}},
            status=422,
        )
        self.assertEqual(
            response.json["errors"],
            [
                {
                    "location": "body",
                    "name": "items",
                    "description": ["CPV group of items (091) should be identical to category CPV group (331)"],
                }
            ],
        )

    # add second item without product and category (CBD shouldn't get object from Catalogue)
    tender_items[0]["classification"]["id"] = "33192230-3"
    second_item = deepcopy(tender_items[0])
    second_item.pop("product")
    second_item.pop("category")
    second_item.pop("id")
    self.app.patch_json(
        f"/tenders/{tender_id}?acc_token={owner_token}",
        {"data": {"items": tender_items + [second_item]}},
    )

    # add category to second item without product
    with patch_market_category(category), patch_market_product(product):
        second_item["category"] = related_category_id
        second_item["classification"]["id"] = "09130000-9"
        response = self.app.patch_json(
            f"/tenders/{tender_id}?acc_token={owner_token}",
            {"data": {"items": tender_items + [second_item]}},
            status=422,
        )
        expected_error = getattr(
            self,
            "items_related_product_mixed_cpv_error",
            "CPV group of items (091) should be identical to category CPV group (331)",
        )
        self.assertEqual(
            response.json["errors"],
            [{"location": "body", "name": "items", "description": [expected_error]}],
        )

        second_item["classification"]["id"] = "33192230-3"
        response = self.app.patch_json(
            f"/tenders/{tender_id}?acc_token={owner_token}",
            {"data": {"items": tender_items + [second_item]}},
        )
        self.assertEqual(response.status, "200 OK")


def tender_vat_not_included(self):
    vat_error = {
        "location": "body",
        "name": "value.valueAddedTaxIncluded",
        "description": "valueAddedTaxIncluded should be false",
    }
    data = deepcopy(self.initial_data)
    data["value"] = {"amount": 500, "currency": "UAH", "valueAddedTaxIncluded": True}

    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(response.json["errors"], [vat_error])

    data["value"]["valueAddedTaxIncluded"] = False
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    tender = response.json["data"]
    token = response.json["access"]["token"]
    self.assertFalse(tender["value"]["valueAddedTaxIncluded"])

    response = self.app.patch_json(
        f"/tenders/{tender['id']}?acc_token={token}",
        {"data": {"value": {**tender["value"], "valueAddedTaxIncluded": True}}},
        status=422,
    )
    self.assertEqual(response.json["errors"], [vat_error])

    # lot inherits tender VAT, so it cannot be set to True either
    lot_id = uuid4().hex
    data["lots"] = [
        {
            "id": lot_id,
            "title": "lot title",
            "description": "lot description",
            "value": {"amount": 500, "currency": "UAH", "valueAddedTaxIncluded": True},
        }
    ]
    for item in data["items"]:
        item["relatedLot"] = lot_id
    for milestone in data.get("milestones", []):
        milestone["relatedLot"] = lot_id
    data["value"]["valueAddedTaxIncluded"] = True
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(response.json["errors"], [vat_error])

    data["value"]["valueAddedTaxIncluded"] = False
    data["lots"][0]["value"]["valueAddedTaxIncluded"] = False
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertFalse(response.json["data"]["lots"][0]["value"]["valueAddedTaxIncluded"])


@mock.patch(
    "openprocurement.tender.limited.procedure.state.tender_details.NegotiationTenderDetailsState.vat_not_included_validation_from",
    calculate_date(get_now(), timedelta(days=1)),
)
def tender_vat_not_included_before_constant(self):
    data = deepcopy(self.initial_data)
    data["value"] = {"amount": 500, "currency": "UAH", "valueAddedTaxIncluded": True}

    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertTrue(response.json["data"]["value"]["valueAddedTaxIncluded"])


@mock.patch(
    "openprocurement.tender.core.procedure.state.tender_details.TENDER_ITEMS_UNIT_VALUE_VALIDATION_FROM",
    get_now() - timedelta(days=1),
)
def tender_items_unit_value(self):
    data = deepcopy(self.initial_data)
    data["value"] = {"amount": 500, "currency": "UAH", "valueAddedTaxIncluded": True}
    data["items"][0]["quantity"] = 5
    data["items"][0]["unit"]["value"] = {"amount": 100, "currency": "UAH", "valueAddedTaxIncluded": True}

    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "items.unit.value.valueAddedTaxIncluded",
                "description": "valueAddedTaxIncluded of items unit value should be False",
            }
        ],
    )

    # unit value VAT is not inherited from tender.value anymore, it stays False
    data["items"][0]["unit"]["value"]["valueAddedTaxIncluded"] = False
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    tender = response.json["data"]
    token = response.json["access"]["token"]
    self.assertTrue(tender["value"]["valueAddedTaxIncluded"])
    self.assertFalse(tender["items"][0]["unit"]["value"]["valueAddedTaxIncluded"])

    items = deepcopy(tender["items"])
    items[0]["unit"]["value"]["valueAddedTaxIncluded"] = True
    response = self.app.patch_json(
        f"/tenders/{tender['id']}?acc_token={token}",
        {"data": {"items": items}},
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "items.unit.value.valueAddedTaxIncluded",
                "description": "valueAddedTaxIncluded of items unit value should be False",
            }
        ],
    )

    # 5 * 50 is less than net tender amount (500 / 1.2)
    items = deepcopy(tender["items"])
    items[0]["unit"]["value"]["amount"] = 50
    response = self.app.patch_json(
        f"/tenders/{tender['id']}?acc_token={token}",
        {"data": {"items": items}},
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "items",
                "description": "Total amount of unit values must be no more than tender.value.amount "
                "and no less than net tender amount",
            }
        ],
    )

    items = deepcopy(tender["items"])
    items[0]["quantity"] = 0
    response = self.app.patch_json(
        f"/tenders/{tender['id']}?acc_token={token}",
        {"data": {"items": items}},
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "items.unit.value.amount",
                "description": "Item.unit.value.amount should be updated to 0 if item.quantity equal to 0",
            }
        ],
    )


@mock.patch(
    "openprocurement.tender.core.procedure.state.tender_details.TENDER_ITEMS_UNIT_VALUE_VALIDATION_FROM",
    calculate_date(get_now(), timedelta(days=1)),
)
def tender_items_unit_value_from_tender(self):
    data = deepcopy(self.initial_data)
    data["value"] = {"amount": 500, "currency": "UAH", "valueAddedTaxIncluded": True}
    data["items"][0]["quantity"] = 5
    data["items"][0]["unit"]["value"] = {"amount": 100, "currency": "UAH", "valueAddedTaxIncluded": False}

    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    # unit value VAT is inherited from tender.value
    self.assertTrue(response.json["data"]["items"][0]["unit"]["value"]["valueAddedTaxIncluded"])


@mock.patch(
    "openprocurement.tender.core.procedure.state.tender_details.TENDER_ITEMS_UNIT_VALUE_VALIDATION_FROM",
    get_now() - timedelta(days=1),
)
def tender_items_unit_value_with_lots(self):
    first_lot_id, second_lot_id = uuid4().hex, uuid4().hex
    data = deepcopy(self.initial_data)
    data["value"] = {"amount": 500, "currency": "UAH", "valueAddedTaxIncluded": False}
    data["lots"] = [
        {
            "id": first_lot_id,
            "title": "first lot title",
            "description": "first lot description",
            "value": {"amount": 300, "currency": "UAH", "valueAddedTaxIncluded": False},
        },
        {
            "id": second_lot_id,
            "title": "second lot title",
            "description": "second lot description",
            "value": {"amount": 200, "currency": "UAH", "valueAddedTaxIncluded": False},
        },
    ]
    first_item = deepcopy(data["items"][0])
    first_item["relatedLot"] = first_lot_id
    first_item["quantity"] = 5
    first_item["unit"]["value"] = {"amount": 60, "currency": "UAH", "valueAddedTaxIncluded": False}
    second_item = deepcopy(data["items"][0])
    second_item["relatedLot"] = second_lot_id
    second_item["quantity"] = 2
    second_item["unit"]["value"] = {"amount": 100, "currency": "UAH", "valueAddedTaxIncluded": False}
    data["items"] = [first_item, second_item]
    for milestone in data.get("milestones", []):
        milestone["relatedLot"] = first_lot_id

    # unit values are summed up within each lot: 5 * 60 == lot 1 value, 2 * 100 == lot 2 value
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    tender = response.json["data"]
    token = response.json["access"]["token"]

    lot_amount_error = {
        "location": "body",
        "name": "items",
        "description": "Total amount of unit values should be equal lot.value.amount if VAT is not included in lot",
    }

    # the sum of the second lot items is not affected by the first lot items
    items = deepcopy(tender["items"])
    items[0]["unit"]["value"]["amount"] = 50
    items[1]["unit"]["value"]["amount"] = 125
    response = self.app.patch_json(
        f"/tenders/{tender['id']}?acc_token={token}",
        {"data": {"items": items}},
        status=422,
    )
    self.assertEqual(response.json["errors"], [lot_amount_error])

    # both lots are validated separately, so the first one can be fixed on its own
    items = deepcopy(tender["items"])
    items[1]["unit"]["value"]["amount"] = 125
    response = self.app.patch_json(
        f"/tenders/{tender['id']}?acc_token={token}",
        {"data": {"items": items}},
        status=422,
    )
    self.assertEqual(response.json["errors"], [lot_amount_error])

    items = deepcopy(tender["items"])
    items[0]["quantity"] = 3
    items[0]["unit"]["value"]["amount"] = 100
    response = self.app.patch_json(
        f"/tenders/{tender['id']}?acc_token={token}",
        {"data": {"items": items}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["items"][0]["unit"]["value"]["amount"], 100)


def create_negotiated_without_prior_notice_tender(self):
    tender = self.get_tender()
    self.assertEqual(tender["status"], "draft")
    self.assertEqual(tender["procurementMethodType"], "negotiatedWithoutPriorNotice")
    self.assertEqual(tender["procurementMethod"], "limited")
    self.assertEqual(
        tender["causeDetails"],
        {
            "code": "twiceUnsuccessful",
            "title": "chupacabra",
            "title_en": "Open bidding or bidding with limited participation was cancelled, including partially "
            "(by lot), due to failure to submit any tender offer",
            "scheme": "LAW4888",
            "legislation": [
                {
                    "version": "2026-05-27",
                    "scheme": "LAW4888",
                    "identifier": {
                        "id": "4888-IX",
                        "legalName": 'Закон України "Про публічні закупівлі"',
                        "legalName_en": 'Law of Ukraine "On Public Procurement"',
                        "uri": "https://zakon.rada.gov.ua/laws/show/4888-20#n1499",
                    },
                    "type": "NATIONAL_LEGISLATION",
                    "article": "Пункт 1 частини 2 статті 51",
                    "article_en": "Clause 1 of part 2 of article 51",
                }
            ],
        },
    )
    self.assertEqual(tender["procedure"], {"accelerated": False})


def create_tender_invalid_procedure(self):
    data = deepcopy(self.initial_data)
    del data["procedure"]
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "procedure", "description": ["This field is required."]}],
    )

    for procedure, name, description in (
        ("yes", "procedure", "'yes' is not of type 'object'"),
        ({}, "procedure", "'accelerated' is a required property"),
        ({"accelerated": "yes"}, "procedure.accelerated", "'yes' is not of type 'boolean'"),
    ):
        data["procedure"] = procedure
        response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
        self.assertEqual(response.json["errors"], [{"location": "body", "name": name, "description": description}])

    response = self.app.patch_json(self.tender_url(), {"data": {"procedure": {"accelerated": True}}}, status=422)
    self.assertEqual(response.json["errors"], [{"location": "body", "name": "procedure", "description": "Rogue field"}])


def create_tender_accelerated(self):
    data = deepcopy(self.initial_data)
    data["procedure"] = {"accelerated": True}
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "config.awardComplainDuration",
                "description": "10 is not one of [5]",
            }
        ],
    )

    config = deepcopy(self.initial_config)
    config["awardComplainDuration"] = 5
    response = self.app.post_json("/tenders", {"data": self.initial_data, "config": config}, status=422)
    self.assertEqual(response.json["errors"][0]["description"], "5 is not one of [10]")

    data["causeDetails"]["code"] = "urgentNecessity"
    response = self.app.post_json("/tenders", {"data": data, "config": config})
    self.assertEqual(response.json["data"]["procedure"], {"accelerated": True})
    self.assertEqual(response.json["config"]["awardComplainDuration"], 5)

    response = self.app.post_json(
        "/tenders",
        {"data": {**data, "procedure": {"accelerated": False}}, "config": self.initial_config},
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "causeDetails",
                "description": {"code": ["Value is not allowed for procedure.accelerated False."]},
            }
        ],
    )

    response = self.app.patch_json(
        self.tender_url(),
        {"data": {"causeDetails": {"code": "urgentNecessity", "title": "chupacabra"}}},
        status=422,
    )
    self.assertEqual(response.json["errors"][0]["name"], "causeDetails")


def cause_details_fields(self):
    data = deepcopy(self.initial_data)
    del data["causeDetails"]["title"]
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "causeDetails", "description": {"title": ["This field is required."]}}],
    )

    data = deepcopy(self.initial_data)
    data["causeDetails"]["description"] = "chupacabra"
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "causeDetails", "description": {"description": "Rogue field"}}],
    )

    data = deepcopy(self.initial_data)
    data["causeDetails"]["scheme"] = "LAW922"
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(response.json["errors"][0]["name"], "causeDetails")


def create_tender_before_law_4888(self):
    module = "openprocurement.tender.core.procedure.validation"
    with (
        mock.patch(f"{module}.LAW_4888_PROCUREMENT_METHOD_TYPES_ENABLED", ["negotiatedWithoutPriorNotice"]),
        mock.patch(f"{module}.LAW_4888_TENDERS_FROM", get_now() + timedelta(days=1)),
        mock.patch(f"{module}.SANDBOX_MODE", False),
    ):
        response = self.app.post_json(
            "/tenders", {"data": self.initial_data, "config": self.initial_config}, status=403
        )
    self.assertEqual(
        response.json["errors"][0]["description"],
        "Forbidden to create tender with procurementMethodType negotiatedWithoutPriorNotice",
    )


def create_negotiated_without_prior_notice_tender_invalid_config(self):
    config = deepcopy(self.initial_config)
    config["hasAwardingOrder"] = True
    response = self.app.post_json("/tenders", {"data": self.initial_data, "config": config}, status=422)
    self.assertEqual(response.json["errors"][0]["name"], "config.hasAwardingOrder")

    config = deepcopy(self.initial_config)
    config["awardComplainDuration"] = 3
    response = self.app.post_json("/tenders", {"data": self.initial_data, "config": config}, status=422)
    self.assertEqual(response.json["errors"][0]["name"], "config.awardComplainDuration")


def create_tender_invalid_cause(self):
    data = deepcopy(self.initial_data)
    data["causeDetails"]["code"] = "tenderDecisionAppeal"
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(response.json["errors"][0]["name"], "causeDetails")

    data = deepcopy(self.initial_data)
    data["cause"] = "twiceUnsuccessful"
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(response.json["errors"], [{"location": "body", "name": "cause", "description": "Rogue field"}])


def activate_tender_lots_required(self):
    data = deepcopy(self.initial_data)
    items = data.pop("items")
    del data["lots"]
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.tender_id, self.tender_token = response.json["data"]["id"], response.json["access"]["token"]

    activation = {"data": {"status": "active.awarded"}}
    response = self.app.patch_json(self.tender_url(), activation, status=422)
    self.assertEqual(
        response.json["errors"], [{"location": "body", "name": "items", "description": ["This field is required."]}]
    )

    lot_id = self.app.post_json(self.tender_url("/lots"), {"data": deepcopy(test_lots[0])}).json["data"]["id"]
    for item in items:
        del item["relatedLot"]
    self.app.patch_json(self.tender_url(), {"data": {"items": items}})
    response = self.app.patch_json(self.tender_url(), activation, status=422)
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "item.relatedLot", "description": "This field is required"}],
    )

    for item in items:
        item["relatedLot"] = lot_id
    self.app.patch_json(self.tender_url(), {"data": {"items": items}})
    response = self.app.patch_json(self.tender_url(), activation, status=403)
    self.assertEqual(
        response.json["errors"][0]["description"],
        f"Can't update tender to active.awarded status: lot {lot_id} has no active award",
    )

    self.publish(self.create_award(lot_id=lot_id)["id"])
    self.assertEqual(self.get_tender()["status"], "active.awarded")


def activate_tender(self):
    response = self.app.patch_json(self.tender_url(), {"data": {"status": "active"}}, status=422)
    self.assertEqual(response.json["errors"][0]["name"], "status")

    response = self.app.patch_json(self.tender_url(), {"data": {"status": "active.awarded"}}, status=403)
    self.assertEqual(
        response.json["errors"][0]["description"],
        f"Can't update tender to active.awarded status: lot {self.initial_data['lots'][0]['id']} has no active award",
    )

    winner = self.create_award()
    pending = self.create_award(supplier=test_other_supplier)
    self.activate_award(winner["id"])
    tender = self.get_tender()
    self.assertEqual(tender["status"], "draft")
    self.assertNotIn("noticePublicationDate", tender)
    self.assertEqual(len(tender["contracts"]), 1)

    response = self.app.patch_json(self.tender_url(), {"data": {"status": "active.awarded"}})
    tender = response.json["data"]
    self.assertEqual(tender["status"], "active.awarded")
    self.assertEqual(tender["noticePublicationDate"], tender["date"])
    self.assertNotIn("notice", [doc.get("documentType") for doc in tender.get("documents", [])])
    self.assertEqual([a["status"] for a in tender["awards"]], ["active", "pending"])

    response = self.app.patch_json(self.tender_url(), {"data": {"title": "new title"}}, status=403)
    self.assertEqual(
        response.json["errors"][0]["description"], "Can't update tender in current (active.awarded) status"
    )
    response = self.create_award(supplier=deepcopy(test_other_supplier) | {"name": "Третій"}, status=403)
    self.assertEqual(
        response.json["errors"][0]["description"],
        "Can't create award in current (active.awarded) tender status",
    )
    self.assertEqual(self.get_tender()["awards"][1]["id"], pending["id"])


def patch_tender_with_pending_awards(self):
    lot_1, lot_2 = (lot["id"] for lot in self.get_tender()["lots"])
    self.create_award(lot_id=lot_2)

    tender = self.app.patch_json(self.tender_url(), {"data": {"title": "new title"}}).json["data"]
    self.assertEqual(tender["title"], "new title")

    lot_3 = self.app.post_json(self.tender_url("/lots"), {"data": deepcopy(test_lots[0])}).json["data"]["id"]
    self.app.patch_json(self.tender_url(f"/lots/{lot_3}"), {"data": {"title": "new lot title"}})
    self.app.delete(self.tender_url(f"/lots/{lot_3}"))

    response = self.app.delete(self.tender_url(f"/lots/{lot_2}"), status=422)
    self.assertEqual(response.json["errors"][0]["description"], "Cannot delete lot with related awards")
    response = self.app.patch_json(
        self.tender_url(), {"data": {"lots": [lot for lot in tender["lots"] if lot["id"] != lot_2]}}, status=422
    )
    self.assertEqual(response.json["errors"][0]["description"], "Cannot delete lot with related awards")


def patch_tender_with_active_award(self):
    lot_1, lot_2 = (lot["id"] for lot in self.get_tender()["lots"])
    winner = self.create_award(lot_id=lot_1)
    self.create_award(lot_id=lot_2)
    self.activate_award(winner["id"])

    error = "Can't update tender when there is an active award."
    response = self.app.patch_json(self.tender_url(), {"data": {"title": "new title"}}, status=403)
    self.assertEqual(response.json["errors"][0]["description"], error)
    response = self.app.post_json(self.tender_url("/lots"), {"data": deepcopy(test_lots[0])}, status=403)
    self.assertEqual(response.json["errors"][0]["description"], error)
    response = self.app.patch_json(self.tender_url(f"/lots/{lot_2}"), {"data": {"title": "new"}}, status=403)
    self.assertEqual(response.json["errors"][0]["description"], error)
    response = self.app.patch_json(
        self.tender_url(), {"data": {"status": "active.awarded", "title": "new title"}}, status=403
    )
    self.assertEqual(response.json["errors"][0]["description"], error)

    self.patch_award(winner["id"], {"status": "cancelled"})
    self.app.patch_json(self.tender_url(), {"data": {"title": "new title"}})
