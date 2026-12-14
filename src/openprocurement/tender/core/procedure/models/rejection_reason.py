from typing import Literal

from pydantic import Field, field_validator

from openprocurement.api.procedure.models.base import Model, validate_uniq_code
from openprocurement.tender.core.procedure.models.criterion import LegislationItem


class PostRejectionReason(Model):
    code: str
    rationale: str | None = None


class RejectionReasonsInputMixin(Model):
    rejectionReasons: list[PostRejectionReason] | None = Field(None, min_length=1)

    @field_validator("rejectionReasons")
    @classmethod
    def validate_rejection_reasons_items(cls, value):
        validate_uniq_code(value)
        return value


class RejectionReason(Model):
    # the fields except code and rationale are set by the system from the dictionary
    # (they are optional, as the patched object is validated before they are set)
    code: str
    title: str | None = None
    title_en: str | None = None
    description: str | None = None
    description_en: str | None = None
    relatesTo: Literal["tenderer", "winner", "candidate"] | None = None
    scheme: str | None = None
    legislation: list[LegislationItem] | None = None
    rationale: str | None = None
