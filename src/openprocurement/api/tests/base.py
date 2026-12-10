import os
import unittest
from contextlib import contextmanager
from copy import deepcopy
from datetime import timedelta
from types import FunctionType
from unittest import mock

import pytest
import webtest
from paste.deploy.loadwsgi import loadapp

from openprocurement.api.constants import VERSION
from openprocurement.api.procedure.kind_details import get_kind_details_reference
from openprocurement.api.utils import get_now

wsgiapp = None


def loadwsgiapp(uri, **kwargs):
    if os.environ.get("SINGLE_APP", False):
        global wsgiapp
        wsgiapp = wsgiapp or loadapp(uri, **kwargs)
        return wsgiapp
    return loadapp(uri, **kwargs)


def snitch(func):
    """
    This method is used to add test function to TestCase classes.
    snitch method gets test function and returns a copy of this function
    with 'test_' prefix at the beginning (to identify this function as
    an executable test).
    It provides a way to implement a storage (python module that
    contains non-executable test functions) for tests and to include
    different set of functions into different test cases.
    """
    return FunctionType(func.__code__, func.__globals__, "test_" + func.__name__, closure=func.__closure__)


class PrefixedTestRequest(webtest.app.TestRequest):
    @classmethod
    def blank(cls, path, *args, **kwargs):
        path = "/api/{}{}".format(VERSION, path)
        return webtest.app.TestRequest.blank(path, *args, **kwargs)


class BaseTestApp(webtest.TestApp):
    RequestClass = PrefixedTestRequest


app_cache = {}


test_signer_info = {
    "name": "Test Testovich",
    "telephone": "+380950000000",
    "email": "example@email.com",
    "iban": "1" * 15,
    "authorizedBy": "Статут компанії",
    "position": "Генеральний директор",
}


def unwrap_app(app):
    """
    Application is wrapped in prefix, request_id and transaction_logger middleware.
    Somehow it's possible to be inconsistent across so few of them,
    so they refer wrapped application as .app or .application.
    :param app:
    :return:
    """
    while (new_app := getattr(app, "app", None)) or (new_app := getattr(app, "application", None)):
        app = new_app
    return app


class BaseWebTest(unittest.TestCase):
    """
    Base Web Test to test openprocurement.api.
    It setups the database before each test and delete it after.
    """

    maxDiff = None
    AppClass = BaseTestApp

    relative_uri = "config:tests.ini"
    relative_to = os.path.dirname(__file__)

    initial_auth = None
    mongodb = None

    @classmethod
    def setUpClass(cls):
        key = (cls.relative_uri, cls.relative_to)
        if key not in app_cache:
            app_cache[key] = cls.AppClass(loadwsgiapp(cls.relative_uri, relative_to=cls.relative_to))
        cls.app = app_cache[key]
        cls.registry = unwrap_app(cls.app).registry

        cls.mongodb = cls.registry.mongodb
        cls.clean_mongodb()

    def setUp(self):
        self.app.authorization = self.initial_auth

    def tearDown(self):
        self.clean_mongodb()

    @classmethod
    def clean_mongodb(cls):
        for collection in cls.mongodb.collections.keys():
            collection = getattr(cls.mongodb, collection, None)
            if collection:  # plugins are optional
                collection.flush()
        cls.mongodb.flush_sequences()


@pytest.fixture(scope="session")
def singleton_app():
    app = BaseTestApp(loadwsgiapp("config:tests.ini", relative_to=os.path.dirname(__file__)))
    unwrap_app(app).registry.docservice_url = "http://localhost"
    return app


@pytest.fixture(scope="function")
def app(singleton_app):
    singleton_app.authorization = None
    yield singleton_app
    mongodb = unwrap_app(singleton_app).registry.mongodb
    if hasattr(mongodb, "tenders"):
        mongodb.tenders.flush()
    if hasattr(mongodb, "plans"):
        mongodb.plans.flush()
    if hasattr(mongodb, "contracts"):
        mongodb.contracts.flush()


@contextmanager
def change_auth(app, auth):
    authorization = app.authorization
    app.authorization = auth
    yield app
    app.authorization = authorization


# CS-22928 kindDetails (openprocurement.api.procedure.kind_details)


def kind_details_required(since=None):
    """
    kindDetails is required for the tenders / plans / frameworks created after `since`
    (default: for any of them; the tests conftest turns the requirement off)
    """
    return mock.patch(
        "openprocurement.api.procedure.kind_details.KIND_DETAILS_REQUIRED_FROM",
        since or get_now() - timedelta(days=1),
    )


def with_kind_details(data):
    """a copy of the data with kindDetails from the dictionary in procuringEntity and buyers"""
    data = deepcopy(data)
    for organization in [data.get("procuringEntity")] + (data.get("buyers") or []):
        if organization and organization.get("kind"):
            organization["kindDetails"] = get_kind_details_reference(organization["kind"])
    return data


def kind_details_mismatch(kind, *fields):
    """kindDetails errors of the fields that don't match the dictionary entry of the kind"""
    reference = get_kind_details_reference(kind)
    return {field: [f"Value must be '{reference[field]}' for kind '{kind}'."] for field in fields}


def kind_details_errors(description, name="procuringEntity"):
    """422 errors of the organization (procuringEntity / buyers) kindDetails"""
    return [{"location": "body", "name": name, "description": description}]
