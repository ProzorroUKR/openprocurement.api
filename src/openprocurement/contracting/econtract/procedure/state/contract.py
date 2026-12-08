from uuid import uuid4

from openprocurement.api.auth import AccreditationLevel
from openprocurement.api.context import get_request, get_request_now
from openprocurement.api.procedure.context import get_tender
from openprocurement.api.procedure.validation import validate_field_change
from openprocurement.api.utils import raise_operation_error
from openprocurement.contracting.core.procedure.models.access import AccessRole
from openprocurement.contracting.core.procedure.state.contract import (
    ContractState,
)
from openprocurement.contracting.econtract.procedure.models.contract import Contract as EContract
from openprocurement.contracting.econtract.procedure.models.contract import PostContract
from openprocurement.contracting.econtract.procedure.models.termination_details import PatchContractTerminationDetails
from openprocurement.tender.core.procedure.contracting import (
    upload_contract_pdf_document,
)


class EContractState(ContractState):
    post_data_model = PostContract
    # PATCH of terminationDetails is validated with the eContract model
    termination_details_patch_data_model = PatchContractTerminationDetails
    termination_details_data_model = EContract

    contract_create_accreditations: tuple = (AccreditationLevel.ACCR_6,)

    # --- request validation (called from the views) ---

    def validate_contract_post_request(self):
        self.validate_input_data(self.get_post_data_model())
        self.validate_accreditation_level(
            levels=self.contract_create_accreditations,
            item="contract",
            operation="creation",
            source="data",
        )

    def validate_termination_details_access(self):
        exempt = self.request.authenticated_role in ("admins", "Administrator")
        if not exempt:
            self.validate_contract_buyer()
            self.validate_contract_status_active()

    def validate_termination_details_patch_request(self):
        self.validate_termination_details_access()
        self.validate_input_data(self.termination_details_patch_data_model)
        self.prepare_termination_details_patch_data()
        self.validate_patch_data_simple(
            self.termination_details_data_model, item_name="contract", context={"root": get_tender()}
        )
        self.validate_no_pending_changes()

    def validate_no_pending_changes(self):
        if "terminationDetails" in self.request.validated["data"]:
            contract = self.request.validated["contract"]
            if any(change.get("status") == "pending" for change in contract.get("changes", [])):
                raise_operation_error(
                    self.request,
                    "Can't create terminationDetails while contract has a pending change",
                    name="terminationDetails",
                )

    def validate_termination_details_delete_request(self):
        self.validate_termination_details_access()
        termination_details = self.request.validated["termination_details"]
        if termination_details.get("status") != "draft":
            raise_operation_error(
                self.request,
                "Can't delete terminationDetails after it has been published",
                name="terminationDetails",
            )

    def prepare_termination_details_patch_data(self):
        """
        terminationDetails is replaced wholesale on PATCH (like amountPaid), but
        status/dateCreated/documents are server-owned and must be carried over
        before the merged payload is validated against the full Contract model.
        status can only move draft -> active as a side effect of a verified
        signature upload (see EContractTerminationDetailsDocumentState), never
        directly via PATCH, so it is always forced back to its previous value.
        """
        request = self.request
        if "terminationDetails" not in request.validated["json_data"]:
            return
        patch_td = request.validated["data"].setdefault("terminationDetails", {})
        before_td = request.validated["contract"].get("terminationDetails") or {}
        patch_td["status"] = before_td.get("status", "draft")
        patch_td["documents"] = before_td.get("documents", [])
        patch_td["dateCreated"] = before_td.get("dateCreated") or get_request_now().isoformat()

    def on_patch(self, before, after) -> None:
        if after["status"] == "pending" and any(
            doc.get("documentType") == "contractSignature" for doc in before.get("documents", [])
        ):
            raise_operation_error(
                self.request,
                f"Forbidden to patch already signed contract in status {after['status']}",
            )
        if before.get("terminationDetails") != after.get("terminationDetails"):
            self.validate_termination_details_patch(before, after)
        super().on_patch(before, after)

    def validate_termination_details_patch(self, before: dict, after: dict) -> None:
        before_td = before.get("terminationDetails") or {}
        after_td = after["terminationDetails"]

        if before_td.get("status") == "active":
            raise_operation_error(
                self.request,
                "Can't modify terminationDetails after it has been published",
                name="terminationDetails",
            )

        report_fields = ("reasonType", "reason", "amountPaid")
        if any(after_td.get(f) != before_td.get(f) for f in report_fields):
            self.validate_termination_details_requirements(after, after_td)

    def validate_termination_details_requirements(self, contract: dict, termination_details: dict) -> None:
        if not termination_details.get("reasonType"):
            raise_operation_error(
                self.request,
                "reasonType is required to activate terminationDetails",
                name="terminationDetails",
                status=422,
            )
        if not termination_details.get("amountPaid"):
            raise_operation_error(
                self.request,
                "amountPaid is required to activate terminationDetails",
                name="terminationDetails",
                status=422,
            )

        if termination_details["reasonType"] == "disrupted":
            if not termination_details.get("reason"):
                raise_operation_error(
                    self.request,
                    "reason is required to activate terminationDetails",
                    name="terminationDetails",
                    status=422,
                )

        if termination_details["reasonType"] == "completed":
            if termination_details["amountPaid"].get("amount", 0) == 0:
                raise_operation_error(
                    self.request,
                    "terminationDetails.amountPaid.amount must be greater than 0",
                    name="terminationDetails",
                    status=422,
                )

        self.validate_contract_value_amount(self.request, termination_details["amountPaid"], name="terminationDetails")
        self.validate_termination_details_amount_paid_not_exceeds_value(contract, termination_details)

    @staticmethod
    def get_effective_contract_value(contract: dict) -> dict:
        value_changes = [
            change
            for change in contract.get("changes", [])
            if change.get("status") == "active" and change.get("modifications", {}).get("value")
        ]

        if not value_changes:
            return contract.get("value") or {}
        last_change = max(value_changes, key=lambda change: change.get("date") or "")
        return last_change["modifications"]["value"]

    def validate_termination_details_amount_paid_not_exceeds_value(
        self, contract: dict, termination_details: dict
    ) -> None:
        amount_paid = termination_details["amountPaid"]
        value = self.get_effective_contract_value(contract)

        self.validate_update_contracting_value_identical(
            self.request, value, amount_paid, name="terminationDetails", status=422
        )

        if amount_paid.get("amount", 0) > value.get("amount", 0):
            raise_operation_error(
                self.request,
                "terminationDetails.amountPaid.amount must not exceed contract value.amount",
                name="terminationDetails",
                status=422,
            )

    def status_up(self, before: str, after: str, data: dict) -> None:
        super().status_up(before, after, data)
        if before != "active" and after == "active":
            self.validate_required_all_participants_signatures(data)

    def validate_required_all_participants_signatures(self, data: dict) -> None:
        suppliers_count = len(data.get("suppliers", []))
        participants_count = suppliers_count + 1  # all suppliers + buyer signature
        signs_count = len([doc for doc in data.get("documents", []) if doc.get("documentType") == "contractSignature"])
        if signs_count != participants_count:
            raise_operation_error(
                self.request,
                f"contractSignature document type for all participants "
                f"is required for contract in `{data.get('status')}` status",
                status=422,
            )

    def prepare_contract(self, before, after):
        for field_name in ("owner", "transfer_token", "access", "contractChangeRationaleTypes", "guarantee"):
            after[field_name] = before.get(field_name)
        if "id" not in after and "_id" not in after:
            after["id"] = uuid4().hex
        self.set_author_of_object(after)

    def validate_on_post(self, before, after) -> None:
        self.prepare_contract(before, after)
        self.validate_cancellation_reason_type(before)
        self.validate_econtract(after)
        self.validate_contract_changes(before, after)
        self.validate_dateSigned(self.request, before, after)
        self.validate_patch_contract_items(self.request, before, after)
        self.validate_milestones(self.request, before, after)
        self.validate_update_contract_value(self.request, before, after)
        self.validate_update_contract_value_net_required(self.request, before, after)
        self.validate_update_contract_value_amount(self.request, before, after)
        self.validate_contract_pending_patch(self.request, before, after)

    def validate_cancellation_reason_type(self, prev_contract):
        for cancellation in prev_contract.get("cancellations", []):
            if cancellation.get("status") == "pending" and cancellation.get("reasonType") == "signingRefusal":
                raise_operation_error(
                    self.request,
                    "For contract with cancellation reason `signingRefusal` buyer should cancel the award.",
                )

    def validate_econtract(self, after):
        for access_details in after["access"]:
            if access_details["role"] in (AccessRole.SUPPLIER, AccessRole.BUYER):
                break
        else:
            raise_operation_error(
                self.request,
                "Forbidden to POST non-electronic contract",
            )

    def validate_contract_changes(self, before, after):
        # check if there are any changes
        updated_contract_data = {}
        for f, v in after.items():
            private_fields = (
                "id",
                "transfer_token",
                "author",
                "documents",
            )
            if f not in private_fields and before.get(f) != v:
                updated_contract_data[f] = v
        self.validate_field_changes(
            before,
            after,
            after["author"],
            fields=list(updated_contract_data.keys()),
        )

    def validate_field_changes(
        self,
        before: dict,
        after: dict,
        author: str,
        fields: list[str],
    ) -> None:
        patch_fields = [
            "items",
            "value",
            "period",
            "title",
            "title_en",
            "description",
            "description_en",
            "dateSigned",
            "milestones",
        ]
        if author == "buyer":
            patch_fields.append("buyer")
        else:
            patch_fields.append("suppliers")

        for field_name in fields:
            validate_field_change(before, after, field_name, patch_fields, "contract")

            if field_name == "buyer":
                after_obj = after.get(field_name, {})
                before_obj = before.get(field_name, {})
                for nested_field_name in after_obj:
                    validate_field_change(before_obj, after_obj, nested_field_name, ["signerInfo"], "buyer")

            if field_name == "suppliers":
                after_obj = after.get(field_name, [{}])[0]
                before_obj = before.get(field_name, [{}])[0]
                for nested_field_name in after_obj:
                    validate_field_change(before_obj, after_obj, nested_field_name, ["signerInfo"], "suppliers")

    def on_post(self, before, after):
        tender = get_request().validated["tender"]
        contract_number = len(tender.get("contracts", "")) + 1
        after.update(
            {
                "id": uuid4().hex,
                "date": get_request_now().isoformat(),
                "contractID": f"{tender['tenderID']}-a{contract_number}",
                "tenderID": tender["tenderID"],
            }
        )

        if mode := tender.get("mode"):
            after["mode"] = mode

        if main_procurement_category := tender.get("mainProcurementCategory"):
            after["mainProcurementCategory"] = main_procurement_category

        upload_contract_pdf_document(after, tender)
        self.set_object_status(before, "cancelled")
        self.set_object_status(before["cancellations"][0], "active", update_date=False)
        base_contract_data = {}
        base_contract_fields = ("id", "status", "awardID", "date", "contractID", "value")
        for field in base_contract_fields:
            base_contract_data[field] = after.get(field)
        tender["contracts"].append(base_contract_data)
        contract_changed = self.synchronize_contracts_data(before)
        self.request.validated["contract_was_changed"] = contract_changed
