"""
The test class cache: the snapshots of setUp of the test classes (in the test process).

The tests reach their states by the real flow of the API (the owner, the bidders, the auction and the chronograph
act, the time travels to the ends of the periods). setUp is the same for the tests of a class: the first test
of the class runs it, the next tests of the class start from its snapshot: the documents of the database,
the attributes of the test, the authorization of the test app, the time and the patches setUp starts.

The snapshot of setUp is cached when setUp:
- starts with the empty database (the tests clean it in tearDown);
- travels in time (setUp without the time travel is cheap: the tests run it themselves);
- adds no cleanups except the end of the time travel and the stop of the patches it starts
  (the cache starts the same patches again: the tests stop them in tearDown or by these cleanups).

TESTS_CLASS_CACHE=0 turns the cache off. src/openprocurement/conftest.py installs it: the docs tests don't use it
(every docs test makes its own requests for the http files).
"""

import os
from collections import Counter, OrderedDict
from copy import deepcopy
from unittest import mock

from freezegun import api as freezegun_api

from openprocurement.api.utils import get_now

TEST_CLASS_CACHE_ENABLED = os.environ.get("TESTS_CLASS_CACHE", "1") != "0"
# the snapshots of the latest classes (the tests of a class run one after another)
TEST_CLASS_CACHE_SIZE = 64

_snapshots: OrderedDict = OrderedDict()
# the hits and the misses of the cache
stats: Counter = Counter()


def install(test_class):
    """setUp of the tests of the class (and of its subclasses) goes through the cache"""
    if TEST_CLASS_CACHE_ENABLED:
        test_class._callSetUp = call_set_up  # pylint: disable=protected-access


def call_set_up(test):
    """TestCase._callSetUp: setUp of the test, or the snapshot of setUp of the first test of the class"""
    if not getattr(test, "class_cache", True):
        return test.setUp()
    snapshot = _snapshots.get(type(test))
    if snapshot:
        stats["hit"] += 1
        _snapshots.move_to_end(type(test))
        return _restore(test, snapshot)

    stats["miss"] += 1
    collections = _collections(test)
    empty = not any(collection.count_documents({}, limit=1) for collection in collections)
    active_patches = mock._patch._active_patches  # type: ignore[attr-defined] # pylint: disable=protected-access
    cleanups, patches = len(test._cleanups), len(active_patches)  # pylint: disable=protected-access
    test.setUp()
    if not empty or not freezegun_api.freeze_factories:
        # (the database has the documents of the other tests; setUp without the time travel is cheap)
        return
    patchers = active_patches[patches:]
    patcher_stops = [patcher.stop for patcher in patchers]
    patcher_cleanups = []
    for function, args, kwargs in test._cleanups[cleanups:]:  # pylint: disable=protected-access
        if function in patcher_stops and not args and not kwargs:
            patcher_cleanups.append(function)
        elif function != test.stop_time_travel:
            # (the cleanups of setUp the cache can't repeat: the test runs it itself)
            return
    try:
        snapshot = {
            "documents": {collection.name: list(collection.find()) for collection in collections},
            # (the attributes keep the patchers themselves: the test stops the ones the cache starts)
            "attrs": deepcopy(_attrs(test), _memo(patchers)),
            "authorization": test.app.authorization,
            "now": get_now(),
            "patchers": patchers,
            "patcher_cleanups": patcher_cleanups,
        }
    except Exception:  # pylint: disable=broad-except
        # (the attributes of the test can't be copied)
        return
    _snapshots[type(test)] = snapshot
    while len(_snapshots) > TEST_CLASS_CACHE_SIZE:
        _snapshots.popitem(last=False)


def _restore(test, snapshot):
    # the effects of setUp outside the test: the document service (BaseWebTest.setUp), the patches
    test.setUpDS()
    for patcher in snapshot["patchers"]:
        patcher.start()
    for function in snapshot["patcher_cleanups"]:
        test.addCleanup(function)
    test.time_travel = None
    # the time of the snapshot goes on (as after setUp)
    test.travel_to(snapshot["now"])
    database = test.mongodb.database
    for name, documents in snapshot["documents"].items():
        database[name].delete_many({})
        if documents:
            database[name].insert_many(deepcopy(documents))
    for name, value in deepcopy(snapshot["attrs"], _memo(snapshot["patchers"])).items():
        setattr(test, name, value)
    test.app.authorization = snapshot["authorization"]


def _collections(test):
    mongodb = test.mongodb
    return [collection.collection for collection in mongodb.collections.values()] + [mongodb.get_sequences_collection()]


def _attrs(test):
    """
    The attributes setUp has set: the data and the patchers, not the methods (the test method of the mock
    decorators is the attribute of the test); the time travel of the test is restored by the time
    """
    return {
        k: v
        for k, v in vars(test).items()
        if not k.startswith("_") and k != "time_travel" and (not callable(v) or isinstance(v, mock._patch))  # type: ignore[attr-defined] # pylint: disable=protected-access
    }


def _memo(patchers):
    """deepcopy keeps the patchers as they are"""
    return {id(patcher): patcher for patcher in patchers}
