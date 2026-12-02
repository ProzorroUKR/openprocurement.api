from cornice.resource import resource

from openprocurement.api.constants import ProcurementMethodType
from openprocurement.tender.core.procedure.views.lot import TenderLotResource
from openprocurement.tender.limited.procedure.state.lot import (
    NegotiatedWithoutPriorNoticeLotState,
    NegotiationLotState,
)


@resource(
    name="negotiation.quick:Tender Lots",
    collection_path="/tenders/{tender_id}/lots",
    path="/tenders/{tender_id}/lots/{lot_id}",
    procurementMethodType=ProcurementMethodType.NEGOTIATION_QUICK,
    description="Tender limited negotiation quick lots",
)
class TenderLimitedNegotiationQuickLotResource(TenderLotResource):
    state_class = NegotiationLotState


@resource(
    name="negotiation:Tender Lots",
    collection_path="/tenders/{tender_id}/lots",
    path="/tenders/{tender_id}/lots/{lot_id}",
    procurementMethodType=ProcurementMethodType.NEGOTIATION,
    description="Tender limited negotiation lots",
)
class TenderLimitedNegotiationLotResource(TenderLimitedNegotiationQuickLotResource):
    pass


@resource(
    name="negotiatedWithoutPriorNotice:Tender Lots",
    collection_path="/tenders/{tender_id}/lots",
    path="/tenders/{tender_id}/lots/{lot_id}",
    procurementMethodType=ProcurementMethodType.NEGOTIATED_WITHOUT_PRIOR_NOTICE,
    description="Tender limited negotiatedWithoutPriorNotice lots",
)
class TenderLimitedNegotiatedWithoutPriorNoticeLotResource(TenderLotResource):
    state_class = NegotiatedWithoutPriorNoticeLotState
