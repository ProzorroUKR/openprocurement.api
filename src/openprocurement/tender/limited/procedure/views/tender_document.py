from cornice.resource import resource

from openprocurement.api.constants import ProcurementMethodType
from openprocurement.tender.core.procedure.views.tender_document import (
    TenderDocumentResource,
)
from openprocurement.tender.limited.procedure.state.tender_document import (
    LimitedTenderDocumentState,
    NegotiatedWithoutPriorNoticeTenderDocumentState,
)


@resource(
    name="reporting:Tender Documents",
    collection_path="/tenders/{tender_id}/documents",
    path="/tenders/{tender_id}/documents/{document_id}",
    procurementMethodType=ProcurementMethodType.REPORTING,
    description="Tender related binary files (PDFs, etc.)",
)
class ReportingTenderDocumentResource(TenderDocumentResource):
    state_class = LimitedTenderDocumentState


@resource(
    name="negotiation:Tender Documents",
    collection_path="/tenders/{tender_id}/documents",
    path="/tenders/{tender_id}/documents/{document_id}",
    procurementMethodType=ProcurementMethodType.NEGOTIATION,
    description="Tender related binary files (PDFs, etc.)",
)
class NegotiationTenderDocumentResource(ReportingTenderDocumentResource):
    pass


@resource(
    name="negotiation.quick:Tender Documents",
    collection_path="/tenders/{tender_id}/documents",
    path="/tenders/{tender_id}/documents/{document_id}",
    procurementMethodType=ProcurementMethodType.NEGOTIATION_QUICK,
    description="Tender related binary files (PDFs, etc.)",
)
class NegotiationQuickTenderDocumentResource(ReportingTenderDocumentResource):
    pass


@resource(
    name="negotiatedWithoutPriorNotice:Tender Documents",
    collection_path="/tenders/{tender_id}/documents",
    path="/tenders/{tender_id}/documents/{document_id}",
    procurementMethodType=ProcurementMethodType.NEGOTIATED_WITHOUT_PRIOR_NOTICE,
    description="Tender related binary files (PDFs, etc.)",
)
class NegotiatedWithoutPriorNoticeTenderDocumentResource(TenderDocumentResource):
    state_class = NegotiatedWithoutPriorNoticeTenderDocumentState
