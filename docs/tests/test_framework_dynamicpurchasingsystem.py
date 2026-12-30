import os
from copy import deepcopy
from datetime import timedelta
from unittest import mock

from openprocurement.api.constants import PERIOD_CHANGE_CAUSES, FrameworkType
from openprocurement.api.tests.base import change_auth
from openprocurement.api.utils import calculate_date, get_now
from openprocurement.framework.core.constants import CANCELLATION_REASONS
from openprocurement.framework.core.tests.base import test_question_data
from openprocurement.framework.dynamicpurchasingsystem.tests.base import (
    BaseFrameworkWebTest,
    test_framework_dps_config,
    test_framework_dps_data,
    test_framework_dps_item_data,
)
from openprocurement.tender.core.procedure.utils import dt_from_iso
from tests.base.constants import DOCS_URL
from tests.base.data import test_docs_organization
from tests.base.test import DumpsWebTestApp, MockWebTestMixin

TARGET_DIR = "docs/source/frameworks/dynamicpurchasingsystem/tutorial/"


class BaseDPSDocsTest(BaseFrameworkWebTest, MockWebTestMixin):
    AppClass = DumpsWebTestApp
    relative_to = os.path.dirname(__file__)
    initial_data = test_framework_dps_data
    initial_config = test_framework_dps_config
    initial_auth = ("Basic", ("broker", ""))
    docservice_url = DOCS_URL

    def setUp(self):
        self.setUpMock()
        self.bulk_db_now_patch = mock.patch(
            "openprocurement.framework.core.database.get_public_modified",
            lambda: get_now().timestamp(),
        )
        self.bulk_db_now_patch.start()
        super().setUp()
        self.initial_data = deepcopy(test_framework_dps_data)
        self.initial_data["qualificationPeriod"]["endDate"] = calculate_date(get_now(), timedelta(days=400)).isoformat()
        self.initial_data["initialTenderPeriod"]["endDate"] = calculate_date(get_now(), timedelta(days=35)).isoformat()
        self.initial_config = deepcopy(test_framework_dps_config)
        self.submission_tokens = {}

    def tearDown(self):
        super().tearDown()
        self.bulk_db_now_patch.stop()
        self.tearDownMock()

    def question_data(self, title, description):
        return dict(deepcopy(test_question_data), title=title, description=description)

    def submission_data(self, identifier_id):
        tenderer = deepcopy(test_docs_organization)
        tenderer["identifier"]["id"] = identifier_id
        return {
            "tenderers": [tenderer],
            "frameworkID": self.framework_id,
            "submissionType": FrameworkType.DYNAMIC_PURCHASING_SYSTEM,
        }

    def submit_submission(self, identifier_id, status="pending"):
        response = self.app.post_json(
            "/submissions",
            {"data": self.submission_data(identifier_id), "config": {"restricted": False}},
        )
        self.assertEqual(response.status, "201 Created")
        submission_id = response.json["data"]["id"]
        self.submission_tokens[submission_id] = response.json["access"]["token"]
        response = self.app.patch_json(
            "/submissions/{}?acc_token={}".format(submission_id, self.submission_tokens[submission_id]),
            {"data": {"status": status}},
        )
        self.assertEqual(response.json["data"]["status"], status)
        return submission_id

    def check_qualification_chronograph(self, qualification_id):
        with change_auth(self.app, ("Basic", ("chronograph", ""))):
            response = self.app.patch_json(
                "/qualifications/{}".format(qualification_id),
                {"data": {"id": qualification_id}},
            )
        self.assertEqual(response.status, "200 OK")
        return response

    def travel_to_framework_end_of_tendering(self):
        framework = self.mongodb.frameworks.get(self.framework_id)
        self.travel_to(dt_from_iso(framework["initialTenderPeriod"]["endDate"]) + timedelta(seconds=1))

    def disclose_submissions(self, number_of_submissions=3):
        for number in range(number_of_submissions):
            self.submit_submission("0013725{}".format(number))
        self.travel_to_framework_end_of_tendering()
        self.check_chronograph()
        response = self.app.get("/frameworks/{}/qualifications".format(self.framework_id))
        return [qualification["id"] for qualification in response.json["data"]]

    def switch_framework_to_active(self):
        for qualification_id in self.disclose_submissions():
            self.activate_qualification(qualification_id)
        framework = self.mongodb.frameworks.get(self.framework_id)
        self.assertEqual(framework["status"], "active")
        return framework

    def publish_framework(self):
        self.create_framework()
        self.activate_framework()


class DPSFrameworkResourceTest(BaseDPSDocsTest):
    def test_docs_tutorial(self):
        with open(TARGET_DIR + "create-framework.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/frameworks",
                {"data": self.initial_data, "config": self.initial_config},
            )
            self.assertEqual(response.status, "201 Created")

        self.framework_id = response.json["data"]["id"]
        self.framework_token = response.json["access"]["token"]

        with open(TARGET_DIR + "patch-framework-draft.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/frameworks/{}?acc_token={}".format(self.framework_id, self.framework_token),
                {
                    "data": {
                        "title": "Ноутбуки та монітори",
                        "description": "Закупівля комп'ютерної техніки",
                    }
                },
            )
            self.assertEqual(response.status, "200 OK")

        with open(TARGET_DIR + "upload-framework-document.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/frameworks/{}/documents?acc_token={}".format(self.framework_id, self.framework_token),
                {
                    "data": {
                        "title": "framework.doc",
                        "url": self.generate_docservice_url(),
                        "hash": "md5:" + "0" * 32,
                        "format": "application/msword",
                    }
                },
            )
            self.assertEqual(response.status, "201 Created")

        with open(TARGET_DIR + "framework-documents.http", "w") as self.app.file_obj:
            response = self.app.get(
                "/frameworks/{}/documents?acc_token={}".format(self.framework_id, self.framework_token)
            )
            self.assertEqual(response.status, "200 OK")

        with open(TARGET_DIR + "publish-framework-short-period.http", "w") as self.app.file_obj:
            self.app.patch_json(
                "/frameworks/{}?acc_token={}".format(self.framework_id, self.framework_token),
                {
                    "data": {
                        "initialTenderPeriod": {"endDate": calculate_date(get_now(), timedelta(days=20)).isoformat()},
                        "status": "active.tendering",
                    }
                },
                status=422,
            )

        with open(TARGET_DIR + "publish-framework.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/frameworks/{}?acc_token={}".format(self.framework_id, self.framework_token),
                {"data": {"status": "active.tendering"}},
            )
            self.assertEqual(response.json["data"]["status"], "active.tendering")

        with open(TARGET_DIR + "framework-listing.http", "w") as self.app.file_obj:
            response = self.app.get("/frameworks")
            self.assertEqual(len(response.json["data"]), 1)

        with open(TARGET_DIR + "register-submission.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/submissions",
                {"data": self.submission_data("00137256"), "config": {"restricted": False}},
            )
            self.assertEqual(response.status, "201 Created")

        submission_id = response.json["data"]["id"]
        submission_token = response.json["access"]["token"]
        self.submission_tokens[submission_id] = submission_token

        with open(TARGET_DIR + "upload-submission-document.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/submissions/{}/documents?acc_token={}".format(submission_id, submission_token),
                {
                    "data": {
                        "title": "submission.doc",
                        "url": self.generate_docservice_url(),
                        "hash": "md5:" + "0" * 32,
                        "format": "application/msword",
                    }
                },
            )
            self.assertEqual(response.status, "201 Created")

        with open(TARGET_DIR + "activate-submission.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/submissions/{}?acc_token={}".format(submission_id, submission_token),
                {"data": {"status": "pending"}},
            )
            self.assertEqual(response.json["data"]["status"], "pending")

        self.travel_to(get_now() + timedelta(days=1))

        with open(TARGET_DIR + "patch-framework-tendering.http", "w") as self.app.file_obj:
            item = deepcopy(test_framework_dps_item_data)
            item["description"] = "Монітори"
            response = self.app.patch_json(
                "/frameworks/{}?acc_token={}".format(self.framework_id, self.framework_token),
                {
                    "data": {
                        "description": "Закупівля комп'ютерної техніки та моніторів",
                        "items": self.initial_data["items"] + [item],
                        "initialTenderPeriod": {"endDate": calculate_date(get_now(), timedelta(days=40)).isoformat()},
                    }
                },
            )
            self.assertEqual(response.status, "200 OK")

        with open(TARGET_DIR + "get-invalidated-submission.http", "w") as self.app.file_obj:
            response = self.app.get("/submissions/{}".format(submission_id))
            self.assertEqual(response.json["data"]["status"], "invalid")

        with open(TARGET_DIR + "restore-submission.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/submissions/{}?acc_token={}".format(submission_id, submission_token),
                {"data": {"status": "pending"}},
            )
            self.assertEqual(response.json["data"]["status"], "pending")

        self.submit_submission("00137257")
        self.submit_submission("00137258")

        self.travel_to_framework_end_of_tendering()
        self.check_chronograph()

        with open(TARGET_DIR + "get-framework-active-qualification.http", "w") as self.app.file_obj:
            response = self.app.get("/frameworks/{}".format(self.framework_id))
            self.assertEqual(response.json["data"]["status"], "active.qualification")

        with open(TARGET_DIR + "get-submissions-by-framework-id.http", "w") as self.app.file_obj:
            response = self.app.get("/frameworks/{}/submissions".format(self.framework_id))
            self.assertEqual(len(response.json["data"]), 3)

        with open(TARGET_DIR + "get-qualifications-by-framework-id.http", "w") as self.app.file_obj:
            response = self.app.get("/frameworks/{}/qualifications".format(self.framework_id))
            self.assertEqual(len(response.json["data"]), 3)

        qualifications = {qualification["submissionID"]: qualification["id"] for qualification in response.json["data"]}
        qualification_id = qualifications.pop(submission_id)
        rejected_submission_id, rejected_qualification_id = qualifications.popitem()
        last_qualification_id = qualifications.popitem()[1]

        with open(TARGET_DIR + "get-qualification.http", "w") as self.app.file_obj:
            response = self.app.get("/qualifications/{}".format(qualification_id))
            self.assertEqual(response.json["data"]["status"], "pending")

        with open(TARGET_DIR + "post-qualification-milestone.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/qualifications/{}/milestones?acc_token={}".format(qualification_id, self.framework_token),
                {"data": {"code": "extensionPeriod", "description": "Необхідні додаткові документи"}},
            )
            self.assertEqual(response.status, "201 Created")

        with open(TARGET_DIR + "register-late-submission.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/submissions",
                {"data": self.submission_data("00137259"), "config": {"restricted": False}},
            )
            self.assertEqual(response.json["config"]["initialSubmission"], False)

        late_submission_id = response.json["data"]["id"]
        late_submission_token = response.json["access"]["token"]

        with open(TARGET_DIR + "activate-late-submission.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/submissions/{}?acc_token={}".format(late_submission_id, late_submission_token),
                {"data": {"status": "active"}},
            )
            self.assertEqual(response.json["data"]["status"], "active")

        with open(TARGET_DIR + "qualification-sign-document-required.http", "w") as self.app.file_obj:
            self.app.patch_json(
                "/qualifications/{}?acc_token={}".format(qualification_id, self.framework_token),
                {"data": {"status": "active"}},
                status=422,
            )

        with open(TARGET_DIR + "upload-qualification-document.http", "w") as self.app.file_obj:
            response = self.app.post_json(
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
            self.assertEqual(response.status, "201 Created")

        with open(TARGET_DIR + "activate-qualification.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/qualifications/{}?acc_token={}".format(qualification_id, self.framework_token),
                {"data": {"status": "active"}},
            )
            self.assertEqual(response.json["data"]["status"], "active")

        complaint_period_end_date = response.json["data"]["complaintPeriod"]["endDate"]

        with open(TARGET_DIR + "ask-qualification-question.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/qualifications/{}/questions".format(qualification_id),
                {
                    "data": self.question_data(
                        "Включення постачальника",
                        "Просимо оприлюднити підстави включення постачальника до системи",
                    )
                },
            )
            self.assertEqual(response.status, "201 Created")

        question_id = response.json["data"]["id"]

        with open(TARGET_DIR + "answer-qualification-question.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/qualifications/{}/questions/{}?acc_token={}".format(
                    qualification_id, question_id, self.framework_token
                ),
                {"data": {"answer": "Заявка відповідає умовам відбору"}},
            )
            self.assertEqual(response.status, "200 OK")

        self.app.post_json(
            "/qualifications/{}/documents?acc_token={}".format(rejected_qualification_id, self.framework_token),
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

        with open(TARGET_DIR + "reject-qualification.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/qualifications/{}?acc_token={}".format(rejected_qualification_id, self.framework_token),
                {"data": {"status": "unsuccessful"}},
            )
            self.assertEqual(response.json["data"]["status"], "unsuccessful")

        with open(TARGET_DIR + "ask-rejection-question.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/qualifications/{}/questions?acc_token={}".format(
                    rejected_qualification_id, self.submission_tokens[rejected_submission_id]
                ),
                {
                    "data": self.question_data(
                        "Відхилення заявки",
                        "Просимо обґрунтувати відхилення заявки",
                    )
                },
            )
            self.assertEqual(response.status, "201 Created")

        rejection_question_id = response.json["data"]["id"]

        self.app.patch_json(
            "/qualifications/{}/questions/{}?acc_token={}".format(
                rejected_qualification_id, rejection_question_id, self.framework_token
            ),
            {"data": {"answer": "Заявка не відповідає умовам відбору"}},
        )

        self.activate_qualification(last_qualification_id)

        with open(TARGET_DIR + "get-framework-active.http", "w") as self.app.file_obj:
            response = self.app.get("/frameworks/{}".format(self.framework_id))
            self.assertEqual(response.json["data"]["status"], "active")

        agreement_id = response.json["data"]["agreementID"]

        with open(TARGET_DIR + "get-agreement.http", "w") as self.app.file_obj:
            response = self.app.get("/agreements/{}".format(agreement_id))
            self.assertEqual(response.json["data"]["status"], "active")

        self.travel_to(dt_from_iso(complaint_period_end_date) + timedelta(seconds=1))
        self.check_qualification_chronograph(qualification_id)

        with open(TARGET_DIR + "get-complete-submission.http", "w") as self.app.file_obj:
            response = self.app.get("/submissions/{}".format(submission_id))
            self.assertEqual(response.json["data"]["status"], "complete")

        with open(TARGET_DIR + "get-agreement-with-contract.http", "w") as self.app.file_obj:
            response = self.app.get("/agreements/{}".format(agreement_id))
            self.assertEqual(len(response.json["data"]["contracts"]), 1)

        framework = self.mongodb.frameworks.get(self.framework_id)
        self.travel_to(dt_from_iso(framework["qualificationPeriod"]["endDate"]) + timedelta(seconds=1))
        self.check_chronograph()

        with open(TARGET_DIR + "get-framework-complete.http", "w") as self.app.file_obj:
            response = self.app.get("/frameworks/{}".format(self.framework_id))
            self.assertEqual(response.json["data"]["status"], "complete")


class DPSFrameworkChangeTest(BaseDPSDocsTest):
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

    def apply_change(self, change):
        self.travel_to(dt_from_iso(change["complaintPeriod"]["endDate"]) + timedelta(seconds=1))
        self.check_chronograph()

    def test_docs_changes(self):
        self.publish_framework()
        framework = self.switch_framework_to_active()
        qualification_period_end_date = framework["qualificationPeriod"]["endDate"]

        with open(TARGET_DIR + "create-change.http", "w") as self.app.file_obj:
            response = self.post_change(
                "prolongationFramework",
                {
                    "qualificationPeriod": {
                        "endDate": (dt_from_iso(qualification_period_end_date) + timedelta(days=100)).isoformat()
                    }
                },
            )
            self.assertEqual(response.json["data"]["status"], "pending")

        change = response.json["data"]

        with open(TARGET_DIR + "upload-change-document.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/frameworks/{}/changes/{}/documents?acc_token={}".format(
                    self.framework_id, change["id"], self.framework_token
                ),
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

        with open(TARGET_DIR + "ask-change-question.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/frameworks/{}/changes/{}/questions".format(self.framework_id, change["id"]),
                {
                    "data": self.question_data(
                        "Продовження строку",
                        "Чи поширюється продовження строку на вже подані заявки?",
                    )
                },
            )
            self.assertEqual(response.status, "201 Created")

        question_id = response.json["data"]["id"]

        with open(TARGET_DIR + "answer-change-question.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/frameworks/{}/changes/{}/questions/{}?acc_token={}".format(
                    self.framework_id, change["id"], question_id, self.framework_token
                ),
                {"data": {"answer": "Строк продовжено через потребу замовників"}},
            )
            self.assertEqual(response.status, "200 OK")

        self.apply_change(change)

        with open(TARGET_DIR + "get-change.http", "w") as self.app.file_obj:
            response = self.app.get("/frameworks/{}/changes/{}".format(self.framework_id, change["id"]))
            self.assertEqual(response.json["data"]["status"], "active")

        with open(TARGET_DIR + "get-framework-after-change.http", "w") as self.app.file_obj:
            response = self.app.get("/frameworks/{}".format(self.framework_id))
            self.assertGreater(response.json["data"]["qualificationPeriod"]["endDate"], qualification_period_end_date)

        item = deepcopy(test_framework_dps_item_data)
        item["description"] = "Монітори"

        with open(TARGET_DIR + "create-change-add-categories.http", "w") as self.app.file_obj:
            response = self.post_change("addCategoriesFramework", {"items": [item]})
            self.assertEqual(response.json["data"]["status"], "pending")

        self.apply_change(response.json["data"])

        with open(TARGET_DIR + "get-framework-with-added-item.http", "w") as self.app.file_obj:
            response = self.app.get("/frameworks/{}".format(self.framework_id))
            self.assertEqual(len(response.json["data"]["items"]), 2)

        removed_item = dict(response.json["data"]["items"][0], active=False)

        with open(TARGET_DIR + "create-change-remove-categories.http", "w") as self.app.file_obj:
            response = self.post_change("removeCategoriesFramework", {"items": [removed_item]})
            self.assertEqual(response.json["data"]["status"], "pending")

        self.apply_change(response.json["data"])

        with open(TARGET_DIR + "get-framework-with-removed-item.http", "w") as self.app.file_obj:
            response = self.app.get("/frameworks/{}".format(self.framework_id))
            self.assertIs(response.json["data"]["items"][0]["active"], False)

        framework = self.mongodb.frameworks.get(self.framework_id)
        change = self.post_change(
            "prolongationFramework",
            {
                "qualificationPeriod": {
                    "endDate": (
                        dt_from_iso(framework["qualificationPeriod"]["endDate"]) + timedelta(days=50)
                    ).isoformat()
                }
            },
        ).json["data"]

        with open(TARGET_DIR + "cancel-change.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/frameworks/{}/changes/{}?acc_token={}".format(self.framework_id, change["id"], self.framework_token),
                {"data": {"status": "cancelled"}},
            )
            self.assertEqual(response.json["data"]["status"], "cancelled")

        with open(TARGET_DIR + "changes-listing.http", "w") as self.app.file_obj:
            response = self.app.get("/frameworks/{}/changes".format(self.framework_id))
            self.assertEqual(len(response.json["data"]), 4)


class DPSFrameworkCancellationTest(BaseDPSDocsTest):
    def post_cancellation(self, reason_type="noDemand"):
        return self.app.post_json(
            "/frameworks/{}/cancellations?acc_token={}".format(self.framework_id, self.framework_token),
            {"data": {"reason": CANCELLATION_REASONS[reason_type], "reasonType": reason_type}},
        )

    def test_docs_cancellation(self):
        self.publish_framework()
        for number in range(3):
            self.submit_submission("0013725{}".format(number))

        with open(TARGET_DIR + "create-cancellation.http", "w") as self.app.file_obj:
            response = self.post_cancellation()
            self.assertEqual(response.json["data"]["status"], "draft")

        cancellation = response.json["data"]

        with open(TARGET_DIR + "upload-cancellation-document.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/frameworks/{}/cancellations/{}/documents?acc_token={}".format(
                    self.framework_id, cancellation["id"], self.framework_token
                ),
                {
                    "data": {
                        "title": "cancellation.p7s",
                        "url": self.generate_docservice_url(),
                        "hash": "md5:" + "0" * 32,
                        "format": "application/pkcs7-signature",
                    }
                },
            )
            self.assertEqual(response.status, "201 Created")

        with open(TARGET_DIR + "activate-cancellation.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/frameworks/{}/cancellations/{}?acc_token={}".format(
                    self.framework_id, cancellation["id"], self.framework_token
                ),
                {"data": {"status": "pending"}},
            )
            self.assertEqual(response.json["data"]["status"], "pending")

        cancellation = response.json["data"]

        with open(TARGET_DIR + "ask-cancellation-question.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/frameworks/{}/cancellations/{}/questions".format(self.framework_id, cancellation["id"]),
                {
                    "data": self.question_data(
                        "Підстава відміни",
                        "Просимо пояснити, чому відбір відміняється",
                    )
                },
            )
            self.assertEqual(response.status, "201 Created")

        question_id = response.json["data"]["id"]

        with open(TARGET_DIR + "answer-cancellation-question.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                "/frameworks/{}/cancellations/{}/questions/{}?acc_token={}".format(
                    self.framework_id, cancellation["id"], question_id, self.framework_token
                ),
                {"data": {"answer": "Потреба в закупівлі відпала"}},
            )
            self.assertEqual(response.status, "200 OK")

        with open(TARGET_DIR + "patch-framework-with-pending-cancellation.http", "w") as self.app.file_obj:
            self.app.patch_json(
                "/frameworks/{}?acc_token={}".format(self.framework_id, self.framework_token),
                {"data": {"description": "Оновлений предмет відбору"}},
                status=403,
            )

        self.travel_to(dt_from_iso(cancellation["complaintPeriod"]["endDate"]) + timedelta(seconds=1))
        self.check_chronograph()

        with open(TARGET_DIR + "get-cancellation.http", "w") as self.app.file_obj:
            response = self.app.get("/frameworks/{}/cancellations/{}".format(self.framework_id, cancellation["id"]))
            self.assertEqual(response.json["data"]["status"], "active")

        with open(TARGET_DIR + "get-framework-cancelled.http", "w") as self.app.file_obj:
            response = self.app.get("/frameworks/{}".format(self.framework_id))
            self.assertEqual(response.json["data"]["status"], "cancelled")

    def test_docs_auto_cancellation(self):
        self.publish_framework()
        for number in range(2):
            self.submit_submission("0013725{}".format(number))

        self.travel_to_framework_end_of_tendering()
        self.check_chronograph()

        with open(TARGET_DIR + "get-framework-auto-cancelled.http", "w") as self.app.file_obj:
            response = self.app.get("/frameworks/{}".format(self.framework_id))
            self.assertEqual(response.json["data"]["status"], "cancelled")
            self.assertEqual(response.json["data"]["cancellations"][0]["reasonType"], "insufficientSubmissions")
