from prozorro_cdb.api.application import Application
from prozorro_cdb.contracting.core.database import ContractCollection


def main(app: Application, *_) -> None:
    app.db.add_collection(
        ContractCollection.object_name,
        ContractCollection,
    )
