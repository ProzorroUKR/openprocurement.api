from cornice.resource import resource

from openprocurement.api.constants import FrameworkType
from openprocurement.framework.core.procedure.views.cancellation_question import (
    CoreCancellationQuestionResource,
)


@resource(
    name=f"{FrameworkType.DYNAMIC_PURCHASING_SYSTEM}:Framework Cancellation Questions",
    collection_path="/frameworks/{framework_id}/cancellations/{cancellation_id}/questions",
    path="/frameworks/{framework_id}/cancellations/{cancellation_id}/questions/{question_id}",
    frameworkType=FrameworkType.DYNAMIC_PURCHASING_SYSTEM,
    description="Framework cancellation related questions",
)
class FrameworkCancellationQuestionsResource(CoreCancellationQuestionResource):
    pass
