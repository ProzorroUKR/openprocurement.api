from cornice.resource import resource
from pyramid.security import Allow, Everyone

from openprocurement.api.constants import ProcurementMethodType
from openprocurement.api.utils import context_unpack, json_view, update_logging_context
from openprocurement.tender.core.procedure.utils import save_tender
from openprocurement.tender.core.procedure.views.award import TenderAwardResource
from openprocurement.tender.core.utils import ProcurementMethodTypePredicate
from openprocurement.tender.limited.procedure.state.award import (
    NegotiatedWithoutPriorNoticeAwardState,
    NegotiationAwardState,
    NegotiationQuickAwardState,
    ReportingAwardState,
)


class LimitedAwardResource(TenderAwardResource):
    """the awards of the limited procedures: the owner creates (and deletes) them (the other procedures generate them)"""

    @json_view(
        content_type="application/json",
        permission="create_award",
    )
    def collection_post(self):
        self.state.validate_award_post_request()
        update_logging_context(self.request, {"award_id": "__new__"})

        tender = self.request.validated["tender"]
        award = self.request.validated["data"]
        self.state.award_on_post(award)

        if "awards" not in tender:
            tender["awards"] = []
        tender["awards"].append(award)

        if save_tender(self.request):
            self.LOGGER.info(
                f"Created tender award {award['id']}",
                extra=context_unpack(
                    self.request,
                    {"MESSAGE_ID": "tender_award_create"},
                    {"award_id": award["id"]},
                ),
            )
            self.request.response.status = 201
            route_prefix = ProcurementMethodTypePredicate.route_prefix(self.request)
            self.request.response.headers["Location"] = self.request.route_url(
                "{}:Tender Awards".format(route_prefix),
                tender_id=tender["_id"],
                award_id=award["id"],
            )
            return {"data": self.serializer_class(award, tender=tender).data}

    @json_view(
        permission="delete_award",
    )
    def delete(self):
        self.state.validate_award_delete_request()
        tender = self.request.validated["tender"]
        award = self.request.validated["award"]
        self.state.validate_award_delete_allowed(award)

        tender["awards"].remove(award)
        if not tender["awards"]:
            del tender["awards"]
        self.state.always(tender)

        saved = save_tender(self.request)

        if saved:
            self.LOGGER.info(
                f"Deleted tender award {award['id']}",
                extra=context_unpack(self.request, {"MESSAGE_ID": "tender_award_delete"}),
            )
            return {"data": self.serializer_class(award, tender=tender).data}


@resource(
    name="reporting:Tender Awards",
    collection_path="/tenders/{tender_id}/awards",
    path="/tenders/{tender_id}/awards/{award_id}",
    description="Tender awards",
    procurementMethodType=ProcurementMethodType.REPORTING,
)
class ReportingAwardResource(LimitedAwardResource):
    state_class = ReportingAwardState

    def __acl__(self):
        acl = [
            (Allow, Everyone, "view_tender"),
            (Allow, "g:brokers", "create_award"),
            (Allow, "g:brokers", "edit_award"),
            (Allow, "g:brokers", "upload_award_documents"),
            (Allow, "g:brokers", "edit_award_documents"),
            (Allow, "g:bots", "upload_award_documents"),
        ]
        return acl


@resource(
    name="negotiation:Tender Awards",
    collection_path="/tenders/{tender_id}/awards",
    path="/tenders/{tender_id}/awards/{award_id}",
    description="Tender awards",
    procurementMethodType=ProcurementMethodType.NEGOTIATION,
)
class NegotiationAwardResource(LimitedAwardResource):
    state_class = NegotiationAwardState

    def __acl__(self):
        acl = [
            (Allow, Everyone, "view_tender"),
            (Allow, "g:brokers", "create_award"),
            (Allow, "g:brokers", "edit_award"),
            (Allow, "g:brokers", "upload_award_documents"),
            (Allow, "g:brokers", "edit_award_documents"),
            (Allow, "g:bots", "upload_award_documents"),
        ]
        return acl


@resource(
    name="negotiation.quick:Tender Awards",
    collection_path="/tenders/{tender_id}/awards",
    path="/tenders/{tender_id}/awards/{award_id}",
    description="Tender awards",
    procurementMethodType=ProcurementMethodType.NEGOTIATION_QUICK,
)
class NegotiationQuickAwardResource(NegotiationAwardResource):
    state_class = NegotiationQuickAwardState


@resource(
    name="negotiatedWithoutPriorNotice:Tender Awards",
    collection_path="/tenders/{tender_id}/awards",
    path="/tenders/{tender_id}/awards/{award_id}",
    description="Tender awards",
    procurementMethodType=ProcurementMethodType.NEGOTIATED_WITHOUT_PRIOR_NOTICE,
)
class NegotiatedWithoutPriorNoticeAwardResource(LimitedAwardResource):
    state_class = NegotiatedWithoutPriorNoticeAwardState

    def __acl__(self):
        return [
            (Allow, Everyone, "view_tender"),
            (Allow, "g:brokers", "create_award"),
            (Allow, "g:brokers", "edit_award"),
            (Allow, "g:brokers", "delete_award"),
            (Allow, "g:brokers", "upload_award_documents"),
            (Allow, "g:brokers", "edit_award_documents"),
            (Allow, "g:bots", "upload_award_documents"),
        ]
