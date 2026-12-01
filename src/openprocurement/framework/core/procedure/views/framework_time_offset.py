from cornice.resource import resource

from openprocurement.api.utils import json_view
from openprocurement.framework.core.procedure.views.base import FrameworkBaseResource


@resource(
    name="Framework time offset",
    path="/frameworks/{framework_id}/time_offset",
    description="Framework virtual clock (sandbox)",
)
class FrameworkTimeOffsetResource(FrameworkBaseResource):
    """
    sandbox: the framework virtual clock (the endpoint is forbidden outside the sandbox)
    GET - the current time_offset and the framework "now"
    POST {"data": {"time_offset": <seconds>}} or {"data": {"now": "<date>"}} - moves the clock forward,
    the offset is written to frameworkDetails (time_offset=<seconds>) of the framework and its agreement
    """

    @json_view(permission="view_framework")
    def get(self):
        self.state.validate_time_offset_get_request()
        return {"data": self.state.get_time_offset_data(self.request.validated["framework"])}

    @json_view(
        content_type="application/json",
        permission="edit_framework",
    )
    def post(self):
        self.state.validate_time_offset_post_request()
        framework = self.request.validated["framework"] = self.request.validated["data"]
        self.save_all_objects()
        return {"data": self.state.get_time_offset_data(framework)}
