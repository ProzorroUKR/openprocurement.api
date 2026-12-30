from typing import Any, Literal
from uuid import uuid4

from pydantic import Field, computed_field

from openprocurement.api.procedure.errors import ValidationError
from openprocurement.api.procedure.models.base import Model, model_field_validator
from openprocurement.api.procedure.models.period import PeriodEndRequired
from openprocurement.api.procedure.types import (
    MD5,
    IsoDateTime,
)
from openprocurement.framework.core.constants import CANCELLATION_REASONS
from openprocurement.framework.core.procedure.models.document import (
    Document,
    PostDocument,
)
from openprocurement.framework.core.procedure.models.question import Question

CancellationReasonType = Literal["noDemand", "forceMajeure"]

# insufficientSubmissions is the reason of the system itself, the framework owner can't use it
SystemCancellationReasonType = Literal["noDemand", "forceMajeure", "insufficientSubmissions"]

CancellationStatus = Literal["draft", "pending", "active", "unsuccessful"]


class CancellationReasonMixin(Model):
    reason: str = Field(min_length=1)
    reasonType: CancellationReasonType

    @model_field_validator("reason")
    def validate_reason(self, value):
        if value != CANCELLATION_REASONS.get(self.reasonType):
            raise ValidationError("Value should be from dictionary `cancellation_reason_type`.")


class PostCancellation(CancellationReasonMixin):
    @computed_field
    def id(self) -> Any:
        return uuid4().hex

    status: Literal["draft"] = "draft"
    reason_en: str | None = None
    documents: list[PostDocument] = []


class PatchCancellation(Model):
    status: Literal["pending", "unsuccessful"] | None = None
    reason: str | None = Field(default=None, min_length=1)
    reason_en: str | None = None
    reasonType: CancellationReasonType | None = None


class Cancellation(CancellationReasonMixin):
    id: MD5 | None = None
    status: CancellationStatus = "draft"
    reasonType: SystemCancellationReasonType
    reason_en: str | None = None
    dateCreated: IsoDateTime | None = None
    date: IsoDateTime | None = None
    dateModified: IsoDateTime | None = None
    complaintPeriod: PeriodEndRequired | None = None
    complaints: list[Any] | None = None
    questions: list[Question] | None = None
    documents: list[Document] | None = None
