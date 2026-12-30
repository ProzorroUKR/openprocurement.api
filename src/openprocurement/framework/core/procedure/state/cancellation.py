from datetime import timedelta
from logging import getLogger

from openprocurement.api.context import get_request_now
from openprocurement.api.utils import raise_operation_error
from openprocurement.api.validation import OPERATIONS
from openprocurement.framework.core.constants import CANCELLATION_COMPLAIN_DURATION
from openprocurement.framework.core.procedure.models.cancellation import (
    Cancellation,
    PatchCancellation,
    PostCancellation,
)
from openprocurement.framework.core.procedure.utils import has_satisfied_complaints
from openprocurement.framework.core.utils import calculate_framework_full_date

LOGGER = getLogger(__name__)


class TenderingCancellationStateMixin:
    cancellation_post_data_model = PostCancellation
    cancellation_patch_data_model = PatchCancellation
    cancellation_data_model = Cancellation
    cancellation_complain_duration = CANCELLATION_COMPLAIN_DURATION
    cancellation_status_changes: dict = {
        "draft": ("draft", "pending"),
        "pending": ("pending", "unsuccessful"),
    }

    def validate_cancellation_post_request(self):
        self.validate_item_owner("framework")
        self.validate_input_data(self.cancellation_post_data_model)
        self.validate_cancellation_framework_status()
        self.validate_pending_cancellation_absent()

    def validate_cancellation_patch_request(self):
        self.validate_item_owner("framework")
        self.validate_patch_input_data(self.cancellation_patch_data_model)
        self.validate_cancellation_framework_status()
        self.validate_cancellation_status_change()
        self.validate_cancellation_reason_change()
        self.validate_patch_data_simple(self.cancellation_data_model, item_name="cancellation")

    def validate_cancellation_framework_status(self):
        status = self.request.validated["framework"].get("status", "")
        if status not in self.cancellation_framework_statuses:
            raise_operation_error(
                self.request,
                f"Can't {OPERATIONS.get(self.request.method)} cancellation in current ({status}) framework status",
            )

    def validate_cancellation_status_change(self):
        cancellation = self.request.validated["cancellation"]
        curr_status = cancellation["status"]
        new_status = self.request.validated["data"].get("status", curr_status)
        if new_status not in self.cancellation_status_changes.get(curr_status, ()):
            raise_operation_error(
                self.request,
                f"Can't update cancellation from current ({curr_status}) to new ({new_status}) status",
            )
        if curr_status == "pending" and new_status == "unsuccessful" and not has_satisfied_complaints(cancellation):
            raise_operation_error(
                self.request,
                "Can't update cancellation to unsuccessful status without satisfied complaint",
            )

    def validate_cancellation_reason_change(self):
        """the reason is what the cancellation is complained about, so it is frozen once it is submitted"""
        before = self.request.validated["cancellation"]
        if before["status"] == "draft":
            return
        after = self.request.validated["data"]
        for field in ("reason", "reason_en", "reasonType"):
            if after.get(field) != before.get(field):
                raise_operation_error(
                    self.request,
                    f"Can't change {field} of cancellation in current ({before['status']}) status",
                    status=422,
                    name=field,
                )

    def on_cancellation_post(self, cancellation, framework):
        now = get_request_now().isoformat()
        cancellation["dateCreated"] = cancellation["date"] = cancellation["dateModified"] = now
        framework.setdefault("cancellations", []).append(cancellation)
        self.update_next_check(framework)

    def on_cancellation_patch(self, before, after, framework):
        after["dateModified"] = get_request_now().isoformat()
        if before["status"] != after["status"]:
            after["date"] = after["dateModified"]
            if after["status"] == "pending":
                self.set_cancellation_complaint_period(after, framework)
        self.update_next_check(framework)

    def set_cancellation_complaint_period(self, cancellation, framework):
        start_date = get_request_now()
        end_date = calculate_framework_full_date(
            start_date,
            timedelta(days=self.cancellation_complain_duration),
            framework=framework,
            working_days=self.working_days_config["cancellationComplainDuration"],
            ceil=True,
        )
        cancellation["complaintPeriod"] = {
            "startDate": start_date.isoformat(),
            "endDate": end_date.isoformat(),
        }
