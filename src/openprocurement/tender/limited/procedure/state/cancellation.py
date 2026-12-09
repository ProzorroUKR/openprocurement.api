from openprocurement.tender.core.procedure.state.cancellation import (
    CancellationStateMixin,
)
from openprocurement.tender.core.procedure.state.tender import TenderState


class ReportingCancellationStateMixin(CancellationStateMixin):
    cancellation_complaint_period_check = False


class ReportingCancellationState(ReportingCancellationStateMixin, TenderState):
    pass


class NegotiationCancellationStateMixin(CancellationStateMixin):
    _after_release_reason_types = [
        "noObjectiveness",
        "unFixable",
        "noDemand",
        "expensesCut",
        "dateViolation",
    ]
    cancellation_complete_lots_check = True
    cancellation_deprecated_activation_without_active_award = True


class NegotiationCancellationState(NegotiationCancellationStateMixin, TenderState):
    pass


class NegotiatedWithoutPriorNoticeCancellationState(CancellationStateMixin, TenderState):
    _after_release_reason_types = [
        "noObjectiveness",
        "unFixable",
        "noDemand",
        "expensesCut",
        "dateViolation",
    ]
    cancellation_complete_lots_check = True
    cancellation_deprecated_activation_without_active_award = True
