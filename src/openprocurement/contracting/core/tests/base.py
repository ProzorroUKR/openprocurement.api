import os
from copy import deepcopy

from openprocurement.api.procedure.utils import apply_data_patch
from openprocurement.api.utils import get_now
from openprocurement.contracting.core.procedure.models.guarantee import (
    GUARANTEE_CRITERION_CLASSIFICATION_ID,
)
from openprocurement.contracting.core.tests.data import test_signer_info
from openprocurement.tender.core.tests.utils import set_tender_periods
from openprocurement.tender.pricequotation.tests.base import (
    TenderContentWebTest as BaseCoreWebTest,
)
from openprocurement.tender.pricequotation.tests.data import (
    test_tender_pq_bids,
)


class BaseContractTest(BaseCoreWebTest):
    relative_to = os.path.dirname(__file__)
    initial_status = "active.qualification"
    initial_bids = test_tender_pq_bids
    tender_document = None
    tender_document_patch = None

    def setUp(self):
        super().setUp()
        self.create_award()

    def save_tender_changes(self):
        if self.tender_document_patch:
            patch = apply_data_patch(self.tender_document, self.tender_document_patch)
            self.tender_document.update(patch)
            self.mongodb.tenders.save(self.tender_document)
            self.tender_document = self.mongodb.tenders.get(self.tender_id)
            self.tender_document_patch = {}

    def create_award(self):
        """the award of the qualification (the API generates it for the best bid)"""
        response = self.app.get(f"/tenders/{self.tender_id}/awards")
        awards = response.json["data"]
        self.award = next(a for a in awards if a["status"] == "pending")
        self.award_id = self.award["id"]


class BaseContractWebTest(BaseContractTest):
    relative_to = os.path.dirname(__file__)
    initial_contract_status = "pending"
    initial_auth = ("Basic", ("broker", ""))

    def setUp(self):
        super().setUp()
        self.activate_award()

    def activate_award(self):
        self.add_sign_doc(self.tender_id, self.tender_token, docs_url=f"/awards/{self.award_id}/documents")
        response = self.app.patch_json(
            f"/tenders/{self.tender_id}/awards/{self.award_id}?acc_token={self.tender_token}",
            {"data": {"status": "active", "qualified": True}},
        )

        response = self.app.get(f"/tenders/{self.tender_id}")
        self.contract_id = response.json["data"]["contracts"][0]["id"]
        response = self.app.get(f"/contracts/{self.contract_id}")
        self.contract = response.json["data"]
        self.bid_token = self.initial_bids_tokens[self.award["bid_id"]]

        response = self.app.patch_json(
            f"/contracts/{self.contract_id}?acc_token={self.tender_token}",
            {"data": {"value": {**self.contract["value"], "amountNet": 440, "valueAddedTaxIncluded": True}}},
        )
        self.contract = response.json["data"]

    def set_bid_guarantee_responses(self, responses):
        """
        The tender with the contract guarantee criterion (source winner): the bidder answers it in the bid
        (`responses` by the titles of the requirements of a group), the bid wins the award
        """
        self.guarantee_criterion = True
        self.initial_bids = None
        self.initial_status = None
        # (the periods of the new tender from now)
        self.initial_data = deepcopy(self.initial_data)
        set_tender_periods(self.initial_data)
        self.create_tender()
        self.set_status("active.tendering")

        response = self.app.get(f"/tenders/{self.tender_id}")
        criteria = response.json["data"]["criteria"]
        criterion = next(c for c in criteria if c["classification"]["id"] == GUARANTEE_CRITERION_CLASSIFICATION_ID)
        titles = {response["requirement"]["title"] for response in responses}
        group = next(
            group
            for group in criterion["requirementGroups"]
            if titles <= {requirement["title"] for requirement in group["requirements"]}
        )
        requirement_ids = {requirement["title"]: requirement["id"] for requirement in group["requirements"]}

        # (the bid of the procedure of the test class)
        bid_data = deepcopy(type(self).initial_bids[0])
        bid, bid_token = self.create_bid(self.tender_id, {**bid_data, "status": "draft"})
        response = self.app.post_json(
            f"/tenders/{self.tender_id}/bids/{bid['id']}/requirement_responses?acc_token={bid_token}",
            {
                "data": [
                    {k: v for k, v in response.items() if k in ("value", "values")}
                    | {"requirement": {"id": requirement_ids[response["requirement"]["title"]]}}
                    for response in responses
                ]
            },
        )
        self.assertEqual(response.status, "201 Created")
        self.submit_bid(self.tender_id, bid["id"], bid_token)
        self.initial_bids_tokens = {bid["id"]: bid_token}

        # the award of the bid
        self.set_status("active.qualification")
        response = self.app.get(f"/tenders/{self.tender_id}/awards")
        awards = response.json["data"]
        self.award = next(award for award in awards if award["status"] == "pending")
        self.award_id = self.award["id"]

    def save_contract_changes(self):
        if self.contract_document_patch:
            patch = apply_data_patch(self.contract_document, self.contract_document_patch)
            self.contract_document.update(patch)
            self.mongodb.contracts.save(self.contract_document)
            self.contract_document = self.mongodb.contracts.get(self.contract_id)
            self.contract_document_patch = {}

    def set_contract_status(self, status):
        self.now = get_now()
        self.contract_document = self.mongodb.contracts.get(self.contract_id)
        self.contract_document_patch = {"status": status}
        if status in ("active", "terminated"):
            self.contract_document_patch.update(
                {
                    "suppliers": [{**self.contract_document["suppliers"][0], "signerInfo": test_signer_info}],
                    "buyer": {**self.contract_document["buyer"], "signerInfo": test_signer_info},
                    "dateSigned": get_now().isoformat(),
                }
            )
            self.tender_document = self.mongodb.tenders.get(self.tender_id)
            contracts = deepcopy(self.tender_document["contracts"])
            contract = [i for i in self.tender_document["contracts"] if self.contract_id == i["id"]][0]
            contract["status"] = "active"
            self.tender_document_patch = {"status": "complete", "contracts": contracts}
            self.save_tender_changes()
        self.save_contract_changes()

    def prepare_contract_for_signing(self):
        # add required fields
        response = self.app.patch_json(
            f"/contracts/{self.contract_id}?acc_token={self.contract_token}",
            {
                "data": {
                    "contractNumber": "123",
                    "period": {
                        "startDate": "2016-03-18T18:47:47.155143+02:00",
                        "endDate": "2016-05-18T18:47:47.155143+02:00",
                    },
                }
            },
        )
        self.assertEqual(response.status, "200 OK")

        # add signerInfo for supplier
        self.app.put_json(
            f"/contracts/{self.contract_id}/suppliers/signer_info?acc_token={self.bid_token}",
            {"data": test_signer_info},
        )
        # add signerInfo for buyer
        self.app.put_json(
            f"/contracts/{self.contract_id}/buyer/signer_info?acc_token={self.contract_token}",
            {"data": test_signer_info},
        )


class BaseContractContentWebTest(BaseContractWebTest):
    def setUp(self):
        super().setUp()
        response = self.app.patch_json(
            "/contracts/{}/credentials?acc_token={}".format(self.contract_id, self.tender_token),
            {"data": {}},
        )
        self.contract_token = response.json["access"]["token"]
        self.set_contract_status(self.initial_contract_status)
