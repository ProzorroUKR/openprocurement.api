from cornice.resource import resource

from openprocurement.api.constants import ProcurementMethodType
from openprocurement.tender.core.procedure.state.tender import TenderState
from openprocurement.tender.core.procedure.views.chronograph import (
    TenderChronographResource,
)


@resource(
    name="negotiation:Tender Chronograph",
    path="/tenders/{tender_id}/chronograph",
    procurementMethodType=ProcurementMethodType.NEGOTIATION,
    description="Tender chronograph",
)
class NegotiationChronographResource(TenderChronographResource):
    state_class = TenderState


@resource(
    name="negotiation.quick:Tender Chronograph",
    path="/tenders/{tender_id}/chronograph",
    procurementMethodType=ProcurementMethodType.NEGOTIATION_QUICK,
    description="Tender chronograph",
)
class NegotiationQuickChronographResource(TenderChronographResource):
    state_class = TenderState


@resource(
    name="negotiatedWithoutPriorNotice:Tender Chronograph",
    path="/tenders/{tender_id}/chronograph",
    procurementMethodType=ProcurementMethodType.NEGOTIATED_WITHOUT_PRIOR_NOTICE,
    description="Tender chronograph",
)
class NegotiatedWithoutPriorNoticeChronographResource(TenderChronographResource):
    pass
