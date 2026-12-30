from copy import deepcopy
from datetime import timedelta

from openprocurement.api.constants import FrameworkType
from openprocurement.api.utils import calculate_date, get_now
from openprocurement.framework.dynamicpurchasingsystem.tests.base import (
    not_market_administrator_id,
)
from openprocurement.framework.core.utils import calculate_framework_full_date
from openprocurement.tender.core.procedure.utils import dt_from_iso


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
    self.assertEqual(framework["frameworkType"], FrameworkType.DYNAMIC_PURCHASING_SYSTEM)
    self.assertEqual(framework["status"], "draft")
    self.assertEqual(framework["initialTenderPeriod"], self.initial_data["initialTenderPeriod"])
    self.assertEqual(len(framework["items"]), 1)
    self.assertEqual(framework["items"][0]["category"], self.initial_data["items"][0]["category"])
    self.assertEqual(framework["items"][0]["profile"], self.initial_data["items"][0]["profile"])
    self.assertEqual(framework["items"][0]["active"], True)
    self.assertEqual(response.json["config"], self.initial_config)

    response = self.app.get("/frameworks/{}".format(framework["id"]))
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["id"], framework["id"])
    self.assertEqual(response.json["config"], self.initial_config)


def create_framework_with_invalid_data(self):
    data = deepcopy(self.initial_data)
    del data["initialTenderPeriod"]
    response = self.app.post_json("/frameworks", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "initialTenderPeriod",
                "description": ["This field is required."],
            }
        ],
    )

    data = deepcopy(self.initial_data)
    data["procuringEntity"]["identifier"]["id"] = not_market_administrator_id
    response = self.app.post_json("/frameworks", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "procuringEntity",
                "description": "Framework can be created only by active market administrator",
            }
        ],
    )

    data = deepcopy(self.initial_data)
    del data["items"][0]["category"]
    del data["items"][0]["profile"]
    response = self.app.post_json("/frameworks", {"data": data, "config": self.initial_config}, status=422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "items",
                "description": "Each item should have category",
            }
        ],
    )


def publish_framework_without_profiled_item(self):
    data = deepcopy(self.initial_data)
    profile = data["items"][0].pop("profile")
    self.create_framework(data=data)

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(self.framework_id, self.framework_token),
        {"data": {"status": "active.tendering"}},
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "items",
                "description": "At least one active item should have both category and profile",
            }
        ],
    )

    item = deepcopy(data["items"][0])
    item["description"] = "Монітори"
    item["profile"] = profile
    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(self.framework_id, self.framework_token),
        {"data": {"items": data["items"] + [item], "status": "active.tendering"}},
    )
    self.assertEqual(response.json["data"]["status"], "active.tendering")


def publish_framework(self):
    self.create_framework()

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(self.framework_id, self.framework_token),
        {"data": {"status": "active.tendering"}},
    )
    self.assertEqual(response.status, "200 OK")

    framework = response.json["data"]
    self.assertEqual(framework["status"], "active.tendering")
    self.assertEqual(framework["initialTenderPeriod"]["endDate"], self.initial_data["initialTenderPeriod"]["endDate"])
    self.assertIn("startDate", framework["initialTenderPeriod"])
    self.assertEqual(framework["qualificationPeriod"]["endDate"], self.initial_data["qualificationPeriod"]["endDate"])
    self.assertEqual(framework["period"]["startDate"], framework["initialTenderPeriod"]["startDate"])
    self.assertEqual(framework["period"]["endDate"], framework["qualificationPeriod"]["endDate"])

    initial_tender_end_date = dt_from_iso(framework["initialTenderPeriod"]["endDate"])
    self.assertEqual(
        framework["enquiryPeriod"]["endDate"],
        calculate_framework_full_date(initial_tender_end_date, -timedelta(days=10)).isoformat(),
    )
    self.assertNotIn("clarificationsUntil", framework["enquiryPeriod"])
    self.assertEqual(
        framework["complaintPeriod"]["endDate"],
        calculate_framework_full_date(initial_tender_end_date, -timedelta(days=4)).isoformat(),
    )
    self.assertEqual(framework["complaintPeriod"]["startDate"], framework["initialTenderPeriod"]["startDate"])


def publish_framework_with_invalid_data(self):
    def publish(status):
        return self.app.patch_json(
            "/frameworks/{}?acc_token={}".format(self.framework_id, self.framework_token),
            {"data": {"status": "active.tendering"}},
            status=status,
        )

    data = deepcopy(self.initial_data)
    del data["items"]
    self.create_framework(data=data)
    response = publish(422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "items",
                "description": "Items are required for framework with hasItems set to true",
            }
        ],
    )

    data = deepcopy(self.initial_data)
    data["initialTenderPeriod"] = {"endDate": calculate_date(get_now(), timedelta(days=29)).isoformat()}
    self.create_framework(data=data)
    response = publish(422)
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "initialTenderPeriod",
                "description": "initialTenderPeriod couldn't be less than 30 full calendar days long",
            }
        ],
    )

    data = deepcopy(self.initial_data)
    data["qualificationPeriod"] = {"endDate": calculate_date(get_now(), timedelta(days=364)).isoformat()}
    self.create_framework(data=data)
    response = publish(403)
    self.assertEqual(
        response.json["errors"][0]["description"],
        "qualificationPeriod couldn't be less than 365 full calendar days long",
    )


def patch_published_framework(self):
    self.create_framework()
    self.activate_framework()

    item = deepcopy(self.initial_data["items"][0])
    item["description"] = "Монітори"
    new_initial_tender_end_date = calculate_date(get_now(), timedelta(days=45)).isoformat()

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(self.framework_id, self.framework_token),
        {
            "data": {
                "description": "Оновлений предмет відбору",
                "items": [item],
                "initialTenderPeriod": {"endDate": new_initial_tender_end_date},
            }
        },
    )
    self.assertEqual(response.status, "200 OK")

    framework = response.json["data"]
    self.assertEqual(framework["status"], "active.tendering")
    self.assertEqual(framework["description"], "Оновлений предмет відбору")
    self.assertEqual(framework["items"][0]["description"], "Монітори")
    self.assertEqual(framework["initialTenderPeriod"]["endDate"], new_initial_tender_end_date)
    self.assertIn("invalidationDate", framework["enquiryPeriod"])
    self.assertEqual(
        framework["enquiryPeriod"]["endDate"],
        calculate_framework_full_date(dt_from_iso(new_initial_tender_end_date), -timedelta(days=10)).isoformat(),
    )
    self.assertEqual(
        framework["complaintPeriod"]["endDate"],
        calculate_framework_full_date(dt_from_iso(new_initial_tender_end_date), -timedelta(days=4)).isoformat(),
    )


def patch_published_framework_without_extension(self):
    self.create_framework()
    self.activate_framework()

    framework = self.mongodb.frameworks.get(self.framework_id)
    self.travel_to_framework_date(
        framework,
        dt_from_iso(framework["initialTenderPeriod"]["endDate"]) - timedelta(days=13),
    )

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(self.framework_id, self.framework_token),
        {"data": {"description": "Оновлений предмет відбору"}},
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "initialTenderPeriod",
                "description": "initialTenderPeriod should be extended by 14 days",
            }
        ],
    )

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(self.framework_id, self.framework_token),
        {
            "data": {
                "description": "Оновлений предмет відбору",
                "initialTenderPeriod": {"endDate": calculate_date(get_now(), timedelta(days=20)).isoformat()},
            }
        },
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["description"], "Оновлений предмет відбору")


def patch_published_framework_with_long_qualification_period(self):
    self.create_framework()
    self.activate_framework()

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(self.framework_id, self.framework_token),
        {"data": {"qualificationPeriod": {"endDate": calculate_date(get_now(), timedelta(days=1500)).isoformat()}}},
        status=403,
    )
    self.assertEqual(
        response.json["errors"][0]["description"],
        "qualificationPeriod couldn't be more than 1461 full calendar days long",
    )


def patch_framework_to_not_allowed_status(self):
    self.create_framework()

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(self.framework_id, self.framework_token),
        {"data": {"status": "active"}},
        status=403,
    )
    self.assertEqual(response.json["errors"][0]["description"], "Can't switch to active status")

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(self.framework_id, self.framework_token),
        {"data": {"status": "complete"}},
        status=422,
    )
    self.assertEqual(response.json["errors"][0]["name"], "status")
