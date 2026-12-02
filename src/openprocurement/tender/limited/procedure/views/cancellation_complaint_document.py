from cornice.resource import resource

from openprocurement.api.constants import ProcurementMethodType
from openprocurement.tender.core.procedure.views.cancellation_complaint_document import (
    CancellationComplaintDocumentResource,
)
from openprocurement.tender.limited.procedure.state.cancellation_complaint_documents import (
    NegotiationCancellationComplaintDocumentState,
)


@resource(
    name="negotiation:Tender Cancellation Complaint Documents",
    collection_path="/tenders/{tender_id}/cancellations/{cancellation_id}/complaints/{complaint_id}/documents",
    path="/tenders/{tender_id}/cancellations/{cancellation_id}/complaints/{complaint_id}/documents/{document_id}",
    procurementMethodType=ProcurementMethodType.NEGOTIATION,
    description="Tender negotiation cancellation complaint documents",
)
class NegotiationCancellationComplaintDocumentResource(CancellationComplaintDocumentResource):
    state_class = NegotiationCancellationComplaintDocumentState


@resource(
    name="negotiation.quick:Tender Cancellation Complaint Documents",
    collection_path="/tenders/{tender_id}/cancellations/{cancellation_id}/complaints/{complaint_id}/documents",
    path="/tenders/{tender_id}/cancellations/{cancellation_id}/complaints/{complaint_id}/documents/{document_id}",
    procurementMethodType=ProcurementMethodType.NEGOTIATION_QUICK,
    description="Tender negotiation.quick cancellation complaint documents",
)
class NegotiationQuickCancellationComplaintDocumentResource(CancellationComplaintDocumentResource):
    state_class = NegotiationCancellationComplaintDocumentState


@resource(
    name="negotiatedWithoutPriorNotice:Tender Cancellation Complaint Documents",
    collection_path="/tenders/{tender_id}/cancellations/{cancellation_id}/complaints/{complaint_id}/documents",
    path="/tenders/{tender_id}/cancellations/{cancellation_id}/complaints/{complaint_id}/documents/{document_id}",
    procurementMethodType=ProcurementMethodType.NEGOTIATED_WITHOUT_PRIOR_NOTICE,
    description="Tender negotiatedWithoutPriorNotice cancellation complaint documents",
)
class NegotiatedWithoutPriorNoticeCancellationComplaintDocumentResource(CancellationComplaintDocumentResource):
    pass
