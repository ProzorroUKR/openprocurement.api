from datetime import datetime, timedelta
from math import ceil

from openprocurement.api.constants import SANDBOX_MODE
from openprocurement.api.context import get_request_now, set_request_time_offset, thread_context
from openprocurement.api.procedure.context import get_object
from openprocurement.api.procedure.models.time_offset import PostTimeOffset
from openprocurement.api.procedure.state.base import BaseState
from openprocurement.api.time_offset import (
    get_details_time_offset,
    get_details_tokens_without_time_offset,
    is_time_offset_enabled,
    set_details_time_offset,
)
from openprocurement.api.utils import raise_operation_error
from openprocurement.api.validation import validate_json_data


class TimeOffsetStateMixin(BaseState):
    """
    sandbox: the virtual clock of an object (time_offset=<seconds> in its details field, see openprocurement.api.time_offset)

    The clock is moved forward
    - with the time_offset endpoint: POST {"data": {"time_offset": <seconds>}} or {"data": {"now": "<date>"}}
    - with PATCH of the object that changes only time_offset of the details field
    it's allowed in any status of the object and doesn't run its patch rules
    """

    time_offset_object_name: str  # "tender", "framework"
    time_offset_details_field: str  # "procurementMethodDetails", "frameworkDetails"

    def get_time_offset_owner_check_exempt_roles(self) -> tuple:
        return ("Administrator",)

    def get_time_offset(self, obj) -> timedelta:
        return get_details_time_offset((obj or {}).get(self.time_offset_details_field)) or timedelta()

    def get_time_offset_data(self, obj) -> dict:
        return {
            "time_offset": int(self.get_time_offset(obj).total_seconds()),
            "now": get_request_now().isoformat(),
        }

    def validate_time_offset_sandbox_mode(self):
        if not SANDBOX_MODE:
            raise_operation_error(
                self.request,
                f"{self.time_offset_object_name.capitalize()} time offset is available only in the sandbox",
            )
        if not is_time_offset_enabled():
            raise_operation_error(
                self.request,
                f"{self.time_offset_object_name.capitalize()} time offset is disabled",
            )

    def validate_time_offset_owner(self):
        if self.request.authenticated_role not in self.get_time_offset_owner_check_exempt_roles():
            self.validate_item_owner(self.time_offset_object_name)

    # the time_offset endpoint

    def validate_time_offset_get_request(self):
        self.validate_time_offset_sandbox_mode()

    def validate_time_offset_post_request(self):
        self.validate_time_offset_sandbox_mode()
        self.validate_time_offset_owner()
        data = self.validate_input_data(PostTimeOffset)
        if data.get("now") is not None:
            # the offset that makes the object "now" not earlier than the requested date
            now = data["now"]
            if isinstance(now, str):
                now = datetime.fromisoformat(now)
            seconds = ceil((now - thread_context.now).total_seconds())
            name = "now"
        else:
            seconds = data["time_offset"]
            name = "time_offset"
        obj = get_object(self.time_offset_object_name)
        details = set_details_time_offset(obj.get(self.time_offset_details_field), seconds)
        self.set_time_offset(obj, details, name=name)

    # PATCH of the object

    def is_time_offset_patch_request(self) -> bool:
        if not SANDBOX_MODE or not is_time_offset_enabled():
            return False
        json_data = validate_json_data(self.request)
        field = self.time_offset_details_field
        if set(json_data) != {field}:
            return False
        details_after = json_data[field]
        details_before = get_object(self.time_offset_object_name).get(field)
        if not isinstance(details_after, str) or details_after == details_before:
            return False
        return get_details_tokens_without_time_offset(details_after) == get_details_tokens_without_time_offset(
            details_before
        )

    def validate_time_offset_patch_request(self):
        self.validate_time_offset_owner()
        details = self.request.validated["json_data"][self.time_offset_details_field]
        self.set_time_offset(get_object(self.time_offset_object_name), details, name=self.time_offset_details_field)

    # common

    def set_time_offset(self, obj, details, name):
        """request.validated["data"] is the object with the new details"""
        time_offset_before = self.get_time_offset(obj)
        updated = self.request.validated["data"] = {**obj, self.time_offset_details_field: details}
        time_offset_after = self.get_time_offset(updated)
        if time_offset_after < time_offset_before:
            raise_operation_error(self.request, "time_offset can't be decreased", status=422, name=name)
        # the request (and the saving of the object) continues in the new clock
        set_request_time_offset(time_offset_after or None)
        self.on_time_offset_change(updated, time_offset_after - time_offset_before)

    def on_time_offset_change(self, data, delta: timedelta):
        """the dates of the object are the same, next_check is in real time: it comes earlier by the delta"""
        self.shift_next_check(data, delta)

    @staticmethod
    def shift_next_check(data, delta: timedelta):
        if delta and data.get("next_check"):
            data["next_check"] = (datetime.fromisoformat(data["next_check"]) - delta).isoformat()
