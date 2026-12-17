import builtins
import os
from contextlib import asynccontextmanager
from contextvars import ContextVar, Token
from decimal import Decimal
from logging import getLogger
from time import monotonic
from typing import Any, Self, TypeVar
from uuid import uuid4

from bson.codec_options import CodecOptions, TypeCodec, TypeRegistry
from bson.decimal128 import Decimal128
from pydantic import BaseModel
from pymongo import ASCENDING, DESCENDING, AsyncMongoClient, IndexModel, ReadPreference, ReturnDocument
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.asynchronous.collection import AsyncCollection
from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern

from prozorro_cdb.api.context import get_real_now_async, get_request_logging_context

logger = getLogger("{}.init".format(__name__))


#  mongodb
class MongodbResourceConflict(Exception):
    """
    On doc update we pass _id and _rev as filter
    _rev can be changed by concurrent requests
    then update_one(or replace_one) doesn't find any document to update and returns matched_count = 0
    that causes MongodbResourceConflict that is shown to the User as 409 response code
    that means they have to retry his request
    """


class DecimalCodec(TypeCodec):
    python_type = Decimal  # the Python type acted upon by this type codec
    bson_type = Decimal128  # the BSON type acted upon by this type codec

    def transform_python(self, value):
        """Function that transforms a custom type value into a type
        that BSON can encode."""
        return Decimal128(value)

    def transform_bson(self, value):
        """Function that transforms a vanilla BSON type value into our
        custom type."""
        return value.to_decimal()


type_registry = TypeRegistry(
    [
        DecimalCodec(),
    ],
)
codec_options = CodecOptions(type_registry=type_registry)


# How many seconds behind "now" the forward feed lags.
# Prevents race conditions where $$NOW is captured at operation start,
# not at commit time — concurrent writes can commit out-of-order and
# permanently disappear from the feed for crawlers.
# Uses MongoDB's own $$NOW to avoid clock drift between API and DB servers.
# See: docs/source/developers/projects/cdb/feed_ordering.rst
FEED_WATERMARK_SECONDS = int(os.environ.get("FEED_WATERMARK_SECONDS", "1"))

# Non-transactional save_data (update_one) longer than this is logged with
# MESSAGE_ID "save_data_duration_exceeded". $$NOW is fixed at the operation start,
# but the write can wait (another transaction holding the document, WiredTiger tickets, eviction)
# and become visible much later. See: docs/source/developers/projects/cdb/feed_ordering.rst
SAVE_DATA_DURATION_WARNING_SECONDS = float(
    os.environ.get("SAVE_DATA_DURATION_WARNING_SECONDS", FEED_WATERMARK_SECONDS / 2)
)


# How save_data writes the document:
# - "replace": the whole document is replaced;
# - "partial_strict" (default): only the changed fields are written when the fields of the document are the same
#   (the result is the same as the replacement), else the whole document is replaced;
# - "partial": only the changed fields are written, the new fields are added after the others
#   (the order of the fields differs from the replacement).
# The update needs the document as the request has read it (data_src), else the whole document is replaced.
SAVE_MODE_REPLACE = "replace"
SAVE_MODE_PARTIAL_STRICT = "partial_strict"
SAVE_MODE_PARTIAL = "partial"
SAVE_MODES = (SAVE_MODE_REPLACE, SAVE_MODE_PARTIAL_STRICT, SAVE_MODE_PARTIAL)
SAVE_MODE = os.environ.get("SAVE_MODE", SAVE_MODE_PARTIAL_STRICT)
if SAVE_MODE not in SAVE_MODES:
    raise ValueError(f"SAVE_MODE must be one of {SAVE_MODES}, got {SAVE_MODE!r}")


def get_public_modified():
    public_modified = {"$divide": [{"$toLong": "$$NOW"}, 1000]}
    return public_modified


# the fields save_data sets on every save (and the ones the reading excludes: is_public, is_test)
SAVE_DATA_FIELDS = ("_id", "_rev", "is_public", "is_test", "public_modified", "public_ts")


def is_same_data(value, other):
    """
    the values are the same in the database: the types and the order of the keys too (1 == 1.0, {a, b} == {b, a}),
    the exponent of the decimals too (Decimal("0.1") == Decimal("0.10"))
    """
    if value is other:
        return True
    value_type = type(value)
    # not isinstance: bool is an int (True == 1 would keep 1 in the database)
    if value_type is not type(other):  # pylint: disable=unidiomatic-typecheck
        return False
    if value_type is dict:
        return list(value) == list(other) and all(is_same_data(v, other[k]) for k, v in value.items())
    if value_type is list:
        return len(value) == len(other) and all(is_same_data(v, o) for v, o in zip(value, other))
    if value_type is Decimal:
        return value.as_tuple() == other.as_tuple()
    return value == other


class MongodbStore:
    collections = {}
    instance = None

    @classmethod
    def create_instance(cls, settings) -> Self:
        if cls.instance is None:
            cls.instance = cls(settings)
        return cls.instance

    @classmethod
    def get_instance(cls) -> Self:
        if cls.instance is None:
            raise RuntimeError("DB is not initialized")
        return cls.instance

    @classmethod
    def drop_instance(cls) -> Self:
        cls.instance = None

    def __init__(self, settings):
        self.settings = settings

        db_name = os.environ.get("DB_NAME", settings["mongodb.db_name"])
        mongodb_uri = os.environ.get("MONGODB_URI", settings["mongodb.uri"])
        max_pool_size = int(os.environ.get("MONGODB_MAX_POOL_SIZE", settings["mongodb.max_pool_size"]))
        min_pool_size = int(os.environ.get("MONGODB_MIN_POOL_SIZE", settings["mongodb.min_pool_size"]))

        # https://docs.mongodb.com/manual/core/causal-consistency-read-write-concerns/#causal-consistency-and-read-and-write-concerns
        raw_read_preference = os.environ.get(
            "READ_PREFERENCE",
            settings.get("mongodb.read_preference", "SECONDARY_PREFERRED"),
        )
        raw_w_concert = os.environ.get("WRITE_CONCERN", settings.get("mongodb.write_concern", "majority"))
        raw_r_concern = os.environ.get("READ_CONCERN", settings.get("mongodb.read_concern", "majority"))
        self.connection = AsyncMongoClient(
            mongodb_uri,
            maxPoolSize=max_pool_size,
            minPoolSize=min_pool_size,
        )
        self.database = self.connection.get_database(
            db_name,
            read_preference=getattr(ReadPreference, raw_read_preference),
            write_concern=WriteConcern(w=int(raw_w_concert) if raw_w_concert.isnumeric() else raw_w_concert),
            read_concern=ReadConcern(level=raw_r_concern),
            codec_options=codec_options,
        )

        self.add_collection("sequences", SequencesCollection)

    def __getattr__(self, name):
        """
        Used in code related to specific packages, like:
        >>> store = MongodbStore(settings)
        >>> store.add_collection("tenders", TenderCollection)
        >>> store.add_collection("plans", PlanCollection)
        >>> store.plans.get(uid)
        >>> store.tenders.save(doc)
        >>> store.tenders.count(filters)

        :param name: collection name
        :return: collection instance
        """
        if name in self.collections:
            return self.collections[name]
        raise AttributeError(f"MongodbStore has no attribute {name}: {list(self.collections.keys())}")

    def add_collection(self, name, cls):
        self.collections[name] = cls(self, self.settings)

    async def create_indexes(self, *_):
        for collection in self.collections.values():
            await collection.create_indexes()

    @staticmethod
    def get_next_rev(current_rev=None):
        """
        This mimics couchdb _rev field
        that prevents concurrent updates
        :param current_rev:
        :return:
        """
        if current_rev:
            version, _ = current_rev.split("-")
            version = int(version)
        else:
            version = 1
        next_rev = f"{version + 1}-{uuid4().hex}"
        return next_rev

    @staticmethod
    async def get(collection, uid, first_revision_only=False):
        projection = {
            "is_public": False,
            "is_test": False,
        }
        if first_revision_only:
            # read-only requests need only the first revision (get_first_revision_date),
            # so the whole history is neither transferred nor decoded
            projection["revisions"] = {"$slice": 1}
        res = await collection.find_one(
            {"_id": uid},
            projection=projection,
            session=get_db_session_async(),
        )
        return res

    async def list(
        self,
        collection,
        fields,
        inclusive_filter: bool = False,
        offset_field="_id",
        offset_value=None,
        mode="all",
        descending=False,
        limit=0,
        filters=None,
    ):
        filters = filters or {}
        filters["is_public"] = True
        if mode == "test":
            filters["is_test"] = True
        elif mode != "_all_":
            filters["is_test"] = False
        if offset_value:
            suffix = "e" if inclusive_filter else ""
            operator = "$lt" if descending else "$gt"
            filters[offset_field] = {operator + suffix: offset_value}

        if offset_field == "public_modified" and FEED_WATERMARK_SECONDS > 0 and (not descending or not offset_value):
            # Watermark: exclude records newer than FEED_WATERMARK_SECONDS.
            # $$NOW is evaluated by MongoDB itself — no cross-server clock drift.
            # Skipped when FEED_WATERMARK_SECONDS=0 (e.g. in tests via monkeypatch).
            #
            # Applied to:
            #   - forward feed (not descending): always, to prevent crawlers from
            #     advancing past records that haven't committed yet.
            #   - descending feed WITHOUT offset (first page only): to guarantee that
            #     pm_max used as a forward-sync starting point is old enough that all
            #     concurrent writes with $$NOW <= pm_max have already committed.
            #     Without this, backward→forward sync can permanently miss records
            #     that were in-flight during the initial descending read.
            #   - descending WITH offset: skipped — paginating through historical data,
            #     no race condition possible for already-committed old records.
            filters["$expr"] = {
                "$lte": [
                    f"${offset_field}",
                    {
                        "$subtract": [
                            {"$divide": [{"$toLong": "$$NOW"}, 1000]},
                            FEED_WATERMARK_SECONDS,
                        ]
                    },
                ]
            }

        results = await collection.find(
            filter=filters,
            projection={f: 1 for f in fields},
            limit=limit,
            sort=((offset_field, DESCENDING if descending else ASCENDING),),
            session=get_db_session_async(),
        ).to_list(None)
        for e in results:
            self.rename_id(e)
        return results

    @staticmethod
    def get_save_pipeline(data, data_src):
        if data_src is not None and SAVE_MODE != SAVE_MODE_REPLACE:
            pipeline = MongodbStore.get_partial_update(data, data_src, SAVE_MODE)
            if pipeline:
                return pipeline
        return [{"$replaceWith": {"$literal": data}}]

    @staticmethod
    def get_partial_update(data, data_src, mode):
        """
        The pipeline of the update of the fields of the document that have changed since the request has read it
        (data_src, the revision the update replaces): mongodb doesn't get, parse and write the whole document again.
        None if the update can't be partial (the whole document is replaced):
        - mode "partial_strict" (SAVE_MODE): the fields are the same and in the same order,
          so the result is the same as the replacement (the order of the fields of the API responses),
          else ("partial") the new fields are added after the others and the removed ones are unset;
        - the changed fields are written as they are (the strict comparison: the types, the order of the keys);
        - the new revisions are appended (the request may have read only the first revision).
        """
        fields = [k for k in data if k not in SAVE_DATA_FIELDS]
        src_fields = [k for k in data_src if k not in SAVE_DATA_FIELDS]
        if mode == SAVE_MODE_PARTIAL_STRICT and fields != src_fields:
            return None
        changes = {}
        revisions = None
        for name, value in data.items():
            if name in data_src and is_same_data(value, data_src[name]):
                continue
            if name == "revisions" and name in data_src:
                src_revisions = data_src[name]
                if len(value) >= len(src_revisions) and is_same_data(value[: len(src_revisions)], src_revisions):
                    revisions = value[len(src_revisions) :]
                    continue
            changes[name] = {"$literal": value}
        pipeline: list[dict] = [{"$set": changes}]
        removed = [k for k in src_fields if k not in data]
        if removed:
            pipeline.append({"$unset": removed})
        if revisions:
            pipeline.append({"$set": {"revisions": {"$concatArrays": ["$revisions", {"$literal": revisions}]}}})
        return pipeline

    async def save_data(self, collection, data, data_src=None, insert=False, modified=True):
        """
        data_src: the document as the request has read it (the revision it saves), the update writes only the fields
        that have changed since then (see SAVE_MODE, get_partial_update), the whole document is replaced without it
        """
        uid = data.pop("id" if "id" in data else "_id")
        revision = data.pop("rev" if "rev" in data else "_rev", None)
        # data_src is usable only as the document of the revision the update replaces (the update filters by it)
        if insert or not data_src or data_src.get("_rev") != revision:
            data_src = None

        data["_id"] = uid
        data["_rev"] = self.get_next_rev(revision)
        data["is_public"] = data.get("status") not in ("draft", "deleted")
        data["is_test"] = data.get("mode") == "test"
        if "is_masked" in data and data.get("is_masked") is not True:
            data.pop("is_masked")

        # real time even with the sandbox time_offset: clients track the updates by it
        if insert:
            data["dateCreated"] = get_real_now_async().isoformat()  # TODO: THIS IS STATE CLASS RESPONSIBILITY
        if modified:
            data["dateModified"] = get_real_now_async().isoformat()  # TODO: THIS IS STATE CLASS RESPONSIBILITY

        pipeline = self.get_save_pipeline(data, data_src)
        if modified:
            pipeline.append(
                {
                    "$set": {
                        "public_modified": get_public_modified(),
                    }
                }
            )
        session = get_db_session_async()
        started_at = monotonic()
        result = await collection.update_one(
            {"_id": uid, "_rev": revision},
            pipeline,
            upsert=insert,
            session=session,
        )
        duration = monotonic() - started_at
        if not result.modified_count and not result.upserted_id:
            raise MongodbResourceConflict("Conflict while updating document. Please, retry")
        # inside a transaction the document becomes visible only at commit
        if modified and not (session and session.in_transaction):
            log_save_data_duration(collection.name, uid, duration)
        return data

    @staticmethod
    async def flush(collection):
        result = await collection.delete_many({})
        return result

    @staticmethod
    async def delete(collection, uid):
        result = await collection.delete_one({"_id": uid}, session=get_db_session_async())
        return result

    @staticmethod
    def rename_id(obj):
        if obj:
            obj["id"] = obj.pop("_id")
        return obj

    @staticmethod
    async def find(collection: AsyncCollection, filters: dict[str, Any]) -> builtins.list[Any]:
        result = await collection.find(filter=filters, session=get_db_session_async()).to_list(None)
        return result


SaveDataT = TypeVar("SaveDataT", bound=BaseModel)


class BaseCollection:
    store: MongodbStore
    object_name = "dummy"
    collection_name: str | None = None  # collection name can be hardcoded

    def __init__(self, store, settings):
        self.store = store
        if self.collection_name is None:
            self.collection_name = os.environ.get(
                f"{self.object_name.upper()}_COLLECTION",
                settings[f"mongodb.{self.object_name.lower()}_collection"],
            )
        self.collection = getattr(store.database, self.collection_name)

    def get_indexes(self) -> list[IndexModel]:
        public_modified_index = IndexModel(
            [
                ("public_modified", ASCENDING),
            ],
            name="public_modified",
        )
        real_by_public_modified_index = IndexModel(
            [
                ("public_modified", ASCENDING),
            ],
            name="real_by_public_modified",
            partialFilterExpression={
                "is_test": False,
                "is_public": True,
            },
        )
        test_by_public_modified_index = IndexModel(
            [
                ("public_modified", ASCENDING),
                ("existing_key", ASCENDING),
                # this hack key was used to allow index with the same fields
                # but different partial index filters
                # https://jira.mongodb.org/browse/SERVER-25023
                # this is not required anymore
                # but we keep it so we don't need to recreate the existing indexes
            ],
            name="test_by_public_modified",
            partialFilterExpression={
                "is_test": True,
                "is_public": True,
            },
        )
        all_by_public_modified_index = IndexModel(
            [
                ("public_modified", ASCENDING),
                ("surely_existing_key", ASCENDING),
                # this hack key was used to allow index with the same fields
                # but different partial index filters
                # https://jira.mongodb.org/browse/SERVER-25023
                # this is not required anymore
                # but we keep it so we don't need to recreate the existing indexes
            ],
            name="all_by_public_modified",
            partialFilterExpression={
                "is_public": True,
            },
        )
        return [
            public_modified_index,
            real_by_public_modified_index,
            test_by_public_modified_index,
            all_by_public_modified_index,
        ]

    async def create_indexes(self) -> None:
        indexes = self.get_indexes()
        # self.collection.drop_indexes()
        # index management probably shouldn't be a part of api initialization
        # a command like `migrate_db` could be called once per release
        # that can manage indexes and data migrations
        # for now I leave it here
        if indexes:
            await self.collection.create_indexes(indexes)

    async def save(self, obj: SaveDataT, data_src=None, insert=False, modified=True) -> SaveDataT:
        data = obj.model_dump(mode="json", warnings=False)
        update = await self.store.save_data(self.collection, data, data_src=data_src, insert=insert, modified=modified)
        update_obj = obj.model_copy(update=update)
        return update_obj

    async def get(self, uid, first_revision_only=False):
        # if a client doesn't use SESSION cookie, reading from primary solves the issues.
        # So client should use the cookie.
        doc = await self.store.get(self.collection, uid, first_revision_only=first_revision_only)
        return doc

    async def list(self, **kwargs):
        result = await self.store.list(self.collection, **kwargs)
        return result

    async def flush(self):
        await self.store.flush(self.collection)

    async def delete(self, uid):
        result = await self.store.delete(self.collection, uid)
        return result

    async def find(self, filters: dict[str, Any]):
        # if a client doesn't use SESSION cookie, reading from primary solves the issues.
        # So client should use the cookie.
        doc = await self.store.find(self.collection, filters)
        return doc


class SequencesCollection(BaseCollection):
    object_name = "sequences"
    collection_name = "sequences"

    async def get_next_value(self, uid):
        result = await self.collection.find_one_and_update(
            {"_id": uid},
            {"$inc": {"value": 1}},
            return_document=ReturnDocument.AFTER,
            upsert=True,
            session=get_db_session_async(),
        )
        return result["value"]

    def get_indexes(self) -> list[IndexModel]:
        return []


def get_mongodb() -> MongodbStore:
    return MongodbStore.get_instance()


def log_save_data_duration(collection_name, uid, duration):
    """
    Logs a warning if a non-transactional save_data that sets public_modified took too long.

    duration includes waiting for write concern (majority) - replication lag alone
    doesn't break feed ordering, but it can't be separated on the client side
    """
    if duration <= SAVE_DATA_DURATION_WARNING_SECONDS:
        return

    msg = {
        "MESSAGE_ID": "save_data_duration_exceeded",
        "SAVE_DATA_DURATION": round(duration, 3),
        "SAVE_DATA_COLLECTION": collection_name,
        "SAVE_DATA_ID": uid,
    }
    try:
        # don't pass msg as `extra` argument: it would be merged into the request logging context
        extra = {**get_request_logging_context(), **msg}
    except LookupError:  # outside of a request (migrations, scripts)
        extra = msg

    logger.warning(
        f"save_data {collection_name} {uid} took {duration:.3f}s, "
        f"threshold {SAVE_DATA_DURATION_WARNING_SECONDS}s, "
        f"feed watermark {FEED_WATERMARK_SECONDS}s",
        extra=extra,
    )


session_var: ContextVar[AsyncClientSession] = ContextVar("session")


def get_db_session_async() -> AsyncClientSession:
    return session_var.get()


def set_db_session_async(db_session) -> Token:
    return session_var.set(db_session)


def reset_db_session_async(token: Token) -> None:
    return session_var.reset(token)


@asynccontextmanager
async def atomic_transaction_async():
    db = get_mongodb().database
    session = get_db_session_async()
    async with await session.start_transaction(
        read_preference=db.read_preference,
        write_concern=db.write_concern,
        read_concern=db.read_concern,
    ):
        yield session
