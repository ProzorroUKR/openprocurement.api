from copy import deepcopy
from datetime import timedelta

from openprocurement.api.constants import PERIOD_CHANGE_CAUSES
from openprocurement.framework.core.tests.base import test_question_data
from openprocurement.framework.core.utils import calculate_framework_full_date
from openprocurement.framework.dynamicpurchasingsystem.tests.base import (
    test_framework_dps_item_data,
)
from openprocurement.framework.dynamicpurchasingsystem.tests.qualification_blanks import (
    disclose_submissions,
)
from openprocurement.tender.core.procedure.utils import dt_from_iso


def switch_framework_to_active(self):
    for qualification_id in disclose_submissions(self):
        self.activate_qualification(qualification_id)
    framework = self.mongodb.frameworks.get(self.framework_id)
    self.assertEqual(framework["status"], "active")
    return framework


def post_change(self, rationale_type, modifications, status=201):
    return self.app.post_json(
        "/frameworks/{}/changes?acc_token={}".format(self.framework_id, self.framework_token),
        {
            "data": {
                "rationale": PERIOD_CHANGE_CAUSES[rationale_type],
                "rationaleType": rationale_type,
                "modifications": modifications,
            }
        },
        status=status,
    )


def prolongation(framework, days=100):
    end_date = dt_from_iso(framework["qualificationPeriod"]["endDate"]) + timedelta(days=days)
    return {"qualificationPeriod": {"endDate": end_date.isoformat()}}


def activate_change(self, change):
    framework = self.mongodb.frameworks.get(self.framework_id)
    self.travel_to_framework_date(
        framework,
        dt_from_iso(change["complaintPeriod"]["endDate"]) + timedelta(seconds=1),
    )
    self.check_chronograph()
    response = self.app.get("/frameworks/{}/changes/{}".format(self.framework_id, change["id"]))
    return response.json["data"]


def create_prolongation_change(self):
    framework = switch_framework_to_active(self)
    qualification_period_end = framework["qualificationPeriod"]["endDate"]

    change = post_change(self, "prolongationFramework", prolongation(framework)).json["data"]
    self.assertEqual(change["status"], "pending")
    self.assertNotIn("previous", change)
    self.assertEqual(change["date"], change["dateCreated"])
    self.assertEqual(change["dateModified"], change["dateCreated"])
    self.assertEqual(
        change["complaintPeriod"]["endDate"],
        calculate_framework_full_date(
            dt_from_iso(change["date"]),
            timedelta(days=10),
            framework=framework,
            working_days=False,
            ceil=True,
        ).isoformat(),
    )

    framework = self.mongodb.frameworks.get(self.framework_id)
    self.assertEqual(framework["qualificationPeriod"]["endDate"], qualification_period_end)
    self.assertEqual(framework["next_check"], change["complaintPeriod"]["endDate"])


def create_prolongation_change_out_of_bounds(self):
    framework = switch_framework_to_active(self)

    response = post_change(self, "prolongationFramework", prolongation(framework, days=1200), status=422)
    self.assertEqual(response.json["errors"][0]["name"], "modifications.qualificationPeriod")
    self.assertEqual(
        response.json["errors"][0]["description"],
        "qualificationPeriod.endDate couldn't be more than 1461 full calendar days from now",
    )

    response = post_change(self, "prolongationFramework", prolongation(framework, days=-320), status=422)
    self.assertEqual(response.json["errors"][0]["name"], "modifications.qualificationPeriod")
    self.assertEqual(
        response.json["errors"][0]["description"],
        "qualificationPeriod.endDate couldn't be less than 30 full calendar days from now",
    )


def activate_prolongation_change(self):
    framework = switch_framework_to_active(self)
    qualification_period_end = framework["qualificationPeriod"]["endDate"]
    modifications = prolongation(framework)
    change = post_change(self, "prolongationFramework", modifications).json["data"]

    change = activate_change(self, change)
    self.assertEqual(change["status"], "active")
    self.assertEqual(change["previous"]["qualificationPeriod"]["endDate"], qualification_period_end)
    self.assertGreater(change["date"], change["dateCreated"])
    self.assertEqual(change["dateModified"], change["date"])

    new_end_date = modifications["qualificationPeriod"]["endDate"]
    framework = self.mongodb.frameworks.get(self.framework_id)
    self.assertEqual(framework["qualificationPeriod"]["endDate"], new_end_date)
    self.assertEqual(framework["period"]["endDate"], new_end_date)
    self.assertEqual(framework["next_check"], new_end_date)

    agreement = self.mongodb.agreements.get(framework["agreementID"])
    self.assertEqual(agreement["period"]["endDate"], new_end_date)


def add_categories_change(self):
    framework = switch_framework_to_active(self)
    item = deepcopy(test_framework_dps_item_data)
    item["description"] = "Монітори"
    change = post_change(self, "addCategoriesFramework", {"items": [item]}).json["data"]

    change = activate_change(self, change)
    self.assertEqual(change["status"], "active")
    self.assertEqual(change["previous"]["items"], [])

    framework = self.mongodb.frameworks.get(self.framework_id)
    self.assertEqual(len(framework["items"]), 2)
    self.assertEqual(framework["items"][1]["description"], "Монітори")
    self.assertIs(framework["items"][1]["active"], True)


def remove_categories_change(self):
    framework = switch_framework_to_active(self)
    added = deepcopy(test_framework_dps_item_data)
    added["description"] = "Монітори"
    activate_change(self, post_change(self, "addCategoriesFramework", {"items": [added]}).json["data"])

    framework = self.mongodb.frameworks.get(self.framework_id)
    item = dict(framework["items"][0], active=False)
    change = post_change(self, "removeCategoriesFramework", {"items": [item]}).json["data"]

    change = activate_change(self, change)
    self.assertEqual(change["status"], "active")
    self.assertEqual(change["previous"]["items"][0]["id"], item["id"])
    self.assertIs(change["previous"]["items"][0]["active"], True)

    framework = self.mongodb.frameworks.get(self.framework_id)
    self.assertEqual(len(framework["items"]), 2)
    self.assertIs(framework["items"][0]["active"], False)
    self.assertIs(framework["items"][1]["active"], True)


def create_change_with_invalid_items(self):
    framework = switch_framework_to_active(self)
    item = framework["items"][0]

    response = post_change(self, "addCategoriesFramework", {"items": [item]}, status=422)
    self.assertEqual(response.json["errors"][0]["name"], "modifications.items")
    self.assertEqual(
        response.json["errors"][0]["description"],
        "Item {} already exists in framework items".format(item["id"]),
    )

    response = post_change(self, "removeCategoriesFramework", {"items": [item]}, status=422)
    self.assertEqual(
        response.json["errors"][0]["description"],
        "Item should be deactivated with active set to false",
    )

    unknown_item = dict(item, id="0" * 32, active=False)
    response = post_change(self, "removeCategoriesFramework", {"items": [unknown_item]}, status=422)
    self.assertEqual(
        response.json["errors"][0]["description"],
        "Item {} not found in framework items".format(unknown_item["id"]),
    )


def add_change_document(self):
    disclose_submissions(self)
    framework = self.mongodb.frameworks.get(self.framework_id)
    change = post_change(self, "prolongationFramework", prolongation(framework)).json["data"]
    url = "/frameworks/{}/changes/{}/documents".format(self.framework_id, change["id"])

    response = self.app.post_json(
        "{}?acc_token={}".format(url, self.framework_token),
        {
            "data": {
                "title": "rationale.p7s",
                "url": self.generate_docservice_url(),
                "hash": "md5:" + "0" * 32,
                "format": "application/pkcs7-signature",
            }
        },
    )
    self.assertEqual(response.status, "201 Created")

    response = self.app.get("/frameworks/{}/changes/{}".format(self.framework_id, change["id"]))
    self.assertEqual(len(response.json["data"]["documents"]), 1)
    self.assertEqual(response.json["data"]["documents"][0]["title"], "rationale.p7s")


def create_change_in_active_qualification(self):
    disclose_submissions(self)
    framework = self.mongodb.frameworks.get(self.framework_id)
    self.assertEqual(framework["status"], "active.qualification")
    self.assertNotIn("next_check", framework)

    modifications = prolongation(framework)
    change = post_change(self, "prolongationFramework", modifications).json["data"]
    self.assertEqual(change["status"], "pending")

    framework = self.mongodb.frameworks.get(self.framework_id)
    self.assertEqual(framework["next_check"], change["complaintPeriod"]["endDate"])

    change = activate_change(self, change)
    self.assertEqual(change["status"], "active")

    framework = self.mongodb.frameworks.get(self.framework_id)
    self.assertEqual(framework["status"], "active.qualification")
    self.assertEqual(
        framework["qualificationPeriod"]["endDate"],
        modifications["qualificationPeriod"]["endDate"],
    )
    self.assertNotIn("next_check", framework)


def create_change_before_framework_active(self):
    response = post_change(
        self,
        "prolongationFramework",
        {"qualificationPeriod": {"endDate": self.initial_data["qualificationPeriod"]["endDate"]}},
        status=403,
    )
    self.assertEqual(
        response.json["errors"][0]["description"],
        "Can't add change in current (active.tendering) framework status",
    )


def create_change_with_invalid_rationale(self):
    framework = switch_framework_to_active(self)
    url = "/frameworks/{}/changes?acc_token={}".format(self.framework_id, self.framework_token)

    response = self.app.post_json(
        url,
        {
            "data": {
                "rationale": "Бо так захотілось",
                "rationaleType": "prolongationFramework",
                "modifications": prolongation(framework),
            }
        },
        status=422,
    )
    self.assertEqual(
        response.json["errors"][0]["description"],
        ["Value should be from dictionary `framework_period_change_causes`."],
    )

    response = self.app.post_json(
        url,
        {
            "data": {
                "rationale": PERIOD_CHANGE_CAUSES["other"],
                "rationaleType": "other",
                "modifications": prolongation(framework),
            }
        },
        status=422,
    )
    self.assertEqual(response.json["errors"][0]["name"], "rationaleType")

    modifications = prolongation(framework)
    modifications["items"] = [dict(framework["items"][0], id=None)]
    response = post_change(self, "prolongationFramework", modifications, status=422)
    self.assertEqual(
        response.json["errors"],
        [{"location": "body", "name": "modifications", "description": {"items": "Rogue field"}}],
    )


def create_several_pending_changes(self):
    framework = switch_framework_to_active(self)
    item = deepcopy(test_framework_dps_item_data)
    item["description"] = "Монітори"

    first = post_change(self, "prolongationFramework", prolongation(framework)).json["data"]
    second = post_change(self, "addCategoriesFramework", {"items": [item]}).json["data"]
    third = post_change(self, "prolongationFramework", prolongation(framework, days=200)).json["data"]

    response = self.app.get("/frameworks/{}/changes".format(self.framework_id))
    self.assertEqual([change["status"] for change in response.json["data"]], ["pending"] * 3)

    framework = self.mongodb.frameworks.get(self.framework_id)
    self.assertEqual(framework["next_check"], first["complaintPeriod"]["endDate"])

    self.travel_to_framework_date(
        framework,
        dt_from_iso(third["complaintPeriod"]["endDate"]) + timedelta(seconds=1),
    )
    self.check_chronograph()

    response = self.app.get("/frameworks/{}/changes".format(self.framework_id))
    self.assertEqual([change["status"] for change in response.json["data"]], ["active"] * 3)

    framework = self.mongodb.frameworks.get(self.framework_id)
    self.assertEqual(len(framework["items"]), 2)
    # the changes of the same field are applied in the order of their creation
    self.assertEqual(
        framework["qualificationPeriod"]["endDate"],
        third["modifications"]["qualificationPeriod"]["endDate"],
    )
    self.assertEqual(
        second["id"],
        next(change["id"] for change in response.json["data"] if change["previous"].get("items") is not None),
    )


def cancel_pending_change(self):
    framework = switch_framework_to_active(self)
    qualification_period_end = framework["qualificationPeriod"]["endDate"]
    change = post_change(self, "prolongationFramework", prolongation(framework)).json["data"]

    response = self.app.patch_json(
        "/frameworks/{}/changes/{}?acc_token={}".format(self.framework_id, change["id"], self.framework_token),
        {"data": {"status": "cancelled"}},
    )
    cancelled = response.json["data"]
    self.assertEqual(cancelled["status"], "cancelled")
    self.assertEqual(cancelled["dateCreated"], change["dateCreated"])
    self.assertGreater(cancelled["date"], change["date"])
    self.assertEqual(cancelled["dateModified"], cancelled["date"])
    self.assertLess(
        dt_from_iso(cancelled["complaintPeriod"]["endDate"]),
        dt_from_iso(change["complaintPeriod"]["endDate"]),
    )

    framework = self.mongodb.frameworks.get(self.framework_id)
    self.assertEqual(framework["qualificationPeriod"]["endDate"], qualification_period_end)
    self.assertEqual(framework["next_check"], qualification_period_end)

    post_change(self, "prolongationFramework", prolongation(framework))


def patch_activated_change(self):
    framework = switch_framework_to_active(self)
    change = post_change(self, "prolongationFramework", prolongation(framework)).json["data"]
    change = activate_change(self, change)

    response = self.app.patch_json(
        "/frameworks/{}/changes/{}?acc_token={}".format(self.framework_id, change["id"], self.framework_token),
        {"data": {"status": "cancelled"}},
        status=403,
    )
    self.assertEqual(
        response.json["errors"][0]["description"],
        "Can't update change in current (active) status",
    )


def ask_and_answer_change_question(self):
    framework = switch_framework_to_active(self)
    change = post_change(self, "prolongationFramework", prolongation(framework)).json["data"]
    url = "/frameworks/{}/changes/{}/questions".format(self.framework_id, change["id"])

    response = self.app.post_json(url, {"data": test_question_data})
    self.assertEqual(response.status, "201 Created")
    question = response.json["data"]
    self.assertEqual(question["title"], test_question_data["title"])
    self.assertNotIn("answer", question)
    self.assertIn("Location", response.headers)

    response = self.app.patch_json(
        "{}/{}?acc_token={}".format(url, question["id"], self.framework_token),
        {"data": {"answer": "Відповідь"}},
    )
    question = response.json["data"]
    self.assertEqual(question["answer"], "Відповідь")
    self.assertEqual(question["dateAnswered"], question["dateAnswered"])

    response = self.app.get("/frameworks/{}/changes/{}".format(self.framework_id, change["id"]))
    self.assertEqual(len(response.json["data"]["questions"]), 1)

    response = self.app.get(url)
    self.assertEqual(len(response.json["data"]), 1)


def ask_change_question_after_activation(self):
    framework = switch_framework_to_active(self)
    change = post_change(self, "prolongationFramework", prolongation(framework)).json["data"]
    change = activate_change(self, change)

    response = self.app.post_json(
        "/frameworks/{}/changes/{}/questions".format(self.framework_id, change["id"]),
        {"data": test_question_data},
        status=403,
    )
    self.assertEqual(
        response.json["errors"][0]["description"],
        "Can't add question in current (active) change status",
    )


def answer_change_question_by_not_owner(self):
    framework = switch_framework_to_active(self)
    change = post_change(self, "prolongationFramework", prolongation(framework)).json["data"]
    url = "/frameworks/{}/changes/{}/questions".format(self.framework_id, change["id"])
    question = self.app.post_json(url, {"data": test_question_data}).json["data"]

    response = self.app.patch_json(
        "{}/{}?acc_token={}".format(url, question["id"], "0" * 32),
        {"data": {"answer": "Відповідь"}},
        status=403,
    )
    self.assertEqual(response.json["errors"][0]["description"], "Forbidden")


def cancel_pending_change_on_framework_complete(self):
    framework = switch_framework_to_active(self)
    qualification_period_end = framework["qualificationPeriod"]["endDate"]

    self.travel_to_framework_date(framework, dt_from_iso(qualification_period_end) - timedelta(days=5))
    change = post_change(self, "prolongationFramework", prolongation(framework)).json["data"]

    framework = self.mongodb.frameworks.get(self.framework_id)
    self.assertEqual(framework["next_check"], qualification_period_end)

    self.travel_to_framework_date(framework, dt_from_iso(qualification_period_end) + timedelta(seconds=1))
    response = self.check_chronograph()
    self.assertEqual(response.json["data"]["status"], "complete")

    response = self.app.get("/frameworks/{}/changes/{}".format(self.framework_id, change["id"]))
    self.assertEqual(response.json["data"]["status"], "cancelled")

    framework = self.mongodb.frameworks.get(self.framework_id)
    self.assertEqual(framework["qualificationPeriod"]["endDate"], qualification_period_end)
