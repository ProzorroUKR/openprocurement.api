from openprocurement.api.context import get_request
from openprocurement.api.procedure.models.organization import ProcuringEntityKind
from openprocurement.api.utils import raise_operation_error
from openprocurement.api.validation import validate_json_data
from openprocurement.framework.core.procedure.models.framework import (
    FrameworkChronographData,
)
from openprocurement.framework.core.procedure.state.framework import (
    FrameworkConfigMixin,
    FrameworkState,
)
from openprocurement.framework.defensepurchasingsystem.procedure.models.framework import (
    Framework,
    PatchActiveFramework,
    PatchFramework,
    PostFramework,
)
from openprocurement.framework.defensepurchasingsystem.procedure.state.agreement import DefenseAgreementState
from openprocurement.framework.defensepurchasingsystem.procedure.state.qualification import (
    DefenseQualificationState,
)
from openprocurement.framework.defensepurchasingsystem.procedure.state.submission import DefenseSubmissionState


class DefenseFrameworkConfigMixin(FrameworkConfigMixin):
    def on_post(self, data):
        super().on_post(data)
        self.validate_restricted_derivatives_config(data)

    def on_patch(self, before, after):
        self.validate_restricted_derivatives_config(after)
        super().on_patch(before, after)

    def validate_restricted_derivatives_config(self, data):
        config = data["config"]
        is_defense = data.get("procuringEntity", {}).get("kind") == ProcuringEntityKind.DEFENSE
        restricted_derivatives = config.get("restrictedDerivatives")

        if not is_defense and restricted_derivatives is True:
            raise_operation_error(
                self.request,
                ["restrictedDerivatives must be false for non-defense procuring entity"],
                status=422,
                name="config.restrictedDerivatives",
            )


class DefenseFrameworkState(DefenseFrameworkConfigMixin, FrameworkState):
    post_data_model = PostFramework
    data_model = Framework
    agreement_class = DefenseAgreementState

    qualification_class = DefenseQualificationState
    submission_class = DefenseSubmissionState
    working_days = True
    min_submissions_number = 3
    min_submissions_number_days = 15
    min_submissions_number_working_days = False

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
