from copy import deepcopy
from datetime import timedelta
from unittest import mock
from uuid import uuid4

from freezegun import freeze_time

from openprocurement.api.constants import ROUTE_PREFIX
from openprocurement.api.context import set_request_now
from openprocurement.api.procedure.kind_details import get_kind_details_reference
from openprocurement.api.procedure.models.organization import (
    ProcuringEntityKind,
)
from openprocurement.api.procedure.utils import parse_date
from openprocurement.api.tests.base import (
    change_auth,
    kind_details_errors,
    kind_details_mismatch,
    kind_details_required,
    with_kind_details,
)
from openprocurement.api.utils import calculate_date, get_now
from openprocurement.framework.core.constants import (
    AGREEMENT_TERMINATION_DETAILS_NOT_ENOUGH_SUBMISSIONS,
)
from openprocurement.framework.core.tests.base import (
    get_framework_unsuccessful_status_check_date,
    test_framework_item_data,
    test_submission_config,
)
from openprocurement.framework.defensepurchasingsystem.tests.base import test_submission_data


def simple_add_framework(self):
    set_request_now()

    u = deepcopy(self.initial_data)
    u["prettyID"] = "UA-F"
    u["dateModified"] = get_now().isoformat()

    assert "_id" not in u
    assert "_rev" not in u

    u["id"] = uuid4().hex
    self.mongodb.frameworks.save(u, insert=True)

    assert "_id" in u
    assert "_rev" in u

    fromdb = self.mongodb.frameworks.get(u["_id"])

    assert u["prettyID"] == fromdb["prettyID"]

    self.mongodb.frameworks.delete(u["_id"])


def listing(self):
    response = self.app.get("/frameworks")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 0)

    frameworks = []

    for i in range(3):
        response = self.app.post_json(
            "/frameworks",
            {
                "data": self.initial_data,
                "config": self.initial_config,
            },
        )
        self.assertEqual(response.status, "201 Created")
        self.assertEqual(response.content_type, "application/json")
        response = self.app.patch_json(
            "/frameworks/{}?acc_token={}".format(response.json["data"]["id"], response.json["access"]["token"]),
            {"data": {"status": self.publication_status}},
        )
        self.assertEqual(response.status, "200 OK")
        self.assertEqual(response.content_type, "application/json")
        frameworks.append(response.json["data"])
    ids = ",".join([i["id"] for i in frameworks])

    response = self.app.get("/frameworks")
    self.assertTrue(ids.startswith(",".join([i["id"] for i in response.json["data"]])))
    self.assertEqual(len(response.json["data"]), 3)
    self.assertEqual(set(response.json["data"][0]), {"id", "dateModified"})
    self.assertEqual({i["id"] for i in response.json["data"]}, {i["id"] for i in frameworks})
    self.assertEqual({i["dateModified"] for i in response.json["data"]}, {i["dateModified"] for i in frameworks})
    self.assertEqual(
        [i["dateModified"] for i in response.json["data"]], sorted([i["dateModified"] for i in frameworks])
    )

    response = self.app.get("/frameworks?limit=1")
    self.assertEqual(response.status, "200 OK")
    self.assertNotIn("prev_page", response.json)
    self.assertEqual(len(response.json["data"]), 1)
    offset = response.json["next_page"]["offset"]

    response = self.app.get(f"/frameworks?offset={offset}")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 2)

    response = self.app.get("/frameworks?limit=2")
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

    response = self.app.get("/frameworks", params=[("opt_fields", "status")])
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 3)
    self.assertEqual(set(response.json["data"][0]), {"id", "dateModified", "status"})
    self.assertIn("opt_fields=status", response.json["next_page"]["uri"])

    response = self.app.get("/frameworks", params=[("opt_fields", "status,owner")])
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 3)
    self.assertEqual(set(response.json["data"][0]), {"id", "dateModified", "status"})
    self.assertIn("opt_fields=status", response.json["next_page"]["uri"])

    response = self.app.get("/frameworks?descending=1")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(len(response.json["data"]), 3)
    self.assertEqual(set(response.json["data"][0]), {"id", "dateModified"})
    self.assertEqual({i["id"] for i in response.json["data"]}, {i["id"] for i in frameworks})
    self.assertEqual(
        [i["dateModified"] for i in response.json["data"]],
        sorted([i["dateModified"] for i in frameworks], reverse=True),
    )

    response = self.app.get("/frameworks?descending=1&limit=2")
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

    test_framework_data2 = self.initial_data.copy()
    test_framework_data2["mode"] = "test"
    response = self.app.post_json(
        "/frameworks",
        {
            "data": test_framework_data2,
            "config": self.initial_config,
        },
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(response.json["data"]["id"], response.json["access"]["token"]),
        {"data": {"status": self.publication_status}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")

    while True:
        response = self.app.get("/frameworks?mode=test")
        self.assertEqual(response.status, "200 OK")
        if len(response.json["data"]) == 1:
            break
    self.assertEqual(len(response.json["data"]), 1)

    response = self.app.get("/frameworks?mode=_all_")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 4)


def listing_changes(self):
    response = self.app.get("/frameworks?feed=changes")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 0)

    frameworks = []

    for i in range(3):
        response = self.app.post_json(
            "/frameworks",
            {
                "data": self.initial_data,
                "config": self.initial_config,
            },
        )
        self.assertEqual(response.status, "201 Created")
        self.assertEqual(response.content_type, "application/json")
        response = self.app.patch_json(
            "/frameworks/{}?acc_token={}".format(response.json["data"]["id"], response.json["access"]["token"]),
            {"data": {"status": self.publication_status}},
        )
        self.assertEqual(response.status, "200 OK")
        self.assertEqual(response.content_type, "application/json")
        frameworks.append(response.json["data"])

    ids = ",".join([i["id"] for i in frameworks])

    while True:
        response = self.app.get("/frameworks?feed=changes")
        self.assertTrue(ids.startswith(",".join([i["id"] for i in response.json["data"]])))
        if len(response.json["data"]) == 3:
            break

    self.assertEqual(",".join([i["id"] for i in response.json["data"]]), ids)
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 3)
    self.assertEqual(set(response.json["data"][0]), {"id", "dateModified"})
    self.assertEqual({i["id"] for i in response.json["data"]}, {i["id"] for i in frameworks})
    self.assertEqual({i["dateModified"] for i in response.json["data"]}, {i["dateModified"] for i in frameworks})
    self.assertEqual(
        [i["dateModified"] for i in response.json["data"]], sorted([i["dateModified"] for i in frameworks])
    )

    response = self.app.get("/frameworks?feed=changes&limit=2")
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

    response = self.app.get("/frameworks?feed=changes", params=[("opt_fields", "status")])
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 3)
    self.assertEqual(set(response.json["data"][0]), {"id", "dateModified", "status"})
    self.assertIn("opt_fields=status", response.json["next_page"]["uri"])

    response = self.app.get("/frameworks?feed=changes", params=[("opt_fields", "status,owner")])
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 3)
    self.assertEqual(set(response.json["data"][0]), {"id", "dateModified", "status"})
    self.assertIn("opt_fields=status", response.json["next_page"]["uri"])

    response = self.app.get("/frameworks?feed=changes&descending=1")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(len(response.json["data"]), 3)
    self.assertEqual(set(response.json["data"][0]), {"id", "dateModified"})
    self.assertEqual({i["id"] for i in response.json["data"]}, {i["id"] for i in frameworks})
    self.assertEqual(
        [i["dateModified"] for i in response.json["data"]],
        sorted([i["dateModified"] for i in frameworks], reverse=True),
    )

    response = self.app.get("/frameworks?feed=changes&descending=1&limit=2")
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

    test_framework_data2 = self.initial_data.copy()
    test_framework_data2["mode"] = "test"
    response = self.app.post_json(
        "/frameworks",
        {
            "data": test_framework_data2,
            "config": self.initial_config,
        },
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(response.json["data"]["id"], response.json["access"]["token"]),
        {"data": {"status": self.publication_status}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")

    while True:
        response = self.app.get("/frameworks?feed=changes&mode=test")
        self.assertEqual(response.status, "200 OK")
        if len(response.json["data"]) == 1:
            break
    self.assertEqual(len(response.json["data"]), 1)

    response = self.app.get("/frameworks?feed=changes&mode=_all_")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 4)


def listing_draft(self):
    response = self.app.get("/frameworks")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 0)

    frameworks = []
    data = self.initial_data

    for i in range(3):
        # Active frameworks
        response = self.app.post_json(
            "/frameworks",
            {
                "data": self.initial_data,
                "config": self.initial_config,
            },
        )
        self.assertEqual(response.status, "201 Created")
        self.assertEqual(response.content_type, "application/json")
        response = self.app.patch_json(
            "/frameworks/{}?acc_token={}".format(response.json["data"]["id"], response.json["access"]["token"]),
            {"data": {"status": self.publication_status}},
        )
        self.assertEqual(response.status, "200 OK")
        self.assertEqual(response.content_type, "application/json")
        frameworks.append(response.json["data"])
        # Draft frameworks
        response = self.app.post_json(
            "/frameworks",
            {
                "data": self.initial_data,
                "config": self.initial_config,
            },
        )
        self.assertEqual(response.status, "201 Created")
        self.assertEqual(response.content_type, "application/json")

    ids = ",".join([i["id"] for i in frameworks])

    while True:
        response = self.app.get("/frameworks")
        self.assertTrue(ids.startswith(",".join([i["id"] for i in response.json["data"]])))
        if len(response.json["data"]) == 3:
            break

    self.assertEqual(len(response.json["data"]), 3)
    self.assertEqual(set(response.json["data"][0]), {"id", "dateModified"})
    self.assertEqual({i["id"] for i in response.json["data"]}, {i["id"] for i in frameworks})
    self.assertEqual({i["dateModified"] for i in response.json["data"]}, {i["dateModified"] for i in frameworks})
    self.assertEqual(
        [i["dateModified"] for i in response.json["data"]], sorted([i["dateModified"] for i in frameworks])
    )


def create_framework_draft_invalid(self):
    request_path = "/frameworks"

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

    data = {
        "frameworkType": self.initial_data["frameworkType"],
        "invalid_field": "invalid_value",
    }
    response = self.app.post_json(request_path, {"data": data}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"], [{"description": "Rogue field", "location": "body", "name": "invalid_field"}]
    )

    data = {
        "frameworkType": self.initial_data["frameworkType"],
        "title_en": "invalid_value",
    }
    response = self.app.post_json(request_path, {"data": data}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertIn(
        {"description": ["This field is required."], "location": "body", "name": "qualificationPeriod"},
        response.json["errors"],
    )
    self.assertIn(
        {"description": ["This field is required."], "location": "body", "name": "procuringEntity"},
        response.json["errors"],
    )
    self.assertIn(
        {"description": ["This field is required."], "location": "body", "name": "classification"},
        response.json["errors"],
    )
    self.assertIn(
        {"description": ["This field is required."], "location": "body", "name": "title"}, response.json["errors"]
    )

    data = {"frameworkType": self.initial_data["frameworkType"], "qualificationPeriod": {"endDate": "invalid_value"}}
    response = self.app.post_json(request_path, {"data": data}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": {"endDate": ["Could not parse invalid_value. Should be ISO8601."]},
                "location": "body",
                "name": "qualificationPeriod",
            }
        ],
    )

    data = {
        "frameworkType": self.initial_data["frameworkType"],
        "qualificationPeriod": {"endDate": "9999-12-31T23:59:59.999999"},
    }
    response = self.app.post_json(request_path, {"data": data}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [{"description": {"endDate": ["date value out of range"]}, "location": "body", "name": "qualificationPeriod"}],
    )

    data = deepcopy(self.initial_data)
    data["classification"]["scheme"] = "Не ДКПП"
    data["classification"]["id"] = "9999999919"
    response = self.app.post_json(request_path, {"data": data}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertTrue(response.json["errors"][0]["description"]["scheme"][0].startswith("Value must be one of"))
    data["classification"]["scheme"] = "ДК021"
    response = self.app.post_json(request_path, {"data": data}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertTrue(response.json["errors"][0]["description"]["id"][0].startswith("Value must be one of"))

    data = deepcopy(self.initial_data)
    data["procuringEntity"]["address"]["region"] = "???"
    response = self.app.post_json(request_path, {"data": data}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": {"address": {"region": ["field address:region not exist in ua_regions catalog"]}},
                "location": "body",
                "name": "procuringEntity",
            }
        ],
    )

    data = deepcopy(self.initial_data)
    data["procuringEntity"]["contactPoint"]["telephone"] = "foobar"
    response = self.app.post_json(request_path, {"data": data}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": {
                    "contactPoint": {
                        "telephone": ["wrong telephone format (could be missed +)"],
                    }
                },
                "location": "body",
                "name": "procuringEntity",
            }
        ],
    )

    del data["procuringEntity"]["contactPoint"]["telephone"]
    del data["procuringEntity"]["contactPoint"]["email"]
    response = self.app.post_json(request_path, {"data": data}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": {
                    "contactPoint": {
                        "email": ["This field is required."],
                    }
                },
                "location": "body",
                "name": "procuringEntity",
            }
        ],
    )


def create_framework_draft_invalid_kind(self):
    request_path = "/frameworks"

    data = deepcopy(self.initial_data)
    data["procuringEntity"]["kind"] = "invalid"
    response = self.app.post_json(request_path, {"data": data}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": {
                    "kind": [
                        "Value must be one of ['authority', 'central', 'defense', 'general', 'other', 'social', 'special']."
                    ]
                },
                "location": "body",
                "name": "procuringEntity",
            }
        ],
    )


def create_framework_draft_url_validation(self):
    request_path = "/frameworks"

    data = deepcopy(self.initial_data)
    data["procuringEntity"]["contactPoint"]["url"] = "https://xn--80abnquv.xn--j1amh/"
    response = self.app.post_json(request_path, {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")

    data["procuringEntity"]["contactPoint"]["url"] = "https://en.wikipedia.org/wiki/ф"
    response = self.app.post_json(request_path, {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")

    data["procuringEntity"]["contactPoint"]["url"] = "http://www.düsseldorf.com/düsseldorf?neighbourhood=Lörick"
    response = self.app.post_json(request_path, {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")

    data["procuringEntity"]["contactPoint"]["url"] = "http://басейни.укр"
    response = self.app.post_json(request_path, {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")

    data["procuringEntity"]["contactPoint"]["url"] = "HTTPS://HONCAPK.PP.UA"
    response = self.app.post_json(request_path, {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")

    data["procuringEntity"]["contactPoint"]["url"] = "foobar.12"
    response = self.app.post_json(request_path, {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": {"contactPoint": {"url": ["Not a well formed URL."]}},
                "location": "body",
                "name": "procuringEntity",
            }
        ],
    )


def create_framework_draft(self):
    response = self.app.post_json(
        "/frameworks",
        {
            "data": self.initial_data,
            "config": self.initial_config,
        },
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    framework = response.json["data"]
    token = response.json["access"]["token"]
    self.assertEqual(framework["status"], "draft")

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(framework["id"], token), {"data": {"status": "active"}}
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    framework = response.json["data"]
    self.assertEqual(framework["status"], "active")

    response = self.app.get("/frameworks/{}".format(framework["id"]))
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    framework = response.json["data"]
    self.assertEqual(framework["status"], "active")
    self.assertTrue(framework["prettyID"].startswith("UA-F"))

    # Check framework config
    framework_config = response.json["config"]
    self.assertEqual(framework_config["restrictedDerivatives"], self.initial_config["restrictedDerivatives"])


def validate_procurement_entity_kind(self):
    self.app.authorization = ("Basic", ("brokerr", ""))
    data = deepcopy(self.initial_data)
    config = deepcopy(self.initial_config)

    with mock.patch(
        "openprocurement.framework.core.procedure.state.framework.PROCUREMENT_ENTITY_KIND_VALIDATION_FROM",
        get_now() - timedelta(days=1),
    ):
        for kind in ProcuringEntityKind:
            resp_status = 201 if kind in self.allowed_proc_entity_kinds else 422
            data["procuringEntity"]["kind"] = kind
            extra_config = {}

            if kind == "defense":
                extra_config["restrictedDerivatives"] = True
            response = self.app.post_json(
                "/frameworks", {"data": data, "config": {**config, **extra_config}}, status=resp_status
            )
            if resp_status == 201:
                self.assertEqual(response.status, "201 Created")
            else:
                self.assertRegex(
                    response.json["errors"][0]["description"],
                    rf"^Framework publishing with type (.+) is not allowed for procuringEntity.kind {kind}$",
                )


def validate_procurement_entity_kind_patch(self):
    self.app.authorization = ("Basic", ("brokerr", ""))

    data = deepcopy(self.initial_data)
    entity = deepcopy(data["procuringEntity"])
    response = self.app.post_json("/frameworks", {"data": data, "config": self.initial_config}, status=201)
    framework_id = response.json["data"]["id"]
    token = response.json["access"]["token"]

    with mock.patch(
        "openprocurement.framework.core.procedure.state.framework.PROCUREMENT_ENTITY_KIND_VALIDATION_FROM",
        get_now() - timedelta(days=1),
    ):
        for kind in ProcuringEntityKind:
            resp_status = 200 if kind in self.allowed_proc_entity_kinds else 422
            entity["kind"] = kind
            entity["name"] = f"new name for {kind}"

            fw = self.mongodb.frameworks.get(framework_id)
            if kind == "defense":
                fw["config"]["restrictedDerivatives"] = True
            else:
                fw["config"]["restrictedDerivatives"] = False
            self.mongodb.frameworks.save(fw)

            response = self.app.patch_json(
                f"/frameworks/{framework_id}?acc_token={token}",
                {"data": {"procuringEntity": entity}},
                status=resp_status,
            )
            if resp_status == 200:
                self.assertEqual(response.status, "200 OK")
            else:
                self.assertRegex(
                    response.json["errors"][0]["description"],
                    rf"^Framework publishing with type (.+) is not allowed for procuringEntity.kind {kind}$",
                )


def create_framework_config_restricted(self):
    data = deepcopy(self.initial_data)

    with change_auth(self.app, ("Basic", ("brokerr", ""))):
        config = deepcopy(self.initial_config)
        config["restrictedDerivatives"] = True
        response = self.app.post_json(
            "/frameworks",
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
                    "description": ["restrictedDerivatives must be false for non-defense procuring entity"],
                    "location": "body",
                    "name": "config.restrictedDerivatives",
                }
            ],
        )

    with change_auth(self.app, ("Basic", ("brokerr", ""))):
        data["procuringEntity"]["kind"] = "defense"
        config["restrictedDerivatives"] = False
        response = self.app.post_json(
            "/frameworks",
            {"data": data, "config": config},
            status=201,
        )
        self.assertEqual(response.status, "201 Created")
        self.assertEqual(response.content_type, "application/json")
        framework = response.json["data"]
        self.assertEqual(framework["procuringEntity"]["kind"], "defense")
        self.assertFalse(response.json["config"]["restrictedDerivatives"])

    with change_auth(self.app, ("Basic", ("brokerr", ""))):
        data["procuringEntity"]["kind"] = "defense"
        config["restrictedDerivatives"] = True
        response = self.app.post_json(
            "/frameworks",
            {"data": data, "config": config},
            status=201,
        )
        self.assertEqual(response.status, "201 Created")
        self.assertEqual(response.content_type, "application/json")
        framework = response.json["data"]
        self.assertEqual(framework["procuringEntity"]["kind"], "defense")
        self.assertTrue(response.json["config"]["restrictedDerivatives"])

    with change_auth(self.app, ("Basic", ("broker", ""))):
        data["procuringEntity"]["kind"] = "defense"
        config = deepcopy(self.initial_config)
        config["restrictedDerivatives"] = True
        response = self.app.post_json(
            "/frameworks",
            {"data": data, "config": config},
            status=403,
        )
        self.assertEqual(response.status, "403 Forbidden")
        self.assertEqual(response.content_type, "application/json")
        self.assertEqual(response.json["status"], "error")
        self.assertEqual(
            response.json["errors"],
            [
                {
                    "location": "url",
                    "name": "accreditation",
                    "description": "Broker Accreditation level does not permit framework restricted data access",
                }
            ],
        )

    with change_auth(self.app, ("Basic", ("brokerr", ""))):
        data["procuringEntity"]["kind"] = "defense"
        config = deepcopy(self.initial_config)
        config["restrictedDerivatives"] = True
        response = self.app.post_json(
            "/frameworks",
            {"data": data, "config": config},
        )

        framework = response.json["data"]
        framework_token = response.json["access"]["token"]

        self.assertNotIn("config", framework)
        self.assertTrue(response.json["config"]["restrictedDerivatives"])
        self.assertEqual(framework["procuringEntity"]["kind"], "defense")

        # patch kind for restrictedDerivatives true
        response = self.app.patch_json(
            f"/frameworks/{framework['id']}?acc_token={framework_token}",
            {"data": {"procuringEntity": {"kind": "general"}}},
            status=422,
        )
        self.assertEqual(
            response.json["errors"],
            [
                {
                    "location": "body",
                    "name": "config.restrictedDerivatives",
                    "description": ["restrictedDerivatives must be false for non-defense procuring entity"],
                }
            ],
        )


def create_framework_items(self):
    self.app.authorization = ("Basic", ("brokerr", ""))
    data = deepcopy(self.initial_data)
    config = deepcopy(self.initial_config)
    config["hasItems"] = True
    response = self.app.post_json(
        "/frameworks",
        {
            "data": data,
            "config": config,
        },
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    framework = response.json["data"]
    token = response.json["access"]["token"]
    self.assertEqual(framework["status"], "draft")

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(framework["id"], token),
        {"data": {"status": "active"}},
        status=422,
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": "Items are required for framework with hasItems set to true",
                "location": "body",
                "name": "items",
            }
        ],
    )

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(framework["id"], token),
        {"data": {"items": [test_framework_item_data]}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    framework = response.json["data"]

    test_framework_item_data_with_invalid_classification = deepcopy(test_framework_item_data)
    test_framework_item_data_with_invalid_classification["classification"]["id"] = "33600000-6"

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(framework["id"], token),
        {"data": {"items": [test_framework_item_data_with_invalid_classification]}},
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
                "name": "items",
                "description": ["CPV class of items (3360) should be identical to framework CPV class (0311)"],
            }
        ],
    )

    self.assertIn("items", framework)

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(framework["id"], token),
        {"data": {"status": "active"}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    framework = response.json["data"]

    self.assertIn("items", framework)
    self.assertEqual(len(framework["items"]), 1)

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(framework["id"], token),
        {"data": {"items": [test_framework_item_data, test_framework_item_data]}},
        status=422,
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "items", "description": "Rogue field"}],
    )


def create_framework_items_required(self):
    self.app.authorization = ("Basic", ("brokerr", ""))
    data = deepcopy(self.initial_data)
    config = deepcopy(self.initial_config)
    config["hasItems"] = False
    data["items"] = [test_framework_item_data]
    response = self.app.post_json(
        "/frameworks",
        {
            "data": data,
            "config": config,
        },
        status=422,
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": "Items are not allowed for framework with hasItems set to false",
                "location": "body",
                "name": "items",
            }
        ],
    )


def patch_framework_draft(self):
    data = deepcopy(self.initial_data)
    response = self.app.post_json(
        "/frameworks",
        {
            "data": data,
            "config": self.initial_config,
        },
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    framework = response.json["data"]
    token = response.json["access"]["token"]
    self.assertEqual(framework["status"], "draft")

    qualification_endDate = calculate_date(get_now(), timedelta(days=90)).isoformat()
    procuring_entity = deepcopy(framework["procuringEntity"])
    procuring_entity["identifier"]["legalName"] = "changed"
    procuring_entity["address"].update({"postalCode": "changed", "streetAddress": "changed", "locality": "changed"})
    framework_patch_data = {
        "procuringEntity": {
            "contactPoint": {"telephone": "+04400000001", "name": "changed", "email": "bb@bb.ua"},
            "identifier": procuring_entity["identifier"],
            "address": procuring_entity["address"],
            "name": "changed",
        },
        "additionalClassifications": [{"scheme": "changed", "id": "changed", "description": "changed"}],
        "classification": {
            "description": "changed",
            "id": "44115810-0",
            "scheme": framework["classification"]["scheme"],
        },
        "title": "changed",
        "description": "changed",
        "qualificationPeriod": {"endDate": qualification_endDate},
    }
    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(framework["id"], token), {"data": framework_patch_data}
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    framework = self.app.get("/frameworks/{}".format(framework["id"])).json["data"]
    contact = framework["procuringEntity"]["contactPoint"]
    self.assertEqual(contact["telephone"], framework_patch_data["procuringEntity"]["contactPoint"]["telephone"])
    self.assertEqual(contact["name"], framework_patch_data["procuringEntity"]["contactPoint"]["name"])
    self.assertEqual(contact["email"], framework_patch_data["procuringEntity"]["contactPoint"]["email"])
    identifier = framework["procuringEntity"]["identifier"]
    self.assertEqual(identifier["legalName"], framework_patch_data["procuringEntity"]["identifier"]["legalName"])
    address = framework["procuringEntity"]["address"]
    self.assertEqual(address["postalCode"], framework_patch_data["procuringEntity"]["address"]["postalCode"])
    self.assertEqual(address["streetAddress"], framework_patch_data["procuringEntity"]["address"]["streetAddress"])
    self.assertEqual(address["locality"], framework_patch_data["procuringEntity"]["address"]["locality"])
    self.assertEqual(framework["procuringEntity"]["name"], framework_patch_data["procuringEntity"]["name"])
    additional = framework["additionalClassifications"][0]
    self.assertEqual(additional["scheme"], framework_patch_data["additionalClassifications"][0]["scheme"])
    self.assertEqual(additional["id"], framework_patch_data["additionalClassifications"][0]["id"])
    self.assertEqual(additional["description"], framework_patch_data["additionalClassifications"][0]["description"])
    classification = framework["classification"]
    self.assertEqual(classification["id"], framework_patch_data["classification"]["id"])
    self.assertEqual(classification["description"], framework_patch_data["classification"]["description"])
    self.assertEqual(framework["title"], framework_patch_data["title"])
    self.assertEqual(framework["description"], framework_patch_data["description"])
    self.assertEqual(framework["qualificationPeriod"], framework_patch_data["qualificationPeriod"])


def patch_framework_draft_to_active(self):
    data = deepcopy(self.initial_data)
    response = self.app.post_json(
        "/frameworks",
        {
            "data": data,
            "config": self.initial_config,
        },
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    framework = response.json["data"]
    token = response.json["access"]["token"]
    self.assertEqual(framework["status"], "draft")

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(framework["id"], token), {"data": {"status": "active"}}
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"]["status"], "active")
    self.assertNotEqual(response.json["data"]["dateModified"], framework["dateModified"])

    data = deepcopy(self.initial_data)
    data["qualificationPeriod"]["endDate"] = calculate_date(get_now(), timedelta(days=366)).isoformat()
    response = self.app.post_json(
        "/frameworks",
        {
            "data": data,
            "config": self.initial_config,
        },
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    framework = response.json["data"]
    token = response.json["access"]["token"]
    self.assertEqual(framework["status"], "draft")

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(framework["id"], token),
        {"data": {"status": "active"}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"]["status"], "active")
    self.assertNotEqual(response.json["data"]["dateModified"], framework["dateModified"])
    self.assertEqual(response.json["data"]["enquiryPeriod"]["startDate"], response.json["data"]["period"]["startDate"])
    self.assertEqual(
        response.json["data"]["qualificationPeriod"]["startDate"], response.json["data"]["period"]["startDate"]
    )

    data = deepcopy(self.initial_data)
    data["qualificationPeriod"]["endDate"] = calculate_date(get_now(), timedelta(days=1095)).isoformat()
    response = self.app.post_json(
        "/frameworks",
        {
            "data": data,
            "config": self.initial_config,
        },
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    framework = response.json["data"]
    token = response.json["access"]["token"]
    self.assertEqual(framework["status"], "draft")

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(framework["id"], token),
        {"data": {"status": "active"}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"]["status"], "active")
    self.assertNotEqual(response.json["data"]["dateModified"], framework["dateModified"])


def patch_framework_draft_to_active_invalid(self):
    data = deepcopy(self.initial_data)
    data["qualificationPeriod"]["endDate"] = (
        calculate_date(get_now(), timedelta(days=self.min_qualification_duration - 1))
    ).isoformat()
    response = self.app.post_json(
        "/frameworks",
        {
            "data": data,
            "config": self.initial_config,
        },
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    framework = response.json["data"]
    token = response.json["access"]["token"]
    self.assertEqual(framework["status"], "draft")

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(framework["id"], token),
        {"data": {"status": "active"}},
        status=403,
    )
    self.assertEqual(response.status, "403 Forbidden")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "data",
                "description": f"qualificationPeriod couldn't be less than {self.min_qualification_duration} full calendar days long",
            }
        ],
    )

    data = deepcopy(self.initial_data)
    data["qualificationPeriod"]["endDate"] = calculate_date(get_now(), timedelta(days=1462)).isoformat()
    response = self.app.post_json(
        "/frameworks",
        {
            "data": data,
            "config": self.initial_config,
        },
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    framework = response.json["data"]
    token = response.json["access"]["token"]
    self.assertEqual(framework["status"], "draft")

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(framework["id"], token),
        {"data": {"status": "active"}},
        status=403,
    )
    self.assertEqual(response.status, "403 Forbidden")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "data",
                "description": "qualificationPeriod couldn't be more than 1461 full calendar days long",
            }
        ],
    )

    # the accelerated framework (the sandbox frameworkDetails): the durations are divided by the accelerator,
    # 12 hours are within the accelerated minimal and maximal qualificationPeriod (the days become minutes)
    data = deepcopy(self.initial_data)
    data["frameworkDetails"] = "quick, accelerator=1440"
    data["qualificationPeriod"]["endDate"] = (get_now() + timedelta(hours=12)).isoformat()
    response = self.app.post_json("/frameworks", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    framework = response.json["data"]
    token = response.json["access"]["token"]

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(framework["id"], token),
        {"data": {"status": "active"}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["status"], "active")


def patch_framework_active(self):
    data = deepcopy(self.initial_data)
    response = self.app.post_json(
        "/frameworks",
        {
            "data": data,
            "config": self.initial_config,
        },
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    framework = response.json["data"]
    token = response.json["access"]["token"]
    self.assertEqual(framework["status"], "draft")

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(framework["id"], token), {"data": {"status": "active"}}
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    framework = response.json["data"]
    self.assertEqual(framework["status"], "active")

    framework_invalid_data_for_active = {
        "classification": framework.get("classification"),
        "title": framework.get("title"),
    }
    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(framework["id"], token),
        {"data": framework_invalid_data_for_active},
        status=422,
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    error_fields = [field["name"] for field in response.json["errors"]]
    self.assertListEqual(sorted(error_fields), list(framework_invalid_data_for_active.keys()))

    framework_ignore_patch_data = {
        "description": framework.get("description"),
        "procuringEntity": {"contactPoint": framework.get("procuringEntity", {}).get("contactPoint")},
    }

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(framework["id"], token), {"data": framework_ignore_patch_data}
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    for field in framework_ignore_patch_data:
        self.assertEqual(framework[field], response.json["data"][field])

    framework_patch_data = {
        "procuringEntity": {
            "contactPoint": {
                "telephone": "+0440000001",
                "name": "changed",
                "email": "bb@bb.com",
            }
        },
        "description": "changed",
    }
    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(framework["id"], token), {"data": framework_patch_data}
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    framework = response.json["data"]
    contact = framework["procuringEntity"]["contactPoint"]
    self.assertEqual(contact["telephone"], framework_patch_data["procuringEntity"]["contactPoint"]["telephone"])
    self.assertEqual(contact["name"], framework_patch_data["procuringEntity"]["contactPoint"]["name"])
    self.assertEqual(contact["email"], framework_patch_data["procuringEntity"]["contactPoint"]["email"])
    self.assertEqual(framework["description"], framework_patch_data["description"])

    qualificationPeriod_endDate = calculate_date(get_now(), timedelta(days=1000)).isoformat()
    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(framework["id"], token),
        {"data": {"qualificationPeriod": {"endDate": qualificationPeriod_endDate}}},
        status=422,
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "qualificationPeriod", "description": "Rogue field"}],
    )


def framework_fields(self):
    response = self.app.post_json(
        "/frameworks",
        {
            "data": self.initial_data,
            "config": self.initial_config,
        },
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    framework = response.json["data"]
    token = response.json["access"]["token"]
    fields = {
        "id",
        "dateModified",
        "dateCreated",
        "prettyID",
        "date",
        "status",
        "owner",
    }
    self.assertEqual(set(framework) - set(self.initial_data), fields)
    self.assertIn(framework["id"], response.headers["Location"])

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(framework["id"], token), {"data": {"status": "active"}}
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    framework = response.json["data"]
    fields.update(("next_check", "enquiryPeriod", "period"))
    self.assertEqual(set(framework) - set(self.initial_data), fields)


def get_framework(self):
    response = self.app.get("/frameworks")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 0)

    response = self.app.post_json(
        "/frameworks",
        {
            "data": self.initial_data,
            "config": self.initial_config,
        },
    )
    self.assertEqual(response.status, "201 Created")
    framework = response.json["data"]

    response = self.app.get("/frameworks/{}".format(framework["id"]))
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"], framework)

    response = self.app.get("/frameworks/{}?opt_jsonp=callback".format(framework["id"]))
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/javascript")
    self.assertIn('callback({"data": {"', response.body.decode())

    response = self.app.get("/frameworks/{}?opt_pretty=1".format(framework["id"]))
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertIn('{\n    "data": {\n        "', response.body.decode())


def periods_deletion(self):
    response = self.app.post_json(
        "/frameworks",
        {
            "data": self.initial_data,
            "config": self.initial_config,
        },
    )
    self.assertEqual(response.status, "201 Created")
    framework = response.json["data"]
    token = response.json["access"]["token"]

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(framework["id"], token),
        {"data": {"qualificationPeriod": {"endDate": None}}},
        status=422,
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": {"endDate": ["This field is required."]},
                "location": "body",
                "name": "qualificationPeriod",
            }
        ],
    )

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(framework["id"], token),
        {"data": {"status": "active"}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    period = response.json["data"]["period"]
    enquiryPeriod = response.json["data"]["enquiryPeriod"]

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(framework["id"], token),
        {"data": {"period": {"startDate": None}}},
        status=422,
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "period", "description": "Rogue field"}],
    )

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(framework["id"], token),
        {"data": {"enquiryPeriod": {"startDate": None}}},
        status=422,
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "enquiryPeriod", "description": "Rogue field"}],
    )


def additional_classifications_deletion(self):
    response = self.app.post_json(
        "/frameworks",
        {
            "data": deepcopy(self.initial_data),
            "config": self.initial_config,
        },
    )
    self.assertEqual(response.status, "201 Created")
    framework = response.json["data"]
    token = response.json["access"]["token"]
    additional_classifications = framework["additionalClassifications"]

    # an empty list deletes the value
    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(framework["id"], token),
        {"data": {"additionalClassifications": []}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertNotIn("additionalClassifications", response.json["data"])

    # restore the value
    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(framework["id"], token),
        {"data": {"additionalClassifications": additional_classifications}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["additionalClassifications"], additional_classifications)

    # null deletes the value as well
    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(framework["id"], token),
        {"data": {"additionalClassifications": None}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertNotIn("additionalClassifications", response.json["data"])

    response = self.app.get("/frameworks/{}".format(framework["id"]))
    self.assertNotIn("additionalClassifications", response.json["data"])


def date_framework(self):
    response = self.app.get("/frameworks")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 0)

    response = self.app.post_json(
        "/frameworks",
        {
            "data": self.initial_data,
            "config": self.initial_config,
        },
    )
    self.assertEqual(response.status, "201 Created")
    framework = response.json["data"]
    token = response.json["access"]["token"]
    date = framework["date"]

    response = self.app.get("/frameworks/{}".format(framework["id"]))
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"]["date"], date)

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(framework["id"], token), {"data": {"title": "Draft_change"}}
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"]["date"], date)

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(framework["id"], token), {"data": {"status": self.publication_status}}
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertNotEqual(response.json["data"]["dateModified"], date)


def dateModified_framework(self):
    response = self.app.get("/frameworks")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 0)

    response = self.app.post_json(
        "/frameworks",
        {
            "data": self.initial_data,
            "config": self.initial_config,
        },
    )
    self.assertEqual(response.status, "201 Created")
    framework = response.json["data"]
    token = response.json["access"]["token"]
    dateModified = framework["dateModified"]

    response = self.app.get("/frameworks/{}".format(framework["id"]))
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"]["dateModified"], dateModified)

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(framework["id"], token), {"data": {"title": "Draft_change"}}
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertNotEqual(response.json["data"]["dateModified"], dateModified)
    framework = response.json["data"]
    dateModified = framework["dateModified"]

    response = self.app.get("/frameworks/{}".format(framework["id"]))
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"], framework)
    self.assertEqual(response.json["data"]["dateModified"], dateModified)

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(framework["id"], token), {"data": {"status": self.publication_status}}
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertNotEqual(response.json["data"]["dateModified"], dateModified)
    framework = response.json["data"]
    dateModified = framework["dateModified"]

    response = self.app.get("/frameworks/{}".format(framework["id"]))
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"], framework)
    self.assertEqual(response.json["data"]["dateModified"], dateModified)


def framework_not_found(self):
    response = self.app.get("/frameworks")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 0)

    response = self.app.get("/frameworks/some_id", status=404)
    self.assertEqual(response.status, "404 Not Found")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(response.json["errors"], [{"description": "Not Found", "location": "url", "name": "framework_id"}])

    response = self.app.patch_json("/frameworks/some_id", {"data": {}}, status=404)
    self.assertEqual(response.status, "404 Not Found")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(response.json["errors"], [{"description": "Not Found", "location": "url", "name": "framework_id"}])


def framework_token_invalid(self):
    response = self.app.post_json(
        "/frameworks",
        {
            "data": self.initial_data,
            "config": self.initial_config,
        },
    )
    self.assertEqual(response.status, "201 Created")
    framework_id = response.json["data"]["id"]

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(framework_id, "fake token"), {"data": {}}, status=403
    )
    self.assertEqual(response.status, "403 Forbidden")
    self.assertEqual(response.json["errors"], [{"description": "Forbidden", "location": "url", "name": "permission"}])

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(framework_id, "токен з кирилицею"),
        {"data": {}},
        status=422,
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


def accreditation_level(self):
    with change_auth(self.app, ("Basic", ("broker1", ""))):
        response = self.app.post_json(
            "/frameworks",
            {
                "data": self.initial_data,
                "config": self.initial_config,
            },
        )
        self.assertEqual(response.status, "201 Created")

    with change_auth(self.app, ("Basic", ("broker2", ""))):
        response = self.app.post_json(
            "/frameworks",
            {
                "data": self.initial_data,
                "config": self.initial_config,
            },
            status=403,
        )
        self.assertEqual(response.status, "403 Forbidden")
        self.assertEqual(response.content_type, "application/json")
        self.assertEqual(
            response.json["errors"],
            [
                {
                    "location": "url",
                    "name": "accreditation",
                    "description": "Broker Accreditation level does not permit framework creation",
                }
            ],
        )

    with change_auth(self.app, ("Basic", ("broker3", ""))):
        response = self.app.post_json(
            "/frameworks",
            {
                "data": self.initial_data,
                "config": self.initial_config,
            },
        )
        self.assertEqual(response.status, "201 Created")

    with change_auth(self.app, ("Basic", ("broker4", ""))):
        response = self.app.post_json(
            "/frameworks",
            {
                "data": self.initial_data,
                "config": self.initial_config,
            },
            status=403,
        )
        self.assertEqual(response.status, "403 Forbidden")
        self.assertEqual(response.content_type, "application/json")
        self.assertEqual(
            response.json["errors"],
            [
                {
                    "location": "url",
                    "name": "accreditation",
                    "description": "Broker Accreditation level does not permit framework creation",
                }
            ],
        )

    with change_auth(self.app, ("Basic", ("broker5", ""))):
        response = self.app.post_json(
            "/frameworks",
            {
                "data": self.initial_data,
                "config": self.initial_config,
            },
        )
        self.assertEqual(response.status, "201 Created")


def unsuccessful_status(self):
    # With not enough submissions
    response = self.app.post_json(
        "/frameworks",
        {
            "data": self.initial_data,
            "config": self.initial_config,
        },
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    self.framework_id = response.json["data"]["id"]
    token = response.json["access"]["token"]
    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(self.framework_id, token), {"data": {"status": "active"}}
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")

    self.check_chronograph()

    if self.min_submissions_number > 1:
        # Create fake agreement to test status change
        # Naturaly agreement is being created by qualification activation
        agreement_id = uuid4().hex
        agreement = {
            "id": agreement_id,
            "agreementType": self.framework_type,
            "status": "active",
        }
        self.mongodb.agreements.save(agreement, insert=True)
        framework = self.mongodb.frameworks.get(self.framework_id)
        framework["agreementID"] = agreement_id
        self.mongodb.frameworks.save(framework)

    response = self.app.get("/frameworks/{}".format(self.framework_id))
    self.assertEqual(response.json["data"]["status"], "active")
    framework_model = self.framework_class.model_validate(response.json["data"])
    date = get_framework_unsuccessful_status_check_date(
        framework_model,
        self.min_submissions_number_days,
        self.min_submissions_number_working_days,
    )
    with freeze_time((date + timedelta(hours=1)).isoformat()):
        with mock.patch(
            "openprocurement.framework.core.procedure.state.chronograph.get_framework_number_of_submissions",
            lambda x, y: self.min_submissions_number - 1,
        ):
            self.check_chronograph()
    response = self.app.get("/frameworks/{}".format(self.framework_id))
    self.assertEqual(response.json["data"]["status"], "unsuccessful")

    if self.min_submissions_number > 1:
        response = self.app.get(f"/agreements/{agreement_id}")
        self.assertEqual(response.json["data"]["status"], "terminated")
        self.assertEqual(
            response.json["data"]["terminationDetails"],
            AGREEMENT_TERMINATION_DETAILS_NOT_ENOUGH_SUBMISSIONS,
        )
    # With submissions
    response = self.app.post_json(
        "/frameworks",
        {
            "data": self.initial_data,
            "config": self.initial_config,
        },
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    self.framework_id = response.json["data"]["id"]
    token = response.json["access"]["token"]
    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(self.framework_id, token), {"data": {"status": "active"}}
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")

    framework_model = self.framework_class.model_validate(response.json["data"])
    date = get_framework_unsuccessful_status_check_date(
        framework_model,
        self.min_submissions_number_days,
        self.min_submissions_number_working_days,
    )
    with freeze_time((date + timedelta(hours=1)).isoformat()):
        with mock.patch(
            "openprocurement.framework.core.procedure.state.chronograph.get_framework_number_of_submissions",
            lambda x, y: self.min_submissions_number,
        ):
            self.check_chronograph()
    response = self.app.get("/frameworks/{}".format(self.framework_id))
    self.assertEqual(response.json["data"]["status"], "active")


def complete_status(self):
    response = self.app.post_json(
        "/frameworks",
        {
            "data": self.initial_data,
            "config": self.initial_config,
        },
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    self.framework_id = response.json["data"]["id"]
    token = response.json["access"]["token"]
    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(self.framework_id, token), {"data": {"status": "active"}}
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")

    self.check_chronograph()
    response = self.app.get("/frameworks/{}".format(self.framework_id))
    self.assertEqual(response.json["data"]["status"], "active")

    framework_model = self.framework_class.model_validate(response.json["data"])
    date = framework_model.qualificationPeriod.endDate
    with freeze_time((date + timedelta(hours=1)).isoformat()):
        with mock.patch(
            "openprocurement.framework.core.procedure.state.chronograph.get_framework_number_of_submissions",
            lambda x, y: self.min_submissions_number,
        ):
            self.check_chronograph()
    response = self.app.get("/frameworks/{}".format(self.framework_id))
    self.assertEqual(response.json["data"]["status"], "complete")


def modify_framework_period(self):
    data = deepcopy(self.initial_data)
    response = self.app.post_json(
        "/frameworks",
        {
            "data": data,
            "config": self.initial_config,
        },
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    framework = response.json["data"]
    token = response.json["access"]["token"]
    self.assertEqual(framework["status"], "draft")

    response = self.app.post_json(
        f"/frameworks/{framework['id']}/changes?acc_token={token}",
        {
            "data": {
                "modifications": {"qualificationPeriod": {"endDate": framework["qualificationPeriod"]["endDate"]}},
                "rationaleType": "other",
                "rationale": "Мені дозволили",
            },
        },
        status=403,
    )
    self.assertEqual(response.status, "403 Forbidden")
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "data", "description": "Can't add change in current (draft) framework status"}],
    )

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(framework["id"], token), {"data": {"status": "active"}}
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    framework = response.json["data"]
    self.assertEqual(framework["status"], "active")

    framework_qualification_period = framework["qualificationPeriod"]
    framework_date_modified = framework["dateModified"]

    new_endDate = (get_now() - timedelta(days=1)).isoformat()

    response = self.app.post_json(
        f"/frameworks/{framework['id']}/changes?acc_token={token}",
        {"data": {}},
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [
            {"location": "body", "name": "rationale", "description": ["This field is required."]},
            {"location": "body", "name": "rationaleType", "description": ["This field is required."]},
            {"location": "body", "name": "modifications", "description": ["This field is required."]},
        ],
    )

    response = self.app.post_json(
        f"/frameworks/{framework['id']}/changes?acc_token={token}",
        {
            "data": {
                "modifications": {},
                "rationaleType": "other",
                "rationale": "Мені дозволили",
            },
        },
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [
            {"location": "body", "name": "modifications", "description": "Framework modifications are empty"},
        ],
    )

    response = self.app.post_json(
        f"/frameworks/{framework['id']}/changes?acc_token={token}",
        {
            "data": {
                "modifications": {"qualificationPeriod": {"endDate": new_endDate}},
                "rationaleType": "other",
                "rationale": "Мені дозволили",
            },
        },
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "modifications.qualificationPeriod",
                "description": "qualificationPeriod.endDate couldn't be less than 30 full calendar days from now",
            },
        ],
    )

    response = self.app.post_json(
        f"/frameworks/{framework['id']}/changes?acc_token={token}",
        {
            "data": {
                "modifications": {"qualificationPeriod": {"startDate": get_now().isoformat(), "endDate": new_endDate}},
                "rationaleType": "other",
                "rationale": "Мені дозволили",
            },
        },
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "modifications",
                "description": {"qualificationPeriod": {"startDate": ["period should begin before its end"]}},
            },
        ],
    )

    response = self.app.post_json(
        f"/frameworks/{framework['id']}/changes?acc_token={token}",
        {
            "data": {
                "modifications": {
                    "qualificationPeriod": {
                        "startDate": (get_now() - timedelta(days=10)).isoformat(),
                        "endDate": new_endDate,
                    }
                },
                "rationaleType": "other",
                "rationale": "Мені дозволили",
            },
        },
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "modifications.qualificationPeriod",
                "description": "Forbidden to change qualification period start date",
            },
        ],
    )

    new_endDate = calculate_date(get_now(), timedelta(days=1500)).isoformat()
    response = self.app.post_json(
        f"/frameworks/{framework['id']}/changes?acc_token={token}",
        {
            "data": {
                "modifications": {
                    "qualificationPeriod": {
                        "startDate": framework_qualification_period["startDate"],
                        "endDate": new_endDate,
                    }
                },
                "rationaleType": "other",
                "rationale": "Мені дозволили",
            },
        },
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "modifications.qualificationPeriod",
                "description": "qualificationPeriod.endDate couldn't be more than 1461 full calendar days from now",
            },
        ],
    )

    new_endDate = calculate_date(get_now(), timedelta(days=100)).isoformat()
    response = self.app.post_json(
        f"/frameworks/{framework['id']}/changes",
        {
            "data": {
                "qualificationPeriod": {
                    "startDate": framework_qualification_period["startDate"],
                    "endDate": new_endDate,
                },
                "modifications": {
                    "qualificationPeriod": {
                        "startDate": framework_qualification_period["startDate"],
                        "endDate": new_endDate,
                    }
                },
                "rationaleType": "other",
                "rationale": "Мені дозволили",
            },
        },
        status=403,
    )
    self.assertEqual(
        response.json["errors"],
        [
            {"location": "url", "name": "permission", "description": "Forbidden"},
        ],
    )

    response = self.app.post_json(
        f"/frameworks/{framework['id']}/changes?acc_token={token}",
        {
            "data": {
                "modifications": {
                    "qualificationPeriod": {
                        "startDate": (get_now() - timedelta(days=10)).isoformat(),
                        "endDate": new_endDate,
                    }
                },
                "rationaleType": "another",
                "rationale": "Мені дозволили",
            },
        },
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "rationaleType",
                "description": ["Value must be one of ['noDemandFramework', 'forceMajeureFramework', 'other']."],
            },
        ],
    )

    response = self.app.post_json(
        f"/frameworks/{framework['id']}/changes?acc_token={token}",
        {
            "data": {
                "modifications": {"qualificationPeriod": {"endDate": new_endDate}},
                "rationale": "Відсутня подальша потреба",
                "rationaleType": "noDemandFramework",
            },
        },
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "rationale",
                "description": ["Value should be from dictionary `framework_period_change_causes`."],
            },
        ],
    )

    response = self.app.post_json(
        f"/frameworks/{framework['id']}/changes?acc_token={token}",
        {
            "data": {
                "modifications": {
                    "qualificationPeriod": {
                        "startDate": framework_qualification_period["startDate"],
                        "endDate": new_endDate,
                    }
                },
                "rationale": "Мені дозволили",
                "rationaleType": "other",
            },
        },
    )
    framework_qualification_period_end_1 = response.json["data"]["modifications"]["qualificationPeriod"]["endDate"]

    response = self.app.get("/frameworks/{}?acc_token={}".format(framework["id"], token))
    self.assertEqual(response.status, "200 OK")
    changed_framework = response.json["data"]
    self.assertEqual(changed_framework["qualificationPeriod"]["startDate"], framework_qualification_period["startDate"])
    self.assertNotEqual(changed_framework["qualificationPeriod"]["endDate"], framework_qualification_period["endDate"])
    self.assertEqual(changed_framework["qualificationPeriod"]["endDate"], framework_qualification_period_end_1)
    self.assertNotEqual(changed_framework["dateModified"], framework_date_modified)
    self.assertEqual(len(changed_framework["changes"]), 1)
    self.assertEqual(changed_framework["dateModified"], changed_framework["changes"][0]["date"])
    framework_model = self.framework_class.model_validate(changed_framework)
    date = get_framework_unsuccessful_status_check_date(
        framework_model,
        self.min_submissions_number_days,
        self.min_submissions_number_working_days,
    )
    self.assertEqual(changed_framework["next_check"], date.isoformat())

    new_endDate = calculate_date(get_now(), timedelta(days=35)).isoformat()
    response = self.app.post_json(
        f"/frameworks/{framework['id']}/changes?acc_token={token}",
        {
            "data": {
                "modifications": {"qualificationPeriod": {"endDate": new_endDate}},
                "rationale": "Мені дозволили",
                "rationaleType": "other",
                "documents": [
                    {
                        "title": "sign.p7s",
                        "url": self.generate_docservice_url(),
                        "hash": "md5:" + "0" * 32,
                        "format": "application/pkcs7-signature",
                    }
                ],
            },
        },
    )
    change = response.json["data"]
    change_id = change["id"]
    framework_qualification_period_end_2 = change["modifications"]["qualificationPeriod"]["endDate"]
    response = self.app.get("/frameworks/{}?acc_token={}".format(framework["id"], token))
    self.assertEqual(response.status, "200 OK")
    changed_framework = response.json["data"]
    self.assertEqual(changed_framework["qualificationPeriod"]["startDate"], framework_qualification_period["startDate"])
    self.assertNotEqual(changed_framework["qualificationPeriod"]["endDate"], framework_qualification_period["endDate"])
    self.assertEqual(changed_framework["qualificationPeriod"]["endDate"], framework_qualification_period_end_2)
    self.assertNotEqual(changed_framework["dateModified"], framework_date_modified)
    self.assertEqual(len(changed_framework["changes"]), 2)
    self.assertEqual(
        changed_framework["changes"][0]["modifications"]["qualificationPeriod"]["endDate"],
        changed_framework["changes"][-1]["previous"]["qualificationPeriod"]["endDate"],
    )
    self.assertEqual(changed_framework["dateModified"], changed_framework["changes"][-1]["date"])
    self.assertNotEqual(changed_framework["period"], framework["period"])

    response = self.app.get("/frameworks/{}/changes?acc_token={}".format(framework["id"], token))
    self.assertEqual(len(response.json["data"]), 2)

    response = self.app.get("/frameworks/{}/changes/{}?acc_token={}".format(framework["id"], change_id, token))
    self.assertEqual(
        response.json["data"]["modifications"]["qualificationPeriod"]["endDate"], framework_qualification_period_end_2
    )

    # add documents
    response = self.app.post_json(
        "/frameworks/{}/changes/{}/documents?acc_token={}".format(framework["id"], change_id, ""),
        {
            "data": {
                "title": "sign.p7s",
                "url": self.generate_docservice_url(),
                "hash": "md5:" + "0" * 32,
                "format": "application/pkcs7-signature",
            }
        },
        status=403,
    )
    self.assertEqual(response.status, "403 Forbidden")
    self.assertEqual(response.json["errors"], [{"description": "Forbidden", "location": "url", "name": "permission"}])

    response = self.app.post_json(
        "/frameworks/{}/changes/{}/documents?acc_token={}".format(framework["id"], change_id, token),
        {
            "data": {
                "title": "sign.p7s",
                "url": self.generate_docservice_url(),
                "hash": "md5:" + "0" * 32,
                "format": "application/pkcs7-signature",
            }
        },
    )
    doc_id = response.json["data"]["id"]
    self.assertEqual(response.json["data"]["title"], "sign.p7s")

    # patch doc
    response = self.app.patch_json(
        "/frameworks/{}/changes/{}/documents/{}?acc_token={}".format(framework["id"], change_id, doc_id, token),
        {
            "data": {
                "title": "sign-1.p7s",
            }
        },
    )
    self.assertEqual(response.json["data"]["title"], "sign-1.p7s")

    # put doc
    self.app.put_json(
        "/frameworks/{}/changes/{}/documents/{}?acc_token={}".format(framework["id"], change_id, doc_id, token),
        {
            "data": {
                "title": "sign-2.p7s",
                "url": self.generate_docservice_url(),
                "hash": "md5:" + "0" * 32,
                "format": "application/pkcs7-signature",
            }
        },
    )

    # get docs
    response = self.app.get(
        "/frameworks/{}/changes/{}/documents?acc_token={}".format(framework["id"], change_id, token),
    )
    self.assertEqual(len(response.json["data"]), 2)
    self.assertEqual(response.json["data"][0]["title"], "sign.p7s")
    self.assertEqual(response.json["data"][-1]["title"], "sign-2.p7s")

    response = self.app.get(
        "/frameworks/{}/changes/{}/documents/{}?acc_token={}".format(framework["id"], change_id, doc_id, token),
    )
    self.assertEqual(response.json["data"]["title"], "sign-2.p7s")
    self.assertEqual(response.json["data"]["previousVersions"][0]["title"], "sign-1.p7s")

    # get change for sign with context
    response = self.app.get(
        "/frameworks/{}/changes/{}?opt_context=true&acc_token={}".format(framework["id"], change_id, token)
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(["data", "context"], list(response.json.keys()))
    self.assertEqual(len(response.json["data"]["documents"]), 3)
    self.assertIn("framework", response.json["context"])
    self.assertEqual(response.json["context"]["framework"]["status"], "active")
    self.assertEqual(len(response.json["context"]["framework"]["changes"]), 2)

    response = self.app.post_json(
        f"/frameworks/{framework['id']}/changes?acc_token={token}",
        {
            "data": {
                "modifications": {"qualificationPeriod": changed_framework["qualificationPeriod"]},
                "rationaleType": "other",
                "rationale": "Мені дозволили",
            },
        },
        status=422,
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "data",
                "description": "No changes detected between framework and current modifications",
            }
        ],
    )

    framework_doc = self.mongodb.frameworks.get(framework["id"])
    framework_doc["status"] = "complete"
    self.mongodb.frameworks.save(framework_doc)

    response = self.app.post_json(
        "/frameworks/{}/changes/{}/documents?acc_token={}".format(framework["id"], change_id, token),
        {
            "data": {
                "title": "sign.p7s",
                "url": self.generate_docservice_url(),
                "hash": "md5:" + "0" * 32,
                "format": "application/pkcs7-signature",
            }
        },
        status=403,
    )
    self.assertEqual(response.status, "403 Forbidden")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "data",
                "description": "Can't add change in current (complete) framework status",
            }
        ],
    )

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(framework["id"], token),
        {"data": {"title": "Нова назва"}},
        status=403,
    )
    self.assertEqual(response.status, "403 Forbidden")
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "data", "description": "Can't switch to complete status"}],
    )


def create_framework_remove_field(self):
    data = deepcopy(self.initial_data)
    data["title_en"] = None
    data["additionalClassifications"] = []

    response = self.app.post_json("/frameworks", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    framework = response.json["data"]
    self.assertNotIn("title_en", framework)
    self.assertNotIn("additionalClassifications", framework)

    framework_doc = self.mongodb.frameworks.get(framework["id"])
    self.assertNotIn("title_en", framework_doc)
    self.assertNotIn("additionalClassifications", framework_doc)


def patch_framework_remove_field(self):
    data = deepcopy(self.initial_data)
    data["title_en"] = "Framework title"

    response = self.app.post_json("/frameworks", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    framework = response.json["data"]
    token = response.json["access"]["token"]
    self.assertEqual(framework["title_en"], "Framework title")
    self.assertEqual(len(framework["additionalClassifications"]), 1)

    response = self.app.patch_json(
        f"/frameworks/{framework['id']}?acc_token={token}",
        {"data": {"title_en": None, "additionalClassifications": []}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    framework = response.json["data"]
    self.assertNotIn("title_en", framework)
    self.assertNotIn("additionalClassifications", framework)

    framework_doc = self.mongodb.frameworks.get(framework["id"])
    self.assertNotIn("title_en", framework_doc)
    self.assertNotIn("additionalClassifications", framework_doc)


def framework_time_offset(self):
    # frameworkDetails is the sandbox only field
    data = deepcopy(self.initial_data)
    data["frameworkDetails"] = "quick"
    with mock.patch("openprocurement.framework.core.procedure.models.framework.SANDBOX_MODE", False):
        response = self.app.post_json("/frameworks", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "frameworkDetails", "description": ["Rogue field"]}],
    )

    # the virtual clock is the sandbox only feature
    self.create_framework()
    with mock.patch("openprocurement.api.procedure.state.time_offset.SANDBOX_MODE", False):
        error = [
            {
                "location": "body",
                "name": "data",
                "description": "Framework time offset is available only in the sandbox",
            }
        ]
        response = self.app.get(f"/frameworks/{self.framework_id}/time_offset", status=403)
        self.assertEqual(response.json["errors"], error)
        response = self.app.post_json(
            f"/frameworks/{self.framework_id}/time_offset?acc_token={self.framework_token}",
            {"data": {"time_offset": 3600}},
            status=403,
        )
        self.assertEqual(response.json["errors"], error)

    # the framework is created at most 2 years ahead
    data = deepcopy(self.initial_data)
    data["frameworkDetails"] = "quick, time_offset=63072001"
    response = self.app.post_json("/frameworks", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "frameworkDetails",
                "description": "time_offset can't be more than 63072000 (730 days) at the creation",
            }
        ],
    )

    # the framework is created in its virtual clock: the input periods are validated against real now + time_offset
    time_offset = timedelta(days=10)
    data = deepcopy(self.initial_data)
    data["frameworkDetails"] = f"quick, time_offset={int(time_offset.total_seconds())}"
    data["qualificationPeriod"]["endDate"] = (
        parse_date(data["qualificationPeriod"]["endDate"]) + time_offset
    ).isoformat()
    real_now = get_now()
    response = self.create_framework(data=data)
    self.assertEqual(response.status, "201 Created")
    framework = response.json["data"]
    self.assertGreaterEqual(parse_date(framework["date"]), real_now + time_offset)
    # the root dateModified stays real (clients track the updates by it)
    self.assertLess(parse_date(framework["dateModified"]), real_now + time_offset)

    response = self.app.get(f"/frameworks/{self.framework_id}/time_offset")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["time_offset"], int(time_offset.total_seconds()))
    self.assertGreaterEqual(parse_date(response.json["data"]["now"]), real_now + time_offset)

    framework = self.activate_framework().json["data"]
    self.assertGreaterEqual(parse_date(framework["period"]["startDate"]), real_now + time_offset)
    next_check = parse_date(framework["next_check"])
    # next_check is real (the chronograph service doesn't know the framework clock)
    self.assertLess(
        next_check, parse_date(framework["qualificationPeriod"]["endDate"]) - time_offset + timedelta(seconds=1)
    )

    # the offset in seconds
    response = self.app.post_json(
        f"/frameworks/{self.framework_id}/time_offset?acc_token={self.framework_token}",
        {"data": {"time_offset": int(time_offset.total_seconds()) + 3600}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["time_offset"], int(time_offset.total_seconds()) + 3600)

    response = self.app.get(f"/frameworks/{self.framework_id}")
    self.assertEqual(
        response.json["data"]["frameworkDetails"],
        f"quick, time_offset={int(time_offset.total_seconds()) + 3600}",
    )
    self.assertEqual(response.json["data"]["qualificationPeriod"], framework["qualificationPeriod"])
    # next_check comes earlier by the delta
    self.assertEqual(parse_date(response.json["data"]["next_check"]), next_check - timedelta(hours=1))
    next_check = parse_date(response.json["data"]["next_check"])

    # the date the framework should live at
    target = get_now() + timedelta(days=20)
    response = self.app.post_json(
        f"/frameworks/{self.framework_id}/time_offset?acc_token={self.framework_token}",
        {"data": {"now": target.isoformat()}},
    )
    self.assertEqual(response.status, "200 OK")
    seconds = response.json["data"]["time_offset"]
    self.assertGreaterEqual(seconds, 20 * 24 * 3600)
    self.assertLess(seconds, 20 * 24 * 3600 + 60)
    self.assertGreaterEqual(parse_date(response.json["data"]["now"]), target)
    response = self.app.get(f"/frameworks/{self.framework_id}")
    delta = timedelta(seconds=seconds) - time_offset - timedelta(hours=1)
    self.assertEqual(parse_date(response.json["data"]["next_check"]), next_check - delta)
    next_check = parse_date(response.json["data"]["next_check"])

    # PATCH that changes only time_offset of frameworkDetails moves the clock too
    response = self.app.patch_json(
        f"/frameworks/{self.framework_id}?acc_token={self.framework_token}",
        {"data": {"frameworkDetails": f"quick, time_offset={seconds + 3600}"}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["frameworkDetails"], f"quick, time_offset={seconds + 3600}")
    self.assertEqual(parse_date(response.json["data"]["next_check"]), next_check - timedelta(hours=1))
    seconds += 3600

    # the clock can't be moved back
    response = self.app.post_json(
        f"/frameworks/{self.framework_id}/time_offset?acc_token={self.framework_token}",
        {"data": {"now": get_now().isoformat()}},
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "now", "description": "time_offset can't be decreased"}],
    )
    response = self.app.patch_json(
        f"/frameworks/{self.framework_id}?acc_token={self.framework_token}",
        {"data": {"frameworkDetails": "quick, time_offset=60"}},
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "frameworkDetails", "description": "time_offset can't be decreased"}],
    )

    # only the owner moves the clock
    response = self.app.post_json(
        f"/frameworks/{self.framework_id}/time_offset",
        {"data": {"time_offset": seconds + 3600}},
        status=403,
    )
    self.assertEqual(response.status, "403 Forbidden")
    response = self.app.patch_json(
        f"/frameworks/{self.framework_id}",
        {"data": {"frameworkDetails": f"quick, time_offset={seconds + 3600}"}},
        status=403,
    )
    self.assertEqual(response.status, "403 Forbidden")

    # the derived objects live in the framework clock
    real_now = get_now()
    submission_data = deepcopy(test_submission_data)
    submission_data["frameworkID"] = self.framework_id
    response = self.app.post_json("/submissions", {"data": submission_data, "config": test_submission_config})
    self.assertEqual(response.status, "201 Created")
    self.assertGreaterEqual(parse_date(response.json["data"]["date"]), real_now + timedelta(seconds=seconds))
    self.assertLess(parse_date(response.json["data"]["dateModified"]), real_now + timedelta(seconds=seconds))


# CS-22928 procuringEntity.kindDetails


def create_framework_kind_details(self):
    data = deepcopy(self.initial_data)
    kind = data["procuringEntity"]["kind"]
    reference = get_kind_details_reference(kind)

    with kind_details_required():
        response = self.app.post_json("/frameworks", {"data": data, "config": self.initial_config}, status=422)
        self.assertEqual(response.json["errors"], kind_details_errors({"kindDetails": ["This field is required."]}))

        data["procuringEntity"]["kindDetails"] = {"title": reference["title"], "title_en": "Other title"}
        response = self.app.post_json("/frameworks", {"data": data, "config": self.initial_config}, status=422)
        self.assertEqual(
            response.json["errors"],
            kind_details_errors({"kindDetails": kind_details_mismatch(kind, "title_en")}),
        )

        # title_en is optional
        data["procuringEntity"]["kindDetails"] = {"title": reference["title"]}
        response = self.app.post_json("/frameworks", {"data": data, "config": self.initial_config})
        self.assertEqual(response.status, "201 Created")
        self.assertEqual(response.json["data"]["procuringEntity"]["kindDetails"], {"title": reference["title"]})


def patch_draft_framework_kind_details(self):
    data = with_kind_details(self.initial_data)
    entity = data["procuringEntity"]

    with kind_details_required():
        response = self.app.post_json("/frameworks", {"data": data, "config": self.initial_config})
        framework_id = response.json["data"]["id"]
        token = response.json["access"]["token"]

        # kind is changed without kindDetails
        entity["kind"] = "special"
        response = self.app.patch_json(
            f"/frameworks/{framework_id}?acc_token={token}",
            {"data": {"procuringEntity": entity}},
            status=422,
        )
        self.assertEqual(
            response.json["errors"],
            kind_details_errors({"kindDetails": kind_details_mismatch("special", "title", "title_en")}),
        )

        entity["kindDetails"] = get_kind_details_reference("special")
        response = self.app.patch_json(
            f"/frameworks/{framework_id}?acc_token={token}",
            {"data": {"procuringEntity": entity}},
        )
        self.assertEqual(response.json["data"]["procuringEntity"]["kind"], "special")
        self.assertEqual(response.json["data"]["procuringEntity"]["kindDetails"], entity["kindDetails"])


def patch_framework_created_before_kind_details_required(self):
    # the framework created before the release has only kind
    data = deepcopy(self.initial_data)
    response = self.app.post_json("/frameworks", {"data": data, "config": self.initial_config})
    framework_id = response.json["data"]["id"]
    token = response.json["access"]["token"]
    entity = data["procuringEntity"]

    with kind_details_required(since=get_now()):
        entity["name"] = "Нова назва"
        response = self.app.patch_json(
            f"/frameworks/{framework_id}?acc_token={token}",
            {"data": {"procuringEntity": entity}},
        )
        self.assertEqual(response.json["data"]["procuringEntity"]["name"], "Нова назва")
        self.assertNotIn("kindDetails", response.json["data"]["procuringEntity"])

        # but it is required for a new one
        response = self.app.post_json("/frameworks", {"data": data, "config": self.initial_config}, status=422)
        self.assertEqual(response.json["errors"], kind_details_errors({"kindDetails": ["This field is required."]}))
