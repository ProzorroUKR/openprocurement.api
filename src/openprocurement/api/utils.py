import logging
from base64 import b64encode
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timedelta
from functools import lru_cache, partial
from json import dumps
from time import time as ttime
from urllib.parse import urlencode, urlparse, urlunsplit
from uuid import uuid4

import requests
import simplejson
from bson import ObjectId, Timestamp
from ciso8601 import parse_datetime
from cornice.renderer import JSONError
from cornice.resource import view
from dateorro import calc_datetime, calc_normalized_datetime, calc_working_datetime
from jsonpointer import JsonPointerException
from nacl.encoding import HexEncoder
from pymongo.errors import DuplicateKeyError, OperationFailure
from pytz import utc
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from webob.multidict import NestedMultiDict

from openprocurement.api.constants import (
    GMDN_CPV_PREFIXES,
    JOURNAL_PREFIX,
    LOGGER,
    ROUTE_PREFIX,
    TZ,
    UA_ROAD_CPV_PREFIXES,
    WORKING_DAYS,
    ProcurementMethodType,
)
from openprocurement.api.constants_env import (
    DST_AWARE_PERIODS_FROM,
    PRODUCT_CATEGORY_VALIDATION_FROM,
)
from openprocurement.api.context import get_local_cache, get_request, get_request_now
from openprocurement.api.events import ErrorDescriptorEvent
from openprocurement.api.exceptions import MongodbResourceConflict
from openprocurement.api.procedure.context import get_tender
from openprocurement.api.procedure.errors import DataValidationError

json_view = partial(view, renderer="json")


class CustomJSONEncoder(simplejson.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, ObjectId):
            return str(obj)
        if isinstance(obj, Timestamp):
            return f"{obj.time}.{obj.inc:010}"
        if isinstance(obj, datetime):
            if not obj.tzinfo:
                obj = utc.localize(obj).astimezone(TZ)
            return obj.isoformat()
        return super().default(obj)


def json_dumps(data, **kw):
    kw["cls"] = CustomJSONEncoder
    kw.pop("default", None)  # ignore pyramids default function provided, to use CustomJSONEncoder.default
    return simplejson.dumps(data, **kw)


def json_error(request, **kw):
    return JSONError(json_dumps, kw, request.errors, request.errors.status)


def get_obj_by_id(
    request,
    collection_name: str,
    obj_id: str,
    raise_error: bool = True,
    first_revision_only: bool | None = None,
):
    if not obj_id:
        return
    if first_revision_only is None:
        # the full revisions history is needed only for writes
        first_revision_only = is_read_only_request(request)
    collection = getattr(request.registry.mongodb, collection_name)
    obj = collection.get(obj_id, first_revision_only=first_revision_only)
    obj_name = collection_name[:-1]
    if obj is None and raise_error:
        request.errors.add("url", f"{obj_name}_id", "Not Found")
        request.errors.status = 404
        raise error_handler(request)
    elif obj is None:
        LOGGER.error(
            f"{obj_name.capitalize()} {obj_id} not found",
            extra=context_unpack(request, {"MESSAGE_ID": f"get_{obj_name}_by_id"}),
        )

    return obj


def get_plan_by_id(request, plan_id: str, raise_error: bool = True):
    return get_obj_by_id(request, "plans", plan_id, raise_error)


def get_plans_by_ids(request, plan_ids: list[str], raise_error: bool = True):
    plans = []
    for plan_id in plan_ids:
        plan = get_plan_by_id(request, plan_id, raise_error=raise_error)
        if plan:
            plans.append(plan)
    return plans


def get_tender_by_id(request, tender_id: str, raise_error: bool = True):
    return get_obj_by_id(request, "tenders", tender_id, raise_error)


def get_contract_by_id(request, contract_id: str, raise_error: bool = True):
    return get_obj_by_id(request, "contracts", contract_id, raise_error)


def get_framework_by_id(request, framework_id: str, raise_error: bool = True):
    return get_obj_by_id(request, "frameworks", framework_id, raise_error)


def get_submission_by_id(request, submission_id: str, raise_error: bool = True):
    return get_obj_by_id(request, "submissions", submission_id, raise_error)


def get_qualification_by_id(request, qualification_id: str, raise_error: bool = True):
    return get_obj_by_id(request, "qualifications", qualification_id, raise_error)


def get_agreement_by_id(request, agreement_id: str, raise_error: bool = True):
    return get_obj_by_id(request, "agreements", agreement_id, raise_error)


def is_read_only_request(request) -> bool:
    return request.method in ("GET", "HEAD")


# the types of the values of the database documents copy_data keeps as they are
IMMUTABLE_DATA_TYPES = (str, int, float, bool, type(None))


def copy_data(data):
    """
    The copy of the data of a database document (dicts, lists, immutable values): ~2.5 times faster than deepcopy
    (it doesn't track the shared and the recursive objects: the decoded documents have none of them)
    """
    data_type = type(data)
    if data_type is dict:
        return {key: copy_data(value) for key, value in data.items()}
    if data_type is list:
        return [copy_data(value) for value in data]
    if data_type in IMMUTABLE_DATA_TYPES:
        return data
    return deepcopy(data)


def request_init_object(request, obj_name, obj, obj_src=None):
    if obj is None:
        return
    if obj_src is None:
        # the source copy is needed only to diff changes on save
        obj_src = obj if is_read_only_request(request) else copy_data(obj)
    request.validated[obj_name] = obj
    request.validated[f"{obj_name}_src"] = obj_src
    init_object(request, obj_name, obj)
    return request.validated[obj_name]


def request_init_objects(request, obj_name, objs_name, objs, objs_src=None):
    if objs is None:
        return
    if objs_src is None:
        objs_src = objs if is_read_only_request(request) else copy_data(objs)
    request.validated[objs_name] = objs
    request.validated[f"{objs_name}_srcs"] = objs_src
    for obj in objs:
        init_object(request, obj_name, obj)
    return request.validated[objs_name]


def init_object(request, obj_name, obj):
    config_serializer = get_config_serializer(request, obj_name)
    if config_serializer:
        obj["config"] = config_serializer(obj.get("config", {})).data

        # TODO:
        #  maybe there is a better single place to do this
        #  or just delete it when we do not need it anymore

        # pylint: disable-next=import-outside-toplevel, cyclic-import
        from openprocurement.api.procedure.validation import (
            validate_restricted_object_action,
        )

        validate_restricted_object_action(request, obj_name, obj)
    return obj


def get_registry_object(registry, key, default=None):
    if not hasattr(registry, key):
        setattr(registry, key, default)
    return getattr(registry, key)


def register_config_serializer(config, obj_name, config_serializer):
    registry_object = get_registry_object(config.registry, "config_serializers", default={})
    registry_object[obj_name] = config_serializer


def get_config_serializer(request, obj_name):
    registry_object = get_registry_object(request.registry, "config_serializers", default={})
    return registry_object.get(obj_name)


def request_init_plan(request, plan, plan_src=None):
    return request_init_object(
        request,
        "plan",
        plan,
        obj_src=plan_src,
    )


def request_init_plans(request, plans, plans_src=None):
    return request_init_objects(
        request,
        "plan",
        "plans",
        plans,
        objs_src=plans_src,
    )


def request_init_tender(request, tender, tender_src=None):
    return request_init_object(
        request,
        "tender",
        tender,
        obj_src=tender_src,
    )


def request_init_root_tender(request, tender, tender_src=None):
    return request_init_object(
        request,
        "root_tender",
        tender,
        obj_src=tender_src,
    )


def request_init_contract(request, contract, contract_src=None):
    return request_init_object(
        request,
        "contract",
        contract,
        obj_src=contract_src,
    )


def request_init_framework(request, framework, framework_src=None):
    return request_init_object(
        request,
        "framework",
        framework,
        obj_src=framework_src,
    )


def request_init_submission(request, submission, submission_src=None):
    return request_init_object(
        request,
        "submission",
        submission,
        obj_src=submission_src,
    )


def request_init_qualification(request, qualification, qualification_src=None):
    return request_init_object(
        request,
        "qualification",
        qualification,
        obj_src=qualification_src,
    )


def request_init_agreement(request, agreement, agreement_src=None):
    return request_init_object(
        request,
        "agreement",
        agreement,
        obj_src=agreement_src,
    )


def request_init_transfer(request, transfer, transfer_src=None):
    return request_init_object(
        request,
        "transfer",
        transfer,
        obj_src=transfer_src,
    )


def request_fetch_plan(request, plan_id, raise_error=True, force=False):
    if should_fetch_object(request, "plan", force=force):
        plan = get_plan_by_id(request, plan_id, raise_error=raise_error)
        request_init_plan(request, plan)
    return request.validated.get("plan")


def request_fetch_plans(request, plan_ids, raise_error=True, force=False):
    if should_fetch_object(request, "plans", force=force):
        plans = get_plans_by_ids(request, plan_ids, raise_error=raise_error)
        request_init_plans(request, plans)
    return request.validated.get("plans")


def request_fetch_tender(request, tender_id, raise_error=True, force=False):
    if should_fetch_object(request, "tender", force=force):
        tender = get_tender_by_id(request, tender_id, raise_error=raise_error)
        request_init_tender(request, tender)


def request_fetch_root_tender(request, tender_id, raise_error=True, force=False):
    if should_fetch_object(request, "root_tender", force=force):
        tender = get_tender_by_id(request, tender_id, raise_error=raise_error)
        request_init_root_tender(request, tender)


def request_fetch_contract(request, contract_id, raise_error=True, force=False):
    if should_fetch_object(request, "contract", force=force):
        contract = get_contract_by_id(request, contract_id, raise_error=raise_error)
        request_init_contract(request, contract)


def request_fetch_framework(request, framework_id, raise_error=True, force=False):
    if should_fetch_object(request, "framework", force=force):
        framework = get_framework_by_id(request, framework_id, raise_error=raise_error)
        request_init_framework(request, framework)


def request_fetch_submission(request, submission_id, raise_error=True, force=False):
    if should_fetch_object(request, "submission", force=force):
        submission = get_submission_by_id(request, submission_id, raise_error=raise_error)
        request_init_submission(request, submission)


def request_fetch_qualification(request, qualification_id, raise_error=True, force=False):
    if should_fetch_object(request, "qualification", force=force):
        qualification = get_qualification_by_id(request, qualification_id, raise_error=raise_error)
        request_init_qualification(request, qualification)


def request_fetch_agreement(request, agreement_id, raise_error=True, force=False):
    if should_fetch_object(request, "agreement", force=force):
        agreement = get_agreement_by_id(request, agreement_id, raise_error=raise_error)
        request_init_agreement(request, agreement)


def request_fetch_root_tender_for_tender(request, tender_id, raise_error=True, force=False):
    request_fetch_tender(request, tender_id, raise_error=raise_error, force=force)
    tender = request.validated["tender"]
    root_tender_id = None

    if tender.get("procurementMethodType") == ProcurementMethodType.CLOSE_FRAMEWORK_AGREEMENT_SELECTION_UA:
        # Fetching root (closeFrameworkAgreementUA) tender
        tender_agreements = tender.get("agreements", [{}])
        agreement = tender_agreements[0]
        root_tender_id = agreement.get("tender_id")
        agreement_id = agreement.get("id")
        if not root_tender_id and agreement_id:
            request_fetch_agreement(request, agreement_id, raise_error=raise_error, force=force)
            agreement = request.validated.get("agreement", {})
            root_tender_id = agreement.get("tender_id")

    elif tender.get("procurementMethodType") in (
        ProcurementMethodType.COMPETITIVE_DIALOGUE_EU_STAGE2,
        ProcurementMethodType.COMPETITIVE_DIALOGUE_UA_STAGE2,
    ):
        # Fetching root (competitiveDialogue) tender
        root_tender_id = tender.get("dialogueID")

    if not root_tender_id:
        return

    request_fetch_root_tender(request, root_tender_id, raise_error=raise_error, force=force)


def get_root_tender(request=None, raise_error=False, force=False) -> dict:
    request = request or get_request()
    tender = request.validated["tender"]
    request_fetch_root_tender_for_tender(request, tender["_id"], raise_error=raise_error, force=force)
    return request.validated.get("root_tender") or tender


def should_fetch_object(request, obj_name, force=False):
    if obj_name not in request.validated or force is True:
        return True
    return False


def get_now():
    return datetime.now(TZ)


def generate_id():
    return uuid4().hex


def sign_message(signer, message):
    return b64encode(signer.sign(message.encode()).signature)


@lru_cache(maxsize=4096)
def sign_docservice_message(signer, message):
    """the signature of the message of a permanent document url (ed25519 signatures are deterministic)"""
    return sign_message(signer, message)


def generate_docservice_url(request, doc_id, temporary=True, prefix=None):
    signer = getattr(request.registry, "docservice_key", None)
    keyid = signer.verify_key.encode(encoder=HexEncoder)[:8].decode()

    parsed_url = urlparse(request.registry.docservice_url)
    query = {}
    if temporary:
        expires = int(ttime()) + 300  # EXPIRES
        mess = "{}\0{}".format(doc_id, expires)
        query["Expires"] = expires
    else:
        mess = doc_id
    if prefix:
        mess = "{}/{}".format(prefix, mess)
        query["Prefix"] = prefix
    # (the permanent urls are the same for a document: the serializers sign them on every response)
    query["Signature"] = sign_docservice_message(signer, mess) if not temporary else sign_message(signer, mess)
    query["KeyID"] = keyid
    return urlunsplit(
        (
            parsed_url.scheme,
            parsed_url.netloc,
            "/get/{}".format(doc_id),
            urlencode(query),
            "",
        )
    )


def error_handler(request, request_params=True, level=logging.INFO):
    errors = request.errors
    params = {"ERROR_STATUS": errors.status}
    if request_params:
        params["ROLE"] = str(request.authenticated_role)
        if request.params:
            params["PARAMS"] = str(dict(request.params))
    if request.matchdict:
        for x, j in request.matchdict.items():
            params[x.upper()] = j
    request.registry.notify(ErrorDescriptorEvent(request, params))

    for item in errors:
        for key, value in item.items():
            if isinstance(value, bytes):
                item[key] = value.decode("utf-8")

    LOGGER.log(
        level,
        'Error on processing request "{}"'.format(dumps(errors, indent=4)),
        extra=context_unpack(request, {"MESSAGE_ID": "error_handler"}, params),
    )
    return json_error(request)


def raise_operation_error(request, message, status=403, location="body", name="data", level=logging.INFO):
    """
    This function mostly used in views validators to add access errors and
    raise exceptions if requested operation is forbidden.
    """
    request.errors.add(location, name, message)
    request.errors.status = status
    raise error_handler(request, level=level)


def update_file_content_type(request):  # XXX TODO
    pass


def request_params(request):
    try:
        params = NestedMultiDict(request.GET, request.POST)
    except UnicodeDecodeError:
        request.errors.add("body", "data", "could not decode params")
        request.errors.status = 422
        raise error_handler(request, False)
    except Exception as e:
        request.errors.add("body", str(e.__class__.__name__), str(e))
        request.errors.status = 422
        raise error_handler(request, False)
    return params


def default_exceptionresponse_view(request):
    code = request.exception.code
    description = request.exception.title
    name = description.lower().replace(" ", "_")

    # keep some original names for backward compatibility
    if code == 403:
        name = "permission"
    elif code == 412:
        name = "precondition"

    # create error
    request.errors.add("url", name, description)
    request.errors.status = code
    return error_handler(request)


def update_logging_context(request, params):
    if not request.__dict__.get("logging_context"):
        request.logging_context = {}

    for x, j in params.items():
        request.logging_context[x.upper()] = j


def context_unpack(request, msg, params=None):
    if params:
        update_logging_context(request, params)
    logging_context = request.logging_context
    journal_context = msg
    for key, value in logging_context.items():
        journal_context[JOURNAL_PREFIX + key] = value
    return journal_context


def fix_url(item, app_url):
    if isinstance(item, list):
        [fix_url(i, app_url) for i in item if isinstance(i, dict) or isinstance(i, list)]
    elif isinstance(item, dict):
        if "format" in item and "url" in item and "?download=" in item["url"]:
            path = item["url"] if item["url"].startswith("/") else "/" + "/".join(item["url"].split("/")[5:])
            item["url"] = app_url + ROUTE_PREFIX + path
            return
        [fix_url(item[i], app_url) for i in item if isinstance(item[i], dict) or isinstance(item[i], list)]


def get_revision_date(revision: dict) -> datetime:
    """
    the revision date in the clock of the object:
    the revisions are dated by the real time, with the sandbox time_offset of that moment
    """
    date = parse_datetime(revision["date"])
    time_offset = revision.get("time_offset")
    if time_offset:
        # the UTC offset of the shifted date (DST)
        return (date + timedelta(seconds=time_offset)).astimezone(TZ)
    return date


def get_first_revision_date(document, default=None):
    revisions = document.get("revisions") if document else None
    return get_revision_date(revisions[0]) if revisions else default


def is_ua_road_classification(classification_id):
    return classification_id[:4] in UA_ROAD_CPV_PREFIXES


def is_gmdn_classification(classification_id):
    return classification_id[:4] in GMDN_CPV_PREFIXES


@contextmanager
def handle_data_exceptions(request):
    try:
        yield
    except DataValidationError as e:
        if isinstance(e.messages, dict):
            for key, value in e.messages.items():
                request.errors.add("body", key, value)
        elif isinstance(e.messages, list):
            for value in e.messages:
                request.errors.add("body", "data", value)
        request.errors.status = 422
        raise error_handler(request)
    except ValueError as e:
        request.errors.add("body", "data", str(e))
        request.errors.status = 422
        raise error_handler(request)
    except JsonPointerException as e:
        request.errors.add("body", "data", str(e))
        request.errors.status = 422
        raise error_handler(request)


@contextmanager
def handle_store_exceptions(request):
    try:
        yield
    except DataValidationError as e:
        for i in e.messages:
            request.errors.add("body", i, e.messages[i])
        request.errors.status = 422
    except DuplicateKeyError:  # pragma: no cover
        request.errors.add("body", "data", "Document already exists")
        request.errors.status = 409
    except MongodbResourceConflict as e:  # pragma: no cover
        request.errors.add("body", "data", str(e))
        request.errors.status = 409
    except OperationFailure as e:
        LOGGER.warning(e.details)
        request.errors.add("body", "data", "Conflict while writing document. Please, retry.")
        request.errors.status = 409
    except Exception as e:  # pragma: no cover
        LOGGER.exception(e)
        request.errors.add("body", "data", str(e))
    if request.errors:
        raise error_handler(request)


def get_currency_rates(request):
    kwargs = {}
    proxy_address = request.registry.settings.get("proxy_address")
    if proxy_address:
        kwargs.update(proxies={"http": proxy_address, "https": proxy_address})
    base_url = "https://bank.gov.ua/NBUStatService/v1/statdirectory/exchange?date={}&json".format(
        get_now().strftime("%Y%m%d")
    )
    try:
        resp = requests.get(base_url, **kwargs)
    except requests.exceptions.RequestException as e:
        raise raise_operation_error(
            request,
            "Error while getting data from bank.gov.ua: {}".format(e),
            status=409,
        )
    try:
        return resp.json()
    except ValueError:
        raise raise_operation_error(request, "Failure of decoding data from bank.gov.ua", status=409)


def get_uah_amount_from_value(request, value, logging_params):
    amount = float(value["amount"])
    currency = value["currency"]
    if currency != "UAH":
        for row in request.currency_rates:
            if row["cc"] == currency:
                currency_rate = row["rate"]
                break
        else:
            raise raise_operation_error(
                request,
                "Couldn't find currency {} on bank.gov.ua".format(currency),
                status=422,
            )

        amount *= currency_rate
        LOGGER.info(
            "Converting {} {} into {} UAH using rate {}".format(
                value["amount"], value["currency"], amount, currency_rate
            ),
            extra=context_unpack(request, {"MESSAGE_ID": "complaint_exchange_rate"}, logging_params),
        )
    return amount


def json_body(request):
    return request.json_body


def requested_fields_changes(request, fieldnames):
    changed_fields = request.validated["json_data"].keys()
    return set(fieldnames) & set(changed_fields)


def get_child_items(parent: dict, item_field: str, item_id: str) -> list:
    return [i for i in parent.get(item_field, []) if i.get("id") == item_id]


def delete_nones(data: dict):
    for k, v in tuple(data.items()):
        if v is None:
            del data[k]


def get_catalogue_object(
    request, uri: str, obj_id: str, valid_statuses: tuple | None = None, related_category: str | None = None
) -> dict:
    catalog_api_host = request.registry.catalog_api_host
    obj_name = uri.split("/")[-1]

    cache_key = f"get_catalogue_object_{uri}_{obj_id}"
    cache = get_local_cache()
    data = cache.get(cache_key)

    if not data:
        try:
            resp = requests.get(f"{catalog_api_host}/api/{uri}/{obj_id}")
        except requests.exceptions.RequestException as e:
            LOGGER.warning(f"Error while getting data from ProZorro e-Catalogues. Details: {e}")
            raise raise_operation_error(
                request,
                "Error while getting data from ProZorro e-Catalogues: Connection closed. Try again later",
                status=502,
            )
        if resp.status_code == 404:
            raise_operation_error(
                request,
                f"{obj_name.capitalize()} {obj_id} not found in catalouges.",
                status=404,
            )
        elif resp.status_code != 200:
            raise_operation_error(
                request,
                f"Fail getting {obj_name} {obj_id}: {resp.status_code} {resp.text}.",
                status=resp.status_code,
            )

        data = cache[cache_key] = resp.json().get("data", {})

    if valid_statuses:
        if data.get("status", "active") not in valid_statuses:
            raise_operation_error(
                request,
                f"{obj_name.capitalize()} {obj_id}: {data['status']} not in {valid_statuses}",
                status=422,
            )

    if (
        get_first_revision_date(get_tender(), default=get_request_now()) > PRODUCT_CATEGORY_VALIDATION_FROM
        and related_category
    ):
        if data.get("relatedCategory") != related_category:
            raise_operation_error(
                request,
                f"{obj_name.capitalize()} {obj_id}: relatedCategory {data.get('relatedCategory')} doesn't match "
                f"category from tender item {related_category}",
                status=422,
            )

    return data


# (connect, read) timeouts, seconds.
RENDER_API_TIMEOUT = (5, 25)

_render_api_session = requests.Session()
_render_api_retry_adapter = HTTPAdapter(
    max_retries=Retry(
        total=1,
        backoff_factor=1,
        status_forcelist=(502, 503, 504),
        allowed_methods=("POST",),
    )
)
_render_api_session.mount("https://", _render_api_retry_adapter)
_render_api_session.mount("http://", _render_api_retry_adapter)


def _post_to_render_api(request, url, data, error_context):
    try:
        resp = _render_api_session.post(
            url,
            json={"data": data},
            auth=(request.registry.render_api_username, request.registry.render_api_password),
            timeout=RENDER_API_TIMEOUT,
        )
    except requests.exceptions.RequestException as e:
        detail, status = e, 502
    else:
        if resp.status_code == 200:
            return resp.json()
        detail, status = f"{resp.status_code} {resp.text}", 422

    raise_operation_error(request, f"Fail uploading {error_context}: {detail}.", status=status)


def upload_contract_pdf(request, data: dict):
    return _post_to_render_api(
        request, f"{request.registry.render_api_host}/api/1.0/contract/upload", data, "contract pdf"
    )


def upload_contract_change_pdf(request, data: dict):
    return _post_to_render_api(
        request, f"{request.registry.render_api_host}/api/1.0/contract/change/upload", data, "contract change pdf"
    )


def get_tender_profile(request, profile_id: str, validate_status: tuple | None = None) -> dict:
    return get_catalogue_object(request, "profiles", profile_id, validate_status)


def get_tender_category(request, category_id: str, validate_status: tuple | None = None) -> dict:
    return get_catalogue_object(request, "categories", category_id, validate_status)


def get_tender_product(
    request, product_id: str, validate_status: tuple | None = None, related_category: str | None = None
) -> dict:
    return get_catalogue_object(request, "products", product_id, validate_status, related_category)


def calculate_normalized_date(date_obj, ceil=False):
    result_date_obj = calc_normalized_datetime(date_obj, ceil=ceil)
    if date_obj > DST_AWARE_PERIODS_FROM:
        result_date_obj = TZ.localize(result_date_obj.replace(tzinfo=None))
    return result_date_obj


def calculate_date(date_obj, timedelta_obj, working_days=False, calendar=WORKING_DAYS):
    if working_days:
        result_date_obj = calc_working_datetime(date_obj, timedelta_obj, calendar=calendar)
    else:
        result_date_obj = calc_datetime(date_obj, timedelta_obj)
    if date_obj > DST_AWARE_PERIODS_FROM:
        result_date_obj = TZ.localize(result_date_obj.replace(tzinfo=None))
    return result_date_obj


def calculate_full_date(date_obj, timedelta_obj, working_days=False, calendar=WORKING_DAYS, ceil=False):
    start_obj = calculate_normalized_date(date_obj, ceil=ceil)
    return calculate_date(start_obj, timedelta_obj, working_days=working_days, calendar=calendar)


def is_boolean(value):
    if isinstance(value, bool):
        return True

    if isinstance(value, str):
        value = value.strip().lower()
        if value in ("true", "1"):
            return True
        elif value in ("false", "0"):
            return False

    return False


def verify_signature_apisign(data, sign):
    request = get_request()

    req_data = {
        "sign": b64encode(sign).decode(),
        "data": b64encode(data).decode(),
    }

    resp = requests.post(
        f"{request.registry.sign_api_host}/verify_data",
        json=req_data,
        auth=(request.registry.sign_api_username, request.registry.sign_api_password),
    )

    try:
        resp_data = resp.json()
    except Exception:
        resp_data = {}

    if resp_data.get("status") != "success":
        try:
            error_description = resp_data["errors"][0]["description"]
        except (KeyError, IndexError):
            error_description = resp.status_code

        raise_operation_error(
            request,
            f"Fail verifying signature: {error_description}.",
            status=422,
        )

    return resp_data["data"]


def verify_signature_apisign_internal(sign):
    """
    Verify a non-detached (internal/enveloped) CMS signature, i.e. one where
    the signed content is embedded inside `sign` itself. Unlike
    `verify_signature_apisign`, no separate `data` is sent - sign_api
    extracts and returns the embedded content as `data["content"]` (base64),
    which the caller must compare against the expected content itself.
    """
    request = get_request()

    req_data = {
        "sign": b64encode(sign).decode(),
    }

    resp = requests.post(
        f"{request.registry.sign_api_host}/verify_data_internal",
        json=req_data,
        auth=(request.registry.sign_api_username, request.registry.sign_api_password),
    )

    try:
        resp_data = resp.json()
    except Exception:
        resp_data = {}

    if resp_data.get("status") != "success":
        try:
            error_description = resp_data["errors"][0]["description"]
        except (KeyError, IndexError):
            error_description = resp.status_code

        raise_operation_error(
            request,
            f"Fail verifying signature: {error_description}.",
            status=422,
        )

    return resp_data["data"]
