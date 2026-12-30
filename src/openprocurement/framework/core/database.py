import re

from pymongo import ASCENDING, IndexModel, UpdateOne

from openprocurement.api.context import (
    get_db_session,
    get_request,
    get_request_real_now,
    get_request_time_offset,
)
from openprocurement.api.database import (
    BaseCollection,
    get_public_modified,
    get_public_ts,
)


def get_next_rev():
    """_rev of the next revision calculated by mongodb itself, for the updates that never read the document"""
    return {
        "$concat": [
            {"$toString": {"$add": [{"$toInt": {"$arrayElemAt": [{"$split": ["$_rev", "-"]}, 0]}}, 1]}},
            "-",
            {"$replaceAll": {"input": {"$toString": {"$rand": {}}}, "find": ".", "replacement": ""}},
        ]
    }


def get_appended_revisions(changes):
    """
    The history of a document updated in bulk: the same revision append_revision writes,
    built as an expression, so that the previous _rev and the previous values
    are taken by mongodb itself and the document is never read
    """
    revision = {
        "author": get_request().authenticated_userid,
        "changes": changes,
        "rev": "$_rev",
        "date": get_request_real_now().isoformat(),
    }
    if time_offset := get_request_time_offset():
        revision["time_offset"] = int(time_offset.total_seconds())
    return {"$concatArrays": [{"$ifNull": ["$revisions", []]}, [revision]]}


class FrameworkCollection(BaseCollection):
    object_name = "framework"

    def save(self, data, insert=False, modified=True):
        self.store.save_data(self.collection, data, insert=insert, modified=modified)


class SubmissionCollection(BaseCollection):
    object_name = "submission"

    def save(self, data, insert=False, modified=True):
        self.store.save_data(self.collection, data, insert=insert, modified=modified)

    def get_indexes(self):
        indexes = super().get_indexes()
        for_framework_by_public_modified = IndexModel(
            [("frameworkID", ASCENDING), ("public_modified", ASCENDING)],
            name="for_framework_by_public_modified",
            partialFilterExpression={
                "is_public": True,
            },
        )
        indexes.append(for_framework_by_public_modified)
        return indexes

    def count_submissions_by_framework_id(self, framework_id, identifier_id, status):
        result = self.collection.count_documents(
            filter={
                "tenderers.identifier.id": identifier_id,
                "status": status,
                # there is an index for these two below
                "frameworkID": framework_id,
                "is_public": True,
            },
        )
        return result

    def invalidate_submissions(self, framework_id, invalidation_date):
        result = self.collection.update_many(
            filter={
                "status": "pending",
                "date": {"$lt": invalidation_date},
                # there is an index for these two below
                "frameworkID": framework_id,
                "is_public": True,
            },
            update=[
                {
                    "$set": {
                        "status": "invalid",
                        "date": invalidation_date,
                        "dateModified": get_request_real_now().isoformat(),
                        "revisions": get_appended_revisions(
                            [
                                {"op": "replace", "path": "/status", "value": "$status"},
                                {"op": "replace", "path": "/date", "value": "$date"},
                            ]
                        ),
                        "_rev": get_next_rev(),
                        "public_modified": get_public_modified(),
                        "public_ts": get_public_ts(),
                    }
                }
            ],
            session=get_db_session(),
        )
        return result.modified_count

    def list_pending_submissions(self, framework_id):
        """Only the fields a qualification is built from: the documents themselves are not needed"""
        result = self.collection_primary.find(
            filter={
                "status": "pending",
                # there is an index for these two below
                "frameworkID": framework_id,
                "is_public": True,
            },
            projection={"owner": True, "owner_token": True, "config": True},
            session=get_db_session(),
        )
        return list(result)

    def disclose_submissions(self, qualification_ids, date_published):
        """
        One round trip for all the submissions of the framework: qualification_ids maps
        the submission id to the id of the qualification created for it
        """
        date_modified = get_request_real_now().isoformat()
        operations = [
            UpdateOne(
                {"_id": submission_id},
                [
                    {
                        "$set": {
                            "status": "active",
                            "qualificationID": qualification_id,
                            "datePublished": date_published,
                            "date": date_published,
                            "dateModified": date_modified,
                            "revisions": get_appended_revisions(
                                [
                                    {"op": "replace", "path": "/status", "value": "$status"},
                                    {"op": "replace", "path": "/date", "value": "$date"},
                                    {"op": "remove", "path": "/datePublished"},
                                    {"op": "remove", "path": "/qualificationID"},
                                ]
                            ),
                            "_rev": get_next_rev(),
                            "public_modified": get_public_modified(),
                            "public_ts": get_public_ts(),
                        }
                    }
                ],
            )
            for submission_id, qualification_id in qualification_ids.items()
        ]
        result = self.collection.bulk_write(operations, ordered=False, session=get_db_session())
        return result.modified_count

    def count_total_submissions_by_framework_id(self, framework_id):
        result = self.collection.count_documents(
            filter={
                "status": {"$nin": ["draft", "deleted"]},
                # there is an index for these two below
                "frameworkID": framework_id,
                "is_public": True,
            },
        )
        return result


class AgreementCollection(BaseCollection):
    object_name = "agreement"

    def save(self, data, insert=False, modified=True):
        if isinstance(data, dict):
            self.store.save_data(self.collection, data, insert=insert, modified=modified)
        else:  # needed for relocation api as it is not refactored yet
            super().save(data, insert=False, modified=True)

    def get_indexes(self):
        indexes = super().get_indexes()
        for_framework_by_public_modified = IndexModel(
            [("frameworkID", ASCENDING), ("public_modified", ASCENDING)],
            name="for_framework_by_public_modified",
            partialFilterExpression={
                "is_public": True,
            },
        )
        indexes.append(for_framework_by_public_modified)

        by_classification = IndexModel(
            [("classification.id", ASCENDING)],
            name="by_classification",
            partialFilterExpression={
                "is_public": True,
                "status": "active",
            },
        )
        indexes.append(by_classification)
        return indexes

    def list_by_classification_id(self, classification_id):
        escaped_classification_id = re.escape(classification_id)
        result = list(
            self.collection.find(
                filter={
                    "classification.id": {"$regex": f"^{escaped_classification_id}"},
                    "is_public": True,
                    "status": "active",
                },
                projection=[
                    "classification",
                    "additionalClassifications",
                    "status",
                    "id",
                    "contracts",
                    "dateModified",
                    "config",
                ],
            )
        )
        # print(
        #     self.collection.find(
        #         filter={
        #             "classification.id": {"$regex": f"^{classification_id}"},
        #             "is_public": True,
        #             "status": "active",
        #         },
        #     ).explain()["executionStats"]["executionStages"]
        # )
        return result

    def has_active_suspended_contracts(self, framework_id, identifier_id):
        result = list(
            self.collection.find(
                filter={
                    "contracts": {
                        "$elemMatch": {
                            "status": {"$in": ["active", "suspended"]},
                            "suppliers.identifier.id": identifier_id,
                        }
                    },
                    # there is an index for these two below
                    "frameworkID": framework_id,
                    "is_public": True,
                },
                projection=["_id"],
                limit=1,
            )
        )
        return bool(result)


class QualificationCollection(BaseCollection):
    object_name = "qualification"

    def save(self, data, insert=False, modified=True):
        self.store.save_data(self.collection, data, insert=insert, modified=modified)

    def get_indexes(self):
        indexes = super().get_indexes()
        for_framework_by_status = IndexModel(
            [("frameworkID", ASCENDING), ("status", ASCENDING)],
            name="for_framework_by_status",
            partialFilterExpression={
                "is_public": True,
            },
        )
        indexes.append(for_framework_by_status)
        return indexes

    def insert_qualifications(self, qualifications):
        """One round trip for all the qualifications created by a single framework event"""
        operations = []
        for qualification in qualifications:
            uid, revision, pipeline = self.store.build_save_pipeline(qualification, insert=True)
            operations.append(UpdateOne({"_id": uid, "_rev": revision}, pipeline, upsert=True))
        result = self.collection.bulk_write(operations, ordered=False, session=get_db_session())
        return len(result.upserted_ids)

    def cancel_pending_qualifications(self, framework_id, date):
        """The qualifications of the cancelled framework: one round trip, no matter how many of them are pending"""
        result = self.collection.update_many(
            filter={
                "status": "pending",
                # there is an index for these two below
                "frameworkID": framework_id,
                "is_public": True,
            },
            update=[
                {
                    "$set": {
                        "status": "cancelled",
                        "date": date,
                        "dateModified": get_request_real_now().isoformat(),
                        "revisions": get_appended_revisions(
                            [
                                {"op": "replace", "path": "/status", "value": "$status"},
                                {"op": "replace", "path": "/date", "value": "$date"},
                            ]
                        ),
                        "_rev": get_next_rev(),
                        "public_modified": get_public_modified(),
                        "public_ts": get_public_ts(),
                    }
                },
                {"$unset": "next_check"},
            ],
            session=get_db_session(),
        )
        return result.modified_count

    def has_pending_initial_qualifications(self, framework_id, qualification_id):
        """The qualification of the request is excluded: its decision is not saved yet"""
        result = self.collection_primary.find_one(
            filter={
                "status": "pending",
                "config.initialSubmission": True,
                "_id": {"$ne": qualification_id},
                # there is an index for these two below
                "frameworkID": framework_id,
                "is_public": True,
            },
            projection={"_id": True},
            session=get_db_session(),
        )
        return result is not None
