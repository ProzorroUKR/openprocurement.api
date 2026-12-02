import threading
from datetime import datetime, timedelta

from pymongo.client_session import ClientSession
from pyramid.request import Request

from openprocurement.api.constants import TZ

# monkey.patch_all() makes this gevent._gevent_clocal.local instance
thread_context = threading.local()


def get_request() -> Request | None:
    return getattr(thread_context, "request", None)


def set_request(request: Request | None) -> None:
    thread_context.request = request


def get_json_data() -> list | dict | None:
    """the request json data (request.validated["json_data"]), inside a request only"""
    return thread_context.request.validated.get("json_data")


def get_data() -> list | dict | None:
    """the request validated data (request.validated["data"]), inside a request only"""
    return thread_context.request.validated.get("data")


def get_local_cache() -> dict:
    """a cache that lives as long as the request, inside a request only"""
    request = thread_context.request
    if getattr(request, "cache", None) is None:
        request.cache = {}
    return request.cache


def set_request_now(now: datetime | None = None) -> None:
    """the request time: it's set once at the beginning of the request and used everywhere"""
    thread_context.now = now or datetime.now(TZ)


def set_request_time_offset(time_offset: timedelta | None) -> None:
    """
    sandbox: the virtual clock of the object the request works with (time_offset=<seconds> in its details)
    get_request_now() returns the real request time shifted by it.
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
    """the request time, shifted by the sandbox time_offset"""
    now = get_request_real_now()
    time_offset = get_request_time_offset()
    if time_offset:
        # the UTC offset of the shifted date (DST), the dates are compared as iso strings
        return (now + time_offset).astimezone(TZ)
    return now


def get_db_session() -> ClientSession | None:
    return getattr(thread_context, "db_session", None)


def set_db_session(db_session: ClientSession | None) -> None:
    thread_context.db_session = db_session
