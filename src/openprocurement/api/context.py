import threading
from datetime import datetime, timedelta

from pymongo.client_session import ClientSession
from pyramid.request import Request

from openprocurement.api.constants import TZ

# monkey.patch_all() makes this gevent._gevent_clocal.local instance
thread_context = threading.local()


def get_request() -> Request:
    return getattr(thread_context, "request", None)


def set_request(request):
    thread_context.request = request


def get_json_data() -> list | dict:
    bid = thread_context.request.validated.get("json_data")
    return bid


def get_data() -> list | dict:
    bid = thread_context.request.validated.get("data")
    return bid


def get_local_cache() -> dict:
    if not hasattr(thread_context.request, "cache"):
        thread_context.request.cache = {}
    return thread_context.request.cache


def set_request_now(now=None):
    """
    request time
    we set it once at the request begging and use everywhere
    """
    thread_context.now = now or datetime.now(TZ)


def set_request_time_offset(time_offset: timedelta | None):
    """
    sandbox: virtual clock of the object the request works with (time_offset=<seconds> in procurementMethodDetails)
    get_request_now() returns the real request time shifted by it.
    It's stored on the request (not in thread_context) because cornice inits a resource twice
    and set_request_now() is called on every init, after the object is loaded.
    """
    request = get_request()
    if request is not None:
        request.time_offset = time_offset


def get_request_time_offset() -> timedelta | None:
    return getattr(get_request(), "time_offset", None)


def get_request_real_now() -> datetime:
    """
    the real request time, not shifted by the sandbox time_offset
    the root dateModified is real: API clients track their position of the updates by it
    """
    return thread_context.now


def get_request_now() -> datetime:
    time_offset = get_request_time_offset()
    if time_offset:
        return thread_context.now + time_offset
    return thread_context.now


def get_db_session() -> ClientSession | None:
    return getattr(thread_context, "db_session", None)


def set_db_session(db_session: ClientSession | None):
    thread_context.db_session = db_session
