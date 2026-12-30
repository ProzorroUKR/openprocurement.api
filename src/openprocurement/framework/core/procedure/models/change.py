from typing import Any, Literal
from uuid import uuid4

from pydantic import Field, computed_field

from openprocurement.api.constants import PERIOD_CHANGE_CAUSES, PeriodChangeCause
from openprocurement.api.procedure.errors import (
    REQUIRED_MESSAGE,
    ROGUE_FIELD_MESSAGE,
    ValidationError,
)
from openprocurement.api.procedure.models.base import Model, model_field_validator
from openprocurement.api.procedure.models.period import PeriodEndRequired
from openprocurement.api.procedure.types import (
    MD5,
    IsoDateTime,
)
from openprocurement.framework.core.procedure.models.document import (
    Document,
    PostDocument,
)
from openprocurement.framework.core.procedure.models.item import MarketplaceItem
from openprocurement.framework.core.procedure.models.question import Question

PeriodChangeCauseDefault = Literal["noDemandFramework", "forceMajeureFramework", "other"]

TenderingPeriodChangeCause = Literal[
    "noDemandFramework",
    "forceMajeureFramework",
    "prolongationFramework",
    "addCategoriesFramework",
    "removeCategoriesFramework",
]

TenderingChangeStatus = Literal["pending", "active", "cancelled"]

# the only modification every rationaleType is allowed to carry
RATIONALE_TYPE_MODIFICATIONS = {
    "noDemandFramework": "qualificationPeriod",
    "forceMajeureFramework": "qualificationPeriod",
    "prolongationFramework": "qualificationPeriod",
    "addCategoriesFramework": "items",
    "removeCategoriesFramework": "items",
}


class Modifications(Model):
    qualificationPeriod: PeriodEndRequired | None = None


class PostChange(Model):
    @computed_field
    def id(self) -> Any:
        return uuid4().hex

    rationale: str = Field(min_length=1)
    rationale_en: str | None = None
    rationaleType: PeriodChangeCauseDefault
    modifications: Modifications
    documents: list[PostDocument] = []

    @model_field_validator("rationale")
    def validate_rationale(self, value):
        if self.rationaleType != "other" and value != PERIOD_CHANGE_CAUSES.get(self.rationaleType):
            raise ValidationError("Value should be from dictionary `framework_period_change_causes`.")


class Change(Model):
    id: MD5 | None = None
    date: IsoDateTime | None = None
    dateModified: IsoDateTime | None = None
    rationale: str = Field(min_length=1)
    rationale_en: str | None = None
    rationaleType: PeriodChangeCause
    modifications: Modifications
    previous: Modifications
    documents: list[Document] | None = None


class TenderingModifications(Model):
    qualificationPeriod: PeriodEndRequired | None = None
    items: list[MarketplaceItem] | None = None


class PostTenderingChange(Model):
    @computed_field
    def id(self) -> Any:
        return uuid4().hex

    rationale: str = Field(min_length=1)
    rationale_en: str | None = None
    rationaleType: TenderingPeriodChangeCause
    modifications: TenderingModifications
    documents: list[PostDocument] = []

    @model_field_validator("rationale")
    def validate_rationale(self, value):
        if value != PERIOD_CHANGE_CAUSES.get(self.rationaleType):
            raise ValidationError("Value should be from dictionary `framework_period_change_causes`.")

    @model_field_validator("modifications")
    def validate_modifications(self, value):
        allowed = RATIONALE_TYPE_MODIFICATIONS[self.rationaleType]
        messages = {field: ROGUE_FIELD_MESSAGE for field in value.model_fields_set if field != allowed}
        if getattr(value, allowed) is None:
            messages[allowed] = REQUIRED_MESSAGE
        if messages:
            raise ValidationError(messages)


class PatchTenderingChange(Model):
    status: Literal["cancelled"] | None = None


class TenderingChange(Model):
    id: MD5 | None = None
    status: TenderingChangeStatus = "pending"
    dateCreated: IsoDateTime | None = None
    date: IsoDateTime | None = None
    dateModified: IsoDateTime | None = None
    rationale: str = Field(min_length=1)
    rationale_en: str | None = None
    rationaleType: TenderingPeriodChangeCause
    modifications: TenderingModifications
    previous: TenderingModifications | None = None
    complaintPeriod: PeriodEndRequired | None = None
    complaints: list[Any] | None = None
    questions: list[Question] | None = None
    documents: list[Document] | None = None
