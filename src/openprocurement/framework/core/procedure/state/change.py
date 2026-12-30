from copy import deepcopy
from datetime import timedelta
from logging import getLogger

from openprocurement.api.context import get_request, get_request_now
from openprocurement.api.utils import raise_operation_error
from openprocurement.api.validation import OPERATIONS
from openprocurement.framework.core.constants import CHANGE_COMPLAIN_DURATION
from openprocurement.framework.core.procedure.models.change import (
    PatchTenderingChange,
    PostChange,
    PostTenderingChange,
    TenderingChange,
)
from openprocurement.framework.core.procedure.state.agreement import AgreementState
from openprocurement.framework.core.procedure.state.framework import FrameworkState
from openprocurement.framework.core.utils import calculate_framework_full_date
from openprocurement.tender.core.procedure.utils import dt_from_iso

LOGGER = getLogger(__name__)


class ChangeState(FrameworkState):
    # post_data_model of the procedure states is the framework one
    change_post_data_model = PostChange

    agreement_class = AgreementState

    # --- request validation (called from the views) ---

    def validate_change_post_request(self):
        self.validate_item_owner("framework")
        self.validate_input_data(self.change_post_data_model)
        self.validate_change_framework_status()

    def validate_change_framework_status(self):
        status = self.request.validated["framework"].get("status", "")
        if status not in self.change_framework_statuses:
            raise_operation_error(
                self.request,
                f"Can't {OPERATIONS.get(self.request.method)} change in current ({status}) framework status",
            )

    def validate_change_on_post(self, data, framework):
        self.validate_modifications(data, framework)
        if "qualificationPeriod" in data.get("modifications", {}):
            self.validate_period(data["modifications"], framework)

    def on_post(self, data, framework):
        if data.get("modifications", {}).get("qualificationPeriod"):
            new_period_end_date = data["modifications"]["qualificationPeriod"]["endDate"]
            data["previous"] = {"qualificationPeriod": deepcopy(framework["qualificationPeriod"])}
            framework["qualificationPeriod"]["endDate"] = new_period_end_date
        data["date"] = data["dateModified"] = get_request_now().isoformat()
        if "changes" not in framework:
            framework["changes"] = []
        framework["changes"].append(data)
        # recalculate next_check and other objects periods after qualificationPeriod was changed
        self.calculate_framework_periods(framework)
        self.update_agreement(framework)
        self.update_next_check(framework)
        if agreement := self.request.validated.get("agreement"):
            self.agreement_class(self.request, framework=framework).update_next_check(agreement)

    def validate_modifications(self, data, framework):
        if not data.get("modifications"):
            raise_operation_error(
                self.request,
                "Framework modifications are empty",
                status=422,
                name="modifications",
            )
        # check if there are any changes
        updated_framework_data = {}
        for f, v in data["modifications"].items():
            if framework.get(f) != v:
                updated_framework_data[f] = v
        if not updated_framework_data:
            raise_operation_error(
                self.request,
                "No changes detected between framework and current modifications",
                status=422,
            )

    def validate_period(self, data, framework):
        if (
            data.get("qualificationPeriod", {}).get("startDate")
            and data["qualificationPeriod"]["startDate"] != framework["qualificationPeriod"]["startDate"]
        ):
            raise_operation_error(
                get_request(),
                "Forbidden to change qualification period start date",
                status=422,
                name="modifications.qualificationPeriod",
            )
        start_date = get_request_now()
        end_date = dt_from_iso(data["qualificationPeriod"]["endDate"])

        end_date_min = calculate_framework_full_date(
            start_date,
            timedelta(days=self.submission_stand_still_duration),
            framework=framework,
            ceil=True,
        )
        if end_date_min > end_date:
            raise_operation_error(
                get_request(),
                f"qualificationPeriod.endDate couldn't be less than "
                f"{self.submission_stand_still_duration} full calendar days from now",
                status=422,
                name="modifications.qualificationPeriod",
            )

        end_date_max = calculate_framework_full_date(
            start_date,
            timedelta(days=self.max_qualification_duration),
            framework=framework,
            ceil=True,
        )
        if end_date_max < end_date:
            raise_operation_error(
                get_request(),
                f"qualificationPeriod.endDate couldn't be more than "
                f"{self.max_qualification_duration} full calendar days from now",
                status=422,
                name="modifications.qualificationPeriod",
            )


class TenderingChangeStateMixin:
    change_post_data_model = PostTenderingChange
    change_patch_data_model = PatchTenderingChange
    change_data_model = TenderingChange
    change_complain_duration = CHANGE_COMPLAIN_DURATION

    def validate_change_post_request(self):
        super().validate_change_post_request()
        self.validate_pending_cancellation_absent()

    def validate_change_patch_request(self):
        self.validate_item_owner("framework")
        self.validate_patch_input_data(self.change_patch_data_model)
        self.validate_change_framework_status()
        self.validate_pending_cancellation_absent()
        self.validate_change_status()
        self.validate_patch_data_simple(self.change_data_model, item_name="change")

    def validate_change_status(self):
        status = self.request.validated["change"]["status"]
        if status != "pending":
            raise_operation_error(
                self.request,
                f"Can't update change in current ({status}) status",
            )

    def validate_change_on_post(self, data, framework):
        self.validate_modified_items(data, framework)
        super().validate_change_on_post(data, framework)

    def validate_modified_items(self, data, framework):
        items = data.get("modifications", {}).get("items")
        if not items:
            return
        framework_item_ids = {item["id"] for item in framework.get("items") or []}
        removal = data["rationaleType"] == "removeCategoriesFramework"
        for item in items:
            if removal and item["id"] not in framework_item_ids:
                raise_operation_error(
                    self.request,
                    f"Item {item['id']} not found in framework items",
                    status=422,
                    name="modifications.items",
                )
            if removal and item["active"] is not False:
                raise_operation_error(
                    self.request,
                    "Item should be deactivated with active set to false",
                    status=422,
                    name="modifications.items",
                )
            if not removal and item["id"] in framework_item_ids:
                raise_operation_error(
                    self.request,
                    f"Item {item['id']} already exists in framework items",
                    status=422,
                    name="modifications.items",
                )

    def on_post(self, data, framework):
        data["status"] = "pending"
        now = get_request_now().isoformat()
        data["dateCreated"] = data["date"] = data["dateModified"] = now
        self.set_change_complaint_period(data, framework)
        framework.setdefault("changes", []).append(data)
        self.update_next_check(framework)

    def on_change_patch(self, before, after, framework):
        after["dateModified"] = get_request_now().isoformat()
        if before["status"] != after["status"]:
            after["date"] = after["dateModified"]
            if after["status"] == "cancelled":
                self.end_change_complaint_period(after)
        self.update_next_check(framework)

    def set_change_complaint_period(self, change, framework):
        start_date = get_request_now()
        end_date = calculate_framework_full_date(
            start_date,
            timedelta(days=self.change_complain_duration),
            framework=framework,
            working_days=self.working_days_config["changeComplainDuration"],
            ceil=True,
        )
        change["complaintPeriod"] = {
            "startDate": start_date.isoformat(),
            "endDate": end_date.isoformat(),
        }
