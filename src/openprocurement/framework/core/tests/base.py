import os.path
from copy import deepcopy
from datetime import timedelta

from openprocurement.api.constants import SESSION
from openprocurement.api.procedure.utils import parse_date
from openprocurement.api.tests.base import BaseWebTest as BaseApiWebTest
from openprocurement.api.tests.base import change_auth
from openprocurement.api.utils import calculate_date, get_now
from openprocurement.framework.core.utils import (
    calculate_framework_full_date,
    get_framework_time_offset,
)
from openprocurement.tender.core.tests.base import BaseWebTest

here = os.path.dirname(os.path.abspath(__file__))
srequest = SESSION.request

now = get_now()

test_framework_data = {
    "id": "117e88a375404c3faf85cdef60f47902",
    "title": "Узагальнена назва закупівлі",
    "description": "Назва предмета закупівлі",
}

test_framework_item_data = {
    "description": "футляри до державних нагород",
    "classification": {"scheme": "ДК021", "description": "Mustard seeds", "id": "03111600-8"},
    "additionalClassifications": [
        {"scheme": "ДКПП", "id": "17.21.1", "description": "папір і картон гофровані, паперова й картонна тара"}
    ],
    "unit": {
        "name": "кг",
        "code": "KGM",
    },
    "quantity": 5,
    "deliveryDate": {
        "startDate": calculate_date(now, timedelta(days=2)).isoformat(),
        "endDate": calculate_date(now, timedelta(days=5)).isoformat(),
    },
    "deliveryAddress": {
        "countryName": "Україна",
        "postalCode": "79000",
        "region": "м. Київ",
        "locality": "м. Київ",
        "streetAddress": "вул. Банкова 1",
    },
}


test_documents = [
    {
        "hash": "md5:00000000000000000000000000000000",
        "title": "framework.doc",
        "format": "application/msword",
        "datePublished": "2020-09-08T01:00:00+03:00",
        "id": "cd52b90af77e4f5b8cb0f210e83987b5",
        "dateModified": "2020-09-08T01:00:00+03:00",
    },
    {
        "hash": "md5:00000000000000000000000000000000",
        "title": "framework_additional_docs.doc",
        "format": "application/msword",
        "datePublished": "2020-09-08T01:00:00+03:00",
        "id": "3fe9486c38a1473ca201e42ebbf9b648",
        "dateModified": "2020-09-08T01:00:00+03:00",
    },
    {
        "hash": "md5:00000000000000000000000000000000",
        "title": "framework_additional_docs.doc",
        "format": "application/msword",
        "datePublished": "2020-09-08T01:00:00+03:00",
        "id": "3fe9486c38a1473ca201e42ebbf9b643",
        "dateModified": "2020-09-08T01:00:00+03:00",
    },
]

tenderer = {
    "name": "Державне управління справами",
    "name_en": "State administration",
    "identifier": {
        "legalName_en": "dus.gov.ua",
        "legalName": "Державне управління справами",
        "scheme": "UA-EDR",
        "id": "00037256",
        "uri": "http://www.dus.gov.ua/",
    },
    "address": {
        "countryName": "Україна",
        "postalCode": "01220",
        "region": "м. Київ",
        "locality": "м. Київ",
        "streetAddress": "вул. Банкова, 11, корпус 1",
    },
    "contactPoint": {
        "name": "Державне управління справами",
        "name_en": "State administration",
        "telephone": "+0440000000",
        "email": "aa@aa.com",
    },
    "scale": "micro",
}

test_submission_config = {
    "restricted": False,
}

ban_milestone_data = {"type": "ban"}

ban_milestone_data_with_documents = {
    "type": "ban",
    "documents": [
        {
            "hash": "md5:00000000000000000000000000000000",
            "title": "milestone.doc",
            "format": "application/msword",
        }
    ],
}

test_question_data = {
    "description": "Просимо додати таблицю потрібної калорійності харчування",
    "title": "Калорійність",
    "author": {
        "address": {
            "countryName": "Україна",
            "locality": "м. Львів",
            "postalCode": "79013",
            "region": "Львівська область",
            "streetAddress": "вул. Островського, 34",
        },
        "contactPoint": {"email": "aagt@gmail.com", "name": "Андрій Олексюк", "telephone": "+380322916930"},
        "identifier": {
            "scheme": "UA-EDR",
            "legalName": "Державне комунальне підприємство громадського харчування «Школяр 2»",
            "id": "00137226",
            "uri": "http://www.sc.gov.ua/",
        },
        "name": "ДКП «Книга»",
    },
}


class BaseFrameworkTest(BaseApiWebTest):
    relative_to = os.path.dirname(__file__)


class FrameworkActionsTestMixin:
    publication_status = "active"
    submission_activation_status = "active"

    def get_auth(self, role=None):
        if role:
            return ("Basic", (role, ""))
        return self.app.authorization

    def get_framework(self, role=None):
        with change_auth(self.app, self.get_auth(role)):
            url = "/frameworks/{}".format(self.framework_id)
            response = self.app.get(url)
            self.assertEqual(response.status, "200 OK")
            self.assertEqual(response.content_type, "application/json")
        return response

    def create_framework(self, data=None, config=None):
        data = data if data is not None else deepcopy(self.initial_data)
        config = config if config is not None else deepcopy(self.initial_config)

        response = self.app.post_json(
            "/frameworks",
            {
                "data": data,
                "config": config,
            },
        )
        self.framework_token = response.json["access"]["token"]
        self.framework_id = response.json["data"]["id"]
        self.assertEqual(response.json["data"]["frameworkType"], self.framework_type)
        return response

    def activate_framework(self):
        response = self.app.patch_json(
            "/frameworks/{}?acc_token={}".format(self.framework_id, self.framework_token),
            {"data": {"status": self.publication_status}},
        )
        self.assertEqual(response.status, "200 OK")
        self.assertEqual(response.json["data"]["frameworkType"], self.framework_type)
        return response

    def get_submission(self, role=None):
        with change_auth(self.app, self.get_auth(role)):
            url = "/submissions/{}".format(self.submission_id)
            response = self.app.get(url)
            self.assertEqual(response.status, "200 OK")
            self.assertEqual(response.content_type, "application/json")
            self.assertEqual(response.json["data"]["submissionType"], self.framework_type)
        return response

    def create_submission(self, data=None, config=None, status=201):
        data = data if data is not None else deepcopy(self.initial_submission_data)
        config = config if config is not None else deepcopy(self.initial_submission_config)
        data["frameworkID"] = self.framework_id
        response = self.app.post_json(
            "/submissions",
            {
                "data": data,
                "config": config,
            },
            status=status,
        )
        if status == 201:
            self.submission_id = response.json["data"]["id"]
            self.submission_token = response.json["access"]["token"]
            self.assertEqual(response.json["data"]["submissionType"], self.framework_type)
        return response

    def activate_submission(self):
        response = self.app.patch_json(
            "/submissions/{}?acc_token={}".format(self.submission_id, self.submission_token),
            {"data": {"status": self.submission_activation_status}},
        )
        self.assertEqual(response.status, "200 OK")
        self.assertEqual(response.json["data"]["submissionType"], self.framework_type)
        if "qualificationID" in response.json["data"]:
            self.qualification_id = response.json["data"]["qualificationID"]
        return response

    def activate_qualification(self, qualification_id=None):
        qual_id = qualification_id or self.qualification_id
        response = self.app.post_json(
            "/qualifications/{}/documents?acc_token={}".format(qual_id, self.framework_token),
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
            f"/qualifications/{qual_id}?acc_token={self.framework_token}",
            {"data": {"status": "active"}},
        )
        self.assertEqual(response.status, "200 OK")
        self.assertEqual(response.json["data"]["qualificationType"], self.framework_type)
        return response

    def complete_submission(self):
        """the submission completes: it is submitted, the framework owner qualifies it"""
        if self.mongodb.submissions.get(self.submission_id)["status"] == "draft":
            self.activate_submission()
        submission = self.mongodb.submissions.get(self.submission_id)
        if submission["status"] == "active":
            self.activate_qualification(submission["qualificationID"])
        self.assertEqual(self.mongodb.submissions.get(self.submission_id)["status"], "complete")

    def terminate_contract(self):
        """the contract of the agreement terminates: the framework owner meets its activation milestone"""
        agreement = self.mongodb.agreements.get(self.agreement_id)
        contract = next(c for c in agreement["contracts"] if c["id"] == self.contract_id)
        activation = next(m for m in contract["milestones"] if m["type"] == "activation")
        framework = self.mongodb.frameworks.get(agreement["frameworkID"])
        with change_auth(self.app, ("Basic", (framework["owner"], ""))):
            response = self.app.patch_json(
                f"/agreements/{self.agreement_id}/contracts/{self.contract_id}/milestones/{activation['id']}"
                f"?acc_token={framework['owner_token']}",
                {"data": {"status": "met"}},
            )
        self.assertEqual(response.status, "200 OK", response.json)
        contract = next(
            c for c in self.mongodb.agreements.get(self.agreement_id)["contracts"] if c["id"] == self.contract_id
        )
        self.assertEqual(contract["status"], "terminated")

    def get_agreement(self, role=None):
        with change_auth(self.app, self.get_auth(role)):
            url = "/agreements/{}".format(self.agreement_id)
            response = self.app.get(url)
            self.assertEqual(response.status, "200 OK")
            self.assertEqual(response.content_type, "application/json")
            self.assertEqual(response.json["data"]["agreementType"], self.framework_type)
        return response


class BaseFrameworkCoreWebTest(BaseWebTest, FrameworkActionsTestMixin):
    initial_data = None
    initial_status = None

    framework_id = None
    min_qualification_duration = 365

    framework_class = None
    # the submission of the framework type (complete_framework gets the submissions of the framework)
    default_submission_data: dict | None = None
    # the minimal number of the submissions of the successful framework
    min_submissions_number = 3

    def tearDown(self):
        self.delete_framework()
        super().tearDown()

    def travel_to_framework_date(self, framework, date):
        """the date of the framework comes: the framework lives in its clock (the sandbox time_offset)"""
        self.travel_to(date - (get_framework_time_offset(framework) or timedelta()))

    def complete_framework(self):
        """
        The framework completes: it is active, it gets the submissions (the minimal number of them),
        its qualification period ends
        """
        framework = self.mongodb.frameworks.get(self.framework_id)
        owner_auth = ("Basic", (framework["owner"], ""))
        if framework["status"] == "draft":
            with change_auth(self.app, owner_auth):
                self.activate_framework()
        with change_auth(self.app, owner_auth):
            for number in range(self.min_submissions_number):
                # the submissions of the different tenderers
                data = deepcopy(self.default_submission_data)
                data["frameworkID"] = self.framework_id
                data["tenderers"][0]["identifier"]["id"] = f"{number:08d}"
                response = self.app.post_json(
                    "/submissions", {"data": data, "config": deepcopy(test_submission_config)}
                )
                self.assertEqual(response.status, "201 Created", response.json)
                response = self.app.patch_json(
                    f"/submissions/{response.json['data']['id']}?acc_token={response.json['access']['token']}",
                    {"data": {"status": "active"}},
                )
                self.assertEqual(response.status, "200 OK", response.json)
        framework = self.mongodb.frameworks.get(self.framework_id)
        self.travel_to_framework_date(
            framework, parse_date(framework["qualificationPeriod"]["endDate"]) + timedelta(seconds=1)
        )
        response = self.check_chronograph()
        self.assertEqual(response.json["data"]["status"], "complete")
        return response

    def check_chronograph(self, data=None):
        with change_auth(self.app, ("Basic", ("chronograph", ""))):
            url = "/frameworks/{}".format(self.framework_id)
            data = data or {"data": {"id": self.framework_id}}
            response = self.app.patch_json(url, data)
            self.assertEqual(response.status, "200 OK")
            self.assertEqual(response.content_type, "application/json")
        return response

    def delete_framework(self):
        if self.framework_id:
            db = self.mongodb.frameworks
            db.delete(self.framework_id)


class BaseAgreementTest(BaseWebTest):
    relative_to = os.path.dirname(__file__)


def get_framework_unsuccessful_status_check_date(framework, days, working_days):
    if framework.period and framework.period.startDate:
        return calculate_framework_full_date(
            framework.period.startDate,
            timedelta(days=days),
            framework=framework.model_dump(by_alias=True),  # the data of a framework (a state works with dicts)
            working_days=working_days,
            ceil=True,
        )
