from logging import getLogger

from openprocurement.tender.core.procedure.state.award_complaint import (
    AwardComplaintStateMixin,
)
from openprocurement.tender.core.procedure.state.tender import TenderState

LOGGER = getLogger(__name__)


class NegotiationAwardComplaintState(AwardComplaintStateMixin, TenderState):
    complaint_post_bid_owner_statuses = None
    complaint_post_allowed_tender_statuses = ("active",)
    complaint_patch_allowed_tender_statuses = ("active",)


class NegotiatedWithoutPriorNoticeAwardComplaintState(AwardComplaintStateMixin, TenderState):
    complaint_post_bid_owner_statuses = None
    complaint_post_allowed_tender_statuses = ("active.awarded",)
    complaint_patch_allowed_tender_statuses = ("active.awarded",)
