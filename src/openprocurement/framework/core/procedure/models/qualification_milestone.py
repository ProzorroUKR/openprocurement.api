from enum import StrEnum
from typing import Any, Literal
from uuid import uuid4

from pydantic import Field, computed_field

from openprocurement.api.context import get_request_now
from openprocurement.api.procedure.models.base import Model
from openprocurement.api.procedure.types import MD5, IsoDateTime


class QualificationMilestoneCode(StrEnum):
    CODE_EXTENSION_PERIOD = "extensionPeriod"


class PostQualificationMilestone(Model):
    code: Literal[QualificationMilestoneCode.CODE_EXTENSION_PERIOD]
    description: str = Field(min_length=1)
    dueDate: IsoDateTime | None = None

    @computed_field
    def id(self) -> Any:
        return uuid4().hex

    @computed_field
    def date(self) -> Any:
        return get_request_now().isoformat()


class QualificationMilestone(Model):
    id: MD5
    code: Literal[QualificationMilestoneCode.CODE_EXTENSION_PERIOD]
    description: str
    dueDate: IsoDateTime | None = None
    date: IsoDateTime


class QualificationMilestoneListMixin(Model):
    milestones: list[QualificationMilestone] | None = None
