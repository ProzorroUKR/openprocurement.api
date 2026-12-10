"""
CS-22928 kindDetails: titles of the organization `kind` (procuringEntity.kind, buyers[].kind)
taken from the organizations/kind.json dictionary (standards).

Rules:
- kindDetails.title / kindDetails.title_en must match the dictionary entry of the kind.
  Checked only when kind or kindDetails changes, so stored objects stay valid after a dictionary update.
- kindDetails is required next to kind in tenders, plans and frameworks created after KIND_DETAILS_REQUIRED_FROM.
  Objects created before keep only kind and are not required to get kindDetails on patch.
- kindDetails.title is required (model), kindDetails.title_en is optional; it is required for tenders
  published in English (procedure.euPublished: true) by required_multilingual_fields of the tender state.
- agreements (from frameworks) and contracts (from tenders) inherit kindDetails as is, without validation.
  If the source has only kind, there is nothing to inherit.
"""

from openprocurement.api.constants import PROCURING_ENTITY_KIND_DICTIONARY
from openprocurement.api.constants_env import KIND_DETAILS_REQUIRED_FROM
from openprocurement.api.procedure.errors import REQUIRED_MESSAGE
from openprocurement.api.procedure.utils import is_obj_const_active
from openprocurement.api.utils import raise_operation_error

KIND_DETAILS_FIELDS = ("title", "title_en")
# may be omitted, but if passed must match the dictionary (title_en is required only for tenders published in English)
KIND_DETAILS_OPTIONAL_FIELDS = ("title_en",)


def get_kind_details_reference(kind: str) -> dict | None:
    """kindDetails expected for the kind: {"title": ..., "title_en": ...}, None for an unknown kind"""
    entry = PROCURING_ENTITY_KIND_DICTIONARY.get(kind)
    if not entry:
        return None
    return {
        # the dictionary has `title_uk` now, `title` is the field name in its next version
        "title": entry.get("title") or entry.get("title_uk"),
        "title_en": entry.get("title_en"),
    }


def is_kind_details_required(obj: dict) -> bool:
    """kindDetails is required for the tender / plan / framework created after KIND_DETAILS_REQUIRED_FROM"""
    return is_obj_const_active(obj, KIND_DETAILS_REQUIRED_FROM)


def get_kind_details_errors(
    organization: dict | None,
    before: dict | None = None,
    required: bool = False,
) -> dict:
    """
    Errors of the organization kindDetails in the 422 description format ({} if valid)
    :param organization: procuringEntity / buyer
    :param before: the same organization before the patch (None on post)
    :param required: kindDetails is required next to kind
    """
    if not organization:
        return {}

    kind = organization.get("kind")
    kind_details = organization.get("kindDetails")

    if not kind_details:
        if required and kind:
            return {"kindDetails": [REQUIRED_MESSAGE]}
        return {}

    if not kind:
        return {"kind": [REQUIRED_MESSAGE]}

    errors = {}
    before = before or {}
    if kind != before.get("kind") or kind_details != before.get("kindDetails"):
        reference = get_kind_details_reference(kind) or {}
        for field in KIND_DETAILS_FIELDS:
            value = kind_details.get(field)
            if value is None and field in KIND_DETAILS_OPTIONAL_FIELDS:
                continue
            if value != reference.get(field):
                errors[field] = [f"Value must be '{reference.get(field)}' for kind '{kind}'."]

    return {"kindDetails": errors} if errors else {}


def get_buyers_kind_details_errors(
    buyers: list | None,
    before_buyers: list | None = None,
    required: bool = False,
) -> list:
    """Errors of buyers[].kindDetails, one dict per buyer (empty for a valid one); [] if all are valid"""
    before_by_id = {buyer.get("id"): buyer for buyer in before_buyers or []}
    errors = [get_kind_details_errors(buyer, before_by_id.get(buyer.get("id")), required) for buyer in buyers or []]
    return errors if any(errors) else []


def validate_kind_details(
    request,
    organization: dict | None,
    before: dict | None = None,
    required: bool = False,
    name: str = "procuringEntity",
) -> None:
    if errors := get_kind_details_errors(organization, before, required):
        raise_operation_error(request, errors, status=422, name=name)


def validate_buyers_kind_details(
    request,
    buyers: list | None,
    before_buyers: list | None = None,
    required: bool = False,
) -> None:
    if errors := get_buyers_kind_details_errors(buyers, before_buyers, required):
        raise_operation_error(request, errors, status=422, name="buyers")
