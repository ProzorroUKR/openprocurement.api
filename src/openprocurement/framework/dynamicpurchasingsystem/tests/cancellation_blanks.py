from copy import deepcopy
from datetime import timedelta

from openprocurement.api.tests.base import change_auth
from openprocurement.framework.core.constants import (
    AGREEMENT_TERMINATION_DETAILS_FRAMEWORK_CANCELLED,
    CANCELLATION_REASONS,
)
from openprocurement.framework.core.tests.base import test_question_data
from openprocurement.framework.core.utils import calculate_framework_full_date
from openprocurement.framework.dynamicpurchasingsystem.tests.change_blanks import (
    post_change,
    prolongation,
    switch_framework_to_active,
)
from openprocurement.framework.dynamicpurchasingsystem.tests.qualification_blanks import (
    disclose_submissions,
)
from openprocurement.tender.core.procedure.utils import dt_from_iso


def post_cancellation(self, reason_type="noDemand", status=None, reason=None, response_status=201):
    data = {
        "reason": CANCELLATION_REASONS[reason_type] if reason is None else reason,
        "reasonType": reason_type,
    }
    response = self.app.post_json(
        "/frameworks/{}/cancellations?acc_token={}".format(self.framework_id, self.framework_token),
        {"data": data},
        status=response_status,
    )
    if status and status != "draft" and response.status_code == 201:
        response = patch_cancellation(self, response.json["data"], status)
    return response


def patch_cancellation(self, cancellation, status=None, data=None, response_status=200):
    return self.app.patch_json(
        "/frameworks/{}/cancellations/{}?acc_token={}".format(
            self.framework_id, cancellation["id"], self.framework_token
        ),
        {"data": {"status": status} if data is None else data},
        status=response_status,
    )


def apply_cancellation(self, cancellation):
    framework = self.mongodb.frameworks.get(self.framework_id)
    self.travel_to_framework_date(
        framework,
        dt_from_iso(cancellation["complaintPeriod"]["endDate"]) + timedelta(seconds=1),
    )
    self.check_chronograph()
    response = self.app.get("/frameworks/{}/cancellations/{}".format(self.framework_id, cancellation["id"]))
    return response.json["data"]


def submit_submissions(self, number_of_submissions):
    submission_ids = []
    for number in range(number_of_submissions):
        data = deepcopy(self.default_submission_data)
        data["tenderers"][0]["identifier"]["id"] = f"{number:08d}"
        self.create_submission(data=data)
        self.activate_submission()
        submission_ids.append(self.submission_id)
    return submission_ids


def create_cancellation_draft(self):
    framework = self.mongodb.frameworks.get(self.framework_id)
    initial_tender_end_date = framework["initialTenderPeriod"]["endDate"]

    cancellation = post_cancellation(self).json["data"]
    self.assertEqual(cancellation["status"], "draft")
    self.assertEqual(cancellation["reasonType"], "noDemand")
    self.assertEqual(cancellation["reason"], CANCELLATION_REASONS["noDemand"])
    self.assertNotIn("complaintPeriod", cancellation)
    self.assertEqual(cancellation["date"], cancellation["dateCreated"])
    self.assertEqual(cancellation["dateModified"], cancellation["dateCreated"])

    framework = self.mongodb.frameworks.get(self.framework_id)
    self.assertEqual(framework["status"], "active.tendering")
    self.assertEqual(framework["next_check"], initial_tender_end_date)

    response = self.app.get("/frameworks/{}/cancellations".format(self.framework_id))
    self.assertEqual(len(response.json["data"]), 1)

    response = self.app.get("/frameworks/{}".format(self.framework_id))
    self.assertEqual(response.json["data"]["cancellations"][0]["id"], cancellation["id"])


def patch_cancellation_to_pending(self):
    framework = self.mongodb.frameworks.get(self.framework_id)

    cancellation = post_cancellation(self).json["data"]
    cancellation = patch_cancellation(self, cancellation, "pending").json["data"]
    self.assertEqual(cancellation["status"], "pending")
    self.assertGreater(cancellation["date"], cancellation["dateCreated"])
    self.assertEqual(cancellation["dateModified"], cancellation["date"])
    self.assertEqual(
        cancellation["complaintPeriod"]["endDate"],
        calculate_framework_full_date(
            dt_from_iso(cancellation["date"]),
            timedelta(days=10),
            framework=framework,
            working_days=False,
            ceil=True,
        ).isoformat(),
    )

    framework = self.mongodb.frameworks.get(self.framework_id)
    self.assertEqual(framework["next_check"], cancellation["complaintPeriod"]["endDate"])


def patch_draft_cancellation_to_unsuccessful(self):
    cancellation = post_cancellation(self).json["data"]

    response = patch_cancellation(self, cancellation, "unsuccessful", response_status=403)
    self.assertEqual(
        response.json["errors"][0]["description"],
        "Can't update cancellation from current (draft) to new (unsuccessful) status",
    )

    # the draft one blocks nothing: the framework lives on and another cancellation can be submitted
    framework = self.mongodb.frameworks.get(self.framework_id)
    self.assertEqual(framework["status"], "active.tendering")
    self.assertEqual(framework["next_check"], framework["initialTenderPeriod"]["endDate"])

    post_cancellation(self, reason_type="forceMajeure", status="pending")


def patch_draft_cancellation_reason(self):
    cancellation = post_cancellation(self).json["data"]

    response = patch_cancellation(self, cancellation, data={"reasonType": "forceMajeure"}, response_status=422)
    self.assertEqual(
        response.json["errors"][0]["description"],
        ["Value should be from dictionary `cancellation_reason_type`."],
    )

    cancellation = patch_cancellation(
        self,
        cancellation,
        data={"reasonType": "forceMajeure", "reason": CANCELLATION_REASONS["forceMajeure"]},
    ).json["data"]
    self.assertEqual(cancellation["reasonType"], "forceMajeure")
    self.assertEqual(cancellation["reason"], CANCELLATION_REASONS["forceMajeure"])

    cancellation = patch_cancellation(self, cancellation, "pending").json["data"]
    response = patch_cancellation(
        self,
        cancellation,
        data={"reasonType": "noDemand", "reason": CANCELLATION_REASONS["noDemand"]},
        response_status=422,
    )
    self.assertEqual(
        response.json["errors"][0]["description"],
        "Can't change reason of cancellation in current (pending) status",
    )


def patch_pending_cancellation_to_unsuccessful(self):
    cancellation = post_cancellation(self, status="pending").json["data"]

    response = patch_cancellation(self, cancellation, "unsuccessful", response_status=403)
    self.assertEqual(
        response.json["errors"][0]["description"],
        "Can't update cancellation to unsuccessful status without satisfied complaint",
    )


def patch_applied_cancellation(self):
    cancellation = post_cancellation(self, status="pending").json["data"]
    cancellation = apply_cancellation(self, cancellation)
    self.assertEqual(cancellation["status"], "active")

    response = patch_cancellation(self, cancellation, "unsuccessful", response_status=403)
    self.assertEqual(
        response.json["errors"][0]["description"],
        "Can't update cancellation in current (cancelled) framework status",
    )


def create_second_pending_cancellation(self):
    post_cancellation(self, status="pending")

    response = post_cancellation(self, reason_type="forceMajeure", status="pending", response_status=403)
    self.assertEqual(response.json["errors"][0]["description"], "Forbidden because of a pending cancellation")


def create_cancellation_with_invalid_data(self):
    response = post_cancellation(self, reason="Бо так захотілось", response_status=422)
    self.assertEqual(
        response.json["errors"][0]["description"],
        ["Value should be from dictionary `cancellation_reason_type`."],
    )

    response = post_cancellation(self, reason_type="insufficientSubmissions", response_status=422)
    self.assertEqual(response.json["errors"][0]["name"], "reasonType")

    response = self.app.post_json(
        "/frameworks/{}/cancellations?acc_token={}".format(self.framework_id, self.framework_token),
        {
            "data": {
                "reason": CANCELLATION_REASONS["noDemand"],
                "reasonType": "noDemand",
                "status": "pending",
            }
        },
        status=422,
    )
    self.assertEqual(response.json["errors"][0]["name"], "status")

    response = self.app.get("/frameworks/{}/cancellations".format(self.framework_id))
    self.assertEqual(response.json["data"], [])


def create_cancellation_in_active_framework(self):
    switch_framework_to_active(self)

    response = post_cancellation(self, response_status=403)
    self.assertEqual(
        response.json["errors"][0]["description"],
        "Can't add cancellation in current (active) framework status",
    )


def cancel_framework_in_tendering(self):
    submission_ids = submit_submissions(self, 3)
    cancellation = post_cancellation(self, status="pending").json["data"]

    pending_date = cancellation["date"]
    cancellation = apply_cancellation(self, cancellation)
    self.assertEqual(cancellation["status"], "active")
    self.assertGreater(cancellation["date"], pending_date)
    self.assertEqual(cancellation["dateModified"], cancellation["date"])

    framework = self.mongodb.frameworks.get(self.framework_id)
    self.assertEqual(framework["status"], "cancelled")
    self.assertNotIn("next_check", framework)

    for submission_id in submission_ids:
        submission = self.mongodb.submissions.get(submission_id)
        self.assertEqual(submission["status"], "pending")
        self.assertNotIn("qualificationID", submission)

    response = self.app.get("/frameworks/{}/qualifications".format(self.framework_id))
    self.assertEqual(response.json["data"], [])


def cancel_framework_in_qualification(self):
    qualification_ids = disclose_submissions(self)
    self.activate_qualification(qualification_ids[0])

    framework = self.mongodb.frameworks.get(self.framework_id)
    self.assertEqual(framework["status"], "active.qualification")
    agreement_id = framework["agreementID"]

    cancellation = post_cancellation(self, status="pending").json["data"]
    cancellation = apply_cancellation(self, cancellation)
    self.assertEqual(cancellation["status"], "active")

    framework = self.mongodb.frameworks.get(self.framework_id)
    self.assertEqual(framework["status"], "cancelled")

    statuses = {}
    for qualification_id in qualification_ids:
        qualification = self.mongodb.qualifications.get(qualification_id)
        statuses[qualification["status"]] = statuses.get(qualification["status"], 0) + 1
        if qualification["status"] == "cancelled":
            self.assertNotIn("next_check", qualification)
            self.assertEqual(
                qualification["revisions"][-1]["changes"],
                [
                    {"op": "replace", "path": "/status", "value": "pending"},
                    {"op": "replace", "path": "/date", "value": qualification["revisions"][-1]["changes"][1]["value"]},
                ],
            )
    self.assertEqual(statuses, {"active": 1, "cancelled": 2})

    agreement = self.mongodb.agreements.get(agreement_id)
    self.assertEqual(agreement["status"], "terminated")
    self.assertEqual(agreement["terminationDetails"], AGREEMENT_TERMINATION_DETAILS_FRAMEWORK_CANCELLED)
    self.assertNotIn("next_check", agreement)


def pending_cancellation_blocks_last_decision(self):
    qualification_ids = disclose_submissions(self)
    cancellation = post_cancellation(self, status="pending").json["data"]

    for qualification_id in qualification_ids:
        self.activate_qualification(qualification_id)

    framework = self.mongodb.frameworks.get(self.framework_id)
    self.assertEqual(framework["status"], "active.qualification")
    self.assertEqual(framework["next_check"], cancellation["complaintPeriod"]["endDate"])

    cancellation = apply_cancellation(self, cancellation)
    self.assertEqual(cancellation["status"], "active")
    self.assertEqual(self.mongodb.frameworks.get(self.framework_id)["status"], "cancelled")


def complete_submission_of_cancelled_framework(self):
    qualification_id = disclose_submissions(self)[0]
    self.activate_qualification(qualification_id)
    qualification = self.mongodb.qualifications.get(qualification_id)
    submission_id = qualification["submissionID"]

    cancellation = post_cancellation(self, status="pending").json["data"]
    apply_cancellation(self, cancellation)

    framework = self.mongodb.frameworks.get(self.framework_id)
    agreement = self.mongodb.agreements.get(framework["agreementID"])
    self.assertEqual(len(agreement["contracts"]), 0)

    self.travel_to_framework_date(
        framework,
        dt_from_iso(qualification["complaintPeriod"]["endDate"]) + timedelta(seconds=1),
    )
    with change_auth(self.app, ("Basic", ("chronograph", ""))):
        response = self.app.patch_json(
            "/qualifications/{}".format(qualification_id), {"data": {"id": qualification_id}}
        )
    self.assertEqual(response.json["data"]["status"], "active")

    self.assertEqual(self.mongodb.submissions.get(submission_id)["status"], "active")
    self.assertNotIn("next_check", self.mongodb.qualifications.get(qualification_id))
    agreement = self.mongodb.agreements.get(framework["agreementID"])
    self.assertEqual(agreement["status"], "terminated")
    self.assertEqual(len(agreement["contracts"]), 0)


def auto_cancellation_reason(self):
    submit_submissions(self, 2)

    framework = self.mongodb.frameworks.get(self.framework_id)
    self.travel_to_framework_date(
        framework,
        dt_from_iso(framework["initialTenderPeriod"]["endDate"]) + timedelta(seconds=1),
    )
    response = self.check_chronograph()
    self.assertEqual(response.json["data"]["status"], "cancelled")

    cancellations = response.json["data"]["cancellations"]
    self.assertEqual(len(cancellations), 1)
    self.assertEqual(cancellations[0]["status"], "active")
    self.assertEqual(cancellations[0]["reasonType"], "insufficientSubmissions")
    self.assertEqual(cancellations[0]["reason"], CANCELLATION_REASONS["insufficientSubmissions"])
    self.assertNotIn("complaintPeriod", cancellations[0])
    self.assertEqual(cancellations[0]["date"], cancellations[0]["dateCreated"])
    self.assertEqual(cancellations[0]["dateModified"], cancellations[0]["dateCreated"])


def pending_cancellation_blocks_framework_patch(self):
    post_cancellation(self, status="pending")

    framework = self.mongodb.frameworks.get(self.framework_id)
    end_date = dt_from_iso(framework["initialTenderPeriod"]["endDate"]) + timedelta(days=10)
    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(self.framework_id, self.framework_token),
        {"data": {"initialTenderPeriod": {"endDate": end_date.isoformat()}}},
        status=403,
    )
    self.assertEqual(
        response.json["errors"][0]["description"],
        "Can't update framework while cancellation is pending",
    )


def pending_cancellation_blocks_changes(self):
    disclose_submissions(self)
    framework = self.mongodb.frameworks.get(self.framework_id)
    qualification_period_end = framework["qualificationPeriod"]["endDate"]
    change = post_change(self, "prolongationFramework", prolongation(framework)).json["data"]
    cancellation = post_cancellation(self, status="pending").json["data"]

    response = post_change(self, "prolongationFramework", prolongation(framework, days=200), status=403)
    self.assertEqual(response.json["errors"][0]["description"], "Forbidden because of a pending cancellation")

    response = self.app.patch_json(
        "/frameworks/{}/changes/{}?acc_token={}".format(self.framework_id, change["id"], self.framework_token),
        {"data": {"status": "cancelled"}},
        status=403,
    )
    self.assertEqual(response.json["errors"][0]["description"], "Forbidden because of a pending cancellation")

    framework = self.mongodb.frameworks.get(self.framework_id)
    self.assertEqual(framework["next_check"], cancellation["complaintPeriod"]["endDate"])

    apply_cancellation(self, cancellation)
    framework = self.mongodb.frameworks.get(self.framework_id)
    self.assertEqual(framework["status"], "cancelled")
    self.assertEqual(framework["changes"][0]["status"], "cancelled")
    self.assertEqual(framework["qualificationPeriod"]["endDate"], qualification_period_end)


def pending_cancellation_blocks_tendering_end(self):
    submit_submissions(self, 3)

    framework = self.mongodb.frameworks.get(self.framework_id)
    initial_tender_end_date = framework["initialTenderPeriod"]["endDate"]
    self.travel_to_framework_date(framework, dt_from_iso(initial_tender_end_date) - timedelta(days=2))
    cancellation = post_cancellation(self, status="pending").json["data"]

    self.travel_to_framework_date(framework, dt_from_iso(initial_tender_end_date) + timedelta(seconds=1))
    response = self.check_chronograph()
    self.assertEqual(response.json["data"]["status"], "active.tendering")

    framework = self.mongodb.frameworks.get(self.framework_id)
    self.assertEqual(framework["next_check"], cancellation["complaintPeriod"]["endDate"])

    cancellation = apply_cancellation(self, cancellation)
    self.assertEqual(cancellation["status"], "active")
    self.assertEqual(self.mongodb.frameworks.get(self.framework_id)["status"], "cancelled")


def add_cancellation_document(self):
    cancellation = post_cancellation(self).json["data"]
    url = "/frameworks/{}/cancellations/{}/documents".format(self.framework_id, cancellation["id"])
    document_data = {
        "title": "cancellation.p7s",
        "url": self.generate_docservice_url(),
        "hash": "md5:" + "0" * 32,
        "format": "application/pkcs7-signature",
    }

    response = self.app.post_json("{}?acc_token={}".format(url, self.framework_token), {"data": document_data})
    self.assertEqual(response.status, "201 Created")

    response = self.app.get("/frameworks/{}/cancellations/{}".format(self.framework_id, cancellation["id"]))
    self.assertEqual(len(response.json["data"]["documents"]), 1)
    self.assertEqual(response.json["data"]["documents"][0]["title"], "cancellation.p7s")

    cancellation = patch_cancellation(self, cancellation, "pending").json["data"]
    cancellation = apply_cancellation(self, cancellation)

    response = self.app.post_json(
        "{}?acc_token={}".format(url, self.framework_token),
        {"data": document_data},
        status=403,
    )
    self.assertEqual(
        response.json["errors"][0]["description"],
        "Can't add document in current (cancelled) framework status",
    )


def ask_and_answer_cancellation_question(self):
    cancellation = post_cancellation(self, status="pending").json["data"]
    url = "/frameworks/{}/cancellations/{}/questions".format(self.framework_id, cancellation["id"])

    response = self.app.post_json(url, {"data": test_question_data})
    self.assertEqual(response.status, "201 Created")
    question = response.json["data"]
    self.assertNotIn("answer", question)

    response = self.app.patch_json(
        "{}/{}?acc_token={}".format(url, question["id"], self.framework_token),
        {"data": {"answer": "Відповідь"}},
    )
    self.assertEqual(response.json["data"]["answer"], "Відповідь")

    response = self.app.get(url)
    self.assertEqual(len(response.json["data"]), 1)


def ask_cancellation_question_in_draft(self):
    cancellation = post_cancellation(self).json["data"]

    response = self.app.post_json(
        "/frameworks/{}/cancellations/{}/questions".format(self.framework_id, cancellation["id"]),
        {"data": test_question_data},
        status=403,
    )
    self.assertEqual(
        response.json["errors"][0]["description"],
        "Can't add question in current (draft) cancellation status",
    )
