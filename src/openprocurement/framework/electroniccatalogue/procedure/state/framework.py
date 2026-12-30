from openprocurement.api.context import get_request
from openprocurement.api.validation import validate_json_data
from openprocurement.framework.core.constants import (
    ELECTRONIC_CATALOGUE_WORKING_DAYS_CONFIG,
)
from openprocurement.framework.core.procedure.models.framework import (
    FrameworkChronographData,
)
from openprocurement.framework.core.procedure.state.framework import FrameworkState
from openprocurement.framework.electroniccatalogue.procedure.models.framework import (
    Framework,
    PatchActiveFramework,
    PatchFramework,
    PostFramework,
)
from openprocurement.framework.electroniccatalogue.procedure.state.agreement import ElectronicDialogueAgreementState
from openprocurement.framework.electroniccatalogue.procedure.state.qualification import (
    ElectronicDialogueQualificationState,
)
from openprocurement.framework.electroniccatalogue.procedure.state.submission import ElectronicDialogueSubmissionState


class ElectronicDialogueFrameworkState(FrameworkState):
    post_data_model = PostFramework
    data_model = Framework
    agreement_class = ElectronicDialogueAgreementState

    qualification_class = ElectronicDialogueQualificationState
    submission_class = ElectronicDialogueSubmissionState
    working_days_config = ELECTRONIC_CATALOGUE_WORKING_DAYS_CONFIG
    min_submissions_number = 1
    min_submissions_number_days = 20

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
