from openprocurement.tender.arma.procedure.models.award import ARMAAward
from openprocurement.tender.arma.procedure.state.tender import (
    ComplexAssetTenderState,
    SimpleAssetTenderState,
)
from openprocurement.tender.core.procedure.state.award import AwardStateMixin


class ARMAAwardStateMixin(AwardStateMixin):
    data_model = ARMAAward
    award_class = ARMAAward

    items_delivery_required: bool = True


class ComplexAssetAwardState(ARMAAwardStateMixin, ComplexAssetTenderState):
    pass


class SimpleAssetAwardState(ARMAAwardStateMixin, SimpleAssetTenderState):
    pass
