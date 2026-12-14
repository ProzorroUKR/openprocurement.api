from copy import deepcopy

from openprocurement.api.constants import (
    REJECTION_REASONS,
    REJECTION_REASONS_RULES,
)
from openprocurement.api.procedure.context import get_tender
from openprocurement.api.utils import raise_operation_error
from openprocurement.tender.core.procedure.models.rejection_reason import (
    PostRejectionReason,
)
from openprocurement.tender.core.procedure.utils import is_law_4888_tender

REJECTION_REASON_DICTIONARY_FIELDS = (
    "title",
    "title_en",
    "description",
    "description_en",
    "relatesTo",
    "scheme",
    "legislation",
)


def get_procedure_rejection_reason_codes(procedure, types, stage=None):
    """
    The codes of the rejection reasons of the procedure (as ordered in the rules dictionary)
    which `relatesTo` (tenderer/winner/candidate) is one of `types`

    :param procedure: the key of the rules dictionary (procurementMethodType, frameworkType)
    :param types: the allowed `relatesTo` values of the rejection reasons
    :param stage: "stage1"/"stage2" for the procedures which rules are split into stages
    """
    rules = REJECTION_REASONS_RULES.get(procedure, {})
    if stage:
        rules = rules.get(stage, {})
    return [code for code in rules.get("codes", []) if REJECTION_REASONS[code]["relatesTo"] in types]


class RejectionReasonsMixin:
    """
    The procuring entity justifies the rejection of an award/qualification with the rejection reasons
    (rejectionReasons) chosen by code from the standards dictionary (instead of title/description).
    The rest of the dictionary entry is set by the system, the procuring entity may add `rationale`.
    """

    # the objects of the procedure are rejected with the rejection reasons (Law 4888 procedures),
    # the other procedures don't have rejectionReasons (the field is not allowed).
    # The flag works for the tenders of Law 4888 only, see `has_rejection_reasons`
    rejection_reasons_enabled: bool = False
    # the name of the object in the error messages
    rejection_reasons_obj_name: str = ""
    # the `relatesTo` values of the rejection reasons that can be used for the object
    rejection_reason_types: tuple[str, ...] = ()

    def has_rejection_reasons(self):
        """
        The objects of the tender are rejected with the rejection reasons:
        the procedure enables them and the tender is a tender of Law 4888 (see `is_law_4888_tender`),
        so the tenders created before the law keep the previous rules (no rejectionReasons)
        """
        return self.rejection_reasons_enabled and is_law_4888_tender()

    def get_rejection_reason_codes(self):
        return get_procedure_rejection_reason_codes(
            get_tender()["procurementMethodType"],
            self.rejection_reason_types,
        )

    def validate_rejection_reasons_allowed(self):
        """
        PATCH of the object (after the input data is validated):
        rejectionReasons can't be passed for the tenders without the rejection reasons
        """
        if not self.has_rejection_reasons() and "rejectionReasons" in self.request.validated["json_data"]:
            raise_operation_error(self.request, "Rogue field", status=422, name="rejectionReasons")

    def set_rejection_reasons_details(self):
        """
        PATCH of the object (after the patched object is validated):
        sets the passed rejection reasons with the details from the dictionary
        """
        if not self.has_rejection_reasons():
            return
        data = self.request.validated["data"]
        json_data = self.request.validated["json_data"]
        if not data or "rejectionReasons" not in json_data:
            return
        # the reasons are built from the passed ones only:
        # the patched list may contain the fields of the previous reasons (qualifications are patched recursively)
        if reasons := json_data["rejectionReasons"]:
            # (already validated with the input model)
            reasons = [PostRejectionReason.validate_data(reason) for reason in reasons]
            data["rejectionReasons"] = self.get_rejection_reasons_details(reasons)
        else:
            data.pop("rejectionReasons", None)

    def validate_rejection_reasons(self, before, after):
        """
        Validates the rejection reasons of the patched object against its status change
        :param before: the object before the patch
        :param after: the patched object
        """
        if not self.has_rejection_reasons():
            return
        before_status, after_status = before["status"], after["status"]
        if before.get("rejectionReasons") != after.get("rejectionReasons") and before_status != "pending":
            raise_operation_error(
                self.request,
                f"Can't update rejectionReasons in current ({before_status}) status",
            )
        # (the other status changes to unsuccessful/active are forbidden by the status rules of the object)
        if before_status == "pending" and before_status != after_status:
            if after_status == "unsuccessful" and not after.get("rejectionReasons"):
                raise_operation_error(
                    self.request,
                    ["This field is required."],
                    status=422,
                    name="rejectionReasons",
                )
            if after_status == "active" and after.get("rejectionReasons"):
                raise_operation_error(
                    self.request,
                    [f"Can't update {self.rejection_reasons_obj_name} to active status with rejectionReasons"],
                    status=422,
                    name="rejectionReasons",
                )

    def get_rejection_reasons_details(self, reasons):
        """
        Validates the codes of the passed rejection reasons
        and returns the rejection reasons with the details from the dictionary
        """
        codes = self.get_rejection_reason_codes()
        errors = [{"code": [f"Value must be one of {codes}."]} for reason in reasons if reason.get("code") not in codes]
        if errors:
            raise_operation_error(self.request, errors, status=422, name="rejectionReasons")

        result = []
        for reason in reasons:
            entry = REJECTION_REASONS[reason["code"]]
            details = {"code": reason["code"]}
            for field_name in REJECTION_REASON_DICTIONARY_FIELDS:
                if field_name in entry:
                    details[field_name] = deepcopy(entry[field_name])
            if reason.get("rationale"):
                details["rationale"] = reason["rationale"]
            result.append(details)
        return result
