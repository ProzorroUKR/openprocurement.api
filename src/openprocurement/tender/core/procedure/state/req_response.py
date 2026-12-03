from openprocurement.api.constants import ProcurementMethodType
from openprocurement.api.constants_env import (
    CRITERION_REQUIREMENT_STATUSES_FROM,
    RELEASE_ECRITERIA_ARTICLE_17,
    REQ_RESPONSE_VALUES_VALIDATION_FROM,
)
from openprocurement.api.context import get_request_now
from openprocurement.api.procedure.context import get_tender
from openprocurement.api.procedure.errors import ConversionError, ValidationError
from openprocurement.api.procedure.state.base import BaseState
from openprocurement.api.procedure.value_types import TYPEMAP
from openprocurement.api.utils import error_handler, raise_operation_error
from openprocurement.api.validation import validate_tender_first_revision_date
from openprocurement.tender.core.constants import (
    BID_EVIDENCE_DOCUMENT_RULES,
    CRITERION_LOCALIZATION,
    CRITERION_TECHNICAL_FEATURES,
    EVIDENCE_DOCUMENT_CONTAINERS,
    PROCURING_ENTITY_EVIDENCE_DOCUMENT_RULES,
    QUALIFICATION_ACTIVATION_BLOCKING_CRITERIA,
    STATEMENT_EVIDENCE_DOCUMENT_TYPES,
    ReqStatuses,
)
from openprocurement.tender.core.procedure.context import get_bid
from openprocurement.tender.core.procedure.models.req_response import (
    PatchRequirementResponse,
    RequirementResponse,
)
from openprocurement.tender.core.procedure.state.utils import diff_items
from openprocurement.tender.core.procedure.utils import (
    bid_in_invalid_status,
    get_criterion_requirement,
    get_requirement_obj,
    is_law_4888_tender,
    tender_created_after,
    tender_created_before,
)


def validate_responses_requirement_uniq(responses: list[dict]) -> None:
    """one response for a requirement (the data of a state)"""
    requirement_ids = [(response.get("requirement") or {}).get("id") for response in responses]
    if len(requirement_ids) != len(set(requirement_ids)):
        raise ValidationError([{"requirement": "Items should be unique by fields: requirement.id"}])


class RequirementResponsesRulesMixin(BaseState):
    """
    requirementResponses of a bid / award / qualification: the same rules for the parent object endpoint
    and for the responses endpoints (/requirement_responses and their evidences), which apply their change
    to the parent object and run its patch hooks (requirement_responses_parent_on_patch)
    """

    # the object holding the responses (its documents / tenderers are referenced by the responses)
    requirement_responses_parent_obj_name: str
    # the responses are checked for a parent object in these statuses only (a draft may be incomplete)
    requirement_responses_checked_statuses: tuple = ("active", "pending")
    # the responses endpoints: the roles exempt from the ownership check per method, and the owned object
    req_response_owner_exempt_roles: dict = {
        "POST": ("Administrator",),
        "PATCH": ("Administrator",),
        "DELETE": ("Administrator",),
    }
    req_response_owner_item = "tender"
    # the errors of the responses rules are reported relative to the endpoint object: the parent (bid / award /
    # qualification) endpoint nests them under `requirementResponses`, the responses / evidences endpoints strip the path
    requirement_responses_error_path_strip = 0
    # by criterion classification id: the `documentType` and the `containers` of the document of an evidence
    evidence_document_rules: dict[str, dict] = {}

    def validate_requirement_responses_change(self, before: dict, after: dict) -> None:
        """
        All responses are checked when the parent object enters a status (creation, activation), the added /
        changed ones on a later change. The responses themselves and the criteria coverage are checked for a
        parent object in the checked statuses only, the value / values consistency (between them) - in any status.
        """
        responses = after.get("requirementResponses") or []
        if responses and tender_created_before(RELEASE_ECRITERIA_ARTICLE_17):
            raise_operation_error(self.request, ["Rogue field."], status=422, name="requirementResponses")
        if before.get("status") != after.get("status"):
            checked_responses, checked_evidences = responses, []
        else:
            diff = diff_items(before.get("requirementResponses") or [], responses, "evidences")
            if not diff:
                return
            checked_responses = diff.added + diff.changed_after
            # evidences changed in a response that is otherwise unchanged (a checked response covers its evidences)
            checked_evidences = []
            for response_before, response in diff.nested:
                if response in checked_responses:
                    continue
                evidences = diff_items(response_before.get("evidences") or [], response.get("evidences") or [], "")
                checked_evidences.extend((response, evidence) for evidence in evidences.added + evidences.changed_after)
        errors = []
        try:
            validate_responses_requirement_uniq(responses)
        except ValidationError as e:
            errors.extend(self.response_error(message) for message in e.messages)
        self.raise_requirement_responses_errors(errors)
        checked_status = after.get("status") in self.requirement_responses_checked_statuses
        if checked_status:
            for response in checked_responses:
                try:
                    self.validate_requirement_response(after, response)
                except ValidationError as e:
                    errors.extend(self.response_error(message) for message in e.messages)
            for response, evidence in checked_evidences:
                try:
                    self.validate_requirement_response_evidence(after, response, evidence)
                except ValidationError as e:
                    errors.extend(self.response_error(message, evidence=True) for message in e.messages)
            self.raise_requirement_responses_errors(errors)
        if get_request_now() > REQ_RESPONSE_VALUES_VALIDATION_FROM:
            for response in checked_responses:
                try:
                    self.validate_response_values(response)
                except ValidationError as e:
                    self.raise_requirement_responses_errors([(["requirementResponses"], e.messages[0])])
        if checked_status:
            try:
                self.validate_requirement_responses_coverage(after, responses)
            except ValidationError as e:
                self.raise_requirement_responses_errors([(["requirementResponses"], e.messages)])

    def response_error(self, message, evidence: bool = False) -> tuple:
        """
        turns a rule error message into (path, messages): {"value": [...]} -> ["requirementResponses", "value"],
        {"evidences": [{"relatedDocument": [...]}]} and evidence errors -> ["requirementResponses", "evidences", ...]
        """
        path = ["requirementResponses"]
        if evidence:
            path.append("evidences")
        if isinstance(message, dict):
            field, messages = next(iter(message.items()))
            if field == "evidences" and evidence:
                return path, messages  # a rule of the response about its evidences, reported for an evidence
            if field == "evidences" and isinstance(messages, list) and messages and isinstance(messages[0], dict):
                path.append("evidences")
                field, messages = next(iter(messages[0].items()))
            return path + [field], messages
        return path, [message]

    def raise_requirement_responses_errors(self, errors: list) -> None:
        """
        :param errors: (path, messages) pairs; the path starts with "requirementResponses"
        The errors are shaped as the models used to shape them for the endpoint object: list fields nest a list of
        one dict, dict fields nest a dict; the errors with the same name are reported together.
        """
        if not errors:
            return
        list_fields = ("requirementResponses", "evidences")
        shaped: dict = {}
        for path, messages in errors:
            keys = path[self.requirement_responses_error_path_strip :] or [path[-1]]
            name, description = keys[0], messages
            for key in reversed(keys[1:]):
                description = {
                    key: [description] if key in list_fields and isinstance(description, dict) else description
                }
            if name in list_fields and isinstance(description, dict):
                description = [description]
            if name in shaped and isinstance(shaped[name], list) and isinstance(description, list):
                shaped[name].extend(description)
            else:
                shaped[name] = description
        for name, description in shaped.items():
            self.request.errors.add("body", name, description)
        self.request.errors.status = 422
        raise error_handler(self.request)

    def validate_requirement_response(self, parent: dict, response: dict) -> None:
        self.validate_response_requirement(response)
        self.validate_response_related_item(response)
        self.match_response_value(response, parent_data=parent)
        self.validate_response_related_tenderer(parent, response)
        self.validate_response_evidences_allowed(response)
        self.validate_response_evidences_related_document(parent, response)
        for evidence in response.get("evidences") or []:
            self.validate_evidence_type(response, evidence)

    def validate_requirement_response_evidence(self, parent: dict, response: dict, evidence: dict) -> None:
        self.validate_response_evidences_allowed(response)
        self.validate_evidence_related_document(parent, response, evidence)
        self.validate_evidence_type(response, evidence)

    def validate_response_related_item(self, response: dict) -> None:
        """former RequirementResponse.validate_relatedItem"""
        related_item = response.get("relatedItem")
        if related_item is None:
            return
        if not any(i and related_item == i["id"] for i in get_tender().get("items")):
            raise ValidationError([{"relatedItem": ["relatedItem should be one of items"]}])

    def validate_response_evidences_allowed(self, response: dict) -> None:
        """former RequirementResponse.validate_evidences: evidences of a winner criterion come after the award"""
        if not response.get("evidences"):
            return
        tender = get_tender()
        criterion = get_criterion_requirement(tender, response["requirement"]["id"])
        if criterion and criterion["source"] == "winner":
            # active.pre-qualification added in CS-20110
            valid_statuses = ["active.awarded", "active.qualification", "active.pre-qualification"]
            if tender["procurementMethodType"] in (ProcurementMethodType.CLOSE_FRAMEWORK_AGREEMENT_UA,):
                valid_statuses.append("active.qualification.stand-still")
            if tender["status"] not in valid_statuses:
                raise ValidationError([{"evidences": ["available only in {} status".format(valid_statuses)]}])

    def validate_requirement_responses_coverage(self, parent: dict, responses: list) -> None:
        """the bid checks that every criterion is answered; awards and qualifications have no such rule"""

    def validate_activation_blocking_responses(self, parent: dict) -> None:
        if parent.get("status") != "active" or not is_law_4888_tender():
            return
        blocking_ids: set[str] = set()
        for req_response in parent.get("requirementResponses") or []:
            if req_response.get("value") is not True:
                continue
            *_, criterion = get_requirement_obj(req_response["requirement"]["id"])
            classification_id = ((criterion or {}).get("classification") or {}).get("id") or ""
            if classification_id in QUALIFICATION_ACTIVATION_BLOCKING_CRITERIA:
                blocking_ids.add(classification_id)
        if blocking_ids:
            raise_operation_error(
                self.request,
                f"Can't update {self.requirement_responses_parent_obj_name} to active status "
                f"with positive response to criteria: {', '.join(sorted(blocking_ids))}",
                status=422,
                name="requirementResponses",
            )

    # --- the responses endpoints ---

    def validate_req_response_get_request(self):
        pass

    def validate_req_response_evidence_get_request(self):
        pass

    def validate_req_response_owner(self):
        if self.request.authenticated_role not in self.req_response_owner_exempt_roles.get(self.request.method, ()):
            self.validate_item_owner(self.req_response_owner_item)

    def validate_req_response_operation_allowed(self):
        raise NotImplementedError

    def validate_req_response_evidence_operation_allowed(self):
        self.validate_req_response_operation_allowed()

    def validate_req_response_object_status(self, obj_name: str, valid_statuses: tuple | list) -> None:
        validate_tender_first_revision_date(self.request, validation_date=RELEASE_ECRITERIA_ARTICLE_17)
        current_status = self.request.validated[obj_name]["status"]
        if current_status not in valid_statuses:
            raise_operation_error(
                self.request,
                "Can't {} object if {} not in {} statuses".format(
                    self.request.method.lower(), obj_name, list(valid_statuses)
                ),
            )

    def requirement_responses_parent_on_patch(self):
        """runs the parent object patch hooks with the change applied by a responses endpoint"""
        raise NotImplementedError

    def validate_response_requirement(self, req_response: dict) -> None:
        parent_obj_name = self.requirement_responses_parent_obj_name
        # Finding out what the f&#ck is going on
        # parent is mist be Bid
        requirement_ref = req_response.get("requirement") or {}
        requirement_ref_id = requirement_ref.get("id")

        # now we use requirement_ref.id to find something in this Bid
        requirement, _, criterion = get_requirement_obj(requirement_ref_id)
        # well this function above only use parent to check if it's Model (???)
        # then it takes Tender.criteria.requirementGroups.requirements
        # finds one with exact "id" and "not default status"
        if not requirement:
            raise ValidationError([{"requirement": ["Requirement should be one of criteria requirements"]}])

        # looks at criterion.source
        # and decides if our requirement_ref actually can be provided by Bid
        # (in this case, also seems this validation can be reused in BaseAward, QualificationMilestoneListMixin)
        source_map = {
            "procuringEntity": ("award", "qualification"),
            "tenderer": ("bid",),
            "winner": ("bid",),
        }
        source = criterion.get("source", "tenderer")
        available_parents = source_map.get(source)
        if available_parents and parent_obj_name.lower() not in available_parents:
            raise ValidationError(
                [
                    {
                        "requirement": [
                            f"Requirement response in {parent_obj_name} "
                            f"can't have requirement criteria with source: {source}"
                        ]
                    }
                ]
            )

    def validate_response_related_tenderer(self, parent_data: dict, req_response: dict) -> None:
        related_tenderer = req_response.get("relatedTenderer")

        if related_tenderer and related_tenderer["id"] not in [
            organization["identifier"]["id"] for organization in parent_data.get("tenderers", "")
        ]:
            raise ValidationError([{"relatedTenderer": ["relatedTenderer should be one of bid tenderers"]}])

    def validate_response_evidences_related_document(self, parent_data: dict, req_response: dict) -> None:
        for evidence in req_response.get("evidences", ""):
            error = self.validate_evidence_related_document(parent_data, req_response, evidence, raise_error=False)
            if error:
                raise ValidationError([{"evidences": error}])

    def validate_evidence_related_document(
        self, parent_data: dict, req_response: dict, evidence: dict, raise_error: bool = True
    ) -> list[dict]:
        parent_obj_name = self.requirement_responses_parent_obj_name
        related_doc = evidence.get("relatedDocument")
        if not related_doc and evidence.get("type") == "document" and not bid_in_invalid_status():
            error_msg = self.related_document_error("This field is required.", req_response)
            if not raise_error:
                return error_msg
            raise ValidationError(error_msg)
        if related_doc:
            *_, criterion = get_requirement_obj(req_response["requirement"]["id"])
            classification_id = ((criterion or {}).get("classification") or {}).get("id") or ""
            law_4888 = is_law_4888_tender()
            rule = (self.evidence_document_rules.get(classification_id) or {}) if law_4888 else {}
            doc_id = related_doc["id"]
            document = None
            for container in rule.get("containers") or EVIDENCE_DOCUMENT_CONTAINERS:
                document = get_doc_from_container(parent_data, container, doc_id)
                if document:
                    break
            if not document:
                error_msg = self.related_document_error(
                    f"relatedDocument.id should be one of {parent_obj_name} documents", req_response
                )
                if not raise_error:
                    return error_msg
                raise ValidationError(error_msg)
            if law_4888 and evidence.get("type") == "statement":
                allowed_document_types = STATEMENT_EVIDENCE_DOCUMENT_TYPES
            else:
                document_type = rule.get("documentType")
                allowed_document_types = (document_type,) if document_type else ()
            if allowed_document_types and document.get("documentType") not in allowed_document_types:
                error_msg = self.related_document_error(
                    f"relatedDocument should have documentType {' or '.join(allowed_document_types)}", req_response
                )
                if not raise_error:
                    return error_msg
                raise ValidationError(error_msg)

    def related_document_error(self, message: str, req_response: dict) -> list[dict]:
        """the evidence errors are not indexed, so the failing requirement is named in the message"""
        requirement_id = (req_response.get("requirement") or {}).get("id")
        if requirement_id:
            message = f"{message.rstrip('.')} (requirement {requirement_id})"
        return [{"relatedDocument": [message]}]

    def validate_evidence_type(self, req_response_data: dict, evidence: dict) -> None:
        requirement_reference = req_response_data["requirement"]
        requirement, *_ = get_requirement_obj(requirement_reference["id"])
        if requirement:
            evidences_type = [i["type"] for i in requirement.get("eligibleEvidences", "")]
            value = evidence.get("type")
            if evidences_type and value not in evidences_type:
                raise ValidationError([{"type": ["type should be one of eligibleEvidences types"]}])

    def validate_response_values(self, response):
        requirement, *_ = get_requirement_obj(response["requirement"]["id"])
        if requirement:
            if requirement.get("expectedValues") is not None and response.get("value") is not None:
                raise ValidationError(f"only 'values' allowed in response for requirement {requirement['id']}")
            elif requirement.get("expectedValues") is None and response.get("values") is not None:
                raise ValidationError(f"only 'value' allowed in response for requirement {requirement['id']}")

    @classmethod
    def _match_expected_value(cls, datatype, requirement, value):
        expected_value = requirement.get("expectedValue")
        if expected_value is not None:
            if datatype(expected_value) != value:
                raise ValidationError(
                    f'Value "{value}" does not match expected value "{expected_value}" '
                    f"in requirement {requirement['id']}"
                )

    @classmethod
    def _match_min_max_value(cls, datatype, requirement, value):
        min_value = requirement.get("minValue")
        max_value = requirement.get("maxValue")

        if min_value is not None and value < datatype(min_value):
            raise ValidationError(
                f"Value {value} is lower than minimal required {min_value} in requirement {requirement['id']}"
            )
        if max_value is not None and value > datatype(max_value):
            raise ValidationError(
                f"Value {value} is higher than required {max_value} in requirement {requirement['id']}"
            )

    @classmethod
    def _match_expected_values(cls, datatype, requirement, values, allow_extra_values=False):
        expected_min_items = requirement.get("expectedMinItems")
        expected_max_items = requirement.get("expectedMaxItems")
        expected_values = requirement.get("expectedValues", [])
        expected_values = {datatype(i) for i in expected_values}
        unique_values = set(values)

        if expected_max_items is not None and expected_max_items < len(unique_values):
            raise ValidationError(
                f"Count of values is higher than maximum of {expected_max_items} for requirement {requirement['id']}"
            )

        if allow_extra_values:
            if expected_min_items is not None and expected_min_items > len(unique_values & expected_values):
                raise ValidationError(
                    f"Count of matching values is less than minimum of {expected_min_items} "
                    f"for requirement {requirement['id']}"
                )

        else:
            if expected_min_items is not None and expected_min_items > len(unique_values):
                raise ValidationError(
                    f"Count of values is less than minimum of {expected_min_items} for requirement {requirement['id']}"
                )

            if expected_values and not set(unique_values).issubset(set(expected_values)):
                raise ValidationError(
                    f"One or more values are not among expected values for requirement {requirement['id']}"
                )

    @classmethod
    def match_response_value(cls, response, parent_data=None):
        requirement, _, criterion = get_requirement_obj(response["requirement"]["id"])

        datatype = TYPEMAP[requirement["dataType"]]

        value = response.get("value")
        values = response.get("values")

        if value is None and not values:
            raise ValidationError([{"value": 'Response required at least one of field ["value", "values"]'}])
        if value is not None and values:
            raise ValidationError([{"value": "Field 'value' conflicts with 'values'"}])
        values = [value] if value is not None else values

        if values is not None:
            try:
                values = [datatype(v) for v in values]
            except ConversionError as e:
                raise ValidationError([{"value": e.messages}])

            for value in values:
                cls._match_expected_value(datatype, requirement, value)
                cls._match_min_max_value(datatype, requirement, value)
            cls._match_expected_values(
                datatype,
                requirement,
                values,
                allow_extra_values=cls._extra_values_allowed(criterion, parent_data),
            )

    @classmethod
    def _extra_values_allowed(cls, criterion, parent_data):
        if not criterion or not parent_data:
            return False

        classification = criterion.get("classification") or {}
        if classification.get("id") not in (CRITERION_TECHNICAL_FEATURES, CRITERION_LOCALIZATION):
            return False

        related_item_id = criterion.get("relatedItem")
        if not related_item_id:
            return False

        return any(
            item.get("id") == related_item_id and item.get("product") for item in (parent_data.get("items") or [])
        )


class BidRequirementResponsesRulesMixin(RequirementResponsesRulesMixin):
    """the requirement responses of a bid (see RequirementResponsesRulesMixin)"""

    requirement_responses_parent_obj_name = "bid"
    req_response_owner_item = "bid"
    evidence_document_rules = BID_EVIDENCE_DOCUMENT_RULES
    # tender statuses in which the responses can be changed on the responses endpoints
    # (an active 24h milestone allows it regardless)
    req_response_allowed_tender_statuses: tuple = ("draft", "draft.pending", "draft.stage2", "active.tendering")

    def validate_req_response_get_request(self):
        self.validate_bid_get_request()

    def validate_req_response_evidence_get_request(self):
        self.validate_bid_get_request()

    def validate_req_response_operation_allowed(self):
        if self.bid_allowed_by_qualification_milestone_24():
            return
        self.validate_req_response_object_status("tender", self.req_response_allowed_tender_statuses)

    def validate_req_response_evidence_operation_allowed(self):
        """the evidences of a winner criterion response are changed by the winner after the award"""
        if self.bid_allowed_by_qualification_milestone_24():
            return
        request = self.request
        tender = get_tender()
        valid_statuses = list(self.req_response_allowed_tender_statuses)
        requirement_id = request.validated["requirement_response"]["requirement"]["id"]
        criterion = get_criterion_requirement(tender, requirement_id)
        if criterion and criterion["source"] == "winner":
            awarded_status = ["active.awarded", "active.qualification"]
            if tender["procurementMethodType"] in (ProcurementMethodType.CLOSE_FRAMEWORK_AGREEMENT_UA,):
                awarded_status.append("active.qualification.stand-still")
            valid_statuses.extend(awarded_status)
            if tender["status"] not in awarded_status:
                raise_operation_error(request, f"available only in {awarded_status} statuses")
            bid_id = request.validated["bid"]["id"]
            if is_law_4888_tender(tender):
                self.validate_evidence_contract_pending(tender, criterion, bid_id)
            else:
                self.validate_evidence_award_active(tender, bid_id)
        self.validate_req_response_object_status("tender", valid_statuses)

    def validate_evidence_award_active(self, tender: dict, bid_id: str) -> None:
        """the winner changes the evidences while their award is active"""
        for award in tender.get("awards", ""):
            if award["status"] == "active" and award["bid_id"] == bid_id:
                return
        raise_operation_error(self.request, "Winner criteria available only with active award")

    def validate_evidence_contract_pending(self, tender: dict, criterion: dict, bid_id: str) -> None:
        """the winner changes the evidences until the contract of the awarded lot is signed,
        the status of the award itself does not matter"""
        lot_id = criterion.get("relatedItem") if criterion.get("relatesTo") == "lot" else None
        award_ids = {
            award["id"]
            for award in tender.get("awards", "")
            if award["bid_id"] == bid_id and (lot_id is None or award.get("lotID") == lot_id)
        }
        for contract in tender.get("contracts", ""):
            if contract.get("awardID") in award_ids and contract.get("status") == "pending":
                return
        raise_operation_error(self.request, "forbidden if contract not in status `pending`")

    def requirement_responses_parent_on_patch(self):
        self.on_patch(self.request.validated["bid_src"], get_bid())

    def validate_requirement_responses_coverage(self, data: dict, requirement_responses: list) -> None:
        """every criterion with source tenderer / winner of the bid lots must be answered, one requirement group per criterion"""
        if self.request.method == "DELETE":
            # a response can be deleted from an active bid to switch the requirement group
            # (the documented 24h flow): the coverage is checked on the next change of the responses
            return

        tender = get_tender()

        # Lists for criteria ids that failed validation
        missed_full_criteria_ids = []
        multiple_group_criteria_ids = []
        missed_partial_criteria_ids = []

        # Get all answered requirements
        all_answered_requirements_ids = [i["requirement"]["id"] for i in requirement_responses]

        # Iterate criteria
        for criteria in tender.get("criteria", []):
            # Initialize variable for lot relation
            related_lot = None

            # Find direct relation to lot
            if criteria.get("relatesTo") == "lot":
                related_lot = criteria["relatedItem"]

            # Find relation to lot through item
            if criteria.get("relatesTo") == "item":
                items = tender.get("items", [])
                item = next((item for item in items if item["id"] == criteria["relatedItem"]), None)
                if item is None:
                    # Non existing item: skip criteria
                    # Should not happen in theory, but happens in practice (i.e. item was deleted)
                    continue
                related_lot = item.get("relatedLot")

            # Skip criteria of lots in which bid is not participating
            if related_lot:
                # Relation to lot is present
                # Check if bid participates in the lot
                for lotVal in data.get("lotValues", ""):
                    if related_lot == lotVal["relatedLot"]:
                        break
                else:
                    # Bid does not participate in the lot
                    # Skip criteria
                    continue

            # Skip non-bid criteria
            if criteria.get("source", "tenderer") not in ("tenderer", "winner"):
                continue

            # Skip criteria that have no active requirements
            if tender_created_after(CRITERION_REQUIREMENT_STATUSES_FROM):
                active_requirements = [
                    requirement
                    for rg in criteria.get("requirementGroups", [])
                    for requirement in rg.get("requirements", [])
                    if requirement.get("status", ReqStatuses.DEFAULT) == ReqStatuses.ACTIVE
                ]
                if not active_requirements:
                    continue

            criteria_ids = {}
            group_answered_requirement_ids = {}

            # Search for answered requirements
            for rg in criteria.get("requirementGroups", []):
                # Get all requirement ids for group
                requirement_ids = {
                    i["id"]
                    for i in rg.get("requirements", [])
                    if i.get("status", ReqStatuses.DEFAULT) != ReqStatuses.CANCELLED
                }

                # Get all answered requirement ids for group
                answered_requirement_ids = {i for i in all_answered_requirements_ids if i in requirement_ids}

                if answered_requirement_ids:
                    group_answered_requirement_ids[rg["id"]] = answered_requirement_ids

                # Save all requirements for each group
                criteria_ids[rg["id"]] = requirement_ids

            if not group_answered_requirement_ids:
                # No answers for this criteria
                missed_full_criteria_ids.append(criteria["id"])
            else:
                # Check if there are multiple groups with answers
                if len(group_answered_requirement_ids) > 1:
                    multiple_group_criteria_ids.append(criteria["id"])

                # Check if all requirements in a group are answered
                rg_id = list(group_answered_requirement_ids.keys())[0]
                if set(criteria_ids[rg_id]).difference(set(group_answered_requirement_ids[rg_id])):
                    missed_partial_criteria_ids.append(criteria["id"])

        if missed_full_criteria_ids:
            raise ValidationError(
                "Responses are required for all criteria with source tenderer/winner, "
                f"failed for criteria {', '.join(missed_full_criteria_ids)}"
            )

        if multiple_group_criteria_ids:
            raise ValidationError(
                "Responses are allowed for only one group of requirements per criterion, "
                f"failed for criteria {', '.join(multiple_group_criteria_ids)}"
            )

        if missed_partial_criteria_ids:
            raise ValidationError(
                "Responses are required for all requirements in a requirement group, "
                f"failed for criteria {', '.join(missed_partial_criteria_ids)}"
            )


class AwardRequirementResponsesRulesMixin(RequirementResponsesRulesMixin):
    """the requirement responses of an award (see RequirementResponsesRulesMixin)"""

    requirement_responses_parent_obj_name = "award"
    req_response_owner_exempt_roles: dict = {"POST": (), "PATCH": (), "DELETE": ("Administrator",)}
    evidence_document_rules = PROCURING_ENTITY_EVIDENCE_DOCUMENT_RULES
    # tender statuses in which the responses can be changed on the responses endpoints
    req_response_allowed_tender_statuses: tuple = ("active.qualification", "active")

    def validate_req_response_operation_allowed(self):
        self.validate_req_response_object_status("tender", self.req_response_allowed_tender_statuses)

    def requirement_responses_parent_on_patch(self):
        award_src, award = self.request.validated["award_src"], self.request.validated["award"]
        self.validate_award_patch(award_src, award)
        self.award_on_patch(award_src, award)


class QualificationRequirementResponsesRulesMixin(RequirementResponsesRulesMixin):
    """the requirement responses of a qualification (see RequirementResponsesRulesMixin)"""

    requirement_responses_parent_obj_name = "qualification"
    # qualification statuses in which the responses can be changed on the responses endpoints
    req_response_allowed_qualification_statuses: tuple = ("pending",)
    evidence_document_rules = PROCURING_ENTITY_EVIDENCE_DOCUMENT_RULES

    def validate_req_response_operation_allowed(self):
        self.validate_req_response_object_status("qualification", self.req_response_allowed_qualification_statuses)

    def requirement_responses_parent_on_patch(self):
        self.qualification_on_patch(
            self.request.validated["qualification_src"], self.request.validated["qualification"]
        )


# the operation rules and the parent patch hooks come from the bid / award / qualification state it's combined with
class ReqResponseStateMixin(RequirementResponsesRulesMixin):  # pylint: disable=abstract-method
    """
    requirement responses endpoint of a bid / award / qualification: request validation and hooks

    The rules are shared with the parent object endpoint: the hooks run the parent patch hooks with the
    change applied, so both endpoints validate the responses identically.
    """

    post_data_model = RequirementResponse
    patch_data_model = PatchRequirementResponse
    data_model = RequirementResponse

    requirement_responses_error_path_strip = 1

    def validate_req_response_post_request(self):
        self.validate_req_response_owner()
        self.validate_req_response_operation_allowed()
        self.validate_input_data(self.get_post_data_model(), allow_bulk=True)

    def validate_req_response_patch_request(self):
        self.validate_req_response_owner()
        self.validate_req_response_operation_allowed()
        self.validate_patch_input_data(self.get_patch_data_model())
        self.validate_patch_data_simple(self.get_data_model(), "requirement_response")

    def validate_req_response_delete_request(self):
        self.validate_req_response_owner()
        self.validate_req_response_operation_allowed()

    def req_response_on_post(self, req_responses: list) -> None:
        self.requirement_responses_parent_on_patch()

    def req_response_on_patch(self, before: dict, after: dict) -> None:
        self.requirement_responses_parent_on_patch()

    def req_response_on_delete(self, req_response: dict) -> None:
        self.requirement_responses_parent_on_patch()


def get_doc_from_container(parent_obj: dict, container_name: str, doc_id: str):
    documents = parent_obj.get(container_name)
    if isinstance(documents, list):
        for document in reversed(documents):
            if document["id"] == doc_id:
                return document
