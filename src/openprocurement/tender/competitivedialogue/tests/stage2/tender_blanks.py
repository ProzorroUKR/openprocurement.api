from copy import deepcopy
from datetime import timedelta
from unittest import mock

from freezegun import freeze_time
from jsonschema import Draft4Validator

from openprocurement.api.constants import TZ
from openprocurement.api.procedure.kind_details import get_kind_details_reference
from openprocurement.api.procedure.utils import parse_date
from openprocurement.api.tests.base import kind_details_required
from openprocurement.api.utils import calculate_date, get_now
from openprocurement.tender.competitivedialogue.constants import CD_STAGE2_STATUS
from openprocurement.tender.competitivedialogue.tests.base import create_dialogue_stage2
from openprocurement.tender.core.procedure.utils import dt_from_iso
from openprocurement.tender.core.tests.base import ocds_release_schema, ocds_resolver
from openprocurement.tender.core.tests.cancellation import (
    activate_cancellation_with_complaints_after_2020_04_19,
)
from openprocurement.tender.core.tests.criteria_utils import add_criteria
from openprocurement.tender.core.tests.utils import (
    change_auth,
)
from openprocurement.tender.core.utils import calculate_tender_full_date
from openprocurement.tender.open.tests.below_threshold.base import (
    test_tender_below_cancellation,
)


# CompetitiveDialogStage2EUResourceTest
def patch_tender_eu(self):
    self.app.authorization = ("Basic", ("broker", ""))
    response = create_dialogue_stage2(self, self.initial_data)
    tender = response.json["data"]
    owner_token = self.tender_token = response.json["access"]["token"]
    self.tender_id = tender["id"]
    self.set_enquiry_period_end()
    # the end of the tendering is close: the changes need the tender period to be extended
    tender_doc = self.mongodb.tenders.get(self.tender_id)
    self.travel_to_tender_date(tender_doc, parse_date(tender_doc["tenderPeriod"]["endDate"]) - timedelta(days=1))

    self.app.authorization = ("Basic", ("broker", ""))
    items = deepcopy(tender["items"])
    items[0]["deliveryDate"]["startDate"] = get_now().isoformat()
    items[0]["deliveryDate"]["endDate"] = calculate_date(get_now(), timedelta(days=2)).isoformat()
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], owner_token),
        {"data": {"items": items}},
        status=403,
    )
    self.assertEqual(response.status, "403 Forbidden")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["errors"][0]["description"], "tenderPeriod should be extended by 7 days")

    response = self.app.get("/tenders/{}".format(tender["id"]))
    tender = response.json["data"]
    tender_period_end_date = (
        calculate_tender_full_date(
            get_now(),
            timedelta(days=7),
            tender=tender,
        )
        + timedelta(seconds=1)
    ).astimezone(TZ)
    enquiry_period_end_date = calculate_tender_full_date(
        tender_period_end_date,
        -timedelta(days=10),
        tender=tender,
    )
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], owner_token),
        {
            "data": {
                "items": items,
                "tenderPeriod": {
                    "startDate": tender["tenderPeriod"]["startDate"],
                    "endDate": tender_period_end_date.isoformat(),
                },
            }
        },
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"]["tenderPeriod"]["endDate"], tender_period_end_date.isoformat())
    self.assertEqual(response.json["data"]["enquiryPeriod"]["endDate"], enquiry_period_end_date.isoformat())


# TenderStage2UAResourceTest
def empty_listing_ua(self):
    response = self.app.get("/tenders")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"], [])
    self.assertNotIn('{\n    "', response.body.decode())
    self.assertNotIn("callback({", response.body.decode())
    self.assertEqual(response.json["next_page"]["offset"], "")
    self.assertNotIn("prev_page", response.json)

    response = self.app.get("/tenders?opt_jsonp=callback")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/javascript")
    self.assertNotIn('{\n    "', response.body.decode())
    self.assertIn("callback({", response.body.decode())

    response = self.app.get("/tenders?opt_pretty=1")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertIn('{\n    "', response.body.decode())
    self.assertNotIn("callback({", response.body.decode())

    response = self.app.get("/tenders?opt_jsonp=callback&opt_pretty=1")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/javascript")
    self.assertIn('{\n    "', response.body.decode())
    self.assertIn("callback({", response.body.decode())

    response = self.app.get("/tenders?offset=2015-01-01T00:00:00+02:00&descending=1&limit=10")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"], [])
    self.assertIn("descending=1", response.json["next_page"]["uri"])
    self.assertIn("limit=10", response.json["next_page"]["uri"])
    self.assertNotIn("descending=1", response.json["prev_page"]["uri"])
    self.assertIn("limit=10", response.json["prev_page"]["uri"])

    response = self.app.get("/tenders?feed=changes")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"], [])
    self.assertEqual(response.json["next_page"]["offset"], "")
    self.assertNotIn("prev_page", response.json)

    response = self.app.get("/tenders?feed=changes&offset=0", status=404)
    self.assertEqual(response.status, "404 Not Found")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(
        response.json["errors"],
        [{"description": "Offset expired/invalid", "location": "url", "name": "offset"}],
    )

    response = self.app.get("/tenders?feed=changes&descending=1&limit=10")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"], [])
    self.assertIn("descending=1", response.json["next_page"]["uri"])
    self.assertIn("limit=10", response.json["next_page"]["uri"])
    self.assertNotIn("descending=1", response.json["prev_page"]["uri"])
    self.assertIn("limit=10", response.json["prev_page"]["uri"])


def patch_tender_ua(self):
    self.app.authorization = ("Basic", ("broker", ""))
    response = create_dialogue_stage2(self, self.initial_data)
    tender = response.json["data"]
    owner_token = self.tender_token = response.json["access"]["token"]
    self.tender_id = tender["id"]
    self.set_status("active.tendering")
    self.set_enquiry_period_end()
    # the end of the tendering is close: the changes need the tender period to be extended
    tender_doc = self.mongodb.tenders.get(self.tender_id)
    self.travel_to_tender_date(tender_doc, parse_date(tender_doc["tenderPeriod"]["endDate"]) - timedelta(days=1))
    self.app.get("/tenders/{}?acc_token={}".format(tender["id"], owner_token))
    self.app.authorization = ("Basic", ("broker", ""))
    items = deepcopy(tender["items"])
    items[0]["deliveryDate"]["startDate"] = get_now().isoformat()
    items[0]["deliveryDate"]["endDate"] = calculate_date(get_now(), timedelta(days=2)).isoformat()
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], owner_token),
        {"data": {"items": items}},
        status=403,
    )
    self.assertEqual(response.status, "403 Forbidden")
    self.assertEqual(response.content_type, "application/json")

    self.assertEqual(response.json["errors"][0]["description"], "tenderPeriod should be extended by 7 days")
    tender_period_end_date = (
        calculate_tender_full_date(
            get_now(),
            timedelta(days=7),
            tender=tender,
        )
        + timedelta(seconds=1)
    ).astimezone(TZ)
    enquiry_period_end_date = calculate_tender_full_date(
        tender_period_end_date,
        -timedelta(days=10),
        tender=tender,
    )

    response = self.app.get("/tenders/{}?acc_token={}".format(tender["id"], owner_token))
    tender = response.json["data"]

    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], owner_token),
        {
            "data": {
                "items": items,
                "tenderPeriod": {
                    "endDate": tender_period_end_date.isoformat(),
                    "startDate": tender["tenderPeriod"]["startDate"],
                },
            }
        },
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"]["tenderPeriod"]["endDate"], tender_period_end_date.isoformat())
    self.assertEqual(response.json["data"]["enquiryPeriod"]["endDate"], enquiry_period_end_date.isoformat())


# CompetitiveDialogStage2ResourceTest


def tender_not_found(self):
    self.app.authorization = ("Basic", ("token", ""))
    response = self.app.get("/tenders")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 0)

    response = self.app.get("/tenders/some_id", status=404)
    self.assertEqual(response.status, "404 Not Found")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(response.json["errors"], [{"description": "Not Found", "location": "url", "name": "tender_id"}])

    self.app.authorization = ("Basic", ("broker", ""))

    response = self.app.patch_json("/tenders/some_id", {"data": {}}, status=404)
    self.assertEqual(response.status, "404 Not Found")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["status"], "error")
    self.assertEqual(response.json["errors"], [{"description": "Not Found", "location": "url", "name": "tender_id"}])


def invalid_procurementMethod(self):
    """Edit field procurementMethod second stage"""
    self.app.authorization = ("Basic", ("broker", ""))
    data = deepcopy(self.initial_data)
    del data["procurementMethod"]
    response = create_dialogue_stage2(self, data)
    self.assertEqual(response.content_type, "application/json")
    tender = response.json["data"]
    token = response.json["access"]["token"]
    self.assertEqual(response.json["data"]["procurementMethod"], "selective")

    add_criteria(self, tender["id"], token)
    self.set_tender_status(tender, token, "draft.stage2")
    # Try edit
    self.app.authorization = ("Basic", ("broker", ""))
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], token),
        {"data": {"procurementMethod": "open", "status": "active.tendering"}},
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "procurementMethod", "description": "Field change's not allowed"}],
    )

    # Can't test different funders for now 'cause we have only one funder in list
    # tender_data['funders'][0]['identifier']['id'] = '11111111'
    # response = self.app.post_json('/tenders', {'data': tender_data})
    # self.assertEqual(response.status, '201 Created')
    # self.assertEqual(response.content_type, 'application/json')
    # self.assertIn('funders', response.json['data'])
    # self.assertEqual(len(response.json['data']['funders']), 2)


def get_tender(self):
    self.app.authorization = ("Basic", ("broker", ""))
    response = self.app.get("/tenders")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 0)

    response = create_dialogue_stage2(self, self.initial_data)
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

    response = self.app.get(f"/tenders/{tender['id']}?opt_schema=ocds")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")

    validator = Draft4Validator(ocds_release_schema, resolver=ocds_resolver)
    errors = list(validator.iter_errors(response.json))
    self.assertFalse(errors, "\n".join(f"{'.'.join(str(p) for p in e.absolute_path)}: {e.message}" for e in errors))


def tender_features(self):
    self.app.authorization = ("Basic", ("broker", ""))
    data = self.initial_data.copy()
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
    response = create_dialogue_stage2(self, data)
    self.assertEqual(response.content_type, "application/json")
    tender = response.json["data"]
    self.assertEqual(tender["features"], data["features"])
    token = self.tender_token = response.json["access"]["token"]
    self.tender_id = response.json["data"]["id"]
    # switch to draft.stage2
    self.set_status(CD_STAGE2_STATUS)
    response = self.app.get("/tenders/{}?acc_token={}".format(tender["id"], token))
    self.assertEqual(response.status, "200 OK")
    self.assertIn("features", response.json["data"])


def patch_tender_1(self):
    self.app.authorization = ("Basic", ("broker", ""))
    response = self.app.get("/tenders")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 0)

    response = create_dialogue_stage2(self, self.initial_data)
    tender = response.json["data"]
    self.assertEqual(tender["status"], "draft.stage2")
    self.tender_id = response.json["data"]["id"]
    owner_token = self.tender_token = response.json["access"]["token"]

    self.set_status(CD_STAGE2_STATUS)

    self.app.authorization = ("Basic", ("broker", ""))
    response = self.app.patch_json(
        "/tenders/{}/credentials?acc_token={}".format(tender["id"], owner_token), {"data": ""}, status=403
    )
    self.assertEqual(response.status, "403 Forbidden")

    response = self.app.patch_json(
        "/tenders/{}/credentials?acc_token={}".format(tender["id"], self.dialogue_token), {"data": ""}
    )
    self.assertEqual(response.status, "200 OK")

    owner_token = self.tender_token = response.json["access"]["token"]

    # switch to active.tendering
    self.set_status("active.tendering")
    tender["status"] = "active.tendering"

    response = self.app.get(f"/tenders/{tender['id']}")
    items = deepcopy(response.json["data"]["items"])

    pq_entity = deepcopy(response.json["data"]["procuringEntity"])
    pq_entity["kind"] = "defense"
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], owner_token),
        {"data": {"procuringEntity": pq_entity}},
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "procuringEntity", "description": "Field change's not allowed"}],
    )

    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], owner_token),
        {"data": {"items": [items[0]]}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(len(response.json["data"]["items"]), 1)
    tender_items = response.json["data"]["items"]

    items = deepcopy(tender_items)
    items[0]["classification"] = {
        "scheme": "CPV",
        "id": "55523100-3",
        "description": "Послуги з харчування у школах",
    }
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], owner_token),
        {"data": {"items": items}},
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "items.classification", "description": "Field change's not allowed"}],
    )

    deliveryDateStart = calculate_date(get_now(), timedelta(days=10)).isoformat()
    deliveryDateEnd = calculate_date(get_now(), timedelta(days=15)).isoformat()

    updates = {
        "description": "Шолом Дарта Вейдера",
        "unit": {"name": "item", "code": "KWT"},
        "quantity": 3,
        "deliveryAddress": {
            "countryName": "Україна",
            "postalCode": "49000",
            "region": "Дніпропетровська область",
            "locality": "м. Дніпро",
            "streetAddress": "вул. Нютона 4",
        },
    }

    for k, v in updates.items():
        item = deepcopy(tender_items[0])
        item[k] = v
        response = self.app.patch_json(
            "/tenders/{}?acc_token={}".format(tender["id"], owner_token), {"data": {"items": [item]}}, status=422
        )
        self.assertEqual(
            response.json["errors"],
            [{"location": "body", "name": f"items.{k}", "description": "Field change's not allowed"}],
        )

    item = deepcopy(tender_items[0])
    item["deliveryDate"] = {"startDate": deliveryDateStart, "endDate": deliveryDateEnd}
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], owner_token), {"data": {"items": [item]}}
    )
    self.assertEqual(response.json["data"]["items"][0]["deliveryDate"]["startDate"], deliveryDateStart)
    self.assertEqual(response.json["data"]["items"][0]["deliveryDate"]["endDate"], deliveryDateEnd)

    self.set_status("complete")

    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], owner_token), {"data": {"status": "active.auction"}}, status=403
    )
    self.assertEqual(response.status, "403 Forbidden")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["errors"][0]["description"], "Can't update tender in current (complete) status")


def dateModified_tender(self):
    self.app.authorization = ("Basic", ("broker", ""))
    response = self.app.get("/tenders")
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(len(response.json["data"]), 0)

    response = create_dialogue_stage2(self, self.initial_data)

    self.tender_id = response.json["data"]["id"]
    owner_token = self.tender_token = response.json["access"]["token"]
    # switch to active.tendering
    response = self.set_status("active.tendering")

    tender = response.json["data"]
    dateModified = tender["dateModified"]

    response = self.app.get("/tenders/{}".format(tender["id"]))
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"]["dateModified"], dateModified)


def guarantee(self):
    self.app.authorization = ("Basic", ("broker", ""))
    # (the guarantee isn't passed to the second stage)
    response = create_dialogue_stage2(self, self.initial_data)
    self.assertNotIn("guarantee", response.json["data"])
    tender = response.json["data"]
    owner_token = self.tender_token = response.json["access"]["token"]
    self.tender_id = response.json["data"]["id"]
    # switch to active.tendering
    self.set_status("active.tendering")
    self.app.authorization = ("Basic", ("broker", ""))
    response = self.app.patch_json(
        "/tenders/{}?acc_token={}".format(tender["id"], owner_token),
        {"data": {"guarantee": {"amount": 70, "currency": "UAH"}}},
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "guarantee", "description": "Field change's not allowed"}],
    )


def tender_Administrator_change(self):
    with change_auth(self.app, ("Basic", ("broker", ""))):
        response = create_dialogue_stage2(self, self.initial_data)
    tender = response.json["data"]

    self.set_tender_status(tender, response.json["access"]["token"], "draft.stage2")
    response = self.set_tender_status(tender, response.json["access"]["token"], "active.tendering")

    tender = response.json["data"]

    self.app.authorization = ("Basic", ("broker", ""))
    tender_db = self.mongodb.tenders.get(tender["id"])
    identifier = tender_db["shortlistedFirms"][0]["identifier"]
    self.test_bids_data[0]["tenderers"][0]["identifier"]["id"] = identifier["id"]
    self.test_bids_data[0]["tenderers"][0]["identifier"]["scheme"] = identifier["scheme"]
    enquiry_period_start = dt_from_iso(tender["enquiryPeriod"]["startDate"])
    with freeze_time(enquiry_period_start.isoformat()):
        response = self.app.post_json(
            "/tenders/{}/questions".format(tender["id"]),
            {"data": {"title": "question title", "description": "question description", "author": self.author_data}},
        )
        self.assertEqual(response.status, "201 Created")
        self.assertEqual(response.content_type, "application/json")
    question = response.json["data"]

    pq_entity = deepcopy(tender["procuringEntity"])
    pq_entity["identifier"]["id"] = "00000000"
    with change_auth(self.app, ("Basic", ("administrator", ""))):
        response = self.app.patch_json(
            "/tenders/{}".format(tender["id"]),
            {"data": {"procuringEntity": pq_entity}},
        )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["data"]["procuringEntity"]["identifier"]["id"], "00000000")

    with change_auth(self.app, ("Basic", ("administrator", ""))):
        response = self.app.patch_json(
            "/tenders/{}/questions/{}".format(tender["id"], question["id"]), {"data": {"answer": "answer"}}, status=403
        )
        self.assertEqual(response.status, "403 Forbidden")
        self.assertEqual(response.content_type, "application/json")
        self.assertEqual(
            response.json["errors"], [{"location": "url", "name": "permission", "description": "Forbidden"}]
        )

    with change_auth(self.app, ("Basic", ("broker", ""))):
        response = create_dialogue_stage2(self, self.initial_data)
    tender = response.json["data"]
    self.tender_id = tender["id"]
    owner_token = self.tender_token = response.json["access"]["token"]

    set_complaint_period_end = getattr(self, "set_complaint_period_end", None)
    if set_complaint_period_end:
        set_complaint_period_end()

    cancellation = deepcopy(test_tender_below_cancellation)
    cancellation.update(
        {
            "status": "active",
        }
    )
    response = self.app.post_json(
        "/tenders/{}/cancellations?acc_token={}".format(tender["id"], owner_token),
        {"data": cancellation},
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    cancellation_id = response.json["data"]["id"]
    activate_cancellation_with_complaints_after_2020_04_19(self, cancellation_id)


def patch_not_author(self):
    self.app.authorization = ("Basic", ("broker", ""))

    response = create_dialogue_stage2(self, self.initial_data)
    tender = response.json["data"]
    owner_token = response.json["access"]["token"]

    self.set_tender_status(tender, response.json["access"]["token"], "draft.stage2")
    response = self.set_tender_status(tender, response.json["access"]["token"], "active.tendering")

    tender = response.json["data"]

    self.app.authorization = ("Basic", ("bot", "bot"))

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
    self.assertEqual(response.content_type, "application/json")
    doc_id = response.json["data"]["id"]
    self.assertIn(doc_id, response.headers["Location"])

    self.app.authorization = ("Basic", ("broker", ""))
    response = self.app.patch_json(
        "/tenders/{}/documents/{}?acc_token={}".format(tender["id"], doc_id, owner_token),
        {"data": {"description": "document description"}},
        status=403,
    )
    self.assertEqual(response.status, "403 Forbidden")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(response.json["errors"][0]["description"], "Can update document only author")


def create_tender_kind_details_inherited(self):
    """
    CS-22928 the second stage tender is created with procuringEntity.kindDetails of the dialogue (the first stage):
    it isn't required and isn't matched with the dictionary on creation
    """
    reference = get_kind_details_reference(self.initial_data["procuringEntity"]["kind"])

    def create_stage2(kind_details=None):
        data = deepcopy(self.initial_data)
        data["procuringEntity"].pop("kindDetails", None)
        if kind_details:
            data["procuringEntity"]["kindDetails"] = kind_details
        response = create_dialogue_stage2(self, data)
        self.assertEqual(response.status, "200 OK")
        return response.json["data"]["procuringEntity"]

    # the dialogue created before the release has only kind (the second stage is created after the release)
    with kind_details_required(since=get_now() + timedelta(seconds=1)):
        procuring_entity = create_stage2()
    self.assertNotIn("kindDetails", procuring_entity)

    with kind_details_required():
        procuring_entity = create_stage2(reference)
        self.assertEqual(procuring_entity["kindDetails"], reference)

        # the dictionary is updated after the dialogue is created: the second stage keeps the previous titles
        previous = {"title": "Назва з попередньої версії довідника", "title_en": "Previous title"}
        references = iter([previous])
        with mock.patch(
            "openprocurement.api.procedure.kind_details.get_kind_details_reference",
            side_effect=lambda kind: next(references, reference),
        ):
            procuring_entity = create_stage2(previous)
        self.assertEqual(procuring_entity["kindDetails"], previous)
