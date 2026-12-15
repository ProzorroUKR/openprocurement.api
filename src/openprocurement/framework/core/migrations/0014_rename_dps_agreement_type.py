import logging
from unittest.mock import ANY

from pymongo import UpdateOne

from openprocurement.api.constants import AgreementType
from openprocurement.api.migrations.base import (
    PymongoCollectionMigration,
    migrate_collection,
)

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)


class Migration(PymongoCollectionMigration):
    description = "Migrating agreementType from dynamicPurchasingSystem to defensePurchasingSystem"

    collection_name = "agreements"

    append_revision = False

    update_date_modified: bool = True
    update_feed_position: bool = True

    log_every: int = 100000
    bulk_max_size: int = 500

    def get_filter(self):
        return {
            "agreementType": "dynamicPurchasingSystem",
        }

    def get_projection(self) -> dict:
        return {
            "agreementType": 1,
        }

    def update_document(self, doc, context=None):
        if doc["agreementType"] == "dynamicPurchasingSystem":
            doc["agreementType"] = "defensePurchasingSystem"

            assert doc["agreementType"] == AgreementType.DEFENSE_PURCHASING_SYSTEM

        return doc

    def run_test(self):
        mock_collection = self.run_test_data(
            [
                {
                    "_id": "39e5353444754b2fbe42bf0282ac951d",
                    "_rev": "1-b2e0f794769c490bacdb8053df816d10",
                    "agreementType": "dynamicPurchasingSystem",
                }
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
                                "agreementType": "defensePurchasingSystem",
                            }
                        },
                        {
                            "$set": {
                                "_rev": ANY,
                            }
                        },
                        {
                            "$set": {
                                "dateModified": ANY,
                            }
                        },
                        {
                            "$set": {
                                "public_modified": ANY,
                                "public_ts": ANY,
                            }
                        },
                    ],
                )
            ]
        )


if __name__ == "__main__":
    migrate_collection(Migration)
