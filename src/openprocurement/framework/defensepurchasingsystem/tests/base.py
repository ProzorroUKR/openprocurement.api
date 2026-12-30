import os
from datetime import timedelta

from openprocurement.api.constants import FrameworkType
from openprocurement.api.tests.base import BaseWebTest, change_auth
from openprocurement.api.utils import calculate_date, get_now
from openprocurement.framework.core.tests.base import (
    BaseFrameworkCoreWebTest,
    tenderer,
    test_submission_config,
)
from openprocurement.framework.defensepurchasingsystem.procedure.models.framework import Framework

now = get_now()

test_framework_defense_data = {
    "frameworkType": FrameworkType.DEFENSE_PURCHASING_SYSTEM,
    "procuringEntity": {
        "contactPoint": {"name": "Державне управління справами", "telephone": "+0440000000", "email": "aa@aa.com"},
        "identifier": {"scheme": "UA-EDR", "id": "00037256", "legalName": "Назва організації"},
        "kind": "general",
        "address": {
            "countryName": "Україна",
            "postalCode": "01220",
            "region": "м. Київ",
            "locality": "м. Київ",
            "streetAddress": "вул. Банкова, 11, корпус 1",
        },
        "name": "Державне управління справами",
    },
    "additionalClassifications": [
        {"scheme": "ДК003", "id": "17.21.1", "description": "папір і картон гофровані, паперова й картонна тара"}
    ],
    "classification": {"scheme": "ДК021", "description": "Mustard seeds", "id": "03111600-8"},
    "title": "Узагальнена назва закупівлі",
    "description": "Назва предмета закупівлі",
    "qualificationPeriod": {"endDate": calculate_date(now, timedelta(days=366)).isoformat()},
}

test_framework_defense_config = {
    "restrictedDerivatives": False,
    "clarificationUntilDuration": 3,
    "qualificationComplainDuration": 0,
    "hasItems": False,
    "hasMarketplace": False,
}

test_submission_data = {
    "tenderers": [tenderer],
    "submissionType": FrameworkType.DEFENSE_PURCHASING_SYSTEM,
}


class BaseApiWebTest(BaseWebTest):
    relative_to = os.path.dirname(__file__)
    initial_auth = ("Basic", ("broker", ""))


class BaseFrameworkWebTest(BaseFrameworkCoreWebTest):
    relative_to = os.path.dirname(__file__)
    initial_data = test_framework_defense_data
    initial_config = test_framework_defense_config
    initial_submission_data: dict | None = None
    initial_submission_config: dict | None = None
    default_submission_data = test_submission_data
    framework_class = Framework
    framework_type = FrameworkType.DEFENSE_PURCHASING_SYSTEM


class FrameworkContentWebTest(BaseFrameworkWebTest):
    initial_status = None

    def setUp(self):
        super().setUp()
        self.create_framework()


class BaseSubmissionContentWebTest(FrameworkContentWebTest):
    initial_submission_data = None
    initial_submission_config = test_submission_config

    def setUp(self):
        super().setUp()
        if self.initial_submission_data:
            self.initial_submission_data["frameworkID"] = self.framework_id
        self.activate_framework()

    def tearDown(self):
        super().tearDown()


class SubmissionContentWebTest(BaseSubmissionContentWebTest):
    def setUp(self):
        super().setUp()
        self.create_submission()


class BaseAgreementContentWebTest(SubmissionContentWebTest):
    def check_chronograph(self, data=None):
        with change_auth(self.app, ("Basic", ("chronograph", ""))):
            url = "/agreements/{}".format(self.agreement_id)
            data = data or {"data": {"id": self.agreement_id}}
            response = self.app.patch_json(url, data)
            self.assertEqual(response.status, "200 OK")
            self.assertEqual(response.content_type, "application/json")
        return response


class AgreementContentWebTest(BaseAgreementContentWebTest):
    def setUp(self):
        super().setUp()
        self.activate_submission()
        self.activate_qualification()
        response = self.get_framework()
        self.agreement_id = response.json["data"]["agreementID"]
        response = self.get_agreement()
        self.contract_id = response.json["data"]["contracts"][0]["id"]


class MilestoneContentWebTest(AgreementContentWebTest):
    def setUp(self):
        super().setUp()
        response = self.create_milestone()
        self.milestone_id = response.json["data"]["id"]

    def create_milestone(self):
        response = self.app.post_json(
            f"/agreements/{self.agreement_id}/contracts/{self.contract_id}/milestones?acc_token={self.framework_token}",
            {"data": self.initial_milestone_data},
        )
        self.assertEqual(response.status, "201 Created")
        return response
