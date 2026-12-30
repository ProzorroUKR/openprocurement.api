from openprocurement.api.procedure.models.address import Address
from openprocurement.api.procedure.models.item import (
    AdditionalClassification as BaseAdditionalClassification,
)
from openprocurement.api.procedure.models.item import (
    CPVClassification,
    TechFeatureItemMixin,
)
from openprocurement.api.procedure.models.item import Item as BaseItem
from openprocurement.api.procedure.models.period import PeriodEndRequired
from openprocurement.api.procedure.models.unit import ItemUnit


class Item(BaseItem):
    classification: CPVClassification
    additionalClassifications: list[BaseAdditionalClassification] = []
    deliveryDate: PeriodEndRequired
    deliveryAddress: Address
    unit: ItemUnit


class MarketplaceItem(TechFeatureItemMixin, BaseItem):
    classification: CPVClassification
    additionalClassifications: list[BaseAdditionalClassification] = []
    active: bool = True
