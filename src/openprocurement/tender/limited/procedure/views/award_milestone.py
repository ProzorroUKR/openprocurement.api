from cornice.resource import resource

from openprocurement.api.constants import ProcurementMethodType
from openprocurement.tender.core.procedure.state.award_milestone import AwardExtensionMilestoneState
from openprocurement.tender.core.procedure.views.award_milestone import (
    BaseAwardMilestoneResource,
)
from openprocurement.tender.limited.procedure.state.award_milestone import (
    ReportingAwardMilestoneState,
)


@resource(
    name="reporting:Tender Award Milestones",
    collection_path="/tenders/{tender_id}/awards/{award_id}/milestones",
    path="/tenders/{tender_id}/awards/{award_id}/milestones/{milestone_id}",
    description="Tender award milestones",
    procurementMethodType=ProcurementMethodType.REPORTING,
)
class ReportingAwardMilestoneResource(BaseAwardMilestoneResource):
    state_class = ReportingAwardMilestoneState


@resource(
    name="negotiation:Tender Award Milestones",
    collection_path="/tenders/{tender_id}/awards/{award_id}/milestones",
    path="/tenders/{tender_id}/awards/{award_id}/milestones/{milestone_id}",
    description="Tender award milestones",
    procurementMethodType=ProcurementMethodType.NEGOTIATION,
)
class NegotiationAwardMilestoneResource(ReportingAwardMilestoneResource):
    pass


@resource(
    name="negotiation.quick:Tender Award Milestones",
    collection_path="/tenders/{tender_id}/awards/{award_id}/milestones",
    path="/tenders/{tender_id}/awards/{award_id}/milestones/{milestone_id}",
    description="Tender award milestones",
    procurementMethodType=ProcurementMethodType.NEGOTIATION_QUICK,
)
class NegotiationQuickAwardMilestoneResource(ReportingAwardMilestoneResource):
    pass


@resource(
    name="negotiatedWithoutPriorNotice:Tender Award Milestones",
    collection_path="/tenders/{tender_id}/awards/{award_id}/milestones",
    path="/tenders/{tender_id}/awards/{award_id}/milestones/{milestone_id}",
    description="Tender award milestones",
    procurementMethodType=ProcurementMethodType.NEGOTIATED_WITHOUT_PRIOR_NOTICE,
)
class NegotiatedWithoutPriorNoticeAwardMilestoneResource(BaseAwardMilestoneResource):
    state_class = AwardExtensionMilestoneState
