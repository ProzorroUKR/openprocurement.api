from cornice.resource import resource

from openprocurement.api.constants import AgreementType
from openprocurement.api.utils import json_view
from openprocurement.framework.core.procedure.views.agreement import AgreementsResource
from openprocurement.framework.defensepurchasingsystem.procedure.state.agreement import DefenseAgreementState


@resource(
    name=f"{AgreementType.DEFENSE_PURCHASING_SYSTEM}:Agreements",
    collection_path="/agreements",
    path="/agreements/{agreement_id}",
    description=f"{AgreementType.DEFENSE_PURCHASING_SYSTEM} agreements",
    agreementType=AgreementType.DEFENSE_PURCHASING_SYSTEM,
    accept="application/json",
)
class DefenseAgreementResource(AgreementsResource):
    state_class = DefenseAgreementState

    @json_view(
        content_type="application/json",
        permission="edit_agreement",
    )
    def patch(self):
        return super().patch()
