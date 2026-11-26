from datetime import datetime, timedelta
from math import ceil

from openprocurement.api.constants import SANDBOX_MODE
from openprocurement.api.context import get_request_now, thread_context
from openprocurement.api.procedure.context import get_tender
from openprocurement.api.utils import raise_operation_error
from openprocurement.tender.core.procedure.models.time_offset import PostTimeOffset
from openprocurement.tender.core.procedure.state.tender import TenderState
from openprocurement.tender.core.utils import get_tender_time_offset, set_details_time_offset


class TenderTimeOffsetState(TenderState):
    """sandbox: the tender virtual clock (time_offset=<seconds> in procurementMethodDetails)"""

    post_data_model = PostTimeOffset
    owner_check_exempt_roles = ("Administrator",)

    def get_time_offset_data(self, tender) -> dict:
        time_offset = get_tender_time_offset(tender) or timedelta()
        return {
            "time_offset": int(time_offset.total_seconds()),
            "now": get_request_now().isoformat(),
        }

    def validate_sandbox_mode(self):
        if not SANDBOX_MODE:
            raise_operation_error(self.request, "Tender time offset is available only in the sandbox")

    def validate_tender_time_offset_get_request(self):
        self.validate_sandbox_mode()

    def validate_tender_time_offset_post_request(self):
        self.validate_sandbox_mode()
        if self.request.authenticated_role not in self.owner_check_exempt_roles:
            self.validate_item_owner("tender")
        data = self.validate_input_data(self.get_post_data_model())
        tender = get_tender()

        if data.get("now") is not None:
            # the offset that makes the tender "now" not earlier than the requested date
            now = data["now"]
            if isinstance(now, str):
                now = datetime.fromisoformat(now)
            seconds = ceil((now - thread_context.now).total_seconds())
            name = "now"
        else:
            seconds = data["time_offset"]
            name = "time_offset"

        time_offset_before = get_tender_time_offset(tender) or timedelta()
        if timedelta(seconds=seconds) < time_offset_before:
            raise_operation_error(
                self.request,
                "time_offset can't be decreased",
                status=422,
                name=name,
            )

        updated = self.request.validated["data"] = {
            **tender,
            "procurementMethodDetails": set_details_time_offset(tender.get("procurementMethodDetails"), seconds),
        }
        self.move_next_check(updated, time_offset_before)
