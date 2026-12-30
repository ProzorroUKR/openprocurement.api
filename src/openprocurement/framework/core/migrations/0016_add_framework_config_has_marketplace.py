import logging
from unittest.mock import ANY

from pymongo import UpdateOne

from openprocurement.api.migrations.base import (
    PymongoCollectionMigration,
    migrate_collection,
)

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)


class Migration(PymongoCollectionMigration):
    description = "Add hasMarketplace to framework configs"

    collection_name = "frameworks"

    append_revision = False

    update_date_modified: bool = False
    update_feed_position: bool = False

    log_every: int = 100000
    bulk_max_size: int = 500

    def get_filter(self):
        return {"config.hasMarketplace": {"$exists": False}}

    def get_projection(self) -> dict:
        return {"config": 1}

    def update_document(self, doc, context=None):
        if doc["config"].get("hasMarketplace") is None:
            doc["config"]["hasMarketplace"] = False
        return doc

    def run_test(self):
        mock_collection = self.run_test_data(
            [
                {
                    "_id": "39e5353444754b2fbe42bf0282ac951d",
                    "_rev": "1-b2e0f794769c490bacdb8053df816d10",
                    "config": {
                        "restricted": False,
                        "hasItems": False,
                    },
                },
                {
                    "_id": "3b2804fb60b94d6ca35192ed6baafb4c",
                    "_rev": "1-a60c88126b244e4fbeed3522268a90c7",
                    "config": {
                        "restricted": True,
                        "hasItems": True,
                    },
                },
            ],
        )

        mock_collection.bulk_write.assert_called_once_with(
            [
                UpdateOne(
                    {
                        "_id": "39e5353444754b2fbe42bf0282ac951d",
                        "_rev": "1-b2e0f794769c490bacdb8053df816d10",
                    },
                    [
                        {
                            "$set": {
                                "_id": "39e5353444754b2fbe42bf0282ac951d",
                                "_rev": "1-b2e0f794769c490bacdb8053df816d10",
                                "config": {
                                    "restricted": False,
                                    "hasItems": False,
                                    "hasMarketplace": False,
                                },
                            }
                        },
                        {
                            "$set": {
                                "_rev": ANY,
                            }
                        },
                    ],
                ),
                UpdateOne(
                    {
                        "_id": "3b2804fb60b94d6ca35192ed6baafb4c",
                        "_rev": "1-a60c88126b244e4fbeed3522268a90c7",
                    },
                    [
                        {
                            "$set": {
                                "_id": "3b2804fb60b94d6ca35192ed6baafb4c",
                                "_rev": "1-a60c88126b244e4fbeed3522268a90c7",
                                "config": {
                                    "restricted": True,
                                    "hasItems": True,
                                    "hasMarketplace": False,
                                },
                            }
                        },
                        {
                            "$set": {
                                "_rev": ANY,
                            }
                        },
                    ],
                ),
            ]
        )


if __name__ == "__main__":
    migrate_collection(Migration)
