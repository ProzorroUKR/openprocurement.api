from copy import deepcopy
from datetime import timedelta
from unittest.mock import patch

from openprocurement.api.utils import calculate_date, get_now
from openprocurement.tender.open.tests.below_threshold.base import test_tender_below_supplier
from openprocurement.tender.core.tests.base import test_tech_feature_criteria
from openprocurement.tender.core.tests.mock import patch_market_product
from openprocurement.tender.core.tests.rejection_reasons import LAW_4888_TENDERS_FROM_PATH
from openprocurement.tender.core.tests.utils import (
    set_bid_items,
    set_bid_responses,
    set_tender_criteria,
)
from openprocurement.tender.pricequotation.tests.data import (
    test_tender_pq_criteria,
    test_tender_pq_response_1,
    test_tender_pq_response_2,
    test_tender_pq_response_3,
    test_tender_pq_response_4,
    test_tender_pq_supplier,
)
from openprocurement.tender.pricequotation.tests.utils import (
    copy_criteria_req_id,
    copy_tender_items,
)


def create_tender_bid_invalid(self):
    response = self.app.get(f"/tenders/{self.tender_id}")
    tender = response.json["data"]

    response = self.app.post_json(
        "/tenders/some_id/bids",
        {"data": {"tenderers": [test_tender_pq_supplier], "value": {"amount": 500}}},
        status=404,
    )
    self.assertEqual(response.status, "404 Not Found")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(response.json["errors"], [{"description": "Not Found", "location": "url", "name": "tender_id"}])

    request_path = "/tenders/{}/bids".format(self.tender_id)
    response = self.app.post(request_path, "data", status=415)
    self.assertEqual(response.status, "415 Unsupported Media Type")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": "Content-Type header should be one of ['application/json']",
                "location": "header",
                "name": "Content-Type",
            }
        ],
    )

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

    response = self.app.post_json(request_path, {"data": {"invalid_field": "invalid_value"}}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"], [{"description": "Rogue field", "location": "body", "name": "invalid_field"}]
    )

    response = self.app.post_json(request_path, {"data": {"tenderers": [{"identifier": "invalid_value"}]}}, status=422)
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": {
                    "identifier": ["Please use a mapping for this field or Identifier instance instead of str."]
                },
                "location": "body",
                "name": "tenderers",
            }
        ],
    )

    rrs = set_bid_responses(tender["criteria"])

    response = self.app.post_json(
        request_path,
        {
            "data": {
                "tenderers": [{"identifier": {}}],
                "requirementResponses": rrs,
            }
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
                "description": [
                    {
                        "contactPoint": ["This field is required."],
                        "identifier": {"scheme": ["This field is required."], "id": ["This field is required."]},
                        "name": ["This field is required."],
                        "address": ["This field is required."],
                        "scale": ["This field is required."],
                    }
                ],
                "location": "body",
                "name": "tenderers",
            }
        ],
    )

    response = self.app.post_json(
        request_path,
        {
            "data": {
                "tenderers": [{"name": "name", "identifier": {"uri": "invalid_value"}}],
                "requirementResponses": rrs,
            }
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
                "description": [
                    {
                        "contactPoint": ["This field is required."],
                        "identifier": {
                            "scheme": ["This field is required."],
                            "id": ["This field is required."],
                            "uri": ["Not a well formed URL."],
                        },
                        "address": ["This field is required."],
                        "scale": ["This field is required."],
                    }
                ],
                "location": "body",
                "name": "tenderers",
            }
        ],
    )

    response = self.app.post_json(
        request_path,
        {
            "data": {
                "tenderers": [test_tender_pq_supplier],
                "requirementResponses": rrs,
            }
        },
        status=422,
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [{"description": ["This field is required."], "location": "body", "name": "value"}],
    )

    response = self.app.post_json(
        request_path,
        {
            "data": {
                "tenderers": [test_tender_pq_supplier],
                "value": {"amount": 500, "valueAddedTaxIncluded": True},
                "requirementResponses": rrs,
            }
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
                "description": [
                    "valueAddedTaxIncluded of bid should be identical to valueAddedTaxIncluded of value of tender"
                ],
                "location": "body",
                "name": "value",
            }
        ],
    )

    response = self.app.post_json(
        request_path,
        {
            "data": {
                "status": "active",
                "tenderers": [test_tender_pq_supplier],
                "value": {"amount": 500, "currency": "USD"},
                "requirementResponses": rrs,
            }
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
                "description": ["currency of bid should be identical to currency of value of tender"],
                "location": "body",
                "name": "value",
            }
        ],
    )

    non_shortlist_org = deepcopy(test_tender_pq_supplier)
    non_shortlist_org["identifier"]["id"] = "69"
    bid_data = {
        "tenderers": [non_shortlist_org],
        "value": {"amount": 500},
        "requirementResponses": rrs,
    }
    set_bid_items(self, bid_data)
    response = self.app.post_json(
        "/tenders/{}/bids".format(self.tender_id),
        {"data": bid_data},
        status=403,
    )
    self.assertEqual(
        response.json,
        {
            "status": "error",
            "errors": [{"location": "body", "name": "data", "description": "Bid is not a member of agreement"}],
        },
    )

    # post bid items without product for tender item from category for catalogue PQ
    bid_data = {
        "tenderers": [test_tender_pq_supplier],
        "value": {"amount": 500},
        "items": copy_tender_items(tender["items"]),  # add item without product
    }
    response = self.app.post_json(
        f"/tenders/{self.tender_id}/bids",
        {"data": bid_data},
        status=422,
    )
    self.assertEqual(
        response.json["errors"][0],
        {"location": "body", "name": "items", "description": {"product": "This field is required."}},
    )


def create_tender_bid(self):
    data = self.mongodb.tenders.get(self.tender_id)
    criteria = data.pop("criteria")

    response = self.app.get(f"/tenders/{self.tender_id}")
    tender = response.json["data"]

    # Revert tender to draft status
    data["status"] = "draft"
    self.mongodb.tenders.save(data)

    bid_data = {
        "tenderers": [test_tender_pq_supplier],
        "value": {"amount": 500},
    }
    set_bid_items(self, bid_data, items=tender["items"])
    response = self.app.post_json(
        f"/tenders/{self.tender_id}/bids",
        {"data": bid_data},
        status=403,
    )
    self.assertEqual(response.status, "403 Forbidden")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "data",
                "description": "Can't add bid in current (draft) tender status",
            }
        ],
    )

    # Restore tender to 'active' status
    data["status"] = "active.tendering"
    data["criteria"] = criteria
    self.mongodb.tenders.save(data)

    rrs = set_bid_responses(tender["criteria"])

    # post first
    bid_data = {
        "tenderers": [test_tender_pq_supplier],
        "value": {"amount": 500},
        "requirementResponses": rrs,
        "documents": None,
        "eligibilityDocuments": [
            {
                "title": "name.doc",
                "url": self.generate_docservice_url(),
                "hash": "md5:" + "0" * 32,
                "format": "application/msword",
            }
        ],
    }
    set_bid_items(self, bid_data, items=tender["items"])
    response = self.app.post_json(
        f"/tenders/{self.tender_id}/bids",
        {"data": bid_data},
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    bid = response.json["data"]
    self.assertEqual(bid["tenderers"][0]["name"], test_tender_pq_supplier["name"])
    self.assertIn("id", bid)
    self.assertIn(bid["id"], response.headers["Location"])

    # post second
    bid_data.update(
        {
            "value": {"amount": 501},
            "requirementResponses": rrs,
        }
    )
    set_bid_items(self, bid_data, items=tender["items"])
    response = self.app.post_json(
        f"/tenders/{self.tender_id}/bids",
        {"data": bid_data},
    )
    self.assertEqual(response.status, "201 Created")

    self.set_status("complete")

    response = self.app.post_json(
        "/tenders/{}/bids".format(self.tender_id),
        {
            "data": {
                "tenderers": [test_tender_pq_supplier],
                "items": copy_tender_items(tender["items"]),
                "value": {"amount": 500},
                "requirementResponses": rrs,
            }
        },
        status=403,
    )
    self.assertEqual(response.status, "403 Forbidden")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["errors"][0]["description"], "Can't add bid in current (complete) tender status")


def requirement_response_validation_multiple_requirements(self):
    response = self.app.get(f"/tenders/{self.tender_id}")
    tender = response.json["data"]
    # the responses to the exclusion criteria of the tender (the ones required to activate it)
    exclusion_rr = set_bid_responses(
        [c for c in tender["criteria"] if c["classification"]["id"].startswith("CRITERION.EXCLUSION")]
    )
    rr = deepcopy(test_tender_pq_response_1)
    copy_criteria_req_id(tender["criteria"], rr)

    bid_data = {
        "tenderers": [test_tender_pq_supplier],
        "value": {"amount": 500},
        "requirementResponses": rr + exclusion_rr,
    }
    set_bid_items(self, bid_data, items=tender["items"])
    response = self.app.post_json(
        f"/tenders/{self.tender_id}/bids",
        {"data": bid_data},
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    test_response = deepcopy(test_tender_pq_response_1)
    copy_criteria_req_id(tender["criteria"], test_response)
    test_response[0]["values"] = ["ivalid"]
    response = self.app.post_json(
        f"/tenders/{self.tender_id}/bids",
        {
            "data": {
                "status": "active",
                "tenderers": [test_tender_pq_supplier],
                "value": {"amount": 500},
                "requirementResponses": test_response + exclusion_rr,
            }
        },
        status=422,
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    data = response.json
    self.assertEqual(data["status"], "error")
    self.assertEqual(
        data["errors"],
        [
            {
                "description": [
                    f"One or more values are not among expected values for requirement {test_response[0]['requirement']['id']}"
                ],
                "location": "body",
                "name": "requirementResponses",
            }
        ],
    )

    test_response = deepcopy(test_tender_pq_response_1)
    copy_criteria_req_id(tender["criteria"], test_response)
    test_response[1]["value"] = "4"
    response = self.app.post_json(
        f"/tenders/{self.tender_id}/bids",
        {
            "data": {
                "status": "active",
                "tenderers": [test_tender_pq_supplier],
                "value": {"amount": 500},
                "requirementResponses": test_response + exclusion_rr,
            }
        },
        status=422,
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    data = response.json
    self.assertEqual(data["status"], "error")
    self.assertEqual(
        data["errors"],
        [
            {
                "description": [
                    f"Value 4 is lower than minimal required 5 in requirement {test_response[1]['requirement']['id']}"
                ],
                "location": "body",
                "name": "requirementResponses",
            }
        ],
    )

    test_response = deepcopy(test_tender_pq_response_1)
    copy_criteria_req_id(tender["criteria"], test_response)
    missed_response = test_response.pop()
    response = self.app.post_json(
        f"/tenders/{self.tender_id}/bids",
        {
            "data": {
                "status": "active",
                "tenderers": [test_tender_pq_supplier],
                "value": {"amount": 500},
                "requirementResponses": test_response + exclusion_rr,
            }
        },
        status=422,
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    data = response.json
    missed_criterion = None
    for criterion in tender["criteria"]:
        for rg in criterion.get("requirementGroups", ""):
            for req in rg.get("requirements", ""):
                if req["id"] == missed_response["requirement"]["id"]:
                    missed_criterion = criterion
                    break
    self.assertEqual(data["status"], "error")
    self.assertEqual(
        data["errors"],
        [
            {
                "description": [
                    "Responses are required for all requirements in a requirement group, "
                    f"failed for criteria {missed_criterion['id']}"
                ],
                "location": "body",
                "name": "requirementResponses",
            }
        ],
    )

    test_response = deepcopy(test_tender_pq_response_1)
    copy_criteria_req_id(tender["criteria"], test_response)
    del test_response[2]["values"]
    response = self.app.post_json(
        f"/tenders/{self.tender_id}/bids",
        {
            "data": {
                "status": "active",
                "tenderers": [test_tender_pq_supplier],
                "value": {"amount": 500},
                "requirementResponses": test_response + exclusion_rr,
            }
        },
        status=422,
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    data = response.json
    self.assertEqual(data["status"], "error")
    self.assertEqual(
        data["errors"],
        [
            {
                "description": [{"value": 'Response required at least one of field ["value", "values"]'}],
                "location": "body",
                "name": "requirementResponses",
            }
        ],
    )

    test_response = deepcopy(test_tender_pq_response_1)
    copy_criteria_req_id(tender["criteria"], test_response)
    test_response[2]["value"] = "ivalid"
    response = self.app.post_json(
        f"/tenders/{self.tender_id}/bids",
        {
            "data": {
                "status": "active",
                "tenderers": [test_tender_pq_supplier],
                "value": {"amount": 500},
                "requirementResponses": test_response + exclusion_rr,
            }
        },
        status=422,
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    data = response.json
    self.assertEqual(data["status"], "error")
    self.assertEqual(
        data["errors"],
        [
            {
                "description": [{"value": "Field 'value' conflicts with 'values'"}],
                "location": "body",
                "name": "requirementResponses",
            }
        ],
    )

    test_response = deepcopy(test_tender_pq_response_1)
    copy_criteria_req_id(tender["criteria"], test_response)
    test_response[2]["values"] = ["Відповідь1", "Відповідь2", "Відповідь3", "Відповідь4"]
    response = self.app.post_json(
        f"/tenders/{self.tender_id}/bids",
        {
            "data": {
                "status": "active",
                "tenderers": [test_tender_pq_supplier],
                "value": {"amount": 500},
                "requirementResponses": test_response + exclusion_rr,
            }
        },
        status=422,
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    data = response.json
    self.assertEqual(data["status"], "error")
    self.assertEqual(
        data["errors"],
        [
            {
                "description": [
                    f"Count of values is higher than maximum of 3 "
                    f"for requirement {test_response[2]['requirement']['id']}"
                ],
                "location": "body",
                "name": "requirementResponses",
            }
        ],
    )

    test_response = deepcopy(test_tender_pq_response_1)
    copy_criteria_req_id(tender["criteria"], test_response)
    test_response[2]["values"] = ["Відповідь1", "Відповідь2", "Відповідь5"]
    response = self.app.post_json(
        f"/tenders/{self.tender_id}/bids",
        {
            "data": {
                "status": "active",
                "tenderers": [test_tender_pq_supplier],
                "value": {"amount": 500},
                "requirementResponses": test_response + exclusion_rr,
            }
        },
        status=422,
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    data = response.json
    self.assertEqual(data["status"], "error")
    self.assertEqual(
        data["errors"],
        [
            {
                "description": [
                    f"One or more values are not among expected values for requirement {test_response[2]['requirement']['id']}"
                ],
                "location": "body",
                "name": "requirementResponses",
            }
        ],
    )


def requirement_response_value_validation_for_expected_values(self):
    data = self.initial_data.copy()
    data.update({"status": "draft"})
    response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    tender = response.json["data"]
    tender_token = response.json["access"]["token"]

    test_criteria = deepcopy(test_tender_pq_criteria)
    set_tender_criteria(test_criteria, tender.get("lots", []), tender.get("items", []))

    test_additional_criteria = deepcopy(test_tech_feature_criteria)
    set_tender_criteria(test_additional_criteria, tender.get("lots", []), tender.get("items", []))
    test_additional_criteria[0]["classification"]["id"] = (
        "CRITERION.SELECTION.TECHNICAL_PROFESSIONAL_ABILITY.TECHNICAL.EQUIPMENT"
    )
    test_additional_criteria[0]["requirementGroups"][0]["requirements"] = [
        {
            "dataType": "string",
            "expectedValues": ["Розчин для інфузій"],
            "title": "Форма випуску",
            "expectedMinItems": 1,
        },
        {
            "dataType": "integer",
            "minValue": 5,
            "title": "Доза діючої речовини",
            "unit": {"code": "KGM", "name": "кілограми"},
        },
    ]

    self.add_contract_proforma_doc(tender["id"], tender_token)

    # switch to tendering and add criteria with expectedValues array
    self.add_sign_doc(tender["id"], tender_token)
    response = self.app.patch_json(
        f"/tenders/{tender['id']}?acc_token={tender_token}",
        {
            "data": {
                "status": "active.tendering",
                "criteria": test_criteria + test_additional_criteria,
            }
        },
    )
    self.assertEqual(response.status, "200 OK")
    tender = response.json["data"]

    # try to response value on expectedValues
    rr = set_bid_responses(tender["criteria"])
    rr[-2] = {
        "requirement": {"id": tender["criteria"][-1]["requirementGroups"][0]["requirements"][0]["id"]},
        "value": "Розчин для інфузій",
    }
    rr[-1] = {
        "requirement": {"id": tender["criteria"][-1]["requirementGroups"][0]["requirements"][1]["id"]},
        "values": [5, 7, 6],
    }

    bid_data = {
        "tenderers": [test_tender_pq_supplier],
        "value": {"amount": 500},
        "requirementResponses": rr,
    }
    set_bid_items(self, bid_data, items=tender["items"])
    response = self.app.post_json(
        f"/tenders/{tender['id']}/bids",
        {"data": bid_data},
        status=422,
    )
    self.assertEqual(response.content_type, "application/json")
    data = response.json
    self.assertEqual(data["status"], "error")
    self.assertEqual(
        data["errors"],
        [
            {
                "description": f"only 'values' allowed in response for requirement {tender['criteria'][-1]['requirementGroups'][0]['requirements'][0]['id']}",
                "location": "body",
                "name": "requirementResponses",
            }
        ],
    )

    rr[-2] = {
        "requirement": {"id": tender["criteria"][-1]["requirementGroups"][0]["requirements"][0]["id"]},
        "values": ["Розчин для інфузій"],
    }

    bid_data = {
        "tenderers": [test_tender_pq_supplier],
        "value": {"amount": 500},
        "requirementResponses": rr,
    }
    set_bid_items(self, bid_data, items=tender["items"])
    response = self.app.post_json(
        f"/tenders/{tender['id']}/bids",
        {"data": bid_data},
        status=422,
    )
    self.assertEqual(response.content_type, "application/json")
    data = response.json
    self.assertEqual(data["status"], "error")
    self.assertEqual(
        data["errors"],
        [
            {
                "description": f"only 'value' allowed in response for requirement {tender['criteria'][-1]['requirementGroups'][0]['requirements'][1]['id']}",
                "location": "body",
                "name": "requirementResponses",
            }
        ],
    )

    rr[-1] = {
        "requirement": {"id": tender["criteria"][-1]["requirementGroups"][0]["requirements"][1]["id"]},
        "value": 5,
    }

    bid_data["requirementResponses"] = rr
    response = self.app.post_json(
        f"/tenders/{tender['id']}/bids",
        {"data": bid_data},
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")

    # invalid value in response
    test_response = deepcopy(rr)
    test_response[-2]["values"] = ["ivalid"]

    bid_data["status"] = "active"
    bid_data["requirementResponses"] = test_response
    response = self.app.post_json(
        f"/tenders/{tender['id']}/bids",
        {"data": bid_data},
        status=422,
    )
    self.assertEqual(response.content_type, "application/json")
    data = response.json
    self.assertEqual(data["status"], "error")
    self.assertEqual(
        data["errors"],
        [
            {
                "description": [
                    f"One or more values are not among expected values for requirement {test_response[-2]['requirement']['id']}"
                ],
                "location": "body",
                "name": "requirementResponses",
            }
        ],
    )

    # Subset check is enforced because the additional criterion is
    # CRITERION.SELECTION.TECHNICAL_PROFESSIONAL_ABILITY.TECHNICAL.EQUIPMENT
    # (not TECHNICAL_FEATURES / LOCAL_ORIGIN_LEVEL) -> allow_extra_values=False.
    test_response = deepcopy(rr)
    test_response[-2]["values"] = ["Розчин для інфузій", "ExtraValue"]
    bid_data["requirementResponses"] = test_response
    response = self.app.post_json(
        f"/tenders/{tender['id']}/bids",
        {"data": bid_data},
        status=422,
    )
    self.assertEqual(
        data["errors"],
        [
            {
                "description": [
                    f"One or more values are not among expected values for requirement {test_response[-2]['requirement']['id']}"
                ],
                "location": "body",
                "name": "requirementResponses",
            }
        ],
    )


def requirement_response_validation_multiple_groups(self):
    with patch(LAW_4888_TENDERS_FROM_PATH, get_now() + timedelta(days=1)):
        self.set_status("active.tendering")
    response = self.app.get(f"/tenders/{self.tender_id}")
    rr = deepcopy(test_tender_pq_response_2)
    criteria = response.json["data"]["criteria"]
    # the responses to the exclusion criteria of the tender (the ones required to activate it)
    exclusion_rr = set_bid_responses(
        [c for c in criteria if c["classification"]["id"].startswith("CRITERION.EXCLUSION")]
    )
    copy_criteria_req_id(criteria, rr)

    response = self.app.post_json(
        "/tenders/{}/bids".format(self.tender_id),
        {
            "data": {
                "status": "active",
                "tenderers": [test_tender_pq_supplier],
                "value": {"amount": 500},
                "requirementResponses": rr + exclusion_rr,
            }
        },
        status=422,
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    data = response.json
    self.assertEqual(data["status"], "error")
    self.assertEqual(
        data["errors"],
        [
            {
                "description": [
                    "Responses are allowed for only one group of requirements per criterion, "
                    f"failed for criteria {criteria[0]['id']}"
                ],
                "location": "body",
                "name": "requirementResponses",
            }
        ],
    )


def requirement_response_validation_multiple_groups_multiple_requirements(self):
    with patch(LAW_4888_TENDERS_FROM_PATH, get_now() + timedelta(days=1)):
        self.set_status("active.tendering")
    response = self.app.get(f"/tenders/{self.tender_id}")
    rr = deepcopy(test_tender_pq_response_3)
    criteria = response.json["data"]["criteria"]
    # the responses to the exclusion criteria of the tender (the ones required to activate it)
    exclusion_rr = set_bid_responses(
        [c for c in criteria if c["classification"]["id"].startswith("CRITERION.EXCLUSION")]
    )
    copy_criteria_req_id(criteria, rr)

    response = self.app.post_json(
        "/tenders/{}/bids".format(self.tender_id),
        {
            "data": {
                "status": "active",
                "tenderers": [test_tender_pq_supplier],
                "value": {"amount": 500},
                "requirementResponses": rr + exclusion_rr,
            }
        },
        status=422,
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    data = response.json
    self.assertEqual(data["status"], "error")
    self.assertEqual(
        data["errors"],
        [
            {
                "description": [
                    "Responses are allowed for only one group of requirements per criterion, "
                    f"failed for criteria {criteria[0]['id']}"
                ],
                "location": "body",
                "name": "requirementResponses",
            }
        ],
    )


def requirement_response_validation_one_group_multiple_requirements(self):
    response = self.app.get(f"/tenders/{self.tender_id}")
    tender = response.json["data"]
    # the responses to the exclusion criteria of the tender (the ones required to activate it)
    exclusion_rr = set_bid_responses(
        [c for c in tender["criteria"] if c["classification"]["id"].startswith("CRITERION.EXCLUSION")]
    )
    rr = deepcopy(test_tender_pq_response_4)
    copy_criteria_req_id(tender["criteria"], rr)

    bid_data = {
        "status": "active",
        "tenderers": [test_tender_pq_supplier],
        "value": {"amount": 500},
        "requirementResponses": rr + exclusion_rr,
    }
    set_bid_items(self, bid_data, items=tender["items"])
    response = self.app.post_json(
        f"/tenders/{self.tender_id}/bids",
        {"data": bid_data},
        status=422,
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    data = response.json
    self.assertEqual(data["status"], "error")
    self.assertEqual(
        data["errors"],
        [
            {
                "description": [
                    f"Count of matching values is less than minimum of 1 for requirement {rr[0]['requirement']['id']}"
                ],
                "location": "body",
                "name": "requirementResponses",
            }
        ],
    )

    rr = deepcopy(test_tender_pq_response_4)
    copy_criteria_req_id(tender["criteria"], rr)
    rr[0]["values"] = ["Розчин"]
    bid_data["requirementResponses"] = rr + exclusion_rr
    bid_data["status"] = "draft"
    response = self.app.post_json(
        "/tenders/{}/bids".format(self.tender_id),
        {"data": bid_data},
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")


def requirement_response_dictionary_expected_items_match(self):
    # Verify matching rules for dictionary-type (dataType=string + expectedValues) requirements:
    #   * common values between response and requirement.expectedValues must be >= expectedMinItems;
    #   * count of unique response values must be <= expectedMaxItems (when it is set);
    #   * response values outside requirement.expectedValues are tolerated only when the response
    #     is on a TECHNICAL_FEATURES / LOCAL_ORIGIN_LEVEL criterion AND the related bid item has
    #     a linked product. PQ bid items always have a linked product (bid_item_product_required),
    #     so the subset check is relaxed here.
    response = self.app.get(f"/tenders/{self.tender_id}")
    tender = response.json["data"]
    # the responses to the exclusion criteria of the tender (the ones required to activate it)
    exclusion_rr = set_bid_responses(
        [c for c in tender["criteria"] if c["classification"]["id"].startswith("CRITERION.EXCLUSION")]
    )
    rr_template = deepcopy(test_tender_pq_response_1)
    copy_criteria_req_id(tender["criteria"], rr_template)

    dictionary_requirement_id = rr_template[2]["requirement"]["id"]

    def post_bid(responses, status=201):
        bid_data = {
            "status": "pending",
            "tenderers": [test_tender_pq_supplier],
            "value": {"amount": 500},
            "requirementResponses": responses + exclusion_rr,
        }
        set_bid_items(self, bid_data, items=tender["items"])
        return self.app.post_json(
            f"/tenders/{self.tender_id}/bids",
            {"data": bid_data},
            status=status,
        )

    # Too few common values: overlap count (0) < expectedMinItems (1) -> rejected.
    responses = deepcopy(rr_template)
    responses[2]["values"] = ["UnknownValue1", "UnknownValue2"]
    response = post_bid(responses, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": [
                    f"Count of matching values is less than minimum of 1 for requirement {dictionary_requirement_id}"
                ],
                "location": "body",
                "name": "requirementResponses",
            }
        ],
    )

    # Too many unique values: unique count (4) > expectedMaxItems (3) -> rejected,
    # even though all values belong to requirement.expectedValues.
    responses = deepcopy(rr_template)
    responses[2]["values"] = ["Відповідь1", "Відповідь2", "Відповідь3", "Відповідь4"]
    response = post_bid(responses, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": [
                    f"Count of values is higher than maximum of 3 for requirement {dictionary_requirement_id}"
                ],
                "location": "body",
                "name": "requirementResponses",
            }
        ],
    )

    # Values include one outside tender's expectedValues. The model-level subset check is relaxed
    # for TECHNICAL_FEATURES criteria with a linked product, but CS-18252 now requires the response
    # to match the product's declared response exactly, so "UnknownValue" (absent from the product)
    # is rejected at the product check.
    responses = deepcopy(rr_template)
    responses[2]["values"] = ["Відповідь1", "Відповідь1", "UnknownValue"]
    response = post_bid(responses, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": 'Requirement "Форма випуску 1" response does not match related product response',
                "location": "body",
                "name": "requirementResponses",
            }
        ],
    )


def requirement_response_dictionary_extra_value_exceeds_max(self):
    response = self.app.get(f"/tenders/{self.tender_id}")
    tender = response.json["data"]
    # the responses to the exclusion criteria of the tender (the ones required to activate it)
    exclusion_rr = set_bid_responses(
        [c for c in tender["criteria"] if c["classification"]["id"].startswith("CRITERION.EXCLUSION")]
    )

    requirement = tender["criteria"][0]["requirementGroups"][0]["requirements"][0]
    requirement_id = requirement["id"]
    requirement_title = requirement["title"]

    rr = [
        {
            "requirement": {"id": requirement_id},
            "values": ["A", "B", "C"],
        }
    ]

    bid_data = {
        "status": "pending",
        "tenderers": [test_tender_pq_supplier],
        "value": {"amount": 500},
        "requirementResponses": rr + exclusion_rr,
    }
    set_bid_items(self, bid_data, items=tender["items"])

    # exceeds expectedMaxItems -> rejected by the model before the product check
    response = self.app.post_json(
        f"/tenders/{self.tender_id}/bids",
        {"data": bid_data},
        status=422,
    )
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": [f"Count of values is higher than maximum of 2 for requirement {requirement_id}"],
                "location": "body",
                "name": "requirementResponses",
            }
        ],
    )

    # matches the product's declared response (mocked product: "Letter" -> ["A"]) -> accepted
    rr[0]["values"] = ["A"]
    bid_data["requirementResponses"] = rr + exclusion_rr
    response = self.app.post_json(
        f"/tenders/{self.tender_id}/bids",
        {"data": bid_data},
    )
    self.assertEqual(response.status, "201 Created")

    # model-valid subset, but "B" is not declared by the product -> rejected by CS-18252 check
    rr[0]["values"] = ["A", "B"]
    bid_data["requirementResponses"] = rr + exclusion_rr
    response = self.app.post_json(
        f"/tenders/{self.tender_id}/bids",
        {"data": bid_data},
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": f'Requirement "{requirement_title}" response does not match related product response',
                "location": "body",
                "name": "requirementResponses",
            }
        ],
    )


def _pq_product_with_responses(responses):
    return {"status": "active", "requirementResponses": responses}


def requirement_response_product_modified_value(self):
    response = self.app.get(f"/tenders/{self.tender_id}")
    tender = response.json["data"]
    # the responses to the exclusion criteria of the tender (the ones required to activate it)
    exclusion_rr = set_bid_responses(
        [c for c in tender["criteria"] if c["classification"]["id"].startswith("CRITERION.EXCLUSION")]
    )
    rr = deepcopy(test_tender_pq_response_1)
    copy_criteria_req_id(tender["criteria"], rr)

    product = _pq_product_with_responses(
        [
            {"requirement": "Форма випуску", "values": ["Розчин для інфузій"]},
            {"requirement": "Доза діючої речовини", "value": 5},
            {"requirement": "Форма випуску 1", "values": ["Відповідь1"]},
        ]
    )

    bid_data = {
        "status": "pending",
        "tenderers": [test_tender_pq_supplier],
        "value": {"amount": 500},
        "requirementResponses": rr + exclusion_rr,
    }
    set_bid_items(self, bid_data, items=tender["items"])
    with patch_market_product(product):
        response = self.app.post_json(
            f"/tenders/{self.tender_id}/bids",
            {"data": bid_data},
            status=422,
        )
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": 'Requirement "Форма випуску 1" response does not match related product response',
                "location": "body",
                "name": "requirementResponses",
            }
        ],
    )


def requirement_response_product_missing_response(self):
    response = self.app.get(f"/tenders/{self.tender_id}")
    tender = response.json["data"]
    # the responses to the exclusion criteria of the tender (the ones required to activate it)
    exclusion_rr = set_bid_responses(
        [c for c in tender["criteria"] if c["classification"]["id"].startswith("CRITERION.EXCLUSION")]
    )
    rr = deepcopy(test_tender_pq_response_1)
    copy_criteria_req_id(tender["criteria"], rr)

    # product omits "Форма випуску 1" entirely
    product = _pq_product_with_responses(
        [
            {"requirement": "Форма випуску", "values": ["Розчин для інфузій"]},
            {"requirement": "Доза діючої речовини", "value": 5},
        ]
    )

    bid_data = {
        "status": "pending",
        "tenderers": [test_tender_pq_supplier],
        "value": {"amount": 500},
        "requirementResponses": rr + exclusion_rr,
    }
    set_bid_items(self, bid_data, items=tender["items"])
    with patch_market_product(product):
        response = self.app.post_json(
            f"/tenders/{self.tender_id}/bids",
            {"data": bid_data},
            status=422,
        )
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": 'Requirement "Форма випуску 1" response not found in related product',
                "location": "body",
                "name": "requirementResponses",
            }
        ],
    )


def requirement_response_product_match(self):
    # Responses matching the product exactly are accepted - on POST to pending and on
    # PATCH draft -> pending (status_up).
    response = self.app.get(f"/tenders/{self.tender_id}")
    tender = response.json["data"]
    # the responses to the exclusion criteria of the tender (the ones required to activate it)
    exclusion_rr = set_bid_responses(
        [c for c in tender["criteria"] if c["classification"]["id"].startswith("CRITERION.EXCLUSION")]
    )
    rr = deepcopy(test_tender_pq_response_1)
    copy_criteria_req_id(tender["criteria"], rr)

    product = _pq_product_with_responses(
        [
            {"requirement": "Форма випуску", "values": ["Розчин для інфузій"]},
            {"requirement": "Доза діючої речовини", "value": 5},
            {"requirement": "Форма випуску 1", "values": ["Відповідь1", "Відповідь2"]},
        ]
    )

    # POST straight to pending
    bid_data = {
        "status": "pending",
        "tenderers": [test_tender_pq_supplier],
        "value": {"amount": 500},
        "requirementResponses": rr + exclusion_rr,
    }
    set_bid_items(self, bid_data, items=tender["items"])
    with patch_market_product(product):
        response = self.app.post_json(
            f"/tenders/{self.tender_id}/bids",
            {"data": bid_data},
        )
    self.assertEqual(response.status, "201 Created")

    # PATCH draft -> pending
    draft_data = deepcopy(bid_data)
    draft_data["status"] = "draft"
    response = self.app.post_json(
        f"/tenders/{self.tender_id}/bids",
        {"data": draft_data},
    )
    self.assertEqual(response.status, "201 Created")
    bid = response.json["data"]
    token = response.json["access"]["token"]

    with patch_market_product(product):
        response = self.app.patch_json(
            f"/tenders/{self.tender_id}/bids/{bid['id']}?acc_token={token}",
            {"data": {"status": "pending"}},
        )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["status"], "pending")


def patch_tender_bid(self):
    response = self.app.get(f"/tenders/{self.tender_id}")
    tender = response.json["data"]

    rrs = set_bid_responses(tender["criteria"])

    bid_data = {
        "tenderers": [test_tender_pq_supplier],
        "value": {"amount": 500},
        "requirementResponses": rrs,
    }
    set_bid_items(self, bid_data, items=tender["items"])
    response = self.app.post_json(
        f"/tenders/{self.tender_id}/bids",
        {"data": bid_data},
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    bid = response.json["data"]
    token = response.json["access"]["token"]

    response = self.app.patch_json(
        "/tenders/{}/bids/{}?acc_token={}".format(self.tender_id, bid["id"], token),
        {"data": {"value": {"amount": 60000}}},
        status=422,
    )
    self.assertEqual(response.status, "422 Unprocessable Entity")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": ["value of bid should be less than value of tender"],
                "location": "body",
                "name": "value",
            }
        ],
    )

    tenderer = deepcopy(test_tender_below_supplier)
    tenderer["name"] = "Державне управління управлінням справами"
    response = self.app.patch_json(
        "/tenders/{}/bids/{}?acc_token={}".format(self.tender_id, bid["id"], token),
        {"data": {"tenderers": [tenderer]}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"]["date"], bid["date"])
    self.assertNotEqual(response.json["data"]["tenderers"][0]["name"], bid["tenderers"][0]["name"])

    response = self.app.patch_json(
        "/tenders/{}/bids/{}?acc_token={}".format(self.tender_id, bid["id"], token),
        {"data": {"value": {"amount": 500}, "tenderers": [test_tender_pq_supplier]}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"]["date"], bid["date"])
    self.assertEqual(response.json["data"]["tenderers"][0]["name"], bid["tenderers"][0]["name"])

    bid["items"][0]["quantity"] = 5  # items values 5 * 80
    bid["items"][0]["unit"]["value"]["amount"] = 80
    response = self.app.patch_json(
        "/tenders/{}/bids/{}?acc_token={}".format(self.tender_id, bid["id"], token),
        {"data": {"value": {"amount": 400}, "items": bid["items"]}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"]["value"]["amount"], 400)
    self.assertEqual(response.json["data"]["items"][0]["quantity"], 5)
    self.assertEqual(response.json["data"]["date"], bid["date"])

    response = self.app.patch_json(
        "/tenders/{}/bids/{}?acc_token={}".format(self.tender_id, bid["id"], token), {"data": {"status": "pending"}}
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"]["status"], "pending")
    self.assertNotEqual(response.json["data"]["date"], bid["date"])

    response = self.app.patch_json(
        "/tenders/{}/bids/{}?acc_token={}".format(self.tender_id, bid["id"], token),
        {"data": {"status": "draft"}},
        status=403,
    )
    self.assertEqual(response.status, "403 Forbidden")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["errors"][0]["description"], "Can't update bid to (draft) status")

    response = self.app.patch_json(
        "/tenders/{}/bids/some_id".format(self.tender_id), {"data": {"value": {"amount": 400}}}, status=404
    )
    self.assertEqual(response.status, "404 Not Found")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(response.json["errors"], [{"description": "Not Found", "location": "url", "name": "bid_id"}])

    response = self.app.patch_json("/tenders/some_id/bids/some_id", {"data": {"value": {"amount": 400}}}, status=404)
    self.assertEqual(response.status, "404 Not Found")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(response.json["errors"], [{"description": "Not Found", "location": "url", "name": "tender_id"}])

    self.set_status("complete")

    response = self.app.get("/tenders/{}/bids/{}".format(self.tender_id, bid["id"]))
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"]["value"]["amount"], 400)

    response = self.app.patch_json(
        "/tenders/{}/bids/{}?acc_token={}".format(self.tender_id, bid["id"], token),
        {"data": {"value": {"amount": 400}}},
        status=403,
    )
    self.assertEqual(response.status, "403 Forbidden")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["errors"][0]["description"], "Can't update bid in current (complete) tender status")


def get_tender_bid(self):
    response = self.app.get(f"/tenders/{self.tender_id}")
    tender = response.json["data"]

    rrs = set_bid_responses(tender["criteria"])

    bid_data = {
        "tenderers": [test_tender_pq_supplier],
        "value": {"amount": 500},
        "requirementResponses": rrs,
        "status": "pending",
    }
    set_bid_items(self, bid_data, items=tender["items"])
    response = self.app.post_json(
        f"/tenders/{self.tender_id}/bids",
        {"data": bid_data},
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    bid = response.json["data"]
    bid_token = response.json["access"]["token"]

    response = self.app.get("/tenders/{}/bids/{}".format(self.tender_id, bid["id"]), status=403)
    self.assertEqual(response.status, "403 Forbidden")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(
        response.json["errors"][0]["description"], "Can't view bid in current (active.tendering) tender status"
    )

    response = self.app.get("/tenders/{}/bids/{}?acc_token={}".format(self.tender_id, bid["id"], bid_token))
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"], bid)

    self.set_status("active.qualification")

    response = self.app.get("/tenders/{}/bids/{}".format(self.tender_id, bid["id"]))
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    bid_data = response.json["data"]

    bid["status"] = "active"
    if "value" in bid:
        bid["initialValue"] = bid["value"]
    for i, lot_value in enumerate(bid.get("lotValues", [])):
        lot_value["status"] = "active"
        lot_value["date"] = bid_data["lotValues"][i]["date"]
        lot_value["initialValue"] = bid_data["lotValues"][i]["value"]

    self.assertEqual(bid_data, bid)

    response = self.app.get("/tenders/{}/bids/some_id".format(self.tender_id), status=404)
    self.assertEqual(response.status, "404 Not Found")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(response.json["errors"], [{"description": "Not Found", "location": "url", "name": "bid_id"}])

    response = self.app.get("/tenders/some_id/bids/some_id", status=404)
    self.assertEqual(response.status, "404 Not Found")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(response.json["errors"], [{"description": "Not Found", "location": "url", "name": "tender_id"}])

    response = self.app.delete(
        "/tenders/{}/bids/{}?acc_token={}".format(self.tender_id, bid["id"], bid_token), status=403
    )
    self.assertEqual(response.status, "403 Forbidden")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(
        response.json["errors"][0]["description"], "Can't delete bid in current (active.qualification) tender status"
    )


def delete_tender_bid(self):
    response = self.app.get(f"/tenders/{self.tender_id}")
    tender = response.json["data"]

    rrs = set_bid_responses(tender["criteria"])

    bid_data = {
        "tenderers": [test_tender_pq_supplier],
        "value": {"amount": 500},
        "requirementResponses": rrs,
    }
    set_bid_items(self, bid_data, items=tender["items"])
    response = self.app.post_json(
        f"/tenders/{self.tender_id}/bids",
        {"data": bid_data},
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    bid = response.json["data"]
    bid_token = response.json["access"]["token"]

    response = self.app.delete("/tenders/{}/bids/{}?acc_token={}".format(self.tender_id, bid["id"], bid_token))
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"], bid)

    revisions = self.mongodb.tenders.get(self.tender_id).get("revisions")
    self.assertTrue(any(i for i in revisions[-2]["changes"] if i["op"] == "remove" and i["path"] == "/bids"))
    self.assertTrue(any(i for i in revisions[-1]["changes"] if i["op"] == "add" and i["path"] == "/bids"))

    response = self.app.delete("/tenders/{}/bids/some_id".format(self.tender_id), status=404)
    self.assertEqual(response.status, "404 Not Found")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(response.json["errors"], [{"description": "Not Found", "location": "url", "name": "bid_id"}])

    response = self.app.delete("/tenders/some_id/bids/some_id", status=404)
    self.assertEqual(response.status, "404 Not Found")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(response.json["errors"], [{"description": "Not Found", "location": "url", "name": "tender_id"}])

    self.set_status("complete")

    # finished tender does not have deleted bid
    response = self.app.get("/tenders/{}/bids/{}".format(self.tender_id, bid["id"]), status=404)
    self.assertEqual(response.status, "404 Not Found")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(response.json["errors"], [{"description": "Not Found", "location": "url", "name": "bid_id"}])


def get_tender_tenderers(self):
    response = self.app.get(f"/tenders/{self.tender_id}")
    tender = response.json["data"]

    rrs = set_bid_responses(tender["criteria"])

    bid_data = {
        "tenderers": [test_tender_pq_supplier],
        "value": {"amount": 500},
        "requirementResponses": rrs,
        "status": "pending",
    }
    set_bid_items(self, bid_data, items=tender["items"])
    response = self.app.post_json(
        f"/tenders/{self.tender_id}/bids",
        {"data": bid_data},
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    bid = response.json["data"]

    response = self.app.get("/tenders/{}/bids".format(self.tender_id), status=403)
    self.assertEqual(response.status, "403 Forbidden")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(
        response.json["errors"][0]["description"], "Can't view bids in current (active.tendering) tender status"
    )

    self.set_status("active.qualification")

    response = self.app.get("/tenders/{}/bids".format(self.tender_id))
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    bid_data = response.json["data"]

    bid["status"] = "active"
    if "value" in bid:
        bid["initialValue"] = bid["value"]
    for i, lot_value in enumerate(bid.get("lotValues", [])):
        lot_value["status"] = "active"
        lot_value["date"] = bid_data["lotValues"][i]["date"]
        lot_value["initialValue"] = bid_data["lotValues"][i]["value"]
    self.assertEqual(response.json["data"][0], bid)

    response = self.app.get("/tenders/some_id/bids", status=404)
    self.assertEqual(response.status, "404 Not Found")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(response.json["errors"], [{"description": "Not Found", "location": "url", "name": "tender_id"}])


def bid_Administrator_change(self):
    response = self.app.get(f"/tenders/{self.tender_id}")
    tender = response.json["data"]

    rrs = set_bid_responses(tender["criteria"])

    bid_data = {
        "tenderers": [test_tender_pq_supplier],
        "value": {"amount": 500},
        "requirementResponses": rrs,
    }
    set_bid_items(self, bid_data, items=tender["items"])
    response = self.app.post_json(
        f"/tenders/{self.tender_id}/bids",
        {"data": bid_data},
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    bid = response.json["data"]

    self.app.authorization = ("Basic", ("administrator", ""))
    tenderer = deepcopy(test_tender_pq_supplier)
    tenderer["identifier"]["legalName"] = "ТМ Валєра"
    response = self.app.patch_json(
        "/tenders/{}/bids/{}".format(self.tender_id, bid["id"]),
        {"data": {"tenderers": [tenderer], "value": {"amount": 400}}},
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [{"description": "Rogue field", "location": "body", "name": "value"}],
    )

    response = self.app.patch_json(
        "/tenders/{}/bids/{}".format(self.tender_id, bid["id"]),
        {"data": {"tenderers": [tenderer]}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"]["tenderers"][0]["identifier"]["legalName"], "ТМ Валєра")


def patch_tender_bid_document(self):
    response = self.app.post_json(
        "/tenders/{}/bids/{}/documents?acc_token={}".format(self.tender_id, self.bid_id, self.bid_token),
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
    self.assertEqual(response.content_type, "application/json")
    doc_id = response.json["data"]["id"]
    self.assertIn(doc_id, response.headers["Location"])

    response = self.app.patch_json(
        "/tenders/{}/bids/{}/documents/{}?acc_token={}".format(self.tender_id, self.bid_id, doc_id, self.bid_token),
        {"data": {"description": "document description"}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(doc_id, response.json["data"]["id"])

    response = self.app.get(
        "/tenders/{}/bids/{}/documents/{}?acc_token={}".format(self.tender_id, self.bid_id, doc_id, self.bid_token)
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(doc_id, response.json["data"]["id"])
    self.assertEqual("document description", response.json["data"]["description"])

    # the bidder submits the bid again (after the changes of its documents)
    self.submit_bid(self.tender_id, self.bid_id, self.bid_token)
    self.set_status("active.awarded")

    response = self.app.patch_json(
        "/tenders/{}/bids/{}/documents/{}?acc_token={}".format(self.tender_id, self.bid_id, doc_id, self.bid_token),
        {"data": {"description": "document description"}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(doc_id, response.json["data"]["id"])
    self.assertEqual("document description", response.json["data"]["description"])


def invalidate_not_agreement_member_bid_via_chronograph(self):
    response = self.app.get(f"/tenders/{self.tender_id}")
    tender = response.json["data"]

    rrs = set_bid_responses(tender["criteria"])

    bid_data = {
        "tenderers": [test_tender_pq_supplier],
        "value": {"amount": 500},
        "requirementResponses": rrs,
    }
    set_bid_items(self, bid_data, items=tender["items"])
    response = self.app.post_json(
        f"/tenders/{self.tender_id}/bids",
        {"data": bid_data},
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    bid = response.json["data"]
    token = response.json["access"]["token"]

    # disqualify supplier from agreement
    agreement = self.mongodb.agreements.get(self.agreement_id)
    agreement["contracts"][0]["status"] = "terminated"
    self.mongodb.agreements.save(agreement)

    # patch bid to pending status
    self.app.patch_json(
        f"/tenders/{self.tender_id}/bids/{bid['id']}?acc_token={token}",
        {"data": {"status": "pending"}},
    )

    self.set_status("active.tendering", startend="end")
    self.check_chronograph()
    response = self.app.get(f"/tenders/{self.tender_id}/bids")
    self.assertEqual(response.json["data"][0]["status"], "invalid")


def bid_items_unit_value_validations(self):
    # Force tender value VAT=True via direct mongo write, bypassing the should_validate_vat_not_included
    # validator. The test verifies bid item validation for both VAT-included and VAT-excluded paths.
    tender_doc = self.mongodb.tenders.get(self.tender_id)
    tender_doc["value"]["valueAddedTaxIncluded"] = True
    self.mongodb.tenders.save(tender_doc)

    response = self.app.get(f"/tenders/{self.tender_id}")
    tender = response.json["data"]

    rrs = set_bid_responses(tender["criteria"])

    bid_data = {
        "tenderers": [test_tender_pq_supplier],
        "value": {"amount": 500, "valueAddedTaxIncluded": True},
        "requirementResponses": rrs,
    }
    set_bid_items(self, bid_data)
    self.assertEqual(tender["value"]["valueAddedTaxIncluded"], True)
    bid_data["items"][0]["unit"]["value"]["valueAddedTaxIncluded"] = True
    response = self.app.post_json(
        "/tenders/{}/bids".format(self.tender_id),
        {"data": bid_data},
        status=422,
    )
    self.assertEqual(response.json["errors"][0]["description"], "valueAddedTaxIncluded of bid unit should be False")

    bid_data["items"][0].update(
        {
            "quantity": 5,
            "unit": {
                "name": tender["items"][0]["unit"]["name"],
                "code": "KGM",
                "value": {"amount": 80.0, "currency": "UAH", "valueAddedTaxIncluded": False},
            },
        }
    )

    # quantity * value.amount is not less than bid net amount
    bid_data["items"][0]["unit"]["value"]["amount"] = (
        83.33  # 83.33 * 5 = 416.65, and amount net of bid 416 - it is in 20% delta
    )
    response = self.app.post_json(
        "/tenders/{}/bids".format(self.tender_id),
        {"data": bid_data},
    )
    self.assertEqual(response.status, "201 Created")

    # bid value with VAT
    data = self.mongodb.tenders.get(self.tender_id)
    data["value"]["valueAddedTaxIncluded"] = False
    self.mongodb.tenders.save(data)
    bid_data["value"]["valueAddedTaxIncluded"] = False

    bid_data["items"][0]["unit"]["value"]["amount"] = (
        100.12  # 100.12 * 5 = 500.6, and amount of bid 500 (without coins it is valid items unit value)
    )
    response = self.app.post_json(
        "/tenders/{}/bids".format(self.tender_id),
        {"data": bid_data},
    )
    self.assertEqual(response.status, "201 Created")

    with patch(
        "openprocurement.tender.core.procedure.validation.ITEMS_UNIT_VALUE_AMOUNT_VALIDATION_FROM",
        calculate_date(get_now(), timedelta(days=1)),
    ):
        bid_data["items"][0]["unit"]["value"]["amount"] = 0
        response = self.app.post_json(
            "/tenders/{}/bids".format(self.tender_id),
            {"data": bid_data},
        )
        self.assertEqual(response.status, "201 Created")
