from copy import deepcopy

from openprocurement.api.utils import get_now
from openprocurement.tender.core.tests.utils import change_auth
from openprocurement.tender.open.tests.below_threshold.base import (
    test_tender_below_author,
)
from openprocurement.tender.open.tests.open_tendering.ua.base import (
    test_tender_open_tendering_cancellation,
)

OPEN_TENDERING_CANCELLATION_REASONS = {
    "noDemand": (
        "Відсутність подальшої потреби у закупівлі",
        "There is no longer any need for the procurement",
        "Пункт 1 частини 1 статті 35",
        "Clause 1 part 1 article 35",
    ),
    "unFixable": (
        "Виявлення порушень законодавства у сфері закупівель, які неможливо усунути, з описом таких порушень",
        "Violations of the public procurement legislation have been identified that cannot be remedied, "
        "together with a description of such violations",
        "Пункт 2 частини 1 статті 35",
        "Clause 2 part 1 article 35",
    ),
    "forceMajeure": (
        "Здійснення закупівлі стало неможливим внаслідок дії обставин непереборної сили",
        "The procurement has become impossible due to force majeure circumstances",
        "Пункт 4 частини 1 статті 35",
        "Clause 4 part 1 article 35",
    ),
    "expensesCut": (
        "Скорочення видатків на здійснення закупівлі",
        "The expenditure allocated for the procurement has been reduced",
        "Пункт 3 частини 1 статті 35",
        "Clause 3 part 1 article 35",
    ),
    "noLocalization": (
        "Не визначено вимоги щодо ступеня локалізації виробництва товару",
        "Localization degree requirements for goods were not defined",
        "Абзац 7 пункту 8 частини 5 розділу XIV",
        "Paragraph 7 clause 8 part 5 section XIV",
    ),
}


def assert_cancellation_reason(self, cancellation, reason_type):
    title, title_en, article, article_en = OPEN_TENDERING_CANCELLATION_REASONS[reason_type]
    self.assertEqual(cancellation["reasonType"], reason_type)
    self.assertEqual(cancellation["title"], title)
    self.assertEqual(cancellation["title_en"], title_en)
    self.assertEqual(
        cancellation["legislation"],
        [
            {
                "version": "2026-05-27",
                "scheme": "LAW4888",
                "identifier": {
                    "id": "4888-IX",
                    "legalName": 'Закон України "Про публічні закупівлі"',
                    "legalName_en": 'Law of Ukraine "On Public Procurement"',
                    "uri": "https://zakon.rada.gov.ua/laws/show/4888-20",
                },
                "type": "NATIONAL_LEGISLATION",
                "article": article,
                "article_en": article_en,
            }
        ],
    )


# TenderCancellationResourceTest


def create_tender_cancellation_reason_type(self):
    request_path = "/tenders/{}/cancellations?acc_token={}".format(self.tender_id, self.tender_token)

    # reasonType is required
    cancellation = deepcopy(test_tender_open_tendering_cancellation)
    del cancellation["reasonType"]
    response = self.app.post_json(request_path, {"data": cancellation}, status=422)
    self.assertEqual(
        response.json["errors"],
        [{"description": ["This field is required"], "location": "body", "name": "reasonType"}],
    )

    # title and title_en are set by the system
    for field in ("title", "title_en"):
        cancellation = deepcopy(test_tender_open_tendering_cancellation)
        cancellation[field] = "Відсутність подальшої потреби у закупівлі"
        response = self.app.post_json(request_path, {"data": cancellation}, status=422)
        self.assertEqual(
            response.json["errors"],
            [{"description": "Rogue field", "location": "body", "name": field}],
        )

    # legislation is set by the system
    cancellation = deepcopy(test_tender_open_tendering_cancellation)
    cancellation["legislation"] = []
    response = self.app.post_json(request_path, {"data": cancellation}, status=422)
    self.assertEqual(
        response.json["errors"],
        [{"description": "Rogue field", "location": "body", "name": "legislation"}],
    )

    # the reasons of the other procedures and the old reason types are not allowed
    for reason_type in ("noOffer", "dateViolation", "noObjectiveness", "cancelled", "unsuccessful"):
        cancellation = deepcopy(test_tender_open_tendering_cancellation)
        cancellation["reasonType"] = reason_type
        response = self.app.post_json(request_path, {"data": cancellation}, status=422)
        self.assertEqual(
            response.json["errors"],
            [
                {
                    "description": [f"Value must be one of {list(OPEN_TENDERING_CANCELLATION_REASONS)}"],
                    "location": "body",
                    "name": "reasonType",
                }
            ],
        )

    # all the reasons of openTendering
    for reason_type in OPEN_TENDERING_CANCELLATION_REASONS:
        cancellation = deepcopy(test_tender_open_tendering_cancellation)
        cancellation["reasonType"] = reason_type
        response = self.app.post_json(request_path, {"data": cancellation})
        self.assertEqual(response.status, "201 Created")
        cancellation = response.json["data"]
        self.assertEqual(cancellation["status"], "draft")
        self.assertEqual(cancellation["cancellationOf"], "tender")
        assert_cancellation_reason(self, cancellation, reason_type)

        response = self.app.get("/tenders/{}/cancellations/{}".format(self.tender_id, cancellation["id"]))
        assert_cancellation_reason(self, response.json["data"], reason_type)


def patch_tender_cancellation_reason_type(self):
    cancellations_path = "/tenders/{}/cancellations?acc_token={}".format(self.tender_id, self.tender_token)

    # draft cancellation can be switched to unsuccessful
    response = self.app.post_json(cancellations_path, {"data": test_tender_open_tendering_cancellation})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.json["data"]["status"], "draft")
    unsuccessful_cancellation_id = response.json["data"]["id"]

    response = self.app.patch_json(
        "/tenders/{}/cancellations/{}?acc_token={}".format(
            self.tender_id, unsuccessful_cancellation_id, self.tender_token
        ),
        {"data": {"status": "unsuccessful"}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["status"], "unsuccessful")
    assert_cancellation_reason(self, response.json["data"], "noDemand")

    # a new cancellation can be created after the unsuccessful one
    response = self.app.post_json(cancellations_path, {"data": test_tender_open_tendering_cancellation})
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.json["data"]["status"], "draft")
    cancellation_id = response.json["data"]["id"]
    self.assertNotEqual(cancellation_id, unsuccessful_cancellation_id)
    assert_cancellation_reason(self, response.json["data"], "noDemand")

    request_path = "/tenders/{}/cancellations/{}?acc_token={}".format(
        self.tender_id, cancellation_id, self.tender_token
    )

    # title is set by the system
    response = self.app.patch_json(
        request_path,
        {"data": {"reasonType": "unFixable", "title": "Відсутність подальшої потреби у закупівлі"}},
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [{"description": "Rogue field", "location": "body", "name": "title"}],
    )

    # the reasons of the other procedures are not allowed
    response = self.app.patch_json(request_path, {"data": {"reasonType": "dateViolation"}}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": [f"Value must be one of {list(OPEN_TENDERING_CANCELLATION_REASONS)}"],
                "location": "body",
                "name": "reasonType",
            }
        ],
    )

    # title, title_en and legislation follow reasonType
    response = self.app.patch_json(request_path, {"data": {"reasonType": "noLocalization"}})
    self.assertEqual(response.status, "200 OK")
    assert_cancellation_reason(self, response.json["data"], "noLocalization")

    response = self.app.patch_json(request_path, {"data": {"reasonType": "forceMajeure"}})
    self.assertEqual(response.status, "200 OK")
    assert_cancellation_reason(self, response.json["data"], "forceMajeure")

    # cancellationReport is required to switch to pending
    response = self.app.patch_json(request_path, {"data": {"status": "pending"}}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": "Document with type 'cancellationReport' and format pkcs7-signature is required",
                "location": "body",
                "name": "documents",
            }
        ],
    )

    response = self.app.patch_json(request_path, {"data": {"status": "active"}}, status=403)
    self.assertEqual(
        response.json["errors"],
        [{"description": "Can't switch cancellation status from draft to active", "location": "body", "name": "data"}],
    )

    # the reason details follow reasonType changed together with the status
    self.add_sign_doc(
        self.tender_id,
        self.tender_token,
        docs_url=f"/cancellations/{cancellation_id}/documents",
        document_type="cancellationReport",
    )
    response = self.app.patch_json(request_path, {"data": {"status": "pending", "reasonType": "expensesCut"}})
    self.assertEqual(response.status, "200 OK")
    cancellation = response.json["data"]
    self.assertEqual(cancellation["status"], "pending")
    assert_cancellation_reason(self, cancellation, "expensesCut")

    response = self.app.get("/tenders/{}".format(self.tender_id))
    tender = response.json["data"]
    self.assertEqual(tender["next_check"], cancellation["complaintPeriod"]["endDate"])
    pending_cancellation = next(i for i in tender["cancellations"] if i["id"] == cancellation_id)
    assert_cancellation_reason(self, pending_cancellation, "expensesCut")

    for status in ("draft", "active", "unsuccessful"):
        response = self.app.patch_json(request_path, {"data": {"status": status}}, status=403)
        self.assertEqual(
            response.json["errors"],
            [
                {
                    "description": f"Can't switch cancellation status from pending to {status}",
                    "location": "body",
                    "name": "data",
                }
            ],
        )

    # satisfied complaint allows to switch the cancellation to unsuccessful
    response = self.app.post_json(
        "/tenders/{}/cancellations/{}/complaints".format(self.tender_id, cancellation_id),
        {
            "data": {
                "title": "complaint title",
                "description": "complaint description",
                "author": test_tender_below_author,
                "status": "pending",
            }
        },
    )
    self.assertEqual(response.status, "201 Created")
    complaint_path = "/tenders/{}/cancellations/{}/complaints/{}".format(
        self.tender_id, cancellation_id, response.json["data"]["id"]
    )

    with change_auth(self.app, ("Basic", ("bot", ""))):
        response = self.app.patch_json(complaint_path, {"data": {"status": "pending"}})
    self.assertEqual(response.status, "200 OK")

    with change_auth(self.app, ("Basic", ("reviewer", ""))):
        response = self.app.patch_json(
            complaint_path,
            {"data": {"status": "accepted", "reviewDate": get_now().isoformat(), "reviewPlace": "some"}},
        )
        self.assertEqual(response.json["data"]["status"], "accepted")
        response = self.app.patch_json(complaint_path, {"data": {"status": "satisfied"}})
        self.assertEqual(response.json["data"]["status"], "satisfied")

    response = self.app.patch_json(request_path, {"data": {"status": "unsuccessful"}})
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["status"], "unsuccessful")
    assert_cancellation_reason(self, response.json["data"], "expensesCut")

    response = self.app.patch_json(
        "{}?acc_token={}".format(complaint_path, self.tender_token),
        {"data": {"status": "resolved", "tendererAction": "tenderer some action"}},
    )
    self.assertEqual(response.json["data"]["status"], "resolved")

    # unsuccessful cancellation can't be updated
    response = self.app.patch_json(request_path, {"data": {"reasonType": "forceMajeure"}}, status=403)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "description": "Can't update cancellation in current (unsuccessful) status",
                "location": "body",
                "name": "data",
            }
        ],
    )


# TenderLotsCancellationResourceTest


def create_tender_lot_cancellation_reason_type(self):
    """
    the partial cancellation: the lot is cancelled after its own complaint period,
    the tender continues with the other lots
    """
    lot_id = self.initial_lots[0]["id"]
    other_lot_id = self.initial_lots[1]["id"]

    cancellation = deepcopy(test_tender_open_tendering_cancellation)
    cancellation.update({"relatedLot": lot_id, "reasonType": "expensesCut"})
    response = self.app.post_json(
        "/tenders/{}/cancellations?acc_token={}".format(self.tender_id, self.tender_token),
        {"data": cancellation},
    )
    self.assertEqual(response.status, "201 Created")
    cancellation = response.json["data"]
    self.assertEqual(cancellation["cancellationOf"], "lot")
    self.assertEqual(cancellation["relatedLot"], lot_id)
    assert_cancellation_reason(self, cancellation, "expensesCut")

    self.add_sign_doc(
        self.tender_id,
        self.tender_token,
        docs_url=f"/cancellations/{cancellation['id']}/documents",
        document_type="cancellationReport",
    )
    response = self.app.patch_json(
        "/tenders/{}/cancellations/{}?acc_token={}".format(self.tender_id, cancellation["id"], self.tender_token),
        {"data": {"status": "pending"}},
    )
    self.assertEqual(response.status, "200 OK")
    cancellation = response.json["data"]
    self.assertEqual(cancellation["status"], "pending")
    # the complaint period of the cancellation is 10 days (config.cancellationComplainDuration)
    # (the test tenders are accelerated, so the period itself is shorter)
    complaint_period = cancellation["complaintPeriod"]
    self.assertLess(complaint_period["startDate"], complaint_period["endDate"])
    self.assertEqual(self.mongodb.tenders.get(self.tender_id)["config"]["cancellationComplainDuration"], 10)

    # the end of the complaint period
    tender = self.mongodb.tenders.get(self.tender_id)
    tender["cancellations"][0]["complaintPeriod"]["endDate"] = get_now().isoformat()
    self.mongodb.tenders.save(tender)
    self.check_chronograph()

    response = self.app.get("/tenders/{}".format(self.tender_id))
    tender = response.json["data"]
    self.assertEqual(tender["status"], "active.tendering")
    lots = {lot["id"]: lot["status"] for lot in tender["lots"]}
    self.assertEqual(lots, {lot_id: "cancelled", other_lot_id: "active"})
    self.assertEqual(tender["cancellations"][0]["status"], "active")
    assert_cancellation_reason(self, tender["cancellations"][0], "expensesCut")

    # the cancelled lot can't be cancelled again
    cancellation = deepcopy(test_tender_open_tendering_cancellation)
    cancellation["relatedLot"] = lot_id
    response = self.app.post_json(
        "/tenders/{}/cancellations?acc_token={}".format(self.tender_id, self.tender_token),
        {"data": cancellation},
        status=403,
    )
    self.assertEqual(response.json["errors"][0]["description"], "Can perform cancellation only in active lot status")

    # the other lot can be cancelled
    cancellation["relatedLot"] = other_lot_id
    response = self.app.post_json(
        "/tenders/{}/cancellations?acc_token={}".format(self.tender_id, self.tender_token),
        {"data": cancellation},
    )
    self.assertEqual(response.status, "201 Created")
    assert_cancellation_reason(self, response.json["data"], "noDemand")
