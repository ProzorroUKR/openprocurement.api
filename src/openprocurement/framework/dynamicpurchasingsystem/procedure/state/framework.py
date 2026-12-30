from openprocurement.api.context import get_request
from openprocurement.api.validation import validate_json_data
from openprocurement.framework.core.procedure.models.framework import (
    FrameworkChronographData,
)
from openprocurement.framework.core.procedure.state.framework import (
    FrameworkState,
    TenderingFrameworkStateMixin,
)
from openprocurement.framework.dynamicpurchasingsystem.procedure.models.framework import (
    Framework,
    PatchActiveFramework,
    PatchFramework,
    PostFramework,
)
from openprocurement.framework.dynamicpurchasingsystem.procedure.state.agreement import DPSAgreementState
from openprocurement.framework.dynamicpurchasingsystem.procedure.state.qualification import (
    DPSQualificationState,
)
from openprocurement.framework.dynamicpurchasingsystem.procedure.state.submission import DPSSubmissionState


class DPSFrameworkState(TenderingFrameworkStateMixin, FrameworkState):
    post_data_model = PostFramework
    data_model = Framework
    agreement_class = DPSAgreementState

    qualification_class = DPSQualificationState
    submission_class = DPSSubmissionState
    min_submissions_number = 3
    min_submissions_number_days = 15

    def get_patch_data_model(self):
        request = get_request()
        validated_framework = request.validated["framework"]
        status = validated_framework["status"]
        request_data = validate_json_data(request)
        new_status = request_data.get("status") or status

        if request.authenticated_role == "chronograph":
            return FrameworkChronographData
        elif new_status == "active":
            return PatchActiveFramework
        return PatchFramework
