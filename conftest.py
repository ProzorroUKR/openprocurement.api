import os

import pytest

# tests run against a single-node replica set: w=1 without waiting for the journal
# and local reads give the same visibility as majority, but every write is faster
os.environ.setdefault("WRITE_CONCERN", "1")
os.environ.setdefault("READ_CONCERN", "local")

# the sandbox virtual clock (time_offset) is disabled by default, the tests run with it enabled
# (src/openprocurement and docs/tests). Set before openprocurement.api.constants is imported
os.environ["TIME_OFFSET_ENABLED"] = "1"

# give every pytest-xdist worker its own database,
# otherwise parallel workers flush and drop each other's data
xdist_worker = os.environ.get("PYTEST_XDIST_WORKER")
if xdist_worker:
    original_db_name = os.environ.get("DB_NAME", "test")
    os.environ["DB_NAME"] = "{}_{}".format(original_db_name, xdist_worker)


@pytest.fixture(autouse=True)
def reset_thread_context_request():
    """
    thread_context.request outlives a test (until the next request sets it):
    the request of a test (e.g. its sandbox time_offset, a mocked request) mustn't leak into the next tests
    """
    yield
    from openprocurement.api.context import set_request

    set_request(None)
