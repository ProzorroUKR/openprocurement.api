from cornice.resource import resource

from openprocurement.api.constants import FrameworkType
from openprocurement.framework.core.procedure.views.change_question import (
    CoreChangeQuestionResource,
)


@resource(
    name=f"{FrameworkType.DYNAMIC_PURCHASING_SYSTEM}:Framework Change Questions",
    collection_path="/frameworks/{framework_id}/changes/{change_id}/questions",
    path="/frameworks/{framework_id}/changes/{change_id}/questions/{question_id}",
    frameworkType=FrameworkType.DYNAMIC_PURCHASING_SYSTEM,
    description="Framework change related questions",
)
class FrameworkChangeQuestionsResource(CoreChangeQuestionResource):
    pass
