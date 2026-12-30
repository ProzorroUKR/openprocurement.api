from copy import deepcopy
from datetime import timedelta

from openprocurement.api.tests.base import change_auth
from openprocurement.api.utils import calculate_full_date
from openprocurement.framework.core.tests.base import test_question_data
from openprocurement.framework.core.utils import calculate_framework_full_date
from openprocurement.tender.core.procedure.utils import dt_from_iso


def disclose_submissions(self):
    for number in range(3):
        data = deepcopy(self.default_submission_data)
        data["tenderers"][0]["identifier"]["id"] = f"{number:08d}"
        self.create_submission(data=data)
        self.activate_submission()

    framework = self.mongodb.frameworks.get(self.framework_id)
    self.travel_to_framework_date(
        framework,
        dt_from_iso(framework["initialTenderPeriod"]["endDate"]) + timedelta(seconds=1),
    )
    self.check_chronograph()

    response = self.app.get("/frameworks/{}/qualifications".format(self.framework_id))
    return [i["id"] for i in response.json["data"]]


def qualification_period(self):
    qualification_ids = disclose_submissions(self)

    framework = self.mongodb.frameworks.get(self.framework_id)
    for qualification_id in qualification_ids:
        response = self.app.get("/qualifications/{}".format(qualification_id))
        qualification = response.json["data"]
        self.assertEqual(response.json["config"]["initialSubmission"], True)
        self.assertEqual(qualification["period"]["startDate"], qualification["date"])
        self.assertEqual(
            qualification["period"]["endDate"],
            calculate_framework_full_date(
                dt_from_iso(qualification["date"]),
                timedelta(days=20),
                framework=framework,
                working_days=True,
                ceil=True,
            ).isoformat(),
        )


def extend_qualification_period(self):
    qualification_id = disclose_submissions(self)[0]

    response = self.app.get("/qualifications/{}".format(qualification_id))
    qualification = response.json["data"]
    period_end_date = qualification["period"]["endDate"]

    response = self.app.post_json(
        "/qualifications/{}/milestones?acc_token={}".format(qualification_id, self.framework_token),
        {"data": {"code": "extensionPeriod", "description": "Потрібні додаткові документи"}},
    )
    self.assertEqual(response.status, "201 Created")
    milestone = response.json["data"]
    self.assertEqual(milestone["code"], "extensionPeriod")
    self.assertEqual(milestone["description"], "Потрібні додаткові документи")

    framework = self.mongodb.frameworks.get(self.framework_id)
    extended_end_date = calculate_framework_full_date(
        dt_from_iso(qualification["period"]["startDate"]),
        timedelta(days=30),
        framework=framework,
        working_days=True,
        ceil=True,
    ).isoformat()
    self.assertEqual(milestone["dueDate"], extended_end_date)
    self.assertGreater(extended_end_date, period_end_date)

    response = self.app.get("/qualifications/{}".format(qualification_id))
    self.assertEqual(response.json["data"]["period"]["endDate"], extended_end_date)

    response = self.app.get("/qualifications/{}/milestones".format(qualification_id))
    self.assertEqual(len(response.json["data"]), 1)
    self.assertEqual(response.json["data"][0]["id"], milestone["id"])

    response = self.app.get("/qualifications/{}/milestones/{}".format(qualification_id, milestone["id"]))
    self.assertEqual(response.json["data"]["id"], milestone["id"])


def extend_qualification_period_twice(self):
    qualification_id = disclose_submissions(self)[0]

    data = {"code": "extensionPeriod", "description": "Потрібні додаткові документи"}
    response = self.app.post_json(
        "/qualifications/{}/milestones?acc_token={}".format(qualification_id, self.framework_token),
        {"data": data},
    )
    self.assertEqual(response.status, "201 Created")

    response = self.app.post_json(
        "/qualifications/{}/milestones?acc_token={}".format(qualification_id, self.framework_token),
        {"data": data},
        status=422,
    )
    self.assertEqual(
        response.json["errors"][0]["description"],
        [{"milestones": ["There can be only one 'extensionPeriod' milestone"]}],
    )


def complete_submission_after_complaint_period(self):
    qualification_ids = disclose_submissions(self)
    qualification_id = qualification_ids[0]

    response = self.app.get("/qualifications/{}".format(qualification_id))
    submission_id = response.json["data"]["submissionID"]

    response = self.activate_qualification(qualification_id)
    qualification = response.json["data"]
    self.assertEqual(qualification["status"], "active")

    complaint_period_end_date = qualification["complaintPeriod"]["endDate"]
    self.assertEqual(
        complaint_period_end_date,
        calculate_full_date(
            dt_from_iso(qualification["complaintPeriod"]["startDate"]),
            timedelta(days=10),
            working_days=False,
            ceil=True,
        ).isoformat(),
    )
    self.assertEqual(self.mongodb.qualifications.get(qualification_id)["next_check"], complaint_period_end_date)

    response = self.app.get("/submissions/{}".format(submission_id))
    self.assertEqual(response.json["data"]["status"], "active")

    framework = self.mongodb.frameworks.get(self.framework_id)
    agreement = self.mongodb.agreements.get(framework["agreementID"])
    self.assertEqual(agreement["status"], "active")
    self.assertEqual(agreement["contracts"], [])

    self.travel_to_framework_date(framework, dt_from_iso(complaint_period_end_date) + timedelta(seconds=1))

    with change_auth(self.app, ("Basic", ("chronograph", ""))):
        response = self.app.patch_json(
            "/qualifications/{}".format(qualification_id),
            {"data": {"id": qualification_id}},
        )
    self.assertEqual(response.status, "200 OK")

    response = self.app.get("/submissions/{}".format(submission_id))
    self.assertEqual(response.json["data"]["status"], "complete")
    self.assertNotIn("next_check", self.mongodb.qualifications.get(qualification_id))

    agreement = self.mongodb.agreements.get(framework["agreementID"])
    self.assertEqual(len(agreement["contracts"]), 1)
    contract = agreement["contracts"][0]
    self.assertEqual(contract["status"], "active")
    self.assertEqual(contract["qualificationID"], qualification_id)
    self.assertEqual(contract["submissionID"], submission_id)


def cancel_qualification_decision(self):
    qualification_id = disclose_submissions(self)[0]

    response = self.app.get("/qualifications/{}".format(qualification_id))
    submission_id = response.json["data"]["submissionID"]

    response = self.activate_qualification(qualification_id)
    complaint_period_end_date = response.json["data"]["complaintPeriod"]["endDate"]

    response = self.app.patch_json(
        "/qualifications/{}?acc_token={}".format(qualification_id, self.framework_token),
        {"data": {"status": "cancelled"}},
    )
    cancelled = response.json["data"]
    self.assertEqual(cancelled["status"], "cancelled")
    self.assertEqual(cancelled["complaintPeriod"]["endDate"], cancelled["date"])
    self.assertLess(cancelled["complaintPeriod"]["endDate"], complaint_period_end_date)
    self.assertNotIn("next_check", self.mongodb.qualifications.get(qualification_id))

    response = self.app.get("/submissions/{}".format(submission_id))
    submission = response.json["data"]
    self.assertEqual(submission["status"], "active")
    self.assertNotEqual(submission["qualificationID"], qualification_id)

    response = self.app.get("/qualifications/{}".format(submission["qualificationID"]))
    qualification = response.json["data"]
    self.assertEqual(qualification["status"], "pending")
    self.assertEqual(qualification["submissionID"], submission_id)
    self.assertNotIn("complaintPeriod", qualification)
    self.assertEqual(
        self.mongodb.qualifications.get(qualification["id"])["next_check"],
        qualification["period"]["endDate"],
    )

    response = self.app.patch_json(
        "/qualifications/{}?acc_token={}".format(qualification_id, self.framework_token),
        {"data": {"status": "pending"}},
        status=403,
    )
    self.assertEqual(
        response.json["errors"][0]["description"],
        "Can't update qualification in current (cancelled) status",
    )


def cancel_qualification_decision_after_contract(self):
    qualification_id = disclose_submissions(self)[0]

    response = self.activate_qualification(qualification_id)
    complaint_period_end_date = response.json["data"]["complaintPeriod"]["endDate"]

    framework = self.mongodb.frameworks.get(self.framework_id)
    self.travel_to_framework_date(framework, dt_from_iso(complaint_period_end_date) + timedelta(seconds=1))
    with change_auth(self.app, ("Basic", ("chronograph", ""))):
        self.app.patch_json(
            "/qualifications/{}".format(qualification_id),
            {"data": {"id": qualification_id}},
        )

    response = self.app.patch_json(
        "/qualifications/{}?acc_token={}".format(qualification_id, self.framework_token),
        {"data": {"status": "cancelled"}},
        status=403,
    )
    self.assertEqual(
        response.json["errors"][0]["description"],
        "Can't cancel qualification of submission in current (complete) status",
    )


def cancel_pending_qualification(self):
    qualification_id = disclose_submissions(self)[0]

    response = self.app.patch_json(
        "/qualifications/{}?acc_token={}".format(qualification_id, self.framework_token),
        {"data": {"status": "cancelled"}},
        status=403,
    )
    self.assertEqual(
        response.json["errors"][0]["description"],
        "Can't update qualification from current (pending) to new (cancelled) status",
    )


def framework_active_after_last_decision(self):
    qualification_ids = disclose_submissions(self)

    for qualification_id in qualification_ids[:-1]:
        self.activate_qualification(qualification_id)
        framework = self.mongodb.frameworks.get(self.framework_id)
        self.assertEqual(framework["status"], "active.qualification")
        self.assertNotIn("next_check", framework)

    response = self.app.post_json(
        "/qualifications/{}/documents?acc_token={}".format(qualification_ids[-1], self.framework_token),
        {
            "data": {
                "title": "sign.p7s",
                "url": self.generate_docservice_url(),
                "hash": "md5:" + "0" * 32,
                "format": "application/pkcs7-signature",
                "documentType": "evaluationReports",
            }
        },
    )
    self.assertEqual(response.status, "201 Created")

    response = self.app.patch_json(
        "/qualifications/{}?acc_token={}".format(qualification_ids[-1], self.framework_token),
        {"data": {"status": "unsuccessful"}},
    )
    self.assertEqual(response.json["data"]["status"], "unsuccessful")

    framework = self.mongodb.frameworks.get(self.framework_id)
    self.assertEqual(framework["status"], "active")
    self.assertEqual(framework["next_check"], framework["qualificationPeriod"]["endDate"])

    self.travel_to_framework_date(
        framework,
        dt_from_iso(framework["qualificationPeriod"]["endDate"]) + timedelta(seconds=1),
    )
    response = self.check_chronograph()
    self.assertEqual(response.json["data"]["status"], "complete")


def complaint_period_without_decision(self):
    qualification_id = disclose_submissions(self)[0]

    response = self.app.get("/qualifications/{}".format(qualification_id))
    qualification = response.json["data"]
    period_end_date = qualification["period"]["endDate"]
    submission_id = qualification["submissionID"]
    self.assertNotIn("complaintPeriod", qualification)
    self.assertEqual(self.mongodb.qualifications.get(qualification_id)["next_check"], period_end_date)

    framework = self.mongodb.frameworks.get(self.framework_id)
    self.travel_to_framework_date(framework, dt_from_iso(period_end_date) + timedelta(seconds=1))

    with change_auth(self.app, ("Basic", ("chronograph", ""))):
        response = self.app.patch_json(
            "/qualifications/{}".format(qualification_id),
            {"data": {"id": qualification_id}},
        )
    qualification = response.json["data"]
    self.assertEqual(qualification["status"], "pending")
    self.assertEqual(qualification["complaintPeriod"]["startDate"], period_end_date)
    self.assertEqual(
        qualification["complaintPeriod"]["endDate"],
        calculate_full_date(
            dt_from_iso(period_end_date), timedelta(days=10), working_days=False, ceil=True
        ).isoformat(),
    )
    self.assertNotIn("next_check", self.mongodb.qualifications.get(qualification_id))

    response = self.activate_qualification(qualification_id)
    qualification = response.json["data"]
    self.assertEqual(qualification["status"], "active")
    self.assertEqual(qualification["complaintPeriod"]["startDate"], qualification["date"])
    self.assertGreater(qualification["complaintPeriod"]["endDate"], period_end_date)
    self.assertEqual(
        self.mongodb.qualifications.get(qualification_id)["next_check"],
        qualification["complaintPeriod"]["endDate"],
    )

    self.assertEqual(self.mongodb.submissions.get(submission_id)["status"], "active")


def extend_qualification_period_invalid(self):
    qualification_id = disclose_submissions(self)[0]

    response = self.app.post_json(
        "/qualifications/{}/milestones?acc_token={}".format(qualification_id, self.framework_token),
        {"data": {"code": "extensionPeriod"}},
        status=422,
    )
    self.assertEqual(
        response.json["errors"],
        [
            {
                "location": "body",
                "name": "description",
                "description": ["This field is required."],
            }
        ],
    )

    response = self.app.post_json(
        "/qualifications/{}/milestones?acc_token={}".format(qualification_id, self.framework_token),
        {"data": {"code": "24h", "description": "Нема такого коду"}},
        status=422,
    )
    self.assertEqual(response.json["errors"][0]["name"], "code")

    response = self.app.post_json(
        "/qualifications/{}/milestones".format(qualification_id),
        {"data": {"code": "extensionPeriod", "description": "Не власник відбору"}},
        status=403,
    )
    self.assertEqual(response.json["errors"][0]["description"], "Forbidden")


def get_submission_token(self, qualification_id):
    qualification = self.mongodb.qualifications.get(qualification_id)
    return self.mongodb.submissions.get(qualification["submissionID"])["owner_token"]


def reject_qualification(self, qualification_id):
    self.app.post_json(
        "/qualifications/{}/documents?acc_token={}".format(qualification_id, self.framework_token),
        {
            "data": {
                "title": "sign.p7s",
                "url": self.generate_docservice_url(),
                "hash": "md5:" + "0" * 32,
                "format": "application/pkcs7-signature",
                "documentType": "evaluationReports",
            }
        },
    )
    return self.app.patch_json(
        "/qualifications/{}?acc_token={}".format(qualification_id, self.framework_token),
        {"data": {"status": "unsuccessful"}},
    )


def ask_question_about_own_rejection(self):
    qualification_id = disclose_submissions(self)[0]
    submission_token = get_submission_token(self, qualification_id)
    reject_qualification(self, qualification_id)
    url = "/qualifications/{}/questions".format(qualification_id)

    response = self.app.post_json(url, {"data": test_question_data}, status=403)
    self.assertEqual(response.json["errors"][0]["description"], "Forbidden")

    response = self.app.post_json("{}?acc_token={}".format(url, submission_token), {"data": test_question_data})
    self.assertEqual(response.status, "201 Created")
    question = response.json["data"]
    self.assertNotIn("answer", question)
    self.assertNotIn("name", question["author"])
    self.assertIn("hash", question["author"])

    response = self.app.patch_json(
        "{}/{}?acc_token={}".format(url, question["id"], self.framework_token),
        {"data": {"answer": "Відповідь"}},
    )
    self.assertEqual(response.json["data"]["answer"], "Відповідь")
    self.assertIn("dateAnswered", response.json["data"])

    response = self.app.get("/qualifications/{}".format(qualification_id))
    self.assertEqual(len(response.json["data"]["questions"]), 1)


def ask_question_about_competitor_inclusion(self):
    qualification_id = disclose_submissions(self)[0]
    submission_token = get_submission_token(self, qualification_id)
    self.activate_qualification(qualification_id)
    url = "/qualifications/{}/questions".format(qualification_id)

    response = self.app.post_json(
        "{}?acc_token={}".format(url, submission_token),
        {"data": test_question_data},
        status=403,
    )
    self.assertEqual(
        response.json["errors"][0]["description"],
        "Submission owner can't add question to own active qualification",
    )

    response = self.app.post_json(url, {"data": test_question_data})
    self.assertEqual(response.status, "201 Created")


def ask_question_about_inaction(self):
    qualification_id = disclose_submissions(self)[0]
    submission_token = get_submission_token(self, qualification_id)
    url = "/qualifications/{}/questions".format(qualification_id)

    response = self.app.post_json(
        "{}?acc_token={}".format(url, submission_token),
        {"data": test_question_data},
        status=403,
    )
    self.assertEqual(
        response.json["errors"][0]["description"],
        "Can't add question before the end of qualification period",
    )

    qualification = self.mongodb.qualifications.get(qualification_id)
    framework = self.mongodb.frameworks.get(self.framework_id)
    self.travel_to_framework_date(framework, dt_from_iso(qualification["period"]["endDate"]) + timedelta(seconds=1))

    response = self.app.post_json(url, {"data": test_question_data}, status=403)
    self.assertEqual(response.json["errors"][0]["description"], "Forbidden")

    response = self.app.post_json("{}?acc_token={}".format(url, submission_token), {"data": test_question_data})
    self.assertEqual(response.status, "201 Created")


def complete_submission_with_unanswered_question(self):
    qualification_id = disclose_submissions(self)[0]
    url = "/qualifications/{}/questions".format(qualification_id)

    response = self.activate_qualification(qualification_id)
    submission_id = response.json["data"]["submissionID"]
    complaint_period_end_date = response.json["data"]["complaintPeriod"]["endDate"]
    self.assertEqual(self.mongodb.qualifications.get(qualification_id)["next_check"], complaint_period_end_date)

    question = self.app.post_json(url, {"data": test_question_data}).json["data"]

    # the qualification waits for the answer, not for a date
    qualification = self.mongodb.qualifications.get(qualification_id)
    self.assertNotIn("next_check", qualification)

    framework = self.mongodb.frameworks.get(self.framework_id)
    self.travel_to_framework_date(framework, dt_from_iso(complaint_period_end_date) + timedelta(seconds=1))
    self.assertEqual(self.mongodb.submissions.get(submission_id)["status"], "active")

    self.app.patch_json(
        "{}/{}?acc_token={}".format(url, question["id"], self.framework_token),
        {"data": {"answer": "Відповідь"}},
    )
    qualification = self.mongodb.qualifications.get(qualification_id)
    self.assertEqual(qualification["next_check"], complaint_period_end_date)

    with change_auth(self.app, ("Basic", ("chronograph", ""))):
        response = self.app.patch_json(
            "/qualifications/{}".format(qualification_id),
            {"data": {"id": qualification_id}},
        )
    self.assertEqual(response.status, "200 OK")

    response = self.app.get("/submissions/{}".format(submission_id))
    self.assertEqual(response.json["data"]["status"], "complete")

    agreement = self.mongodb.agreements.get(framework["agreementID"])
    self.assertEqual(len(agreement["contracts"]), 1)


def ask_qualification_question_after_decision(self):
    qualification_id = disclose_submissions(self)[0]
    self.activate_qualification(qualification_id)

    response = self.app.post_json(
        "/qualifications/{}/questions".format(qualification_id),
        {"data": test_question_data},
        status=403,
    )
    self.assertEqual(
        response.json["errors"][0]["description"],
        "Can't add question in current (active) qualification status",
    )
