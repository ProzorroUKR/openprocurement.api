"""
The cache of the states the tests reach by the real flow of the API (in the test process).

The first test of a class reaches the state by the API (the owner, the bidders, the auction and the chronograph
act, the time travels to the ends of the periods), the next tests of the class start from its result:
the documents of the database, the attributes of the test the flow has set and the time of the state.

The state is reused only when it is the same for the tests:
- the flow runs in setUp (the test method mocks don't apply) with the same documents of the database
  (the tests clean it in tearDown: e.g. the agreement of the tender the test creates first)
  and the same attributes of the test, up to the ids and the dates the tests generate
  (the test gets the ones of the state: the documents and all the attributes of the test are restored);
- the flow has traveled in time (the states without the time travel are cheap: the test reaches them itself).

TESTS_CLASS_CACHE=0 turns the cache off (the tests reach the states themselves).
"""

import json
import os
import re
import sys
from collections import Counter, OrderedDict
from copy import deepcopy
from datetime import date, datetime

from freezegun import api as freezegun_api

from openprocurement.api.utils import get_now

TEST_CLASS_CACHE_ENABLED = os.environ.get("TESTS_CLASS_CACHE", "1") != "0"
# the states of the latest classes (the tests of a class run one after another)
TEST_CLASS_CACHE_SIZE = 64

_states = OrderedDict()
# the hits and the misses of the cache
stats = Counter()


def reach_state(test, name, reach, key=None):
    """
    `reach()` brings the test to the state by the API, or the test starts from the cached result of it:
    `name` and `key` (the arguments of the flow) identify the state of the test class
    """
    if not TEST_CLASS_CACHE_ENABLED or not getattr(test, "class_cache", True) or not _in_setup():
        return reach()
    collections = _collections(test)
    try:
        attrs = _attrs(test)
        documents = {collection.name: _documents_data(collection) for collection in collections}
        # (one dump: the same ids of the attributes and of the documents are the same in the key)
        state_key = (type(test).__module__, type(test).__qualname__, name, _dump([attrs, documents, key]))
    except Exception:  # pylint: disable=broad-except
        # (the attributes of the test can't be compared)
        return reach()

    state = _states.get(state_key)
    if state:
        stats["hit"] += 1
        _states.move_to_end(state_key)
        return _restore(test, state)

    stats["miss"] += 1
    result = reach()
    if not freezegun_api.freeze_factories:
        # the state without the time travel (the test reaches it itself)
        return result
    try:
        after = _attrs(test)
        state = {
            "documents": {collection.name: list(collection.find({})) for collection in collections},
            # (all of them: the ids and the dates the test has generated are the ones of the state)
            "attrs": deepcopy(after),
            "removed": [k for k in attrs if k not in after],
            "now": get_now(),
            "result": deepcopy(result),
        }
    except Exception:  # pylint: disable=broad-except
        return result
    _states[state_key] = state
    while len(_states) > TEST_CLASS_CACHE_SIZE:
        _states.popitem(last=False)
    return result


def _restore(test, state):
    # the time of the state goes on (as after the flow)
    test.travel_to(state["now"])
    database = test.mongodb.database
    for name, documents in state["documents"].items():
        # (the documents the test has created before the flow are the ones of the state)
        database[name].delete_many({})
        if documents:
            database[name].insert_many(deepcopy(documents))
    for name, value in state["attrs"].items():
        setattr(test, name, deepcopy(value))
    for name in state["removed"]:
        delattr(test, name)
    return deepcopy(state["result"])


def _in_setup():
    """the flow runs in setUp of the test (not in the test method)"""
    frame = sys._getframe(2)  # pylint: disable=protected-access
    while frame:
        if frame.f_code.co_name == "_callSetUp":
            return True
        if frame.f_code.co_name == "_callTestMethod":
            return False
        frame = frame.f_back
    return False


def _collections(test):
    mongodb = test.mongodb
    return [collection.collection for collection in mongodb.collections.values()] + [mongodb.get_sequences_collection()]


def _documents_data(collection):
    """
    The data of the documents (without the fields of the saves: the revision, the time of the feed),
    in the order of the data (the ids are generated)
    """
    documents = [
        {k: v for k, v in document.items() if k != "_rev" and not k.startswith("public_")}
        for document in collection.find()
    ]
    return sorted(documents, key=_dump)


def _attrs(test):
    """
    The attributes of the test the flow depends on and sets: the data, not the methods (the test method
    of the mock decorators is the attribute of the test); the time travel of the test is restored by the time
    """
    return {k: v for k, v in vars(test).items() if not k.startswith("_") and k != "time_travel" and not callable(v)}


UUID_RE = re.compile(r"\b[0-9a-f]{32}\b")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?([+-]\d{2}:\d{2}|Z)?")
SIGNATURE_RE = re.compile(r"Signature=[^&\"]+")


def _dump(value):
    """
    The representation of the value for the key of the state: the ids (in the order they appear),
    the dates and the document signatures the tests generate are the same for the tests
    (the objects without the value representation make the keys of the different tests different)
    """

    def default(obj):
        if isinstance(obj, (datetime, date)):
            return obj.isoformat()
        return repr(obj)

    dump = json.dumps(value, sort_keys=True, default=default)
    ids = {}
    dump = UUID_RE.sub(lambda m: ids.setdefault(m.group(), f"<id{len(ids)}>"), dump)
    dump = DATE_RE.sub("<date>", dump)
    return SIGNATURE_RE.sub("Signature=<signature>", dump)
