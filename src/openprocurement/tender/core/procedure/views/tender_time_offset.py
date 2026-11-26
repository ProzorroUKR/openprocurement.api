from logging import getLogger

from cornice.resource import resource

from openprocurement.api.utils import context_unpack, json_view
from openprocurement.tender.core.procedure.state.tender_time_offset import TenderTimeOffsetState
from openprocurement.tender.core.procedure.utils import save_tender
from openprocurement.tender.core.procedure.views.base import TenderBaseResource
from openprocurement.tender.core.utils import set_tender_time_offset

LOGGER = getLogger(__name__)


@resource(
    name="Tender time offset",
    path="/tenders/{tender_id}/time_offset",
    description="Tender virtual clock (sandbox)",
)
class TenderTimeOffsetResource(TenderBaseResource):
    """
    sandbox: the tender virtual clock (the endpoint is forbidden outside the sandbox)
    GET - the current time_offset and the tender "now"
    POST {"data": {"time_offset": <seconds>}} or {"data": {"now": "<date>"}} - moves the clock forward,
    the offset is written to procurementMethodDetails (time_offset=<seconds>)
    """

    state_class = TenderTimeOffsetState

    @json_view(permission="view_tender")
    def get(self):
        self.state.validate_tender_time_offset_get_request()
        return {"data": self.state.get_time_offset_data(self.request.validated["tender"])}

    @json_view(
        content_type="application/json",
        permission="edit_tender",
    )
    def post(self):
        self.state.validate_tender_time_offset_post_request()
        tender = self.request.validated["tender"] = self.request.validated["data"]
        # the tender is saved in its new clock
        set_tender_time_offset(tender)
        if save_tender(self.request):
            LOGGER.info(
                f"Updated tender {tender['_id']} time_offset: {tender['procurementMethodDetails']}",
                extra=context_unpack(self.request, {"MESSAGE_ID": "tender_time_offset_post"}),
            )
        return {"data": self.state.get_time_offset_data(tender)}
