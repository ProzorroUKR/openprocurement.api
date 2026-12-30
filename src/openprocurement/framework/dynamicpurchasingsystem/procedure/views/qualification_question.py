from cornice.resource import resource

from openprocurement.api.constants import FrameworkType
from openprocurement.framework.core.procedure.views.qualification_question import (
    CoreQualificationQuestionResource,
)
from openprocurement.framework.dynamicpurchasingsystem.procedure.state.question import (
    DPSQualificationQuestionState,
)


@resource(
    name=f"{FrameworkType.DYNAMIC_PURCHASING_SYSTEM}:Qualification Questions",
    collection_path="/qualifications/{qualification_id}/questions",
    path="/qualifications/{qualification_id}/questions/{question_id}",
    qualificationType=FrameworkType.DYNAMIC_PURCHASING_SYSTEM,
    description=f"{FrameworkType.DYNAMIC_PURCHASING_SYSTEM} qualification questions",
)
class QualificationQuestionsResource(CoreQualificationQuestionResource):
    state_class = DPSQualificationQuestionState
