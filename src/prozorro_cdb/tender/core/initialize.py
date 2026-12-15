from prozorro_cdb.api.application import Application
from prozorro_cdb.tender.core.database import TenderCollection


def main(app: Application, *_) -> None:
    app.db.add_collection(
        TenderCollection.object_name,
        TenderCollection,
    )
