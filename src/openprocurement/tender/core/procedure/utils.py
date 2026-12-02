import math
import urllib.parse
from collections.abc import Iterable
from copy import deepcopy
from datetime import datetime, timedelta
from decimal import Decimal
from hashlib import sha512
from logging import getLogger
from uuid import uuid4

from barbecue import vnmax
from jsonpatch import JsonPatchException
from jsonpatch import apply_patch as apply_json_patch
from jsonpointer import JsonPointerException, resolve_pointer
from pyramid.exceptions import URLDecodeError

from openprocurement.api.constants import (
    AUCTION_REPLAN_BUFFER_MINUTES,
    BID_REQUIRED_ITEMS_TENDER_TYPES,
    CONTRACT_TEMPLATES,
    DEFAULT_CONTRACT_TEMPLATE_KEY,
    TZ,
    ProcurementMethodType,
)
from openprocurement.api.constants_env import (
    BID_ITEMS_REQUIRED_FROM,
    CRITERION_REQUIREMENT_STATUSES_FROM,
    LAW_4888_TENDERS_FROM,
    RELEASE_2020_04_19,
)
from openprocurement.api.context import get_json_data, get_request_now, get_request_real_now
from openprocurement.api.context import get_request as get_api_request
from openprocurement.api.mask import mask_object_data
from openprocurement.api.mask_deprecated import mask_object_data_deprecated
from openprocurement.api.procedure.context import get_tender
from openprocurement.api.procedure.errors import ValidationError
from openprocurement.api.procedure.utils import (
    append_revision,
    get_revision_changes,
    is_obj_const_active,
    save_object,
)
from openprocurement.api.utils import (
    calculate_normalized_date,
    context_unpack,
    error_handler,
    get_child_items,
    get_first_revision_date,
    get_revision_date,
    get_tender_by_id,
    raise_operation_error,
    request_init_tender,
)
from openprocurement.api.validation import validate_json_data
from openprocurement.tender.competitivedialogue.constants import (
    CD_STAGE_2_EU_DEFAULT_CONFIG,
    CD_STAGE_2_UA_DEFAULT_CONFIG,
)
from openprocurement.tender.core.constants import (
    AUCTION_STAND_STILL_TIME,
    BIDDER_TIME,
    LAW_4888_PROCUREMENT_METHOD_TYPES_ENABLED,
    SERVICE_TIME,
)
from openprocurement.tender.core.procedure.context import get_bid, get_request
from openprocurement.tender.core.procedure.mask import TENDER_MASK_MAPPING
from openprocurement.tender.core.procedure.serializers.tender_credentials import (
    tender_token_serializer,
)
from openprocurement.tender.core.utils import QUICK, calculate_tender_full_date
from openprocurement.tender.limited.constants import LIMITED_VALUE_AMOUNT_THRESHOLD_MAPPING

LOGGER = getLogger(__name__)


def dt_from_iso(string):
    """
    datetime.fromisofomat() works fine if we don't change the object
    it add a static offset that is not aware of day light saving time
    tzinfo=datetime.timezone(datetime.timedelta(seconds=10800))
    and if we add timedelta +100 days, the result will be
    "2021-08-03T10:29:47.976944+03:00"
    not
    "2021-08-03T09:29:47.976944+02:00"
    :param string:
    :return:
    """
    dt = datetime.fromisoformat(string)
    dt = dt.astimezone(tz=TZ)
    return dt


def set_ownership(item, request, with_transfer=True, access_role=None):
    if not item.get("owner"):  # ???
        if not access_role:
            item["owner"] = request.authenticated_userid
    token = uuid4().hex
    if access_role:
        access_list = item.setdefault("access", [])
        access_found = False

        for access_details in access_list:
            if access_details["role"] == access_role:
                access_details["owner"] = request.authenticated_userid
                access_details["token"] = token
                access_found = True
        if not access_found:
            access_list.append({"token": token, "role": access_role, "owner": request.authenticated_userid})
    else:
        item["owner_token"] = token
    access = {"token": token}
    if with_transfer:
        transfer = uuid4().hex
        item["transfer_token"] = sha512(transfer.encode("utf-8")).hexdigest()
        access["transfer"] = transfer
    return access


def save_tender(
    request,
    modified: bool = True,
    insert: bool = False,
) -> bool:
    obj = request.validated["tender"]
    obj_src = request.validated["tender_src"]

    patch = get_revision_changes(obj, obj_src)
    if not patch:
        return False

    update_tender_status_change_revision(obj, patch, get_request_now())
    append_revision(request, obj, patch)

    return save_object(request, "tender", modified, insert)


def update_tender_status_change_revision(tender, patch, date):
    status_changes = [
        p
        for p in patch
        if all(
            [
                not p["path"].startswith("/bids/"),
                p["path"].endswith("/status"),
                p["op"] == "replace",
            ]
        )
    ]
    for change in status_changes:
        obj = resolve_pointer(tender, change["path"].replace("/status", ""))
        if obj and hasattr(obj, "date"):
            date_path = change["path"].replace("/status", "/date")
            if obj.date and not any(p for p in patch if date_path == p["path"]):
                patch.append(
                    {
                        "op": "replace",
                        "path": date_path,
                        "value": obj.date.isoformat(),
                    }
                )
            elif not obj.date:
                patch.append(
                    {
                        "op": "remove",
                        "path": date_path,
                    }
                )
            obj.date = date
    return tender


def set_mode_test_titles(item):
    for key, prefix in (
        ("title", "ТЕСТУВАННЯ"),
        ("title_en", "TESTING"),
    ):
        if not item.get(key) or not item[key].startswith(f"[{prefix}]"):
            item[key] = f"[{prefix}] {item.get(key) or ''}"


def submission_method_details_includes(substr, tender):
    details = tender.get("submissionMethodDetails")
    if details:
        substrs = substr if isinstance(substr, (tuple, list)) else (substr,)
        return any(substr in details for substr in substrs)
    return False


def normalize_should_start_after(start_after, tender):
    if submission_method_details_includes(QUICK, tender):
        return start_after
    return calculate_normalized_date(start_after, ceil=True)


def contracts_allow_to_complete(contracts) -> bool:
    active_exists = False
    for contract in contracts:
        if contract.get("status") == "pending":
            return False
        if contract.get("status") == "active":
            active_exists = True
    return active_exists


def get_contracts_values_related_to_patched_contract(contracts, patched_contract_id, updated_value, award_id):
    _contracts_values = []

    for contract in contracts:
        if contract.get("status") != "cancelled" and contract.get("awardID") == award_id:
            if contract.get("id") != patched_contract_id:
                _contracts_values.append(contract.get("value", {}))
            else:
                _contracts_values.append(updated_value)
    return _contracts_values


def find_item_by_id(list_items: list, find_id: str) -> dict:
    for item in list_items:
        if item.get("id") == find_id:
            return item
    return {}


def get_criterion_requirement(tender, requirement_id) -> dict | None:
    for criteria in tender.get("criteria", ""):
        for group in criteria.get("requirementGroups", ""):
            for req in group.get("requirements", ""):
                if req["id"] == requirement_id:
                    return criteria


def bid_in_invalid_status() -> bool | None:
    request = get_request()
    if "/bids" not in request.url:
        return None
    json_data = get_json_data()
    status = json_data.get("status") if isinstance(json_data, dict) else None
    if not status:
        bid = get_bid()
        status = bid["status"] if bid else "draft"
    return status in (
        "deleted",
        "invalid",
        "invalid.pre-qualification",
        "unsuccessful",
        "draft",
    )


def validate_field(
    data,
    field,
    before=None,
    enabled=True,
    required=True,
    rogue=True,
    default=None,
):
    request = get_request()
    if before is not None and before.get(field) is not None:
        # in case if field is already set in old tender before this rule applied
        # we should allow to change it or remove
        rogue = False

    # field is enabled (or optional)
    if enabled is True and data.get(field) is None:
        if default is not None:
            data[field] = default
        elif required is True:
            raise_operation_error(
                request,
                ["This field is required."],
                status=422,
                location="body",
                name=field,
            )

    # field is disabled (or optional)
    if enabled is False and data.get(field) is not None:
        if rogue is True:
            raise_operation_error(
                request,
                ["Rogue field."],
                status=422,
                location="body",
                name=field,
            )


def get_bids_before_auction_results(tender):
    request = get_request()
    initial_doc = request.validated["tender_src"]
    auction_revisions = (
        revision for revision in reversed(tender.get("revisions", [])) if revision["author"] == "auction"
    )
    for revision in auction_revisions:
        try:
            initial_doc = apply_json_patch(initial_doc, revision["changes"])
        except (JsonPointerException, JsonPatchException) as e:
            LOGGER.exception(
                e,
                extra=context_unpack(request, {"MESSAGE_ID": "fail_get_tendering_bids"}),
            )
    return deepcopy(initial_doc["bids"])


def tender_created_after(dt, tender=None):
    tender = tender or get_tender()
    tender_created = get_first_revision_date(tender, default=get_request_now())
    return tender_created > dt


def tender_created_before(dt, tender=None):
    tender = tender or get_tender()
    tender_created = get_first_revision_date(tender, default=get_request_now())
    return tender_created < dt


def tender_created_in(dt_from, dt_to, tender=None):
    return tender_created_after(dt_from, tender) and tender_created_before(dt_to, tender)


def tender_created_after_2020_rules(tender=None):
    return tender_created_after(RELEASE_2020_04_19, tender)


def is_law_4888_tender(tender=None):
    """checks whether the tender has to use the validations of the new law 4888"""
    tender = tender or get_tender()
    if tender.get("procurementMethodType") in LAW_4888_PROCUREMENT_METHOD_TYPES_ENABLED:
        return True
    return tender_created_after(LAW_4888_TENDERS_FROM, tender)


def filter_features(features, items, lot_ids=None):
    lot_ids = lot_ids or [None]
    lot_items = [i["id"] for i in items if i.get("relatedLot") in lot_ids]  # all items in case of non-lot tender
    features = [
        feature
        for feature in (features or tuple())
        if any(
            (
                feature["featureOf"] == "tenderer",
                feature["featureOf"] == "lot" and feature["relatedItem"] in lot_ids,
                feature["featureOf"] == "item" and feature["relatedItem"] in lot_items,
            )
        )
    ]  # all features in case of non-lot tender
    return features


def activate_bids(bids):
    for bid in bids:
        lot_values = bid.get("lotValues", "")
        if lot_values:
            for lot_value in lot_values:
                lot_value["status"] = "active"
        if bid["status"] == "pending":
            bid["status"] = "active"
    return bids


def find_lot(tender, lot_id):
    for lot in tender.get("lots", ""):
        if lot and lot["id"] == lot_id:
            return lot


def validate_features_custom_weight(data, features, max_sum):
    if features:
        if data.get("lots"):
            if any(
                [
                    round(
                        vnmax(filter_features(features, data.get("items") or [], lot_ids=[lot["id"]])),
                        15,
                    )
                    > max_sum
                    for lot in data["lots"]
                ]
            ):
                raise ValidationError(
                    "Sum of max value of all features for lot should be less then or equal to {:.0f}%".format(
                        max_sum * 100
                    )
                )
        else:
            if round(vnmax(features), 15) > max_sum:
                raise ValidationError(
                    "Sum of max value of all features should be less then or equal to {:.0f}%".format(max_sum * 100)
                )


def round_up_to_ten(value):
    return int(math.ceil(value / 10.0) * 10)


def restrict_value_to_bounds(value, min_value, max_value):
    if value < min_value:
        return min_value
    if value > max_value:
        return max_value
    return value


def calc_auction_end_time(bids, start):
    return start + bids * BIDDER_TIME + SERVICE_TIME + AUCTION_STAND_STILL_TIME


def calc_auction_replan_time(bids, start):
    auction_end_time = calc_auction_end_time(bids, start)
    return auction_end_time + timedelta(minutes=AUCTION_REPLAN_BUFFER_MINUTES)


def generate_tender_id(request):
    # real time even with the sandbox time_offset: the ids are sequential by the creation date
    now = get_request_real_now()
    uid = f"tender_{now.date().isoformat()}"
    index = request.registry.mongodb.get_next_sequence_value(uid)
    return "UA-{:04}-{:02}-{:02}-{:06}-a".format(now.year, now.month, now.day, index)


def extract_complaint_type(request):
    """
    request method
    determines which type of complaint is processed
    returns complaint_type
    used in isComplaint route predicate factory
    to match complaintType predicate
    to route to Claim or Complaint view
    """

    path = extract_path(request)
    matchdict = matchdict_from_path(path)

    complaint_id = matchdict.get("complaint_id")
    # extract complaint type from POST request
    if not complaint_id:
        data = validate_json_data(request)
        complaint_type = data.get("type", None)
        # before RELEASE_2020_04_19 claim type is default if no value provided
        if not complaint_type:
            complaint_type = "claim"
        return complaint_type

    # extract complaint type from tender for PATCH request
    complaint_resource_names = ["award", "qualification"]
    for complaint_resource_name in complaint_resource_names:
        complaint_resource = _extract_resource(request, matchdict, request.tender_doc, complaint_resource_name)
        if complaint_resource:
            break

    if not complaint_resource:
        complaint_resource = request.tender_doc

    complaint = _extract_resource(request, matchdict, complaint_resource, "complaint")
    return complaint.get("type")


def extract_path(request):
    try:
        # empty if mounted under a path in mod_wsgi, for example
        path = urllib.parse.unquote(request.environ["PATH_INFO"] or "/")
    except KeyError:
        path = "/"
    except UnicodeDecodeError as e:
        raise URLDecodeError(e.encoding, e.object, e.start, e.end, e.reason)
    return path


def extract_tender_id(request) -> str | None:
    if request.matchdict and "tender_id" in request.matchdict:
        return request.matchdict.get("tender_id")

    path = extract_path(request)
    # extract tender id
    parts = path.split("/")
    if len(parts) > 2 and parts[1] == "tenders":
        return parts[2]  # without ROUTE_PREFIX
    if len(parts) > 4 and parts[3] == "tenders":
        return parts[4]  # with ROUTE_PREFIX
    return None


def extract_tender_doc(request):
    tender_id = extract_tender_id(request)
    if tender_id:
        doc = get_tender_by_id(request, tender_id)

        # wartime measures
        mask_object_data_deprecated(request, doc)
        mask_object_data(request, doc, TENDER_MASK_MAPPING)

        return doc


def matchdict_from_path(path, root_resource="tenders"):
    path_parts = path.split("/")
    start_index = path_parts.index(root_resource)
    resource_path = path_parts[start_index:]
    return {"{}_id".format(k[:-1]): v for k, v in zip(resource_path[::2], resource_path[1::2])}


def _extract_resource(request, matchdict, parent_resource, resource_name):
    resource_id = matchdict.get(f"{resource_name}_id")
    if resource_id:
        resources = get_child_items(parent_resource, f"{resource_name}s", resource_id)
        if not resources:
            request.errors.add("url", f"{resource_name}_id", "Not Found")
            request.errors.status = 404
            raise error_handler(request)
        return resources[-1]
    return None


def get_supplier_contract(contracts, tenderers):
    for contract in contracts:
        if contract["status"] == "active":
            for supplier in contract.get("suppliers", ""):
                for tenderer in tenderers:
                    if supplier["identifier"]["id"] == tenderer["identifier"]["id"]:
                        return contract


def extract_document_id(request):
    path = extract_path(request)
    for root_resource in ("documents", "qualification_documents", "financial_documents", "eligibility_documents"):
        if f"/{root_resource}/" in path:
            matchdict = matchdict_from_path(path, root_resource=root_resource)
            return matchdict.get(f"{root_resource[:-1]}_id")


def is_multi_currency_tender(check_funders=False):
    # for old contracting api, there is no tender in request.
    # But anyway multi currency can be only in belowThreshold, competitiveOrdering and new contracting
    if tender := get_tender():
        return tender["config"]["valueCurrencyEquality"] is False and (tender.get("funders") or not check_funders)


def was_changed_after_approve_review_request(tender: dict, review_request_date: dict) -> bool:
    excluded_changed_field = (
        "questions",
        "tenderPeriod",
        "next_check",
        "reviewRequests",
    )

    request = get_request()
    tender_src = request.validated["tender_src"]

    changes = get_revision_changes(tender, tender_src)
    revisions = [{"date": get_request_now().isoformat(), "changes": changes}]
    revisions.extend(tender.get("revisions", [])[::-1])

    for rev in revisions:
        if review_request_date >= get_revision_date(rev):
            break

        for change in rev.get("changes", ""):
            path = change.get("path", "")
            if path and path.split("/")[1] not in excluded_changed_field:
                return True

    return False


def check_is_waiting_for_inspector_approve(tender: dict, lot_id=None, valid_statuses=None) -> bool:
    if not valid_statuses:
        return False

    status = tender.get("status", "")
    inspector = tender.get("inspector")

    if status not in valid_statuses or not inspector:
        return False

    rev_reqs = [i for i in tender.get("reviewRequests", []) if i.get("lotID") == lot_id and i["tenderStatus"] == status]

    if not rev_reqs:
        return True

    rev_req = rev_reqs[-1]

    return not rev_req.get("approved") or not rev_req.get("is_valid")


def check_is_tender_waiting_for_inspector_approve(tender: dict, lot_id=None) -> bool:
    return check_is_waiting_for_inspector_approve(tender, lot_id, valid_statuses=["active.enquiries"])


def check_is_contract_waiting_for_inspector_approve(tender: dict, lot_id=None) -> bool:
    return check_is_waiting_for_inspector_approve(
        tender, lot_id, valid_statuses=["active.qualification", "active.awarded"]
    )


def prepare_tender_item_for_contract(item):
    prepated_item = dict(item)
    if prepated_item.get("profile", None):
        prepated_item.pop("profile")
    return prepated_item


def is_bid_items_required():
    tender = get_tender()
    tender_pm = tender["procurementMethodType"]
    return is_obj_const_active(tender, BID_ITEMS_REQUIRED_FROM) and tender_pm in BID_REQUIRED_ITEMS_TENDER_TYPES


def get_requirement_obj(requirement_id: str, tender: dict = None):
    if not tender:
        tender = get_tender()
    for criteria in tender.get("criteria", ""):
        for group in criteria.get("requirementGroups", ""):
            for req in reversed(group.get("requirements", "")):
                if req["id"] == requirement_id:
                    if (
                        tender_created_after(CRITERION_REQUIREMENT_STATUSES_FROM)
                        and req.get("status", "active") != "active"
                    ):
                        continue
                    return req, group, criteria
    return None, None, None


def get_contract_template_names_for_prefix(
    prefix: str,
    active_only: bool = True,
) -> set[str]:
    expected_names = set()
    for template in CONTRACT_TEMPLATES[prefix]["templates"]:
        if not active_only or template["active"]:
            expected_names.add(template["name"])
    return expected_names


def get_contract_template_names_default(active_only: bool = True) -> set[str]:
    template_names = set()
    if DEFAULT_CONTRACT_TEMPLATE_KEY in CONTRACT_TEMPLATES:
        template_names = get_contract_template_names_for_prefix(DEFAULT_CONTRACT_TEMPLATE_KEY, active_only)
    return template_names


def get_contract_template_names_for_classification_id(
    classification_id: str,
    active_only: bool = True,
) -> set[str]:
    template_names = set()

    # Find all matching prefixes for this classification id
    matching_prefixes = set()
    for prefix in CONTRACT_TEMPLATES:
        if classification_id.startswith(prefix):
            matching_prefixes.add(prefix)

    if matching_prefixes:
        # Find templates for each matching prefix
        for prefix in matching_prefixes:
            prefix_expected_names = get_contract_template_names_for_prefix(prefix, active_only)

            # Zero templates means we found prefix that explicitly forbids templates usage
            # Interrupt searching and return empty set
            if len(prefix_expected_names) == 0:
                return set()

            # Add templates to classification expected names
            template_names.update(prefix_expected_names)

    # If no templates found, use default templates
    if len(template_names) == 0:
        template_names = get_contract_template_names_default(active_only)

    return template_names


def get_contract_template_names_for_classification_ids(
    classification_ids: Iterable[str],
    active_only: bool = True,
) -> set[str]:
    template_names = set()

    # Gather template names for all classifications
    template_sets = [
        get_contract_template_names_for_classification_id(classification_id, active_only)
        for classification_id in classification_ids
    ]

    # Zero templates in classification template set means forbidden templates usage for this classification
    # If all classifications forbid templates usage, then templates are forbidden overall
    if all(len(template_set) == 0 for template_set in template_sets):
        return set()

    # Find intersection of all classification template sets
    template_names = template_sets[0]
    for template_set in template_sets[1:]:
        template_names &= template_set
        # Early exit if intersection becomes empty
        if len(template_names) == 0:
            break

    # If intersection is empty, use default templates
    if len(template_names) == 0:
        template_names = get_contract_template_names_default(active_only)

    return template_names


def get_lot_value_status(lot_value, bid):
    """
    Get lot value status from lot value.
    In the past procedures without pre-qualification lotValues didn't have status field, and we still have that data in DB.
    Fallback for lot values without status for backward compatibility:
    - if bid is pending we assume that lot value is pending
    - otherwise we assume that lot value is active
    """
    if lot_value.get("status"):
        return lot_value["status"]
    if bid.get("status") == "pending":
        return "pending"
    return "active"


def validate_allowed_field_change_in_list(before, after, field_name, nested_field_names):
    items = after.get(field_name, [])
    before_items = before.get(field_name, [])
    request = get_request()
    if len(items) != len(before_items):
        raise_operation_error(
            request,
            "List size change's not allowed",
            status=422,
            location="body",
            name=f"{field_name}",
        )

    for after_item, before_item in zip(items, before_items):
        keys_difference = set(before_item.keys()) - set(after_item.keys())
        if keys_difference:
            raise_operation_error(
                get_request(),
                f"Forbidden to delete fields {keys_difference}",
            )
        for item_field_name, after_value in after_item.items():
            before_value = before_item.get(item_field_name)

            # take all allowed nested fields provided with path
            allowed_nested = [nf for nf in nested_field_names if nf.startswith(f"{item_field_name}.")]

            if allowed_nested:
                after_copy = deepcopy(after_value)
                before_copy = deepcopy(before_value)

                for nf in allowed_nested:
                    remove_nested_value(
                        after_copy,
                        nf[len(item_field_name) + 1 :],  # if path is `unit.value.amount` we need only `value.amount`
                    )
                    remove_nested_value(before_copy, nf[len(item_field_name) + 1 :])

                # if something changed left -> error
                if after_copy != before_copy:
                    raise_operation_error(
                        request,
                        f"It is allowed to change only fields: {nested_field_names}",
                        location="body",
                        name=f"{field_name}.{item_field_name}",
                        status=422,
                    )

            else:
                # if field not in nested_field_names and has been changed
                if item_field_name not in nested_field_names and after_value != before_value:
                    raise_operation_error(
                        request,
                        "Field change's not allowed",
                        location="body",
                        name=f"{field_name}.{item_field_name}",
                        status=422,
                    )


def remove_nested_value(data: dict, path: str):
    """
    Delete nested value from dict
    Path could be like this: 'unit.value.amount'.
    """
    keys = path.split(".")
    for k in keys[:-1]:
        if not isinstance(data, dict) or k not in data:
            return None
        data = data[k]
    data.pop(keys[-1], None)


def filter_nested_values(data, *allowed_paths):
    if not allowed_paths:
        return [] if isinstance(data, list) else {}

    allowed_paths = set(p for p in allowed_paths if p)

    def filter_value(obj, paths):
        if isinstance(obj, list):
            return [filter_value(item, paths) for item in obj]
        if not isinstance(obj, dict):
            return obj
        by_key = {}
        for p in paths:
            if "." in p:
                key, rest = p.split(".", 1)
                by_key.setdefault(key, set()).add(rest)
            else:
                by_key.setdefault(p, set()).add(None)
        result = {}
        for key, sub_paths in by_key.items():
            if key not in obj:
                continue
            sub_paths.discard(None)
            if not sub_paths:
                result[key] = obj[key]
            else:
                result[key] = filter_value(obj[key], sub_paths)
        return result

    return filter_value(data, allowed_paths)


def fraction_to_decimal(fraction):
    return Decimal(fraction.numerator) / Decimal(fraction.denominator)


DECIMAL_COMPARE_ACCURACY = Decimal("1e-12")


def equals_decimal_and_corrupted(value, corrupted_value):
    """
    Ex. value is Decimal('0.1'),
    tender.feature.enum values can be like
    '0.050000000000000002776', '0.10000000000000000555', '0.14999999999999999445'
    how do I check this ?
    """
    corrupted_value = Decimal(corrupted_value)
    return value == corrupted_value or value == corrupted_value.quantize(DECIMAL_COMPARE_ACCURACY)


# ================= procedure-specific helpers (former tender/<procedure>/procedure/utils.py) =================


# --- esco ---


def get_bid_identifier(bid):
    identifier = bid["tenderers"][0]["identifier"]
    return identifier["scheme"], identifier["id"]


def all_bids_values(tender, identifier):
    """
    :param tender:
    :param identifier: a tuple (identifier.scheme, identifier.id)
    :return: every lotValue for a specified (identifier.scheme, identifier.id)
    """
    for every_bid in tender["bids"]:
        if get_bid_identifier(every_bid) == identifier:
            yield from every_bid["lotValues"]


# --- limited: reporting ---


def reporting_cause_is_required(data):
    procedure_kind = data.get("procuringEntity", {}).get("kind")
    return all(
        [
            procedure_kind != "other",
            not data.get("procurementMethodRationale"),
            (
                data.get("value")
                and data["value"].get("amount")
                and data.get("mainProcurementCategory")
                and LIMITED_VALUE_AMOUNT_THRESHOLD_MAPPING.get(procedure_kind, {}).get(data["mainProcurementCategory"])
                and data["value"]["amount"]
                >= LIMITED_VALUE_AMOUNT_THRESHOLD_MAPPING[procedure_kind][data["mainProcurementCategory"]]
            ),
        ]
    )


# --- competitiveDialogue: shortlisted firms keys and stage2 creation ---

CD_STAGE2_COPY_FIELDS = (
    "title_ru",
    "mode",
    "procurementMethodDetails",
    "title_en",
    "description",
    "description_en",
    "description_ru",
    "title",
    "minimalStep",
    "value",
    "procuringEntity",
    "submissionMethodDetails",
    "buyers",
    "contractTemplateName",
    "mainProcurementCategory",
)


def prepare_shortlisted_firms_keys(shortlistedFirms):
    """Make list with keys
    key = {identifier_id}_{identifier_scheme}_{lot_id}
    """
    all_keys = set()
    for firm in shortlistedFirms:
        key = "{firm_id}_{firm_scheme}".format(
            firm_id=firm["identifier"]["id"], firm_scheme=firm["identifier"]["scheme"]
        )
        if firm.get("lots"):
            keys = {"{key}_{lot_id}".format(key=key, lot_id=lot["id"]) for lot in firm.get("lots")}
        else:
            keys = {key}
        all_keys |= keys
    return all_keys


def prepare_shortlisted_firms_author_key(obj):
    """Make key
    {author.identifier.id}_{author.identifier.scheme}
    or
    {author.identifier.id}_{author.identifier.scheme}_{id}
    if obj has relatedItem and questionOf != tender or obj has relatedLot than
    """
    base_key = "{id}_{scheme}".format(
        scheme=obj["author"]["identifier"]["scheme"],
        id=obj["author"]["identifier"]["id"],
    )
    related_id = None
    if obj.get("relatedLot"):
        related_id = obj.get("relatedLot")
    elif obj.get("relatedItem") and obj.get("questionOf") in ("lot", "item"):
        related_id = obj.get("relatedItem")
    if related_id:
        base_key = "{base_key}_{id}".format(
            base_key=base_key,
            id=related_id,
        )
    return base_key


def prepare_shortlisted_firms_bid_keys(bid):
    """Make list with keys
    key = {identifier_id}_{identifier_scheme}_{lot_id}
    """
    all_keys = set()
    for tenderer in bid["tenderers"]:
        key = "{id}_{scheme}".format(id=tenderer["identifier"]["id"], scheme=tenderer["identifier"]["scheme"])
        if bid.get("lotValues"):
            keys = {"{key}_{lot_id}".format(key=key, lot_id=lot["relatedLot"]) for lot in bid.get("lotValues")}
        else:
            keys = {key}
        all_keys |= keys
    return all_keys


# competitiveDialogue stage2 creation logic


def prepare_stage2_tender_data(tender: dict) -> dict:
    new_tender = {
        "id": uuid4().hex,
        "procurementMethod": "selective",
        "status": "draft.stage2",
        "dialogueID": tender["_id"],
        "tenderID": f"{tender['tenderID']}.2",
        "owner": tender["owner"],
        "dialogue_token": tender_token_serializer(tender["owner_token"]),
    }

    for field_name in CD_STAGE2_COPY_FIELDS:
        if field_name in tender:
            new_tender[field_name] = tender[field_name]

    if tender["procurementMethodType"].endswith("EU"):
        new_tender["procurementMethodType"] = ProcurementMethodType.COMPETITIVE_DIALOGUE_EU_STAGE2
        config = CD_STAGE_2_EU_DEFAULT_CONFIG
    else:
        new_tender["procurementMethodType"] = ProcurementMethodType.COMPETITIVE_DIALOGUE_UA_STAGE2
        config = CD_STAGE_2_UA_DEFAULT_CONFIG

    new_tender["tenderPeriod"] = {
        "startDate": get_request_now().isoformat(),
        "endDate": calculate_tender_full_date(
            get_request_now(),
            timedelta(days=config["minTenderingDuration"]),
            tender=tender,
        ).isoformat(),
    }

    old_lots = process_cd_stage2_qualifications(tender, new_tender)
    if "features" in tender:
        process_cd_stage2_features(new_tender, tender["features"], old_lots)

    process_cd_stage2_criteria(tender, new_tender)

    return new_tender


def cd_get_bid_by_id(bids: list, bid_id: str) -> dict:
    for bid in bids:
        if bid["id"] == bid_id:
            return bid


def prepare_cd_stage2_lot(orig_tender: dict, lot_id: str, items: list) -> dict:
    lot = {}
    for tender_lot in orig_tender["lots"]:
        if tender_lot["id"] == lot_id:
            lot = tender_lot
            break
    if lot.get("status") != "active":
        return {}

    for item in orig_tender["items"]:
        if item.get("relatedLot") == lot_id:
            items.append(item)
    return lot


def process_cd_stage2_qualifications(tender: dict, new_tender: dict) -> dict:
    old_lots, items, short_listed_firms = {}, [], {}
    for qualification in tender["qualifications"]:
        if qualification["status"] == "active":
            bid = cd_get_bid_by_id(tender["bids"], qualification["bidID"])
            if qualification.get("lotID"):
                if qualification["lotID"] not in old_lots:
                    lot = prepare_cd_stage2_lot(tender, qualification["lotID"], items)
                    if not lot:
                        continue
                    old_lots[qualification["lotID"]] = lot
                for bid_tender in bid["tenderers"]:
                    if bid_tender["identifier"]["id"] not in short_listed_firms:
                        identifier = {
                            "name": bid_tender["name"],
                            "identifier": bid_tender["identifier"],
                            "lots": [{"id": old_lots[qualification["lotID"]]["id"]}],
                        }
                        short_listed_firms[bid_tender["identifier"]["id"]] = identifier
                    else:
                        short_listed_firms[bid_tender["identifier"]["id"]]["lots"].append(
                            {"id": old_lots[qualification["lotID"]]["id"]}
                        )
            else:
                new_tender["items"] = deepcopy(tender["items"])
                for bid_tender in bid["tenderers"]:
                    if bid_tender["identifier"]["id"] not in short_listed_firms:
                        identifier = {"name": bid_tender["name"], "identifier": bid_tender["identifier"], "lots": []}
                        short_listed_firms[bid_tender["identifier"]["id"]] = identifier
    new_tender["shortlistedFirms"] = list(short_listed_firms.values())
    new_tender["lots"] = list(old_lots.values())
    if items:
        new_tender["items"] = items
    return old_lots


def process_cd_stage2_features(new_tender: dict, features: list, old_lots: dict) -> None:
    new_tender["features"] = []
    for feature in features:
        if feature["featureOf"] == "tenderer":
            new_tender["features"].append(feature)
        elif feature["featureOf"] == "item":
            if feature["relatedItem"] in (item["id"] for item in new_tender["items"]):
                new_tender["features"].append(feature)
        elif feature["featureOf"] == "lot":
            if feature["relatedItem"] in old_lots.keys():
                new_tender["features"].append(feature)


def process_cd_stage2_criteria(tender: dict, new_tender: dict):
    new_tender["criteria"] = []
    for criterion in tender.get("criteria", []):
        if criterion.get("classification", {}).get("id", "") == "CRITERION.OTHER.CONTRACT.GUARANTEE":
            new_tender["criteria"].append(criterion)


def save_stage_2_tender(tender: dict) -> None:
    request = get_api_request()
    request_init_tender(request, tender, tender_src={})
    save_object(request, "tender", insert=True)
