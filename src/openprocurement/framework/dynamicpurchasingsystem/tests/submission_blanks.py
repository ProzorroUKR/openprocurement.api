from copy import deepcopy
from datetime import timedelta

from openprocurement.tender.core.procedure.utils import dt_from_iso


def submit_submission(self):
    response = self.app.post_json(
        "/submissions",
        {"data": self.initial_submission_data, "config": self.initial_submission_config},
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.json["data"]["status"], "draft")
    self.assertEqual(response.json["config"]["initialSubmission"], True)

    submission_id = response.json["data"]["id"]
    submission_token = response.json["access"]["token"]

    response = self.app.patch_json(
        "/submissions/{}?acc_token={}".format(submission_id, submission_token),
        {"data": {"status": "pending"}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["status"], "pending")


def submit_second_submission_of_tenderer(self):
    self.create_submission()
    self.activate_submission()

    self.create_submission()
    response = self.app.patch_json(
        "/submissions/{}?acc_token={}".format(self.submission_id, self.submission_token),
        {"data": {"status": "pending"}},
        status=403,
    )
    self.assertEqual(
        response.json["errors"][0]["description"],
        f"Tenderer already have active submission for framework {self.framework_id}",
    )


def submit_submission_in_draft_framework(self):
    self.create_framework()

    data = deepcopy(self.default_submission_data)
    data["frameworkID"] = self.framework_id
    response = self.app.post_json(
        "/submissions",
        {"data": data, "config": self.initial_submission_config},
        status=403,
    )
    self.assertEqual(
        response.json["errors"][0]["description"],
        "Submission cannot be add without framework period",
    )


def invalidate_submissions_on_framework_change(self):
    self.create_submission()
    submission_date = self.activate_submission().json["data"]["date"]

    response = self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(self.framework_id, self.framework_token),
        {"data": {"description": "Оновлений предмет відбору"}},
    )
    self.assertEqual(response.status, "200 OK")
    invalidation_date = response.json["data"]["enquiryPeriod"]["invalidationDate"]

    response = self.get_submission()
    self.assertEqual(response.json["data"]["status"], "invalid")
    self.assertEqual(response.json["data"]["date"], invalidation_date)

    stored_submission = self.mongodb.submissions.get(self.submission_id)
    revision = stored_submission["revisions"][-1]
    self.assertEqual(
        revision["changes"],
        [
            {"op": "replace", "path": "/status", "value": "pending"},
            {"op": "replace", "path": "/date", "value": submission_date},
        ],
    )
    self.assertNotEqual(revision["rev"], stored_submission["_rev"])

    response = self.app.patch_json(
        "/submissions/{}?acc_token={}".format(self.submission_id, self.submission_token),
        {"data": {"status": "pending"}},
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.json["data"]["status"], "pending")
    self.assertGreater(response.json["data"]["date"], invalidation_date)


def invalid_submission_after_tendering(self):
    submissions = []
    for number in range(4):
        data = deepcopy(self.default_submission_data)
        data["tenderers"][0]["identifier"]["id"] = f"{number:08d}"
        self.create_submission(data=data)
        self.activate_submission()
        submissions.append((self.submission_id, self.submission_token))

    self.app.patch_json(
        "/frameworks/{}?acc_token={}".format(self.framework_id, self.framework_token),
        {"data": {"description": "Оновлений предмет відбору"}},
    )

    invalid_submission_id, invalid_submission_token = submissions[0]
    self.assertEqual(self.mongodb.submissions.get(invalid_submission_id)["status"], "invalid")

    for submission_id, submission_token in submissions[1:]:
        response = self.app.patch_json(
            "/submissions/{}?acc_token={}".format(submission_id, submission_token),
            {"data": {"status": "pending"}},
        )
        self.assertEqual(response.json["data"]["status"], "pending")

    framework = self.mongodb.frameworks.get(self.framework_id)
    self.travel_to_framework_date(
        framework,
        dt_from_iso(framework["initialTenderPeriod"]["endDate"]) + timedelta(seconds=1),
    )
    self.assertEqual(self.check_chronograph().json["data"]["status"], "active.qualification")

    for status in ("pending", "active"):
        response = self.app.patch_json(
            "/submissions/{}?acc_token={}".format(invalid_submission_id, invalid_submission_token),
            {"data": {"status": status}},
            status=403,
        )
        self.assertEqual(
            response.json["errors"][0]["description"],
            f"Can't update submission from current (invalid) to new ({status}) status",
        )

    # the invalid submission does not block a late one of the same tenderer
    data = deepcopy(self.default_submission_data)
    data["tenderers"][0]["identifier"]["id"] = "00000000"
    self.create_submission(data=data)
    response = self.app.patch_json(
        "/submissions/{}?acc_token={}".format(self.submission_id, self.submission_token),
        {"data": {"status": "active"}},
    )
    self.assertEqual(response.json["data"]["status"], "active")
    self.assertIn("qualificationID", response.json["data"])

    self.assertEqual(self.mongodb.submissions.get(invalid_submission_id)["status"], "invalid")


def disclose_submissions(self):
    submission_ids = []
    submission_dates = {}
    for number in range(3):
        data = deepcopy(self.default_submission_data)
        data["tenderers"][0]["identifier"]["id"] = f"{number:08d}"
        self.create_submission(data=data)
        response = self.activate_submission()
        submission_ids.append(self.submission_id)
        submission_dates[self.submission_id] = response.json["data"]["date"]

    data = deepcopy(self.default_submission_data)
    data["tenderers"][0]["identifier"]["id"] = "00000009"
    self.create_submission(data=data)
    draft_submission_id = self.submission_id

    framework = self.mongodb.frameworks.get(self.framework_id)
    initial_tender_end_date = framework["initialTenderPeriod"]["endDate"]
    self.assertEqual(framework["next_check"], initial_tender_end_date)

    self.travel_to_framework_date(framework, dt_from_iso(initial_tender_end_date) + timedelta(seconds=1))
    response = self.check_chronograph()
    self.assertEqual(response.json["data"]["status"], "active.qualification")
    self.assertNotIn("next_check", self.mongodb.frameworks.get(self.framework_id))

    for submission_id in submission_ids:
        response = self.app.get("/submissions/{}".format(submission_id))
        submission = response.json["data"]
        self.assertEqual(submission["status"], "active")
        self.assertEqual(submission["datePublished"], initial_tender_end_date)
        self.assertEqual(submission["date"], initial_tender_end_date)

        response = self.app.get("/qualifications/{}".format(submission["qualificationID"]))
        qualification = response.json["data"]
        self.assertEqual(qualification["status"], "pending")
        self.assertEqual(qualification["frameworkID"], self.framework_id)
        self.assertEqual(qualification["submissionID"], submission_id)
        self.assertEqual(qualification["date"], initial_tender_end_date)

        stored_submission = self.mongodb.submissions.get(submission_id)
        revision = stored_submission["revisions"][-1]
        self.assertEqual(revision["author"], "chronograph")
        self.assertEqual(
            revision["changes"],
            [
                {"op": "replace", "path": "/status", "value": "pending"},
                {"op": "replace", "path": "/date", "value": submission_dates[submission_id]},
                {"op": "remove", "path": "/datePublished"},
                {"op": "remove", "path": "/qualificationID"},
            ],
        )
        self.assertNotEqual(revision["rev"], stored_submission["_rev"])

        stored_qualification = self.mongodb.qualifications.get(submission["qualificationID"])
        self.assertEqual(len(stored_qualification["revisions"]), 1)
        self.assertEqual(stored_qualification["revisions"][0]["author"], "chronograph")

    response = self.app.get("/frameworks/{}/submissions".format(self.framework_id))
    self.assertEqual({i["id"] for i in response.json["data"]}, set(submission_ids))

    response = self.app.get("/frameworks/{}/qualifications".format(self.framework_id))
    self.assertEqual(len(response.json["data"]), len(submission_ids))

    draft_submission = self.mongodb.submissions.get(draft_submission_id)
    self.assertEqual(draft_submission["status"], "draft")
    self.assertNotIn("qualificationID", draft_submission)


def cancel_framework_without_enough_submissions(self):
    submission_ids = []
    for number in range(2):
        data = deepcopy(self.default_submission_data)
        data["tenderers"][0]["identifier"]["id"] = f"{number:08d}"
        self.create_submission(data=data)
        self.activate_submission()
        submission_ids.append(self.submission_id)

    framework = self.mongodb.frameworks.get(self.framework_id)
    self.travel_to_framework_date(
        framework,
        dt_from_iso(framework["initialTenderPeriod"]["endDate"]) + timedelta(seconds=1),
    )
    response = self.check_chronograph()
    self.assertEqual(response.json["data"]["status"], "cancelled")
    self.assertNotIn("next_check", self.mongodb.frameworks.get(self.framework_id))

    for submission_id in submission_ids:
        response = self.app.get("/submissions/{}".format(submission_id))
        submission = response.json["data"]
        self.assertEqual(submission["status"], "pending")
        self.assertNotIn("datePublished", submission)
        self.assertNotIn("qualificationID", submission)

    response = self.app.get("/frameworks/{}/qualifications".format(self.framework_id))
    self.assertEqual(response.json["data"], [])


def cancel_framework_without_submissions(self):
    framework = self.mongodb.frameworks.get(self.framework_id)
    self.travel_to_framework_date(
        framework,
        dt_from_iso(framework["initialTenderPeriod"]["endDate"]) + timedelta(seconds=1),
    )
    response = self.check_chronograph()
    self.assertEqual(response.json["data"]["status"], "cancelled")


def submit_late_submission(self):
    for number in range(3):
        data = deepcopy(self.default_submission_data)
        data["tenderers"][0]["identifier"]["id"] = f"{number:08d}"
        self.create_submission(data=data)
        self.activate_submission()

    framework = self.mongodb.frameworks.get(self.framework_id)
    initial_tender_end_date = framework["initialTenderPeriod"]["endDate"]
    self.travel_to_framework_date(framework, dt_from_iso(initial_tender_end_date) + timedelta(seconds=1))
    self.assertEqual(self.check_chronograph().json["data"]["status"], "active.qualification")

    data = deepcopy(self.default_submission_data)
    data["tenderers"][0]["identifier"]["id"] = "00000010"
    response = self.create_submission(data=data)
    self.assertEqual(response.json["data"]["status"], "draft")
    self.assertEqual(response.json["config"]["initialSubmission"], False)

    response = self.app.patch_json(
        "/submissions/{}?acc_token={}".format(self.submission_id, self.submission_token),
        {"data": {"status": "pending"}},
        status=403,
    )
    self.assertEqual(
        response.json["errors"][0]["description"],
        "Can't update submission from current (draft) to new (pending) status",
    )

    response = self.app.patch_json(
        "/submissions/{}?acc_token={}".format(self.submission_id, self.submission_token),
        {"data": {"status": "active"}},
    )
    submission = response.json["data"]
    self.assertEqual(submission["status"], "active")
    self.assertGreater(submission["datePublished"], initial_tender_end_date)

    response = self.app.get("/qualifications/{}".format(submission["qualificationID"]))
    self.assertEqual(response.json["data"]["status"], "pending")
    self.assertEqual(response.json["data"]["submissionID"], submission["id"])
    self.assertEqual(response.json["config"]["initialSubmission"], False)


def submit_late_submission_of_disclosed_tenderer(self):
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

    data = deepcopy(self.default_submission_data)
    data["tenderers"][0]["identifier"]["id"] = "00000000"
    self.create_submission(data=data)

    response = self.app.patch_json(
        "/submissions/{}?acc_token={}".format(self.submission_id, self.submission_token),
        {"data": {"status": "active"}},
        status=403,
    )
    self.assertEqual(
        response.json["errors"][0]["description"],
        f"Tenderer already have active submission for framework {self.framework_id}",
    )


def activate_submission_before_chronograph(self):
    self.create_submission()

    framework = self.mongodb.frameworks.get(self.framework_id)
    self.travel_to_framework_date(
        framework,
        dt_from_iso(framework["initialTenderPeriod"]["endDate"]) + timedelta(seconds=1),
    )

    for status in ("pending", "active"):
        response = self.app.patch_json(
            "/submissions/{}?acc_token={}".format(self.submission_id, self.submission_token),
            {"data": {"status": status}},
            status=403,
        )
        self.assertEqual(
            response.json["errors"][0]["description"],
            f"Can't update submission from current (draft) to new ({status}) status",
        )


def submit_submission_in_cancelled_framework(self):
    framework = self.mongodb.frameworks.get(self.framework_id)
    self.travel_to_framework_date(
        framework,
        dt_from_iso(framework["initialTenderPeriod"]["endDate"]) + timedelta(seconds=1),
    )
    self.assertEqual(self.check_chronograph().json["data"]["status"], "cancelled")

    data = deepcopy(self.default_submission_data)
    data["frameworkID"] = self.framework_id
    response = self.app.post_json(
        "/submissions",
        {"data": data, "config": self.initial_submission_config},
        status=403,
    )
    self.assertEqual(
        response.json["errors"][0]["description"],
        "Can't add submission in current (cancelled) framework status",
    )

    response = self.app.get("/frameworks/{}/qualifications".format(self.framework_id))
    self.assertEqual(response.json["data"], [])
