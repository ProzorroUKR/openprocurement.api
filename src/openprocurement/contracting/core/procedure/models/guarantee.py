from typing import Annotated, Any, Literal

from pydantic import Discriminator, Field, Tag

from openprocurement.api.procedure.models.base import Model
from openprocurement.api.procedure.models.unit import Unit

GUARANTEE_TYPE_GUARANTOR = "guarantor"
GUARANTEE_TYPE_DEPOSIT = "deposit"

GUARANTEE_CRITERION_CLASSIFICATION_ID = "CRITERION.OTHER.CONTRACT.GUARANTEE"
GUARANTEE_FORM_REQUIREMENT_TITLE = "Вид забезпечення"
GUARANTEE_IBAN_REQUIREMENT_TITLE = "Рахунок Замовника (IBAN) для зарахування коштів забезпечення"
GUARANTEE_SIZE_REQUIREMENT_TITLE = "Розмір забезпечення, % від вартості Договору про закупівлю"
GUARANTEE_DURATION_REQUIREMENT_TITLE = (
    "Строк дії забезпечення після закінчення строку дії Договору про закупівлю, календарних днів"
)

GUARANTEE_TYPE_NAMES = {
    GUARANTEE_TYPE_GUARANTOR: {
        "name": "Зобов’язання третьої особи",
        "name_en": "Third-party undertaking",
    },
    GUARANTEE_TYPE_DEPOSIT: {
        "name": "Грошові кошти",
        "name_en": "Cash deposit",
    },
}


class GuaranteeType(Model):
    code: Literal["guarantor", "deposit"]
    name: str | None = None
    name_en: str | None = None


class GuaranteeSize(Model):
    value: float = Field(ge=0)
    unit: Unit


class GuaranteeDuration(Model):
    value: int = Field(ge=0)
    unit: Unit


class BaseGuarantee(Model):
    type: GuaranteeType
    size: GuaranteeSize


class GuarantorGuarantee(BaseGuarantee):
    form: str
    duration: GuaranteeDuration


class DepositGuarantee(BaseGuarantee):
    iban: str = Field(min_length=15, max_length=33)


GUARANTEE_TYPE_CLASS_NAMES = {
    GUARANTEE_TYPE_GUARANTOR: "GuarantorGuarantee",
    GUARANTEE_TYPE_DEPOSIT: "DepositGuarantee",
}


def guarantee_kind(value: Any) -> str | None:
    if isinstance(value, Model):
        return type(value).__name__
    if isinstance(value, dict):
        if type_value := value.get("type"):
            code = type_value.get("code") if isinstance(type_value, dict) else None
            return GUARANTEE_TYPE_CLASS_NAMES.get(code) if code else None
    return None


GuaranteeField = Annotated[
    Annotated[GuarantorGuarantee, Tag("GuarantorGuarantee")] | Annotated[DepositGuarantee, Tag("DepositGuarantee")],
    Discriminator(guarantee_kind),
]
