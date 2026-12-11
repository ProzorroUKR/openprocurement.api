from base64 import b64encode
from copy import deepcopy
from urllib.parse import urlencode
from uuid import uuid4

import pytest
from nacl.encoding import HexEncoder

from openprocurement.api.tests.base import app, singleton_app, unwrap_app
from openprocurement.planning.api.tests.base import test_plan_data
from openprocurement.tender.open.tests.below_threshold.base import (
    test_tender_below_buyer,
    test_tender_below_lots,
)
from openprocurement.tender.core.tests.base import test_default_criteria
from openprocurement.tender.core.tests.criteria_utils import build_missing_lot_criteria
from openprocurement.tender.core.tests.utils import (
    drop_document_evidences,
    set_tender_criteria,
    set_tender_lots,
)
from openprocurement.tender.open.tests.above_threshold_ua.base import (
    test_tender_openua_config,
    test_tender_openua_data,
)

fixtures = (app, singleton_app)

test_tender_openua_central_data = deepcopy(test_tender_openua_data)

test_plan_central_data = deepcopy(test_plan_data)
test_plan_central_data["procuringEntity"]["identifier"] = test_tender_openua_central_data["procuringEntity"][
    "identifier"
]

test_tender_openua_central_data["status"] = "draft"
test_tender_openua_central_data["procuringEntity"]["kind"] = "central"
test_tender_openua_central_data["items"] = test_tender_openua_central_data["items"][:1]
test_tender_openua_central_data["items"][0]["classification"]["id"] = test_plan_central_data["items"][0][
    "classification"
]["id"]
test_tender_openua_central_data["buyers"] = [deepcopy(test_tender_below_buyer)]
test_tender_openua_central_data["buyers"][0]["id"] = uuid4().hex
test_tender_openua_central_data["items"][0]["relatedBuyer"] = test_tender_openua_central_data["buyers"][0]["id"]


def add_criteria(app, tender_id, tender_token):
    """
    The criteria the tender needs to be activated. The evidences of the `document` type are dropped:
    they reference a document of the tender, and the plans of the tender are tested here, not the criteria
    """
    tender = app.get("/tenders/{}".format(tender_id)).json["data"]
    criteria = deepcopy(test_default_criteria)
    set_tender_criteria(criteria, tender.get("lots") or [], tender.get("items") or [])
    criteria.extend(build_missing_lot_criteria(criteria, tender.get("lots") or []))
    drop_document_evidences(criteria)
    response = app.post_json(
        "/tenders/{}/criteria?acc_token={}".format(tender_id, tender_token),
        {"data": criteria},
    )
    assert response.status == "201 Created"


def test_get_tender_plans_404(app):
    response = app.get("/tenders/{}/plans".format("a" * 32), status=404)
    assert response.json == {
        "status": "error",
        "errors": [{"location": "url", "name": "tender_id", "description": "Not Found"}],
    }


@pytest.fixture(scope="function")
def tender(app):
    app.authorization = ("Basic", ("broker", "broker"))
    test_data = deepcopy(test_tender_openua_central_data)
    response = app.post_json("/tenders", {"data": test_data, "config": test_tender_openua_config})
    assert response.status == "201 Created"
    return response.json


@pytest.fixture(scope="function")
def plan(app):
    app.authorization = ("Basic", ("broker", "broker"))
    response = app.post_json("/plans", {"data": deepcopy(test_plan_central_data)})
    return response.json


def test_get_tender_plans_empty(app, tender):
    response = app.get("/tenders/{}/plans".format(tender["data"]["id"]))
    assert response.status == "200 OK"
    assert response.json == {"data": []}


def test_post_tender_plan_403(app, tender):
    app.post_json("/tenders/{}/plans".format(tender["data"]["id"]), {"data": {}}, status=403)


def test_post_tender_plan_empty(app, tender):
    response = app.post_json(
        "/tenders/{}/plans?acc_token={}".format(tender["data"]["id"], tender["access"]["token"]), {}, status=422
    )
    assert response.json == {
        "status": "error",
        "errors": [{"location": "body", "name": "data", "description": "Data not available"}],
    }


def test_post_tender_plan_data_empty(app, tender):
    response = app.post_json(
        "/tenders/{}/plans?acc_token={}".format(tender["data"]["id"], tender["access"]["token"]),
        {"data": {}},
        status=422,
    )
    assert response.json == {
        "status": "error",
        "errors": [{"description": ["This field is required."], "location": "body", "name": "id"}],
    }


def test_post_tender_plan_404(app, tender):
    response = app.post_json(
        "/tenders/{}/plans?acc_token={}".format(tender["data"]["id"], tender["access"]["token"]),
        {"data": {"id": tender["data"]["id"]}},
        status=404,
    )
    assert response.json == {
        "status": "error",
        "errors": [{"description": "Not Found", "location": "url", "name": "plan_id"}],
    }


def test_post_tender_plan_success(app, tender, plan):
    response = app.post_json(
        "/tenders/{}/plans?acc_token={}".format(tender["data"]["id"], tender["access"]["token"]),
        {"data": {"id": plan["data"]["id"]}},
    )
    assert response.json["data"] == [{"id": plan["data"]["id"]}]

    response = app.get("/tenders/{}".format(tender["data"]["id"]))
    assert response.json["data"]["dateModified"] > tender["data"]["dateModified"]

    response = app.get("/plans/{}".format(plan["data"]["id"]))
    assert response.json["data"]["tender_id"] == tender["data"]["id"]
    assert response.json["data"]["dateModified"] > plan["data"]["dateModified"]

    # second plan
    response = app.post_json("/plans", {"data": deepcopy(test_plan_central_data)})
    another_plan = response.json

    response = app.post_json(
        "/tenders/{}/plans?acc_token={}".format(tender["data"]["id"], tender["access"]["token"]),
        {"data": {"id": another_plan["data"]["id"]}},
    )
    assert response.json["data"] == [{"id": plan["data"]["id"]}, {"id": another_plan["data"]["id"]}]


def test_fail_not_draft(app, plan):
    app.authorization = ("Basic", ("broker", "broker"))

    test_data = deepcopy(test_tender_openua_central_data)
    del test_data["status"]
    lots_data = deepcopy(test_tender_below_lots)
    set_tender_lots(test_data, lots_data)
    response = app.post_json("/tenders", {"data": test_data, "config": test_tender_openua_config})
    assert response.status == "201 Created"

    tender = response.json

    add_criteria(app, tender["data"]["id"], tender["access"]["token"])

    signer = unwrap_app(app).registry.docservice_key
    keyid = signer.verify_key.encode(encoder=HexEncoder)[:8].decode()

    uuid = uuid4().hex
    doc_hash = "0" * 32
    msg = "{}\0{}".format(uuid, doc_hash).encode()
    signature = b64encode(signer.sign(msg).signature)
    query = {"Signature": signature, "KeyID": keyid}
    doc_url = "http://localhost/get/{}?{}".format(uuid, urlencode(query))
    response = app.post_json(
        f"/tenders/{tender['data']['id']}/documents?acc_token={tender['access']['token']}",
        {
            "data": {  # pass documents with the tender post request
                "title": "name.doc",
                "url": doc_url,
                "hash": "md5:" + doc_hash,
                "format": "application/msword",
                "documentType": "contractProforma",
            }
        },
    )
    assert response.status == "201 Created"

    uuid = uuid4().hex
    doc_hash = "0" * 32
    msg = "{}\0{}".format(uuid, doc_hash).encode()
    signature = b64encode(signer.sign(msg).signature)
    query = {"Signature": signature, "KeyID": keyid}
    doc_url = "http://localhost/get/{}?{}".format(uuid, urlencode(query))
    response = app.post_json(
        f"/tenders/{tender['data']['id']}/documents?acc_token={tender['access']['token']}",
        {
            "data": {
                "title": "sign.p7s",
                "url": doc_url,
                "hash": "md5:" + doc_hash,
                "format": "application/pdf",
                "documentType": "notice",
            }
        },
    )
    assert response.status == "201 Created"

    response = app.patch_json(
        f"/tenders/{tender['data']['id']}?acc_token={tender['access']['token']}",
        {"data": {"status": "active.tendering"}},
    )
    assert response.status == "200 OK"

    response = app.post_json(
        "/tenders/{}/plans?acc_token={}".format(tender["data"]["id"], tender["access"]["token"]),
        {"data": {"id": plan["data"]["id"]}},
        status=403,
    )
    assert response.json == {
        "status": "error",
        "errors": [{"location": "body", "name": "data", "description": "Only allowed in draft tender status"}],
    }


def test_fail_non_central(app, plan):
    app.authorization = ("Basic", ("broker", "broker"))

    test_data = deepcopy(test_tender_openua_data)
    test_data.pop("bids", None)
    test_data.pop("revisions", None)
    test_data.pop("status", None)
    response = app.post_json("/tenders", {"data": test_data, "config": test_tender_openua_config})
    assert response.status == "201 Created"
    tender = response.json

    response = app.post_json(
        "/tenders/{}/plans?acc_token={}".format(tender["data"]["id"], tender["access"]["token"]),
        {"data": {"id": plan["data"]["id"]}},
        status=403,
    )
    assert response.json == {
        "status": "error",
        "errors": [
            {"location": "body", "name": "data", "description": "Only allowed for procurementEntity.kind = 'central'"}
        ],
    }


def test_fail_duplicate(app, tender, plan):
    response = app.post_json(
        "/tenders/{}/plans?acc_token={}".format(tender["data"]["id"], tender["access"]["token"]),
        {"data": {"id": plan["data"]["id"]}},
    )
    assert response.status == "200 OK"

    # the same
    response = app.post_json(
        "/tenders/{}/plans?acc_token={}".format(tender["data"]["id"], tender["access"]["token"]),
        {"data": {"id": plan["data"]["id"]}},
        status=422,
    )
    assert response.json == {
        "status": "error",
        "errors": [{"description": "Can't update plan in 'complete' status", "location": "body", "name": "status"}],
    }

    # what if plan hasn't been updated for an unknown reason
    plan_obj = unwrap_app(app).registry.mongodb.plans.get(plan["data"]["id"])
    del plan_obj["tender_id"]
    plan_obj["status"] = "scheduled"
    unwrap_app(app).registry.mongodb.save_data(unwrap_app(app).registry.mongodb.plans.collection, plan_obj)

    response = app.post_json(
        "/tenders/{}/plans?acc_token={}".format(tender["data"]["id"], tender["access"]["token"]),
        {"data": {"id": plan["data"]["id"]}},
        status=422,
    )
    assert response.json == {
        "status": "error",
        "errors": [{"description": ["The list should not contain duplicates"], "location": "body", "name": "plans"}],
    }
    # in this case the plan might be completed manually
