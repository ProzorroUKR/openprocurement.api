from pydantic import model_validator

from openprocurement.api.procedure.errors import FieldError
from openprocurement.api.procedure.models.base import Model
from openprocurement.api.procedure.types import IsoDateTime


class PostTimeOffset(Model):
    """
    sandbox: moving the virtual clock of an object (tender, framework), one of
    time_offset - the offset in seconds (a negative one is in the past),
    now - the date the object should "live" at (the offset is calculated from the real time)
    the clock is moved only forward: the new offset can't be less than the current one
    """

    time_offset: int | None = None
    now: IsoDateTime | None = None

    @model_validator(mode="after")
    def validate_time_offset_or_now(self):
        if self.time_offset is None and self.now is None:
            raise FieldError("time_offset", "time_offset or now is required")
        if self.time_offset is not None and self.now is not None:
            raise FieldError("now", "time_offset and now can't be used together")
        return self
