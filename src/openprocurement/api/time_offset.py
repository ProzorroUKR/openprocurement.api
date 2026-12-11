"""
sandbox: the virtual clock of an object, "time_offset=<seconds>" in its details field
(procurementMethodDetails of tenders, frameworkDetails of frameworks)

The object lives (and stores its dates) in real time + time_offset; the derived objects
(contracts of tenders; submissions, qualifications, agreements of frameworks) use the same clock.
The root dateModified and next_check stay real: the API clients and the chronograph work in real time.
A negative time_offset (set at the creation) starts the object in the past; the clock is moved only forward.
The virtual clock is enabled with the TIME_OFFSET_ENABLED env (disabled by default): otherwise time_offset
in the details is ignored and the objects live in real time.
"""

import re
from datetime import timedelta

from openprocurement.api.constants import SANDBOX_MODE, TIME_OFFSET_ENABLED
from openprocurement.api.context import get_db_session

TIME_OFFSET_RE = re.compile(r"(?:^|[\s,])time_offset=(?P<time_offset>-?\d+)\b")


# an object is created at most 2 years ahead
TIME_OFFSET_MAX = timedelta(days=2 * 365)
TIME_OFFSET_MAX_ERROR = (
    f"time_offset can't be more than {int(TIME_OFFSET_MAX.total_seconds())} "
    f"({TIME_OFFSET_MAX.days} days) at the creation"
)


def is_time_offset_beyond_max(time_offset: timedelta | None) -> bool:
    return time_offset is not None and time_offset > TIME_OFFSET_MAX


def is_time_offset_enabled() -> bool:
    """the virtual clock is enabled with the TIME_OFFSET_ENABLED env"""
    return TIME_OFFSET_ENABLED


def get_details_time_offset(details) -> timedelta | None:
    """None for no (or zero) time_offset or the disabled virtual clock, a negative one is in the past"""
    if not is_time_offset_enabled():
        return None
    if details and isinstance(details, str):
        re_obj = TIME_OFFSET_RE.search(details)
        if re_obj:
            seconds = int(re_obj.group("time_offset"))
            if seconds:
                return timedelta(seconds=seconds)
    return None


def set_details_time_offset(details, seconds: int) -> str:
    """details with time_offset=<seconds> (the other tokens and their order are kept)"""
    tokens = [token.strip() for token in (details or "").split(",")]
    tokens = [token for token in tokens if token and not token.startswith("time_offset=")]
    if seconds:
        tokens.append(f"time_offset={seconds}")
    return ", ".join(tokens)


def get_details_tokens_without_time_offset(details) -> set[str]:
    tokens = {token.strip() for token in (details or "").split(",")}
    return {token for token in tokens if token and not token.startswith("time_offset=")}


def get_agreement_time_offset(request, agreement) -> timedelta | None:
    """
    the clock of an agreement (None outside the sandbox)
    - an agreement of a framework: its frameworkDetails (a copy of the framework one, moved with the framework)
    - a cfaua agreement: the clock of the closeFrameworkAgreementUA tender that created it (tender_id)
    """
    if not SANDBOX_MODE or not agreement:
        return None
    if agreement.get("frameworkID"):
        return get_details_time_offset(agreement.get("frameworkDetails"))
    if agreement.get("tender_id"):
        tender = request.registry.mongodb.tenders.collection.find_one(
            {"_id": agreement["tender_id"]},
            projection={"procurementMethodDetails": True},
            session=get_db_session(),
        )
        return get_details_time_offset((tender or {}).get("procurementMethodDetails"))
    return None
