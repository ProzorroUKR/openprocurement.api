from openprocurement.tender.core.procedure.models.lot import PatchLot
from openprocurement.tender.core.procedure.state.lot import LotStateMixin
from openprocurement.tender.limited.procedure.models.lot import (
    LimitedLot,
    LimitedPatchLot,
    LimitedPostLot,
    NegotiatedWithoutPriorNoticeLot,
    NegotiatedWithoutPriorNoticePostLot,
)
from openprocurement.tender.limited.procedure.state.tender_details import (
    NegotiatedWithoutPriorNoticeTenderDetailsState,
    NegotiationTenderDetailsState,
)


class NegotiationLotState(LotStateMixin, NegotiationTenderDetailsState):
    post_data_model = LimitedPostLot
    patch_data_model = LimitedPatchLot
    data_model = LimitedLot


class NegotiatedWithoutPriorNoticeLotState(LotStateMixin, NegotiatedWithoutPriorNoticeTenderDetailsState):
    post_data_model = NegotiatedWithoutPriorNoticePostLot
    patch_data_model = PatchLot
    data_model = NegotiatedWithoutPriorNoticeLot
