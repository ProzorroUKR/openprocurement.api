from openprocurement.api.procedure.state.time_offset import TimeOffsetStateMixin
from openprocurement.tender.core.procedure.state.tender import TenderState


class TenderTimeOffsetState(TimeOffsetStateMixin, TenderState):
    """sandbox: the tender virtual clock (time_offset=<seconds> in procurementMethodDetails)"""

    time_offset_object_name = "tender"
    time_offset_details_field = "procurementMethodDetails"
