import os
from datetime import timedelta

from openprocurement.api.constants import FrameworkType
from openprocurement.api.tests.base import BaseWebTest
from openprocurement.api.utils import calculate_date, get_now
from openprocurement.framework.core.constants import AUTHORIZED_CPB
from openprocurement.framework.core.tests.base import (
    BaseFrameworkCoreWebTest,
    tenderer,
    test_submission_config,
)
from openprocurement.framework.dynamicpurchasingsystem.procedure.models.framework import (
    Framework,
)


def get_cpb_ids_by_market_administration():
    administrator = next(cpb for cpb in AUTHORIZED_CPB if cpb["active"] and cpb.get("marketAdministrator"))
    not_administrator = next(cpb for cpb in AUTHORIZED_CPB if not cpb.get("marketAdministrator"))
    return administrator["identifier"]["id"], not_administrator["identifier"]["id"]


market_administrator_id, not_market_administrator_id = get_cpb_ids_by_market_administration()

now = get_now()

test_framework_dps_item_data = {
    "description": "Ноутбуки",
    "classification": {"scheme": "ДК021", "description": "Mustard seeds", "id": "03111600-8"},
    "category": "655360-30000000-889652",
    "profile": "655360-30000000-889652-40000777",
}

test_framework_dps_data = {
    "frameworkType": FrameworkType.DYNAMIC_PURCHASING_SYSTEM,
    "procuringEntity": {
        "contactPoint": {"name": "Державне управління справами", "telephone": "+0440000000", "email": "aa@aa.com"},
        "identifier": {"scheme": "UA-EDR", "id": market_administrator_id, "legalName": "Назва організації"},
        "kind": "central",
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
    "initialTenderPeriod": {"endDate": calculate_date(now, timedelta(days=31)).isoformat()},
    "items": [test_framework_dps_item_data],
}

test_framework_dps_config = {
    "restrictedDerivatives": False,
    "clarificationUntilDuration": 0,
    "qualificationComplainDuration": 10,
    "hasItems": True,
    "hasMarketplace": True,
}

test_submission_data = {
    "tenderers": [tenderer],
    "submissionType": FrameworkType.DYNAMIC_PURCHASING_SYSTEM,
}


class BaseApiWebTest(BaseWebTest):
    relative_to = os.path.dirname(__file__)
    initial_auth = ("Basic", ("broker", ""))


class BaseFrameworkWebTest(BaseFrameworkCoreWebTest):
    relative_to = os.path.dirname(__file__)
    initial_data = test_framework_dps_data
    initial_config = test_framework_dps_config
    initial_submission_data: dict | None = None
    initial_submission_config: dict | None = None
    default_submission_data = test_submission_data
    framework_class = Framework
    framework_type = FrameworkType.DYNAMIC_PURCHASING_SYSTEM
    publication_status = "active.tendering"
    submission_activation_status = "pending"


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


class SubmissionContentWebTest(BaseSubmissionContentWebTest):
    def setUp(self):
        super().setUp()
        self.create_submission()
