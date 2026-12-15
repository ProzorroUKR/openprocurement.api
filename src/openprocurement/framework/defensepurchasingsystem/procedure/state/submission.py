from openprocurement.framework.core.procedure.state.submission import SubmissionState
from openprocurement.framework.defensepurchasingsystem.procedure.models.submission import PostSubmission, Submission


class DefenseSubmissionState(SubmissionState):
    post_data_model = PostSubmission
    data_model = Submission
