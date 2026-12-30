from openprocurement.framework.core.procedure.state.question import (
    QualificationQuestionState,
)
from openprocurement.framework.dynamicpurchasingsystem.procedure.state.qualification import (
    DPSQualificationState,
)


class DPSQualificationQuestionState(QualificationQuestionState):
    qualification_class = DPSQualificationState
