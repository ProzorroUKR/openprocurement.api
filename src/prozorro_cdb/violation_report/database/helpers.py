import logging

from aiohttp import web

from openprocurement.api.constants import SANDBOX_MODE, ProcurementMethodType
from openprocurement.tender.core.utils import get_tender_time_offset
from prozorro_cdb.api.context import get_real_now_async, set_time_offset_async
from prozorro_cdb.api.database.store import get_mongodb
from prozorro_cdb.violation_report.database.schema.agreement import Agreement
from prozorro_cdb.violation_report.database.schema.contract import Contract
from prozorro_cdb.violation_report.database.schema.tender import Tender
from prozorro_cdb.violation_report.database.schema.violation_report import (
    ViolationReportDBModel,
)

logger = logging.getLogger(__name__)


async def get_contract_or_404(contract_id: str) -> Contract:
    db = get_mongodb()
    # tenders, contracts and agreements are only read here, their revisions history isn't needed
    contract = await db.contract.get(contract_id, first_revision_only=True)
    if contract is None:
        raise web.HTTPNotFound(text="Contract not found.")
    return Contract.model_validate(contract)


async def get_pq_tender_or_error(tender_id: str) -> Tender:
    db = get_mongodb()
    tender = await db.tender.get(tender_id, first_revision_only=True)
    if tender is None:
        raise web.HTTPNotFound(text="Tender not found.")
    if tender["procurementMethodType"] != ProcurementMethodType.PRICE_QUOTATION:
        raise web.HTTPBadRequest(text="priceQuotation procedure expected.")
    # violation reports live in the virtual clock of their tender (sandbox time_offset)
    set_time_offset_async(get_tender_time_offset(tender))
    return Tender.model_validate(tender)


async def get_agreement_or_404(agreement_id: str) -> Agreement:
    db = get_mongodb()
    tender = await db.agreement.get(agreement_id, first_revision_only=True)
    if tender is None:
        raise web.HTTPNotFound(text="Agreement not found.")
    return Agreement.model_validate(tender)


async def create_violation_report(violation_report: ViolationReportDBModel) -> ViolationReportDBModel:
    db = get_mongodb()
    return await db.violation_report.save(violation_report, insert=True)


async def update_violation_report(
    violation_report: ViolationReportDBModel,
    modified: bool = True,
) -> ViolationReportDBModel:
    db = get_mongodb()
    return await db.violation_report.save(violation_report, insert=False, modified=modified)


async def get_violation_report_or_404(violation_report_id: str) -> ViolationReportDBModel:
    db = get_mongodb()
    obj = await db.violation_report.get(violation_report_id)
    if obj is None:
        raise web.HTTPNotFound(text="Violation Report not found.")
    if SANDBOX_MODE:
        # violation reports live in the virtual clock of their tender (sandbox time_offset)
        tender = await db.tender.get(obj["tender_id"], first_revision_only=True)
        set_time_offset_async(get_tender_time_offset(tender))
    return ViolationReportDBModel.model_validate(obj)


async def get_tender_violation_reports(tender_id: str, contract_id: str | None = None) -> list[ViolationReportDBModel]:
    db = get_mongodb()
    filters = {"tender_id": tender_id}
    if contract_id is not None:
        filters["contract_id"] = contract_id
    objs = await db.violation_report.find(filters)
    return [ViolationReportDBModel.model_validate(obj) for obj in objs]


async def get_violation_report_pretty_id() -> str:
    db = get_mongodb()
    # real time even with the sandbox time_offset: the ids are sequential by the creation date
    ctime = get_real_now_async().date()
    index = await db.sequences.get_next_value(f"violation_report_{ctime.isoformat()}")
    return "UA-D-{:04}-{:02}-{:02}-{:06}".format(
        ctime.year,
        ctime.month,
        ctime.day,
        index,
    )
