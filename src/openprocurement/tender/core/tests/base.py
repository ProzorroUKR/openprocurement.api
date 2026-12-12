import json
import os
from base64 import b64encode
from copy import deepcopy
from datetime import datetime, timedelta
from urllib.parse import urlencode
from uuid import uuid4

import freezegun
import standards
from freezegun import api as freezegun_api
from freezegun import freeze_time
from jsonschema.validators import RefResolver
from nacl.encoding import HexEncoder
from requests.models import Response
from webtest import AppError

from openprocurement.api.constants import ARTICLE_20, SESSION
from openprocurement.api.constants_env import TWO_PHASE_COMMIT_FROM
from openprocurement.api.context import set_request_now
from openprocurement.api.procedure.models.document import TenderDocumentType
from openprocurement.api.procedure.utils import parse_date
from openprocurement.api.tests.base import BaseWebTest as BaseApiWebTest
from openprocurement.api.utils import get_now
from openprocurement.tender.core.constants import (
    CRITERION_ENVIRONMENTAL_MANAGEMENT_MEASURES,
    CRITERION_EVIDENCE_DOCUMENT_TYPES,
    CRITERION_SUBCONTRACTING_PROPORTION,
)
from openprocurement.tender.core.tests.utils import (
    change_auth,
    generate_req_response,
    has_document_evidence,
    set_bid_items,
    set_bid_lotvalues,
    set_bid_requirement_responses,
    set_bid_responses,
    set_criteria_evidences_document,
    set_tender_criteria,
    set_tender_lots,
    set_tender_periods,
)
from openprocurement.tender.core.utils import get_tender_time_offset

now = datetime.now()

current_dir = os.path.dirname(os.path.abspath(__file__))

with open(os.path.join(current_dir, "data", "lcc_lot_criteria.json")) as json_file:
    test_lcc_lot_criteria = json.load(json_file)

# the time travel of the tests (freezegun) isn't for the mongodb driver: it measures its timeouts by time.monotonic,
# a jump of days fails the heartbeat of its server monitor, the pool is reset and the running operations are cancelled
# ("operation cancelled")
freezegun.configure(extend_ignore_list=["pymongo"])


with open(os.path.join(current_dir, "data", "release-package-schema.json")) as json_file:
    ocds_release_schema = json.load(json_file)


with open(os.path.join(current_dir, "data", "lcc_tender_criteria.json")) as json_file:
    test_lcc_tender_criteria = json.load(json_file)


def get_criteria_by_ids(criteria, ids):
    return [c for c in criteria if c["classification"]["id"] in ids]


def get_criteria_by_ids_prefix(criteria, prefix):
    return [c for c in criteria if c["classification"]["id"].startswith(prefix)]


def patch_string_requirements_without_expected_values(criteria):
    string_titles_without_expected_values = {
        "Рахунок Замовника (IBAN) для зарахування коштів забезпечення": {
            "expectedValues": ["UA213223130000026007233566001"],
            "expectedMinItems": 1,
        },
    }

    for criterion in criteria:
        for requirement_group in criterion.get("requirementGroups", []):
            for requirement in requirement_group.get("requirements", []):
                if patch := string_titles_without_expected_values.get(requirement.get("title")):
                    requirement.update(patch)


def patch_unfilled_standards_fields(criteria):
    """
    The fields the law 4888 criteria of the standards leave empty (the API rejects them):
    the legislation of a law that isn't published yet (an empty identifier uri) and an empty source
    """
    for criterion in criteria:
        legislation = criterion.get("legislation")
        if legislation:
            criterion["legislation"] = [item for item in legislation if (item.get("identifier") or {}).get("uri")]
        if not criterion.get("source"):
            criterion["source"] = "tenderer"


ocds_resolver = RefResolver(base_uri=f"file://{os.path.join(current_dir, 'data')}/", referrer=ocds_release_schema)

test_criteria_other = standards.load("criteria/law_4888/tender/other_criteria.json")
test_article_20_criteria = standards.load("criteria/law_4888/tender/selection_criteria.json")
test_article_21_criteria = standards.load("criteria/law_4888/tender/exclusion_criteria.json")

# the criteria of the tenders created before Law 4888 (the tests of the previous rules patch LAW_4888_TENDERS_FROM)
test_criteria_other_before_law_4888 = standards.load("criteria/other.json")
test_criteria_article_16 = standards.load("criteria/article_16.json")
test_criteria_article_17 = standards.load("criteria/article_17.json")

ARTICLE_20_EXCLUDING_SUBCONTRACTING = ARTICLE_20 - {CRITERION_SUBCONTRACTING_PROPORTION}

test_criteria_decree_1178 = standards.load("criteria/decree_1178.json")
test_criteria_lcc = standards.load("criteria/LCC.json")
test_criteria_ukraine_facility = standards.load("criteria/ukraine_facility.json")

test_criteria_all = []
test_criteria_all.extend(test_criteria_other)
test_criteria_all.extend(test_article_21_criteria)
test_criteria_all.extend(test_article_20_criteria)

test_criteria_all_before_law_4888 = []
test_criteria_all_before_law_4888.extend(test_criteria_other_before_law_4888)
test_criteria_all_before_law_4888.extend(test_criteria_article_17)

# standards requirements with dataType=string but no expectedValues (free-text fields),
patch_string_requirements_without_expected_values(test_criteria_all)
patch_string_requirements_without_expected_values(test_criteria_all_before_law_4888)
patch_unfilled_standards_fields(test_criteria_all)

test_other_criteria = get_criteria_by_ids_prefix(test_criteria_other, "CRITERION.OTHER")
test_exclusion_criteria = get_criteria_by_ids_prefix(test_criteria_all, "CRITERION.EXCLUSION")
# the selection criteria every procedure may have (article 20 is added by the law 4888 rules of the procedure)
test_selection_criteria = get_criteria_by_ids(
    test_criteria_all,
    {CRITERION_ENVIRONMENTAL_MANAGEMENT_MEASURES, CRITERION_SUBCONTRACTING_PROPORTION},
)

test_language_criteria = get_criteria_by_ids(test_criteria_all, "CRITERION.OTHER.BID.LANGUAGE")
test_tender_guarantee_criteria = get_criteria_by_ids(test_criteria_all, "CRITERION.OTHER.BID.GUARANTEE")
test_contract_guarantee_criteria = get_criteria_by_ids(test_criteria_all, "CRITERION.OTHER.CONTRACT.GUARANTEE")
test_localization_criteria = get_criteria_by_ids(
    test_criteria_all, "CRITERION.OTHER.SUBJECT_OF_PROCUREMENT.LOCAL_ORIGIN_LEVEL"
)

test_tech_feature_criteria = get_criteria_by_ids_prefix(
    test_criteria_all, "CRITERION.OTHER.SUBJECT_OF_PROCUREMENT.TECHNICAL_FEATURES"
)

test_lcc_criteria = test_criteria_lcc

test_main_criteria = []
test_main_criteria.extend(
    [
        criterion
        for criterion in test_other_criteria
        if criterion not in test_tender_guarantee_criteria
        and criterion not in test_contract_guarantee_criteria
        and criterion not in test_tech_feature_criteria
        and criterion not in test_localization_criteria
    ]
)
test_main_criteria.extend(test_exclusion_criteria)
test_main_criteria.extend(test_selection_criteria)

test_default_criteria = []
test_default_criteria.extend(test_main_criteria)
test_default_criteria.extend(test_article_20_criteria[:1])


test_requirement_groups = test_exclusion_criteria[0]["requirementGroups"]


srequest = SESSION.request


class BaseWebTest(BaseApiWebTest):
    initial_auth = ("Basic", ("token", ""))
    docservice_url = "http://localhost"
    relative_to = os.path.dirname(__file__)
    # the code of the rejection reason (rejectionReasons) for the procedures
    # that require it to reject an award/qualification (title/description are not used)
    rejection_reason_code = None

    def get_rejection_data(self, data):
        """
        Returns a copy of the award/qualification patch data in the format of the procedure
        (the procedures with rejection_reason_code require rejectionReasons for the unsuccessful status)
        """
        data = deepcopy(data)
        if self.rejection_reason_code and data.get("status") == "unsuccessful" and "rejectionReasons" not in data:
            data["rejectionReasons"] = [{"code": self.rejection_reason_code}]
        return data

    def setUp(self):
        super().setUp()
        self.setUpDS()
        self.time_travel = None

    def travel_to(self, date):
        """
        Moves the time of the test (the API, the chronograph, get_now() of the test) to `date`, the time goes on
        from it (freezegun with tick): the API reaches the later statuses by its real processes
        """
        if isinstance(date, str):
            date = parse_date(date)
        if freezegun_api.freeze_factories:
            # the time is already frozen (by the test or the previous travel): the same clock moves
            freezegun_api.freeze_factories[-1].move_to(date)
            return
        self.time_travel = freeze_time(date, tick=True)
        self.time_travel.start()
        # (a cleanup: it runs when setUp fails too, tearDown doesn't)
        self.addCleanup(self.stop_time_travel)

    def stop_time_travel(self):
        if self.time_travel:
            self.time_travel.stop()
            self.time_travel = None

    def setUpDS(self):
        self.registry.docservice_url = self.docservice_url

        def request(method, url, **kwargs):
            response = Response()
            if method == "POST" and "/upload" in url:
                url = self.generate_docservice_url()
                response.status_code = 200
                response.encoding = "application/json"
                data = '{{"url":"{url}","hash":"md5:{md5}","format":"{format}","title":"{title}"}}'.format(
                    url=url, md5="0" * 32, title="name.doc", format="application/msword"
                )
                response._content = '{{"data": {data},"get_url":"{url}"}}'.format(url=url, data=data).encode()
                response.reason = "200 OK"
            return response

        SESSION.request = request

    def generate_docservice_url(self, doc_hash=None):
        uuid = uuid4().hex
        doc_hash = doc_hash or "0" * 32
        signer = self.registry.docservice_key
        keyid = signer.verify_key.encode(encoder=HexEncoder)[:8].decode()
        msg = "{}\0{}".format(uuid, doc_hash).encode()
        signature = b64encode(signer.sign(msg).signature)
        query = {"Signature": signature, "KeyID": keyid}
        return "{}/get/{}?{}".format(self.docservice_url, uuid, urlencode(query))

    def get_doc_id_from_url(self, url):
        ds_url_start = f"{self.docservice_url}/get/"
        if url.startswith(ds_url_start):
            prefix_len = len(ds_url_start)
            return url[prefix_len : prefix_len + 32]
        else:
            return url.split("?download=")[1]

    def tearDownDS(self):
        SESSION.request = srequest
        self.registry.docservice_url = None

    def tearDown(self):
        self.tearDownDS()
        super().tearDown()


class BaseCoreWebTest(BaseWebTest):
    initial_data = None
    initial_config = None
    initial_criteria = None
    default_criteria = None
    initial_status = None
    initial_bids = None
    initial_lots = None
    initial_agreement_data = None

    # the bids the bidders submit when the tender has less than the procedure needs (minBidsNumber) to go on
    default_bids = None
    # the bids of the procedure have the parameters of the features of the tender
    bids_have_parameters = True
    # the tendering of the procedure ends when the questions are answered: the owner answers them
    # (until enquiryPeriod.clarificationsUntil); False: the procedures that don't wait for the answers
    answer_questions_before_tendering_end = True
    # the lots of the tender of the procedure: the tender gets them when the test doesn't set initial_lots
    default_lots = None

    # the tenders of the procedures with lots (the items are related to the lots since RELATED_LOT_REQUIRED_FROM)
    # get default_lots when the test doesn't set initial_lots
    lots_required = True
    # the procedure has lots (False: the procedures without lots, e.g. reporting, priceQuotation)
    lots_allowed = True
    # the owner adds the contract proforma to activate the tender (the procedures with contracts)
    contract_proforma_required = True

    tender_for_funders = None
    guarantee_criterion = None
    bid_item_product_required = False
    should_add_contract_proforma_doc = True

    agreement_id = None
    tender_id = None

    tender_class = None

    # the statuses of all the procedures in their order (a procedure goes through some of them)
    status_flow = (
        "draft",
        "active.enquiries",
        "active.tendering",
        "active.pre-qualification",
        "active.pre-qualification.stand-still",
        "active.auction",
        "active.qualification",
        "active.qualification.stand-still",
        "active.awarded",
        "complete",
    )
    # the statuses the procedure doesn't have: set_status reaches the status of the procedure that stands for them
    # (e.g. the first stage of the competitive dialogue has no auction and qualification)
    status_aliases: dict = {}

    def setUp(self):
        super().setUp()
        self.criteria_doc_ids = {}
        self.initial_data = deepcopy(self.initial_data)
        self.initial_config = deepcopy(self.initial_config)
        if self.initial_data and ("tenderPeriod" in self.initial_data or "enquiryPeriod" in self.initial_data):
            set_tender_periods(self.initial_data)
        if (
            not self.initial_lots
            and self.lots_required
            and self.lots_allowed
            and self.initial_data
            and self.initial_data.get("items")
        ):
            if not self.default_lots:
                self.fail(f"{type(self).__name__}: set default_lots (the lots of the tender of the procedure)")
            self.initial_lots = self.default_lots
        if self.initial_lots:
            self.initial_lots = deepcopy(self.initial_lots)
            set_tender_lots(self.initial_data, self.initial_lots)
            self.initial_lots = self.initial_data["lots"]
        if self.initial_bids:
            self.initial_bids = deepcopy(self.initial_bids)
            for bid in self.initial_bids:
                if self.initial_lots:
                    set_bid_lotvalues(bid, self.initial_lots)
        if self.initial_criteria:
            self.initial_criteria = deepcopy(self.initial_criteria)
            self.initial_criteria = set_tender_criteria(
                self.initial_criteria,
                self.initial_data.get("lots", []),
                self.initial_data.get("items", []),
            )
        if self.initial_agreement_data and "items" in self.initial_agreement_data:
            self.initial_agreement_data["items"] = self.initial_data["items"]

    def tearDown(self):
        self.delete_tender()
        super().tearDown()

    def set_initial_status(self, tender, status=None):
        if not status:
            status = self.primary_tender_status
        # the test goes on with the tender it activates
        self.tender_id = tender["data"]["id"]
        self.tender_token = tender["access"]["token"]

        # pylint: disable-next=import-outside-toplevel, cyclic-import
        from openprocurement.tender.core.tests.criteria_utils import add_criteria

        add_criteria(self, tender["data"]["id"], tender["access"]["token"])
        if "active" in status:
            response = self.app.post_json(
                f"/tenders/{tender['data']['id']}/documents?acc_token={tender['access']['token']}",
                {
                    "data": {  # pass documents with the tender post request
                        "title": "name.doc",
                        "url": self.generate_docservice_url(),
                        "hash": "md5:" + "0" * 32,
                        "format": "application/msword",
                        "documentType": "contractProforma",
                    }
                },
            )
            self.assertEqual(response.status, "201 Created")

            self.add_sign_doc(tender["data"]["id"], tender["access"]["token"])
        response = self.app.patch_json(
            f"/tenders/{tender['data']['id']}?acc_token={tender['access']['token']}",
            {"data": {"status": status}},
        )

        assert response.status == "200 OK"
        return response

    def create_bid(self, tender_id, bid_data, status=None):
        tender = self.mongodb.tenders.get(tender_id)
        # the shared test data may still hold the lot values / items of a tender created by a previous test
        lot_ids = {lot["id"] for lot in tender.get("lots", [])}
        lot_values = bid_data.get("lotValues") or []
        if tender.get("lots") and (not lot_values or any(v.get("relatedLot") not in lot_ids for v in lot_values)):
            set_bid_lotvalues(bid_data, tender["lots"])
        item_ids = {item["id"] for item in tender.get("items", [])}
        items = bid_data.get("items") or []
        if not items or any(item.get("id") not in item_ids for item in items):
            set_bid_items(self, bid_data, tender["items"], tender_id=tender_id)
        else:
            set_bid_requirement_responses(self, bid_data, tender)

        response = self.app.post_json("/tenders/{}/bids".format(tender_id), {"data": bid_data})
        token = response.json["access"]["token"]

        bid = response.json["data"]
        if bid_data.get("status", "") != "draft" and get_now() > TWO_PHASE_COMMIT_FROM:
            response = self.set_responses(tender_id, response.json, status=status)
            if response.json and "data" in response.json:
                bid = response.json["data"]

        return bid, token

    def add_contract_proforma_doc(self, tender_id, owner_token):
        response = self.app.post_json(
            f"/tenders/{tender_id}/documents?acc_token={owner_token}",
            {
                "data": {
                    "title": "name.doc",
                    "url": self.generate_docservice_url(),
                    "hash": "md5:" + "0" * 32,
                    "format": "application/msword",
                    "documentType": "contractProforma",
                }
            },
        )
        self.assertEqual(response.status, "201 Created")
        return response

    def add_sign_doc(self, tender_id, owner_token, docs_url="/documents", document_type="notice", doc_id=None):
        request_body = {
            "data": {
                "title": "sign.p7s",
                "documentType": document_type,
                "url": self.generate_docservice_url(),
                "hash": "md5:" + "0" * 32,
                "format": "application/pkcs7-signature",
            }
        }

        if doc_id:
            response = self.app.put_json(
                f"/tenders/{tender_id}{docs_url}/{doc_id}?acc_token={owner_token}",
                request_body,
            )
        else:
            response = self.app.post_json(
                f"/tenders/{tender_id}{docs_url}?acc_token={owner_token}",
                request_body,
            )
        return response

    def add_criteria_doc(self, tender_id, tender_token, document_type=TenderDocumentType.EVALUATION_CRITERIA):
        response = self.add_sign_doc(tender_id, tender_token, document_type=document_type)
        return response.json["data"]["id"]

    def get_criteria_doc_id(
        self, tender_id=None, tender_token=None, document_type=TenderDocumentType.EVALUATION_CRITERIA
    ):
        tender_id = tender_id or self.tender_id
        tender_token = tender_token or self.tender_token
        key = (tender_id, document_type)
        if key not in self.criteria_doc_ids:
            self.criteria_doc_ids[key] = self.add_criteria_doc(tender_id, tender_token, document_type)
        return self.criteria_doc_ids[key]

    def set_criteria_evidences_doc(self, data, tender_id=None, tender_token=None, classification_id=None):
        for criterion in data if isinstance(data, list) else [data]:
            # (a criterion without a document evidence needs no document of the tender)
            if not has_document_evidence(criterion):
                continue
            criterion_classification_id = (criterion.get("classification") or {}).get("id") or classification_id
            document_type = CRITERION_EVIDENCE_DOCUMENT_TYPES.get(
                criterion_classification_id, TenderDocumentType.EVALUATION_CRITERIA
            )
            set_criteria_evidences_document(criterion, self.get_criteria_doc_id(tender_id, tender_token, document_type))
        return data

    def cancel_lot_criteria(self, lot_id, tender_id=None, tender_token=None):
        """
        The owner cancels the requirements of the criteria of the lot: a lot with the active requirements
        of its criteria can't be deleted (the law 4888 tenders have a selection criterion of every lot).
        The procedures of TENDERS_WITHOUT_CRITERIA have no criteria resource at all, so there is nothing
        to cancel for them
        """
        tender_id = tender_id or self.tender_id
        tender_token = tender_token or self.tender_token
        response = self.app.get(f"/tenders/{tender_id}/criteria", status="*")
        if response.status_int == 404:
            return
        self.assertEqual(response.status, "200 OK")
        for criterion in response.json["data"]:
            if criterion.get("relatedItem") != lot_id:
                continue
            for requirement_group in criterion["requirementGroups"]:
                for requirement in requirement_group["requirements"]:
                    if requirement.get("status", "active") != "active":
                        continue
                    response = self.app.put_json(
                        f"/tenders/{tender_id}/criteria/{criterion['id']}"
                        f"/requirement_groups/{requirement_group['id']}/requirements/{requirement['id']}"
                        f"?acc_token={tender_token}",
                        {"data": {"status": "cancelled"}},
                    )
                    self.assertEqual(response.status, "200 OK")

    def activate_bid(self, tender_id, bid_id, bid_token, doc_id=None):
        self.add_sign_doc(
            tender_id, bid_token, docs_url=f"/bids/{bid_id}/documents", document_type="proposal", doc_id=doc_id
        )
        response = self.app.patch_json(
            f"/tenders/{tender_id}/bids/{bid_id}?acc_token={bid_token}",
            {"data": {"status": "pending"}},
        )
        return response

    def add_bid_responses(self, tender_id, bid_id, bid_token):
        """the bidder responds to the criteria of the tender it hasn't responded yet"""
        response = self.app.get(f"/tenders/{tender_id}/bids/{bid_id}?acc_token={bid_token}")
        bid = response.json["data"]
        responded = {response["requirement"]["id"] for response in bid.get("requirementResponses", [])}
        response = self.app.get(f"/tenders/{tender_id}")
        criteria = response.json["data"].get("criteria", [])
        # (the criterion is answered by the responses to the requirements of one of its groups:
        # the group the bidder has started to answer, the first one otherwise)
        responses = []
        for criterion in criteria:
            if criterion.get("source", "tenderer") not in ("tenderer", "winner"):
                continue
            groups = criterion.get("requirementGroups", [])
            answered = [g for g in groups if any(r["id"] in responded for r in g.get("requirements", []))]
            for group in answered or groups[:1]:
                responses.extend(
                    generate_req_response(requirement)
                    for requirement in group.get("requirements", [])
                    if requirement["id"] not in responded
                )
        if responses:
            response = self.app.post_json(
                f"/tenders/{tender_id}/bids/{bid_id}/requirement_responses?acc_token={bid_token}",
                {"data": responses},
            )
            self.assertEqual(response.status, "201 Created")
        return bid

    def submit_bid(self, tender_id, bid_id, bid_token):
        """
        The bidder submits the bid (again, after its changes): responds to the criteria it hasn't responded yet,
        signs the proposal (again) and submits it
        """
        bid = self.add_bid_responses(tender_id, bid_id, bid_token)
        proposal_id = next(
            (d["id"] for d in bid.get("documents", []) if d.get("documentType") == "proposal"),
            None,
        )
        response = self.activate_bid(tender_id, bid_id, bid_token, doc_id=proposal_id)
        self.assertEqual(response.status, "200 OK")
        return response

    def set_responses(self, tender_id, bid, status=None):
        if not status:
            status = "pending"

        patch_data = {"status": status}
        if "requirementResponses" not in bid["data"]:
            response = self.app.get("/tenders/{}".format(tender_id))
            tender = response.json["data"]
            rr = set_bid_responses(tender.get("criteria", []))
            if rr:
                patch_data["requirementResponses"] = rr

        response = self.app.patch_json(
            f"/tenders/{tender_id}/bids/{bid['data']['id']}?acc_token={bid['access']['token']}",
            {"data": patch_data},
        )
        assert response.status == "200 OK"
        return response

    def set_status(self, status, startend="start"):
        """the tender reaches the status by the real processes of the API (`startend="end"`: its period has ended)"""
        status = self.status_aliases.get(status, status)
        if status in self.status_flow:
            return self.reach_status(status, end=startend == "end")
        if status == "unsuccessful" and startend == "start":
            return self.reach_unsuccessful_status()
        self.fail(f"the tender can't reach {status!r} ({startend}) by the API")

    # the real status flow

    def reach_status(self, status, end=False):
        """
        The tender reaches the status by the API: the owner, the bidders, the auction and the chronograph act,
        the time travels to the ends of the periods. `end`: the period of the status has ended
        (the chronograph hasn't switched the tender yet)
        """
        self.target_status = status
        for _ in range(len(self.status_flow) + 1):
            tender = self.mongodb.tenders.get(self.tender_id)
            current = tender["status"]
            if current == status:
                break
            if current not in self.status_flow or (
                status in self.status_flow and self.status_flow.index(current) > self.status_flow.index(status)
            ):
                self.fail(f"the tender can't reach {status} from {current} by the API")
            # the participants act with their own authorization (the owner is the broker that created the tender)
            with change_auth(self.app, ("Basic", (tender["owner"], ""))):
                getattr(self, "pass_" + current.replace(".", "_").replace("-", "_"))(tender)
            if self.mongodb.tenders.get(self.tender_id)["status"] == current:
                self.fail(f"the tender stays in {current} on the way to {status}")
        else:
            self.fail(f"the tender doesn't reach {status}")
        if end:
            self.travel_to_status_end(self.mongodb.tenders.get(self.tender_id))
        return self.get_tender()

    def travel_to_tender_date(self, tender, date):
        """the date of the tender comes: the tender lives in its clock (the sandbox time_offset)"""
        self.travel_to(date - (get_tender_time_offset(tender) or timedelta()))

    def end_awards_complaint_periods(self, tender_id=None):
        """the complaint periods of the awards end: the time travels to the latest one"""
        tender = self.mongodb.tenders.get(tender_id or self.tender_id)
        ends = [
            parse_date(award["complaintPeriod"]["endDate"])
            for award in tender.get("awards", [])
            if award.get("complaintPeriod", {}).get("endDate")
        ]
        if ends:
            date = max(ends) + timedelta(seconds=1)
            if date - (get_tender_time_offset(tender) or timedelta()) > get_now():
                self.travel_to_tender_date(tender, date)

    def set_enquiry_period_end(self):
        """the enquiry period of the tender has ended (the chronograph hasn't switched the tender yet)"""
        if self.primary_tender_status == "active.enquiries":
            # the enquiries are the status of the procedure
            self.set_status("active.enquiries", startend="end")
            return
        # the enquiries are the beginning of the tendering (the tendering goes on)
        self.set_status("active.tendering")
        tender = self.mongodb.tenders.get(self.tender_id)
        if tender.get("enquiryPeriod", {}).get("endDate"):
            self.travel_to_tender_date(tender, parse_date(tender["enquiryPeriod"]["endDate"]) + timedelta(seconds=1))

    def set_complaint_period_end(self):
        """the complaint period of the tender has ended (the tendering goes on)"""
        self.set_status("active.tendering")
        tender = self.mongodb.tenders.get(self.tender_id)
        # (the procedures without the complaints on the tender have no complaint period)
        if tender.get("complaintPeriod", {}).get("endDate"):
            self.travel_to_tender_date(tender, parse_date(tender["complaintPeriod"]["endDate"]) + timedelta(seconds=1))

    def travel_to_status_end(self, tender):
        if tender["status"] == "active.awarded":
            # the awarding ends with the complaint periods of the awards (the contracts can be signed)
            return self.end_awards_complaint_periods()
        status_period = {
            "active.enquiries": "enquiryPeriod",
            "active.tendering": "tenderPeriod",
            "active.pre-qualification.stand-still": "qualificationPeriod",
            "active.qualification.stand-still": "awardPeriod",
        }
        period = tender.get(status_period.get(tender["status"], ""), {})
        if not period.get("endDate"):
            self.fail(f"no period end of the {tender['status']} status")
        self.travel_to_tender_date(tender, parse_date(period["endDate"]) + timedelta(seconds=1))

    def pass_draft(self, tender):
        # the owner adds the criteria the tender doesn't have yet (the ones required to activate it)
        # pylint: disable-next=import-outside-toplevel, cyclic-import
        from openprocurement.tender.core.tests.criteria_utils import add_criteria

        add_criteria(self, self.tender_id, self.tender_token)
        lot_ids = [lot["id"] for lot in tender.get("lots", [])]
        if lot_ids and any(not item.get("relatedLot") for item in tender["items"]):
            # the owner relates the items to the lots
            items = [{**item, "relatedLot": item.get("relatedLot") or lot_ids[0]} for item in tender["items"]]
            response = self.app.patch_json(
                f"/tenders/{self.tender_id}?acc_token={self.tender_token}",
                {"data": {"items": items}},
            )
            self.assertEqual(response.status, "200 OK")
        documents = tender.get("documents", [])
        if (
            self.contract_proforma_required
            and not tender.get("contractTemplateName")
            and not any(d.get("documentType") == "contractProforma" for d in documents)
        ):
            self.add_contract_proforma_doc(self.tender_id, self.tender_token)
        if not any(d.get("documentType") == "notice" for d in documents):
            self.add_sign_doc(self.tender_id, self.tender_token)
        response = self.app.patch_json(
            f"/tenders/{self.tender_id}?acc_token={self.tender_token}",
            {"data": {"status": self.primary_tender_status}},
        )
        self.assertEqual(response.status, "200 OK")

    def pass_active_enquiries(self, tender):
        if tender.get("inspector") and not any(
            review_request.get("tenderStatus") == "active.enquiries" and review_request.get("approved")
            for review_request in tender.get("reviewRequests", [])
        ):
            # the tender with the inspector: the owner requests the review, the inspector approves it
            response = self.app.post_json(
                f"/tenders/{self.tender_id}/review_requests?acc_token={self.tender_token}", {"data": {}}
            )
            self.assertEqual(response.status, "201 Created")
            with change_auth(self.app, ("Basic", ("inspector", ""))):
                response = self.app.patch_json(
                    f"/tenders/{self.tender_id}/review_requests/{response.json['data']['id']}",
                    {"data": {"approved": True}},
                )
                self.assertEqual(response.status, "200 OK")
        # the tendering starts at the start of the tender period (the end of the enquiries if it has no start)
        start = tender.get("tenderPeriod", {}).get("startDate") or tender["enquiryPeriod"]["endDate"]
        self.travel_to_tender_date(tender, parse_date(start) + timedelta(seconds=1))
        self.check_chronograph()

    def pass_active_pre_qualification(self, tender):
        # the owner admits the bidders (the pending qualifications) and ends the pre-qualification
        for qualification in tender.get("qualifications", []):
            if qualification["status"] != "pending":
                continue
            self.add_sign_doc(
                self.tender_id, self.tender_token, docs_url=f"/qualifications/{qualification['id']}/documents"
            )
            response = self.app.patch_json(
                f"/tenders/{self.tender_id}/qualifications/{qualification['id']}?acc_token={self.tender_token}",
                {"data": {"status": "active", "qualified": True, "eligible": True}},
            )
            self.assertEqual(response.status, "200 OK")
        # the owner signs the evaluation report of the pre-qualification (a new version of the signed one)
        report_id = next(
            (d["id"] for d in tender.get("documents", []) if d.get("documentType") == "evaluationReports"), None
        )
        self.add_sign_doc(self.tender_id, self.tender_token, document_type="evaluationReports", doc_id=report_id)
        response = self.app.patch_json(
            f"/tenders/{self.tender_id}?acc_token={self.tender_token}",
            {"data": {"status": "active.pre-qualification.stand-still"}},
        )
        self.assertEqual(response.status, "200 OK")

    def pass_active_pre_qualification_stand_still(self, tender):
        self.travel_to_tender_date(tender, parse_date(tender["qualificationPeriod"]["endDate"]) + timedelta(seconds=1))
        self.check_chronograph()
        tender = self.mongodb.tenders.get(self.tender_id)
        if tender["status"] == "active.pre-qualification.stand-still":
            # the stand-still ends when the complaints on the qualifications are reviewed
            for qualification in tender.get("qualifications", []):
                self.review_complaints(
                    f"/tenders/{self.tender_id}/qualifications/{qualification['id']}/complaints",
                    qualification.get("complaints", []),
                )
            self.check_chronograph()

    def pass_active_qualification_stand_still(self, tender):
        self.travel_to_tender_date(tender, parse_date(tender["awardPeriod"]["endDate"]) + timedelta(seconds=1))
        self.check_chronograph()

    def pass_active_tendering(self, tender):
        if self.answer_questions_before_tendering_end:
            self.answer_questions(tender)
        self.submit_bids(tender)
        self.travel_to_tender_date(tender, parse_date(tender["tenderPeriod"]["endDate"]) + timedelta(seconds=1))
        self.check_chronograph()
        tender = self.mongodb.tenders.get(self.tender_id)
        if tender["status"] == "active.tendering" and tender.get("complaints"):
            # the tendering ends when the complaints on the tender are reviewed
            self.review_complaints(f"/tenders/{self.tender_id}/complaints", tender["complaints"])
            self.check_chronograph()

    def answer_questions(self, tender):
        """the owner answers the questions (the tendering ends when they are answered)"""
        for question in tender.get("questions", []):
            if question.get("answer"):
                continue
            response = self.app.patch_json(
                f"/tenders/{self.tender_id}/questions/{question['id']}?acc_token={self.tender_token}",
                {"data": {"answer": "answer"}},
            )
            self.assertEqual(response.status, "200 OK")

    def get_default_bids(self):
        if self.default_bids:
            return self.default_bids
        # pylint: disable-next=import-outside-toplevel, cyclic-import
        from openprocurement.tender.open.tests.below_threshold.base import test_tender_below_bids

        return test_tender_below_bids

    def submit_bids(self, tender):
        """the bidders submit the bids the procedure needs to go on (minBidsNumber of a lot)"""
        config = tender.get("config") or {}
        needed = config.get("minBidsNumber") or 1
        target = getattr(self, "target_status", None)
        if config.get("hasAuction") and target == "active.auction":
            # the auction of the lot takes place with 2 bids at least
            needed = max(needed, 2)
        lot_ids = [lot["id"] for lot in tender.get("lots", []) if lot.get("status", "active") == "active"]
        submitted = [bid for bid in tender.get("bids", []) if bid.get("status") in ("pending", "active")]
        if lot_ids:
            counts = [
                sum(any(v.get("relatedLot") == lot_id for v in bid.get("lotValues", [])) for bid in submitted)
                for lot_id in lot_ids
            ]
            # the tender goes on when a lot of it has the bids it needs
            missing = min(needed - count for count in counts)
        else:
            missing = needed - len(submitted)
        if missing <= 0:
            return
        end = parse_date(tender["tenderPeriod"]["endDate"]) - (get_tender_time_offset(tender) or timedelta())
        if get_now() >= end:
            self.fail(f"the tender period has ended with less bids than the procedure needs ({needed})")
        if not hasattr(self, "initial_bids_tokens") or self.initial_bids_tokens is None:
            self.initial_bids_tokens = {}
        used = {t["identifier"]["id"] for bid in submitted for t in bid.get("tenderers", [])}
        # the other bidders first (e.g. the second stage of the competitive dialogue is for the different firms)
        templates = sorted(self.get_default_bids(), key=lambda b: b["tenderers"][0]["identifier"]["id"] in used)
        for i in range(missing):
            bid_data = deepcopy(templates[i % len(templates)])
            bid_data.pop("lotValues", None)
            bid_data.pop("items", None)
            lot_value = next(
                (lot["value"] for lot in tender.get("lots", []) if lot["id"] in lot_ids and "value" in lot),
                tender.get("value"),
            )
            if lot_value and "amount" in bid_data.get("value", {}):
                # the bid in the currency of the tender, not more than the value of the lot
                bid_data["value"].update(
                    currency=lot_value["currency"],
                    valueAddedTaxIncluded=lot_value.get("valueAddedTaxIncluded", True),
                    amount=min(bid_data["value"]["amount"], lot_value["amount"]),
                )
            if tender.get("features") and self.bids_have_parameters:
                # the bidder chooses the values of the features of the tender
                bid_data["parameters"] = [
                    {"code": feature["code"], "value": feature["enum"][0]["value"]} for feature in tender["features"]
                ]
            # (create_bid responds to the criteria of the tender and submits the bid)
            bid, token = self.create_bid(self.tender_id, bid_data)
            self.initial_bids_tokens[bid["id"]] = token

    def pass_active_auction(self, tender):
        # the auction starts at its planned time and reports the bids as they are
        lots = [lot for lot in tender.get("lots", []) if lot.get("status", "active") == "active"]
        starts = [
            parse_date(obj["auctionPeriod"]["startDate"])
            for obj in (lots or [tender])
            if obj.get("auctionPeriod", {}).get("startDate") and not obj["auctionPeriod"].get("endDate")
        ]
        if starts:
            self.travel_to_tender_date(tender, max(starts) + timedelta(seconds=1))
        with change_auth(self.app, ("Basic", ("auction", ""))):
            response = self.app.get(f"/tenders/{self.tender_id}/auction")
            auction = response.json["data"]
            if lots:
                for lot in lots:
                    if lot.get("auctionPeriod", {}).get("endDate"):
                        continue
                    bids = [
                        {
                            "id": bid["id"],
                            "lotValues": [
                                {
                                    "relatedLot": lot_value["relatedLot"],
                                    "value": self.auction_bid_value(lot_value["value"]),
                                }
                                for lot_value in bid.get("lotValues", [])
                            ],
                        }
                        for bid in auction.get("bids", [])
                    ]
                    self.app.post_json(f"/tenders/{self.tender_id}/auction/{lot['id']}", {"data": {"bids": bids}})
            else:
                bids = [
                    {"id": bid["id"], "value": self.auction_bid_value(bid["value"])}
                    for bid in auction.get("bids", [])
                    if "value" in bid
                ]
                self.app.post_json(f"/tenders/{self.tender_id}/auction", {"data": {"bids": bids}})

    def auction_bid_value(self, value):
        """the value of the bid the auction reports (the fields the auction results of the procedure have)"""
        return value

    def pass_active_qualification(self, tender):
        # the owner awards the bidders the qualification offers (the pending awards)
        for award in tender.get("awards", []):
            if award["status"] != "pending":
                continue
            if not any(d.get("documentType") == "notice" for d in award.get("documents", [])):
                # (the award the test has signed already)
                self.add_sign_doc(self.tender_id, self.tender_token, docs_url=f"/awards/{award['id']}/documents")
            url = f"/tenders/{self.tender_id}/awards/{award['id']}?acc_token={self.tender_token}"
            response = self.app.patch_json(
                url, {"data": {"status": "active", "qualified": True, "eligible": True}}, expect_errors=True
            )
            if response.status_int == 422 and any(e.get("name") == "eligible" for e in response.json["errors"]):
                # the procedures without the eligibility
                response = self.app.patch_json(url, {"data": {"status": "active", "qualified": True}})
            self.assertEqual(response.status, "200 OK", response.json)
        self.check_chronograph()

    def pass_active_awarded(self, tender):
        # the complaint periods of the awards end, the owner and the winners sign the contracts
        ends = [
            parse_date(award["complaintPeriod"]["endDate"])
            for award in tender.get("awards", [])
            if award["status"] == "active" and award.get("complaintPeriod", {}).get("endDate")
        ]
        if ends:
            self.travel_to_tender_date(tender, max(ends) + timedelta(seconds=1))
            self.check_chronograph()
        self.review_award_complaints()
        # pylint: disable-next=import-outside-toplevel, cyclic-import
        from openprocurement.tender.core.tests.utils import activate_contract

        awards = {award["id"]: award for award in tender.get("awards", [])}
        tender = self.mongodb.tenders.get(self.tender_id)
        # the token of the winner (the bids created by the tests themselves: the token of the bid)
        bid_tokens = {bid["id"]: bid.get("owner_token") for bid in tender.get("bids", [])}
        bid_tokens.update(getattr(self, "initial_bids_tokens", None) or {})
        for contract in tender.get("contracts", []):
            if contract["status"] != "pending":
                continue
            bid_token = bid_tokens[awards[contract["awardID"]]["bid_id"]]
            activate_contract(self, self.tender_id, contract["id"], self.tender_token, bid_token)
        self.check_chronograph()

    def review_complaints(self, complaints_url, complaints):
        """
        The blocking complaints are reviewed: the reviewer declines (stops) the complaints,
        the owner answers the claims
        """
        for complaint in complaints:
            url = f"{complaints_url}/{complaint['id']}"
            status = complaint["status"]
            if complaint.get("type", "complaint") == "claim":
                if status == "claim":
                    response = self.app.patch_json(
                        f"{url}?acc_token={self.tender_token}",
                        {
                            "data": {
                                "status": "answered",
                                "resolutionType": "resolved",
                                "resolution": "resolution text " * 2,
                            }
                        },
                    )
                    self.assertEqual(response.status, "200 OK", response.json)
                continue
            with change_auth(self.app, ("Basic", ("reviewer", ""))):
                if status == "pending":
                    response = self.app.patch_json(
                        url,
                        {"data": {"status": "accepted", "reviewDate": get_now().isoformat(), "reviewPlace": "here"}},
                    )
                    self.assertEqual(response.status, "200 OK", response.json)
                    status = "accepted"
                if status == "accepted":
                    response = self.app.patch_json(url, {"data": {"status": "declined"}})
                    self.assertEqual(response.status, "200 OK", response.json)
                elif status == "stopping":
                    response = self.app.patch_json(
                        url, {"data": {"status": "stopped", "rejectReason": "tenderCancelled"}}
                    )
                    self.assertEqual(response.status, "200 OK", response.json)

    def reach_unsuccessful_status(self):
        """
        The tender becomes unsuccessful: the owner disqualifies all the bidders (the complaints are reviewed,
        the decisions made are cancelled), the stand-still and the complaint periods end
        """
        for _ in range(10):
            tender = self.mongodb.tenders.get(self.tender_id)
            status = tender["status"]
            if status == "unsuccessful":
                return self.get_tender()
            with change_auth(self.app, ("Basic", (tender["owner"], ""))):
                if status == "active.pre-qualification.stand-still":
                    # the decisions are fixed in the stand-still: the reviewer satisfies a complaint on them
                    # (the tender returns to the pre-qualification)
                    self.satisfy_complaint("qualifications", tender)
                elif status == "active.pre-qualification":
                    self.disqualify_bidders("qualifications", tender)
                    tender = self.mongodb.tenders.get(self.tender_id)
                    if tender["status"] == "active.pre-qualification":
                        self.pass_active_pre_qualification(tender)
                        tender = self.mongodb.tenders.get(self.tender_id)
                    self.travel_to_status_end(tender)
                elif status in ("active.qualification", "active.awarded"):
                    self.disqualify_bidders("awards", tender)
                    self.end_awards_complaint_periods()
                else:
                    self.fail(f"the tender can't become unsuccessful from {status} by the API")
                self.check_chronograph()
        self.fail("the tender doesn't become unsuccessful")

    def disqualify_bidders(self, collection, tender):
        """the owner disqualifies the bidders: cancels the decisions made, rejects the pending ones"""
        for obj in tender.get(collection, []):
            # the complaints block the decisions
            self.review_complaints(
                f"/tenders/{self.tender_id}/{collection}/{obj['id']}/complaints", obj.get("complaints", [])
            )
        for obj in tender.get(collection, []):
            if obj["status"] == "active":
                response = self.app.patch_json(
                    f"/tenders/{self.tender_id}/{collection}/{obj['id']}?acc_token={self.tender_token}",
                    {"data": {"status": "cancelled"}},
                )
                self.assertEqual(response.status, "200 OK", response.json)
        tender = self.mongodb.tenders.get(self.tender_id)
        for obj in tender.get(collection, []):
            if obj["status"] != "pending":
                continue
            self.add_sign_doc(self.tender_id, self.tender_token, docs_url=f"/{collection}/{obj['id']}/documents")
            url = f"/tenders/{self.tender_id}/{collection}/{obj['id']}?acc_token={self.tender_token}"
            data = self.get_rejection_data({"status": "unsuccessful", "qualified": False, "eligible": False})
            response = self.app.patch_json(url, {"data": data}, expect_errors=True)
            if response.status_int == 422 and any(e.get("name") == "eligible" for e in response.json["errors"]):
                # the procedures without the eligibility
                data.pop("eligible")
                response = self.app.patch_json(url, {"data": data})
            self.assertEqual(response.status, "200 OK", response.json)
        tender = self.mongodb.tenders.get(self.tender_id)
        for obj in tender.get(collection, []):
            for complaint in obj.get("complaints", []):
                if complaint["status"] == "satisfied":
                    # the owner has reconsidered the decision the complaint is satisfied on
                    response = self.app.patch_json(
                        f"/tenders/{self.tender_id}/{collection}/{obj['id']}/complaints/{complaint['id']}"
                        f"?acc_token={self.tender_token}",
                        {"data": {"status": "resolved", "tendererAction": "the decision is reconsidered"}},
                    )
                    self.assertEqual(response.status, "200 OK", response.json)

    def satisfy_complaint(self, collection, tender):
        """the reviewer satisfies a complaint on the decisions (the owner has to reconsider them)"""
        for obj in tender.get(collection, []):
            for complaint in obj.get("complaints", []):
                if complaint.get("type", "complaint") != "complaint" or complaint["status"] not in (
                    "pending",
                    "accepted",
                ):
                    continue
                url = f"/tenders/{self.tender_id}/{collection}/{obj['id']}/complaints/{complaint['id']}"
                with change_auth(self.app, ("Basic", ("reviewer", ""))):
                    if complaint["status"] == "pending":
                        response = self.app.patch_json(
                            url,
                            {
                                "data": {
                                    "status": "accepted",
                                    "reviewDate": get_now().isoformat(),
                                    "reviewPlace": "here",
                                }
                            },
                        )
                        self.assertEqual(response.status, "200 OK", response.json)
                    response = self.app.patch_json(url, {"data": {"status": "satisfied"}})
                    self.assertEqual(response.status, "200 OK", response.json)
                return
        self.fail(f"no complaint on the {collection} to satisfy")

    def review_award_complaints(self):
        """the complaints on the awards are reviewed (they block the contracts)"""
        tender = self.mongodb.tenders.get(self.tender_id)
        for award in tender.get("awards", []):
            self.review_complaints(
                f"/tenders/{self.tender_id}/awards/{award['id']}/complaints", award.get("complaints", [])
            )

    def get_tender(self, role="token"):
        with change_auth(self.app, ("Basic", (role, ""))):
            url = "/tenders/{}".format(self.tender_id)
            response = self.app.get(url)
            self.assertEqual(response.status, "200 OK")
            self.assertEqual(response.content_type, "application/json")
        return response

    def check_chronograph(self, data=None, status=200):
        with change_auth(self.app, ("Basic", ("chronograph", ""))):
            url = "/tenders/{}/chronograph".format(self.tender_id)
            data = data or {"data": {"id": self.tender_id}}
            try:
                response = self.app.patch_json(url, data, status=status)
            except AppError:
                # skip if there is no chronograph endpoint
                pass
            else:
                self.assertEqual(response.content_type, "application/json")
                return response

    def delete_tender(self):
        if self.tender_id:
            self.mongodb.tenders.delete(self.tender_id)

    def append_24hours_milestone(self, bid_id):
        """the owner sets the 24 hours milestone to the bid (to its pending qualification or award)"""
        tender = self.mongodb.tenders.get(self.tender_id)
        for resource, bid_key in (("qualifications", "bidID"), ("awards", "bid_id")):
            for item in tender.get(resource, []):
                if item[bid_key] == bid_id and item["status"] == "pending":
                    with change_auth(self.app, ("Basic", (tender["owner"], ""))):
                        response = self.app.post_json(
                            f"/tenders/{self.tender_id}/{resource}/{item['id']}/milestones"
                            f"?acc_token={tender['owner_token']}",
                            {"data": {"code": "24h", "description": "The documents of the bid are to be fixed"}},
                        )
                    self.assertEqual(response.status, "201 Created", response.json)
                    return
        self.fail(f"the bid {bid_id} has no pending qualification or award")

    def create_tender(self, config=None):
        data = deepcopy(self.initial_data)
        config = config if config else deepcopy(self.initial_config)
        response = self.app.post_json("/tenders", {"data": data, "config": config})
        tender = response.json["data"]
        self.tender_token = response.json["access"]["token"]
        self.tender_id = tender["id"]
        criteria = []
        if self.initial_criteria:
            set_tender_criteria(
                self.initial_criteria,
                tender.get("lots", []),
                tender.get("items", []),
            )
            self.set_criteria_evidences_doc(self.initial_criteria)
            response = self.app.post_json(
                "/tenders/{}/criteria?acc_token={}".format(self.tender_id, self.tender_token),
                {"data": self.initial_criteria},
            )
            criteria = response.json["data"]
        if self.guarantee_criterion:
            guarantee_criteria = deepcopy(getattr(self, "guarantee_criterion_data", test_contract_guarantee_criteria))
            set_tender_criteria(
                guarantee_criteria,
                tender.get("lots", []),
                tender.get("items", []),
            )
            self.set_criteria_evidences_doc(guarantee_criteria)
            self.app.post_json(
                "/tenders/{}/criteria?acc_token={}".format(self.tender_id, self.tender_token),
                {"data": guarantee_criteria},
                status=201,
            )

        if self.should_add_contract_proforma_doc:
            self.add_contract_proforma_doc(self.tender_id, self.tender_token)

        status = tender["status"]
        if self.initial_bids:
            self.initial_bids_tokens = {}
            response = self.set_status("active.tendering")
            # self.app.patch_json(f"/tenders/{self.tender_id}?acc_token={self.tender_token}", {"data": {}})
            status = response.json["data"]["status"]
            bids = []
            # the responses to the criteria of the tender (the criteria required to activate it included)
            response = self.app.get(f"/tenders/{self.tender_id}")
            rrs = set_bid_responses(response.json["data"].get("criteria", []))
            for bid in self.initial_bids:
                bid = bid.copy()
                set_bid_items(self, bid, tender["items"])
                if rrs:
                    bid["requirementResponses"] = rrs
                if hasattr(self, "initial_bid_status") and self.initial_bid_status:
                    bid["status"] = self.initial_bid_status
                bid, bid_token = self.create_bid(self.tender_id, bid)
                bid_id = bid["id"]
                bids.append(bid)
                self.initial_bids_tokens[bid_id] = bid_token
            self.initial_bids = bids
        if self.initial_status and self.initial_status != status:
            statuses = self.status_flow
            if (
                status in statuses
                and self.initial_status in statuses
                and statuses.index(self.initial_status) < statuses.index(status)
            ):
                # the tender with the bids has passed the initial status already
                return
            status = self.initial_status
            self.set_status(status)

    def create_agreement(self, agreement=None):
        if self.mongodb.agreements.get(self.agreement_id):
            self.delete_agreement()
        agreement = agreement or self.initial_agreement_data
        agreement.setdefault("_id", self.agreement_id)
        agreement["dateModified"] = get_now().isoformat()
        set_request_now()
        self.mongodb.agreements.save(agreement, insert=True)

    def delete_agreement(self):
        self.mongodb.agreements.delete(self.agreement_id)
