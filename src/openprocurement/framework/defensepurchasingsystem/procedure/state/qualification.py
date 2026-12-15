from openprocurement.framework.core.procedure.state.qualification import (
    QualificationState,
)
from openprocurement.framework.defensepurchasingsystem.procedure.models.qualification import Qualification


class DefenseQualificationState(QualificationState):
    data_model = Qualification
