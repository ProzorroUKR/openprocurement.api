import os
from copy import deepcopy
from datetime import timedelta
from unittest.mock import patch

from openprocurement.api.constants import FrameworkType
from openprocurement.api.utils import calculate_date, get_now
from openprocurement.framework.core.tests.base import (
    BaseFrameworkCoreWebTest,
    test_question_data,
)
from openprocurement.framework.defensepurchasingsystem.tests.base import (
    test_framework_defense_config,
    test_framework_defense_data,
)
from tests.base.constants import DOCS_URL
from tests.base.test import DumpsWebTestApp, MockWebTestMixin

TARGET_DIR_QUESTIONS = "docs/source/frameworks/basic-actions/http/questions/"
TARGET_DIR_TIME_OFFSET = "docs/source/frameworks/basic-actions/http/time-offset/"

test_framework_defense_data = deepcopy(test_framework_defense_data)
test_framework_defense_config = deepcopy(test_framework_defense_config)


class QuestionsFrameworkOpenResourceTest(BaseFrameworkCoreWebTest, MockWebTestMixin):
    AppClass = DumpsWebTestApp
    relative_to = os.path.dirname(__file__)
    initial_data = test_framework_defense_data
    initial_config = test_framework_defense_config
    framework_type = FrameworkType.DEFENSE_PURCHASING_SYSTEM
    freezing_datetime = "2023-01-01T00:00:00+02:00"
    docservice_url = DOCS_URL

    def setUp(self):
        self.setUpMock()
        super().setUp()

    def tearDown(self):
        super().tearDown()
        self.tearDownMock()

    def test_docs(self):
        self.app.authorization = ("Basic", ("broker", ""))

        # empty frameworks listing
        data = deepcopy(self.initial_data)
        data["qualificationPeriod"]["endDate"] = calculate_date(get_now(), timedelta(days=400)).isoformat()
        response = self.app.get("/frameworks")
        self.assertEqual(response.json["data"], [])

        # create frameworks
        self.create_framework(data=data)
        self.activate_framework()

        with open(TARGET_DIR_QUESTIONS + "get-framework.http", "w") as self.app.file_obj:
            response = self.app.get("/frameworks/{}".format(self.framework_id))
            self.assertEqual(response.status, "200 OK")

        # Questions

        with open(TARGET_DIR_QUESTIONS + "ask-question.http", "w") as self.app.file_obj:
            response = self.app.post_json(f"/frameworks/{self.framework_id}/questions", {"data": test_question_data})
            self.assertEqual(response.status, "201 Created")
            question = response.json["data"]

        with open(TARGET_DIR_QUESTIONS + "get-question.http", "w") as self.app.file_obj:
            response = self.app.get(
                f"/frameworks/{self.framework_id}/questions/{question['id']}?acc_token={self.framework_token}",
            )
            self.assertEqual(response.status, "200 OK")

        with open(TARGET_DIR_QUESTIONS + "answer-question.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                f"/frameworks/{self.framework_id}/questions/{question['id']}?acc_token={self.framework_token}",
                {"data": {"answer": "Таблицю додано в файлі"}},
            )
            self.assertEqual(response.status, "200 OK")

        with open(TARGET_DIR_QUESTIONS + "answer-question-invalid.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                f"/frameworks/{self.framework_id}/questions/{question['id']}",
                {"data": {"answer": "Таблицю додано в файлі"}},
                status=403,
            )
            self.assertEqual(response.status, "403 Forbidden")

        with open(TARGET_DIR_QUESTIONS + "list-questions.http", "w") as self.app.file_obj:
            response = self.app.get(f"/frameworks/{self.framework_id}/questions")
            self.assertEqual(response.status, "200 OK")

        with open(TARGET_DIR_QUESTIONS + "get-answer.http", "w") as self.app.file_obj:
            response = self.app.get(f"/frameworks/{self.framework_id}/questions/{question['id']}")
            self.assertEqual(response.status, "200 OK")

        # Speed up time
        self.tick(delta=timedelta(days=14))

        with open(TARGET_DIR_QUESTIONS + "ask-question-invalid.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                f"/frameworks/{self.framework_id}/questions",
                {"data": test_question_data},
                status=403,
            )
            self.assertEqual(response.status, "403 Forbidden")
            self.assertIn(
                "Question can be add only during the enquiry period",
                response.json["errors"][0]["description"],
            )

        self.tick_delta = None
        self.tick(delta=timedelta(days=5))  # after enquiryPeriod.clarificationsUntil pass
        with open(TARGET_DIR_QUESTIONS + "answer-question-after-clarifications-until.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                f"/frameworks/{self.framework_id}/questions/{question['id']}?acc_token={self.framework_token}",
                {"data": {"answer": "Таблицю додано"}},
                status=403,
            )
            self.assertEqual(response.status, "403 Forbidden")
            self.assertIn(
                "Allowed to update question only before enquiryPeriod.clarificationsUntil",
                response.json["errors"][0]["description"],
            )

    def test_docs_time_offset(self):
        # the virtual clock of the framework is the sandbox only feature
        sandbox_mode = patch("openprocurement.api.procedure.state.time_offset.SANDBOX_MODE", True)
        sandbox_mode.start()
        self.addCleanup(sandbox_mode.stop)

        self.app.authorization = ("Basic", ("broker", ""))
        data = deepcopy(self.initial_data)
        data["qualificationPeriod"]["endDate"] = calculate_date(get_now(), timedelta(days=400)).isoformat()
        self.create_framework(data=data)
        framework = self.activate_framework().json["data"]

        with open(TARGET_DIR_TIME_OFFSET + "framework-time-offset-get.http", "w") as self.app.file_obj:
            response = self.app.get(f"/frameworks/{self.framework_id}/time_offset")
            self.assertEqual(response.status, "200 OK")
            self.assertEqual(response.json["data"]["time_offset"], 0)

        with open(TARGET_DIR_TIME_OFFSET + "framework-time-offset-post-seconds.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                f"/frameworks/{self.framework_id}/time_offset?acc_token={self.framework_token}",
                {"data": {"time_offset": 86400}},
            )
            self.assertEqual(response.status, "200 OK")
            self.assertEqual(response.json["data"]["time_offset"], 86400)

        with open(TARGET_DIR_TIME_OFFSET + "framework-time-offset-post-now.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                f"/frameworks/{self.framework_id}/time_offset?acc_token={self.framework_token}",
                {"data": {"now": framework["enquiryPeriod"]["endDate"]}},
            )
            self.assertEqual(response.status, "200 OK")

        with open(TARGET_DIR_TIME_OFFSET + "framework-time-offset-get-after.http", "w") as self.app.file_obj:
            response = self.app.get(f"/frameworks/{self.framework_id}/time_offset")
            self.assertEqual(response.status, "200 OK")
            self.assertGreaterEqual(response.json["data"]["now"], framework["enquiryPeriod"]["endDate"])

        with open(TARGET_DIR_TIME_OFFSET + "framework-time-offset-post-decrease.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                f"/frameworks/{self.framework_id}/time_offset?acc_token={self.framework_token}",
                {"data": {"time_offset": 86400}},
                status=422,
            )
            self.assertEqual(response.json["errors"][0]["description"], "time_offset can't be decreased")
