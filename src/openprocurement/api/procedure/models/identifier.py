import re
from typing import Any

from openprocurement.api.constants import OraCode
from openprocurement.api.constants_env import EDR_FORMAT_VALIDATION_FROM
from openprocurement.api.procedure.models.base import Model, model_field_validator
from openprocurement.api.procedure.types import Url
from openprocurement.api.procedure.utils import is_obj_const_active

LEGAL_ENTITY_RE = re.compile(r"^\d{8}$")
FOP_RE = re.compile(r"^\d{10}$")
FOP_PASSPORT_BOOK_RE = re.compile(r"^[А-ЩЬЮЯЄІЇҐ]{2}\d{6}$", re.IGNORECASE)
FOP_ID_CARD_RE = re.compile(r"^\d{9}$")

UA_EDR_ID_RES = (LEGAL_ENTITY_RE, FOP_RE, FOP_PASSPORT_BOOK_RE, FOP_ID_CARD_RE)

UA_EDR_SCHEMA = "UA-EDR"


class Identifier(Model):
    scheme: OraCode
    id: Any
    legalName: str | None = None
    legalName_en: str | None = None
    legalName_ru: str | None = None
    uri: Url | None = None

    @model_field_validator("id", with_context=True)
    def validate_format(self, value, info):
        """
        `info.context["root"]` is the root object being validated (tender, contract, ...), passed by the
        caller via `Model.validate_data(data, context={"root": ...})` so the format check is gated by its
        creation date.
        """
        root = (info.context or {}).get("root")
        if self.scheme == UA_EDR_SCHEMA and is_obj_const_active(root, EDR_FORMAT_VALIDATION_FROM):
            if not any(pattern.match(value) for pattern in UA_EDR_ID_RES):
                raise ValueError(f"Identifier id '{value}' has invalid format for scheme '{self.scheme}'")
