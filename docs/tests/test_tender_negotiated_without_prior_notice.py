import os
from copy import deepcopy
from datetime import timedelta

from openprocurement.tender.core.tests.utils import activate_contract
from openprocurement.tender.limited.tests.base import test_tender_negotiation_config
from openprocurement.tender.limited.tests.tender import BaseTenderWebTest
from tests.base.constants import AUCTIONS_URL, DOCS_URL
from tests.base.data import test_docs_lots, test_docs_tender_limited, test_docs_tenderer
from tests.base.test import DumpsWebTestApp, MockWebTestMixin
from tests.test_tender_config import TenderConfigCSVMixin

test_tender_standard_data = deepcopy(test_docs_tender_limited)
test_tender_standard_data["procurementMethodType"] = "negotiatedWithoutPriorNotice"
test_tender_standard_data["value"]["valueAddedTaxIncluded"] = False
test_tender_standard_data["procedure"] = {"accelerated": False}
test_tender_standard_data["causeDetails"] = {
    "code": "twiceUnsuccessful",
    "title": "Відкриті торги або торги з обмеженою участю було відмінено, у тому числі частково (за лотом), "
    "через неподання жодної тендерної пропозиції",
    "scheme": "LAW4888",
}

test_lots = deepcopy(test_docs_lots)
for lot in test_lots:
    lot["value"] = {"amount": 250000, "currency": "UAH", "valueAddedTaxIncluded": False}

LOT_1_ID = "1" * 32
test_tender_standard_data["lots"] = [{**test_lots[0], "id": LOT_1_ID}]
for item in test_tender_standard_data["items"]:
    item["relatedLot"] = LOT_1_ID

test_tender_accelerated_data = deepcopy(test_tender_standard_data)
test_tender_accelerated_data["procedure"] = {"accelerated": True}
test_tender_accelerated_data["causeDetails"] = {
    "code": "urgentNecessity",
    "title": "Це критично необхідно, якщо з причин надзвичайної невідкладності, зумовленої непередбачуваними для "
    "замовника обставинами, строки для проведення відкритих торгів або торгів з обмеженою участю, або конкурентної "
    "процедури з переговорами не можуть бути дотримані.",
    "scheme": "LAW4888",
}

test_tender_standard_config = deepcopy(test_tender_negotiation_config)
test_tender_standard_config["hasAwardingOrder"] = False
test_tender_standard_config["awardComplainDuration"] = 10

test_tender_accelerated_config = deepcopy(test_tender_standard_config)
test_tender_accelerated_config["awardComplainDuration"] = 5

test_tenderer2 = deepcopy(test_docs_tenderer)
test_tenderer2["name"] = "ТОВ «Шкільне харчування»"
test_tenderer2["identifier"]["id"] = "00137257"
test_tenderer2["identifier"]["legalName"] = "Товариство з обмеженою відповідальністю «Шкільне харчування»"

test_tenderer3 = deepcopy(test_docs_tenderer)
test_tenderer3["name"] = "ФОП Петренко"
test_tenderer3["identifier"]["id"] = "00137258"
test_tenderer3["identifier"]["legalName"] = "Фізична особа - підприємець Петренко Петро Петрович"

BASE_DIR = "docs/source/tendering/negotiatedwithoutpriornotice/"
STANDARD_TARGET_DIR = BASE_DIR + "http/standard/"
STANDARD_TARGET_CSV_DIR = BASE_DIR + "csv/standard/"
ACCELERATED_TARGET_DIR = BASE_DIR + "http/accelerated/"
ACCELERATED_TARGET_CSV_DIR = BASE_DIR + "csv/accelerated/"


class TenderNegotiatedWithoutPriorNoticeBaseTest(BaseTenderWebTest, MockWebTestMixin, TenderConfigCSVMixin):
    AppClass = DumpsWebTestApp

    relative_to = os.path.dirname(__file__)
    docservice_url = DOCS_URL
    auctions_url = AUCTIONS_URL

    def setUp(self):
        self.setUpMock()
        super().setUp()

    def tearDown(self):
        super().tearDown()
        self.tearDownMock()

    def award_data(self, supplier, amount, lot_id=None):
        data = {
            "suppliers": [supplier],
            "value": {"amount": amount, "currency": "UAH", "valueAddedTaxIncluded": False},
        }
        if lot_id:
            data["lotID"] = lot_id
        return data

    def end_award_complaint_periods(self):
        tender = self.mongodb.tenders.get(self.tender_id)
        for award in tender["awards"]:
            if award.get("complaintPeriod"):
                award["complaintPeriod"]["endDate"] = award["complaintPeriod"]["startDate"]
        self.mongodb.tenders.save(tender)


class TenderNegotiatedWithoutPriorNoticeStandardResourceTest(TenderNegotiatedWithoutPriorNoticeBaseTest):
    initial_data = test_tender_standard_data
    initial_config = test_tender_standard_config

    def test_docs_config_csv(self):
        self.write_config_pmt_csv(
            pmt="negotiatedWithoutPriorNotice.standard",
            file_path=STANDARD_TARGET_CSV_DIR + "config.csv",
        )

    def test_docs_allowed_kind_csv(self):
        self.write_allowed_kind_csv(
            pmt="negotiatedWithoutPriorNotice",
            file_path=STANDARD_TARGET_CSV_DIR + "kind.csv",
        )

    def test_docs(self):
        request_path = "/tenders?opt_pretty=1"

        self.app.authorization = ("Basic", ("broker", ""))

        data = deepcopy(test_tender_standard_data)
        del data["procedure"]
        with open(STANDARD_TARGET_DIR + "tender-post-without-procedure.http", "w") as self.app.file_obj:
            self.app.post_json(
                "/tenders?opt_pretty=1", {"data": data, "config": test_tender_standard_config}, status=422
            )

        data["procedure"] = {"accelerated": "no"}
        with open(STANDARD_TARGET_DIR + "tender-post-invalid-procedure.http", "w") as self.app.file_obj:
            self.app.post_json(
                "/tenders?opt_pretty=1", {"data": data, "config": test_tender_standard_config}, status=422
            )

        with open(STANDARD_TARGET_DIR + "tender-post-invalid-config.http", "w") as self.app.file_obj:
            self.app.post_json(
                "/tenders?opt_pretty=1",
                {"data": test_tender_standard_data, "config": test_tender_accelerated_config},
                status=422,
            )

        with open(STANDARD_TARGET_DIR + "tender-post-attempt-json-data.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/tenders?opt_pretty=1", {"data": test_tender_standard_data, "config": test_tender_standard_config}
            )
            self.assertEqual(response.status, "201 Created")

        tender = response.json["data"]
        owner_token = response.json["access"]["token"]
        self.tender_id = tender["id"]

        with open(STANDARD_TARGET_DIR + "blank-tender-view.http", "w") as self.app.file_obj:
            response = self.app.get(f"/tenders/{self.tender_id}")
            self.assertEqual(response.status, "200 OK")

        with open(STANDARD_TARGET_DIR + "patch-procedure.http", "w") as self.app.file_obj:
            self.app.patch_json(
                f"/tenders/{self.tender_id}?acc_token={owner_token}",
                {"data": {"procedure": {"accelerated": True}}},
                status=422,
            )

        with open(STANDARD_TARGET_DIR + "tender-listing-no-auth.http", "w") as self.app.file_obj:
            self.app.authorization = None
            response = self.app.get(request_path)
            self.assertEqual(response.status, "200 OK")

        self.app.authorization = ("Basic", ("broker", ""))

        lot_1 = LOT_1_ID
        with open(STANDARD_TARGET_DIR + "tender-add-lot-2.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                f"/tenders/{self.tender_id}/lots?acc_token={owner_token}", {"data": test_lots[1]}
            )
            self.assertEqual(response.status, "201 Created")
        lot_2 = response.json["data"]["id"]

        tender_url = f"/tenders/{self.tender_id}?acc_token={owner_token}"
        with open(STANDARD_TARGET_DIR + "tender-activating.http", "w") as self.app.file_obj:
            self.app.patch_json(tender_url, {"data": {"status": "active.awarded"}}, status=403)

        awards = {}
        for name, supplier, amount, lot_id in (
            ("lot-1-winner", test_docs_tenderer, 240000, lot_1),
            ("lot-1-other", test_tenderer2, 245000, lot_1),
            ("lot-2-winner", test_docs_tenderer, 230000, lot_2),
            ("lot-2-other", test_tenderer3, 235000, lot_2),
        ):
            with open(STANDARD_TARGET_DIR + f"create-award-{name}.http", "w") as self.app.file_obj:
                response = self.app.post_json(
                    f"/tenders/{self.tender_id}/awards?acc_token={owner_token}",
                    {"data": self.award_data(supplier, amount, lot_id)},
                )
                self.assertEqual(response.status, "201 Created")
            awards[name] = response.json["data"]["id"]

        with open(STANDARD_TARGET_DIR + "awards-listing.http", "w") as self.app.file_obj:
            self.app.get(f"/tenders/{self.tender_id}/awards")

        response = self.app.post_json(
            f"/tenders/{self.tender_id}/awards?acc_token={owner_token}",
            {"data": self.award_data(test_tenderer3, 236000, lot_1)},
        )
        with open(STANDARD_TARGET_DIR + "delete-award.http", "w") as self.app.file_obj:
            response = self.app.delete(
                f"/tenders/{self.tender_id}/awards/{response.json['data']['id']}?acc_token={owner_token}"
            )
            self.assertEqual(response.status, "200 OK")

        with open(STANDARD_TARGET_DIR + "tender-patch-with-pending-awards.http", "w") as self.app.file_obj:
            response = self.app.patch_json(tender_url, {"data": {"description": "Закупівля шкільного харчування"}})
            self.assertEqual(response.status, "200 OK")

        award_url = f"/tenders/{self.tender_id}/awards/{awards['lot-1-winner']}?acc_token={owner_token}"
        award_docs_url = f"/awards/{awards['lot-1-winner']}/documents"

        winner_data = {"status": "active", "qualified": True, "description": "Найвигідніша пропозиція"}
        with open(STANDARD_TARGET_DIR + "award-notice-document-required.http", "w") as self.app.file_obj:
            self.app.patch_json(award_url, {"data": winner_data}, status=422)

        self.tick()
        with open(STANDARD_TARGET_DIR + "award-add-notice-document.http", "w") as self.app.file_obj:
            response = self.add_sign_doc(self.tender_id, owner_token, docs_url=award_docs_url)
        notice_id = response.json["data"]["id"]

        self.tick()
        with open(STANDARD_TARGET_DIR + "tender-patch-after-award-sign.http", "w") as self.app.file_obj:
            response = self.app.patch_json(tender_url, {"data": {"description": "Закупівля гарячого харчування"}})
            self.assertEqual(response.status, "200 OK")

        with open(STANDARD_TARGET_DIR + "award-notice-signed-before-changes.http", "w") as self.app.file_obj:
            self.app.patch_json(award_url, {"data": winner_data}, status=422)

        self.tick()
        with open(STANDARD_TARGET_DIR + "award-sign-again.http", "w") as self.app.file_obj:
            self.add_sign_doc(self.tender_id, owner_token, docs_url=award_docs_url, doc_id=notice_id)

        with open(STANDARD_TARGET_DIR + "confirm-winner.http", "w") as self.app.file_obj:
            response = self.app.patch_json(award_url, {"data": winner_data})
            self.assertEqual(response.status, "200 OK")

        with open(STANDARD_TARGET_DIR + "tender-patch-with-active-award.http", "w") as self.app.file_obj:
            self.app.patch_json(tender_url, {"data": {"description": "Закупівля харчування"}}, status=403)

        with open(STANDARD_TARGET_DIR + "tender-activating-lot-without-winner.http", "w") as self.app.file_obj:
            self.app.patch_json(tender_url, {"data": {"status": "active.awarded"}}, status=403)

        self.tick()
        self.add_sign_doc(self.tender_id, owner_token, docs_url=f"/awards/{awards['lot-2-winner']}/documents")
        with open(STANDARD_TARGET_DIR + "confirm-winner-lot-2.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                f"/tenders/{self.tender_id}/awards/{awards['lot-2-winner']}?acc_token={owner_token}",
                {"data": winner_data},
            )
            self.assertEqual(response.status, "200 OK")

        with open(STANDARD_TARGET_DIR + "tender-activate.http", "w") as self.app.file_obj:
            response = self.app.patch_json(tender_url, {"data": {"status": "active.awarded"}})
            self.assertEqual(response.status, "200 OK")

        with open(STANDARD_TARGET_DIR + "tender-active-awarded.http", "w") as self.app.file_obj:
            response = self.app.get(f"/tenders/{self.tender_id}")
            self.assertEqual(response.json["data"]["status"], "active.awarded")

        with open(STANDARD_TARGET_DIR + "active-tender-listing-no-auth.http", "w") as self.app.file_obj:
            self.app.authorization = None
            response = self.app.get(request_path + "&opt_fields=procedure")
            self.assertEqual(response.status, "200 OK")

        self.app.authorization = ("Basic", ("broker", ""))

        with open(STANDARD_TARGET_DIR + "create-award-after-publication.http", "w") as self.app.file_obj:
            self.app.post_json(
                f"/tenders/{self.tender_id}/awards?acc_token={owner_token}",
                {"data": self.award_data(test_tenderer3, 244000, lot_1)},
                status=403,
            )

        self.tick()
        self.add_sign_doc(self.tender_id, owner_token, docs_url=f"/awards/{awards['lot-1-other']}/documents")
        with open(STANDARD_TARGET_DIR + "confirm-second-winner.http", "w") as self.app.file_obj:
            self.app.patch_json(
                f"/tenders/{self.tender_id}/awards/{awards['lot-1-other']}?acc_token={owner_token}",
                {"data": winner_data},
                status=422,
            )

        with open(STANDARD_TARGET_DIR + "award-cancel-winner.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                f"/tenders/{self.tender_id}/awards/{awards['lot-2-winner']}?acc_token={owner_token}",
                {"data": {"status": "cancelled"}},
            )
            self.assertEqual(response.status, "200 OK")

        with open(STANDARD_TARGET_DIR + "contracts-after-cancel.http", "w") as self.app.file_obj:
            self.app.get(f"/tenders/{self.tender_id}/contracts")

        self.tick()
        self.add_sign_doc(self.tender_id, owner_token, docs_url=f"/awards/{awards['lot-2-other']}/documents")
        with open(STANDARD_TARGET_DIR + "confirm-new-winner.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                f"/tenders/{self.tender_id}/awards/{awards['lot-2-other']}?acc_token={owner_token}",
                {"data": {**winner_data, "description": "Найвигідніша з решти пропозицій"}},
            )
            self.assertEqual(response.status, "200 OK")

        self.end_award_complaint_periods()
        for contract in self.app.get(f"/tenders/{self.tender_id}/contracts").json["data"]:
            if contract["status"] == "pending":
                activate_contract(self, self.tender_id, contract["id"], owner_token, owner_token)

        with open(STANDARD_TARGET_DIR + "tender-complete.http", "w") as self.app.file_obj:
            response = self.app.get(f"/tenders/{self.tender_id}")
            self.assertEqual(response.json["data"]["status"], "complete")

        data = deepcopy(test_tender_standard_data)
        del data["lots"]
        for item in data["items"]:
            del item["relatedLot"]
        response = self.app.post_json("/tenders", {"data": data, "config": test_tender_standard_config})
        tender_id, token = response.json["data"]["id"], response.json["access"]["token"]
        with open(STANDARD_TARGET_DIR + "tender-activating-without-lots.http", "w") as self.app.file_obj:
            self.app.patch_json(
                f"/tenders/{tender_id}?acc_token={token}", {"data": {"status": "active.awarded"}}, status=422
            )

    def test_docs_cancellation(self):
        self.app.authorization = ("Basic", ("broker", ""))

        response = self.app.post_json(
            "/tenders", {"data": test_tender_standard_data, "config": test_tender_standard_config}
        )
        self.tender_id = response.json["data"]["id"]
        owner_token = response.json["access"]["token"]
        response = self.app.post_json(
            f"/tenders/{self.tender_id}/awards?acc_token={owner_token}",
            {"data": self.award_data(test_docs_tenderer, 240000, LOT_1_ID)},
        )
        award_id = response.json["data"]["id"]
        self.tick()
        self.add_sign_doc(self.tender_id, owner_token, docs_url=f"/awards/{award_id}/documents")
        self.app.patch_json(
            f"/tenders/{self.tender_id}/awards/{award_id}?acc_token={owner_token}",
            {"data": {"status": "active", "qualified": True, "description": "Найвигідніша пропозиція"}},
        )
        self.app.patch_json(
            f"/tenders/{self.tender_id}?acc_token={owner_token}", {"data": {"status": "active.awarded"}}
        )

        with open(STANDARD_TARGET_DIR + "prepare-cancellation-invalid-reason.http", "w") as self.app.file_obj:
            self.app.post_json(
                f"/tenders/{self.tender_id}/cancellations?acc_token={owner_token}",
                {"data": {"reason": "cancellation reason", "reasonType": "forceMajeure"}},
                status=422,
            )

        with open(STANDARD_TARGET_DIR + "prepare-cancellation.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                f"/tenders/{self.tender_id}/cancellations?acc_token={owner_token}",
                {"data": {"reason": "cancellation reason", "reasonType": "noDemand"}},
            )
            self.assertEqual(response.status, "201 Created")

        cancellation_id = response.json["data"]["id"]
        cancellation_url = f"/tenders/{self.tender_id}/cancellations/{cancellation_id}?acc_token={owner_token}"

        with open(STANDARD_TARGET_DIR + "update-cancellation-reasonType.http", "w") as self.app.file_obj:
            response = self.app.patch_json(cancellation_url, {"data": {"reasonType": "dateViolation"}})
            self.assertEqual(response.status, "200 OK")

        with open(STANDARD_TARGET_DIR + "upload-cancellation-doc.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                f"/tenders/{self.tender_id}/cancellations/{cancellation_id}/documents?acc_token={owner_token}",
                {
                    "data": {
                        "title": "Notice.pdf",
                        "url": self.generate_docservice_url(),
                        "hash": "md5:" + "0" * 32,
                        "format": "application/pdf",
                    }
                },
            )
            self.assertEqual(response.status, "201 Created")

        with open(STANDARD_TARGET_DIR + "cancellation-sign-doc-is-required.http", "w") as self.app.file_obj:
            self.app.patch_json(cancellation_url, {"data": {"status": "pending"}}, status=422)

        with open(STANDARD_TARGET_DIR + "upload-cancellation-report-doc.http", "w") as self.app.file_obj:
            self.add_sign_doc(
                self.tender_id,
                owner_token,
                docs_url=f"/cancellations/{cancellation_id}/documents",
                document_type="cancellationReport",
            )

        with open(STANDARD_TARGET_DIR + "pending-cancellation.http", "w") as self.app.file_obj:
            response = self.app.patch_json(cancellation_url, {"data": {"status": "pending"}})
            self.assertEqual(response.status, "200 OK")

        self.tick(delta=timedelta(days=11))
        self.check_chronograph()

        with open(STANDARD_TARGET_DIR + "active-cancellation.http", "w") as self.app.file_obj:
            response = self.app.get(cancellation_url)
            self.assertEqual(response.json["data"]["status"], "active")

        with open(STANDARD_TARGET_DIR + "tender-cancelled.http", "w") as self.app.file_obj:
            response = self.app.get(f"/tenders/{self.tender_id}")
            self.assertEqual(response.json["data"]["status"], "cancelled")


class TenderNegotiatedWithoutPriorNoticeAcceleratedResourceTest(TenderNegotiatedWithoutPriorNoticeBaseTest):
    initial_data = test_tender_accelerated_data
    initial_config = test_tender_accelerated_config

    def test_docs_config_csv(self):
        self.write_config_pmt_csv(
            pmt="negotiatedWithoutPriorNotice.accelerated",
            file_path=ACCELERATED_TARGET_CSV_DIR + "config.csv",
        )

    def test_docs_allowed_kind_csv(self):
        self.write_allowed_kind_csv(
            pmt="negotiatedWithoutPriorNotice",
            file_path=ACCELERATED_TARGET_CSV_DIR + "kind.csv",
        )

    def test_docs(self):
        self.app.authorization = ("Basic", ("broker", ""))

        with open(ACCELERATED_TARGET_DIR + "tender-post-invalid-config.http", "w") as self.app.file_obj:
            self.app.post_json(
                "/tenders?opt_pretty=1",
                {"data": test_tender_accelerated_data, "config": test_tender_standard_config},
                status=422,
            )

        data = deepcopy(test_tender_accelerated_data)
        data["procedure"] = {"accelerated": False}
        with open(ACCELERATED_TARGET_DIR + "tender-post-invalid-cause.http", "w") as self.app.file_obj:
            self.app.post_json(
                "/tenders?opt_pretty=1", {"data": data, "config": test_tender_standard_config}, status=422
            )

        with open(ACCELERATED_TARGET_DIR + "tender-post-attempt-json-data.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                "/tenders?opt_pretty=1",
                {"data": test_tender_accelerated_data, "config": test_tender_accelerated_config},
            )
            self.assertEqual(response.status, "201 Created")

        owner_token = response.json["access"]["token"]
        self.tender_id = response.json["data"]["id"]

        with open(ACCELERATED_TARGET_DIR + "create-award.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                f"/tenders/{self.tender_id}/awards?acc_token={owner_token}",
                {"data": self.award_data(test_docs_tenderer, 240000, LOT_1_ID)},
            )
            self.assertEqual(response.status, "201 Created")
        winner_id = response.json["data"]["id"]

        with open(ACCELERATED_TARGET_DIR + "create-award-2.http", "w") as self.app.file_obj:
            response = self.app.post_json(
                f"/tenders/{self.tender_id}/awards?acc_token={owner_token}",
                {"data": self.award_data(test_tenderer2, 245000, LOT_1_ID)},
            )
            self.assertEqual(response.status, "201 Created")
        other_id = response.json["data"]["id"]

        self.tick()
        with open(ACCELERATED_TARGET_DIR + "award-add-notice-document.http", "w") as self.app.file_obj:
            self.add_sign_doc(self.tender_id, owner_token, docs_url=f"/awards/{winner_id}/documents")

        with open(ACCELERATED_TARGET_DIR + "confirm-winner.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                f"/tenders/{self.tender_id}/awards/{winner_id}?acc_token={owner_token}",
                {"data": {"status": "active", "qualified": True, "description": "Найвигідніша пропозиція"}},
            )
            self.assertEqual(response.status, "200 OK")

        with open(ACCELERATED_TARGET_DIR + "tender-activate.http", "w") as self.app.file_obj:
            response = self.app.patch_json(
                f"/tenders/{self.tender_id}?acc_token={owner_token}", {"data": {"status": "active.awarded"}}
            )
            self.assertEqual(response.json["data"]["status"], "active.awarded")

        with open(ACCELERATED_TARGET_DIR + "awards-listing.http", "w") as self.app.file_obj:
            response = self.app.get(f"/tenders/{self.tender_id}/awards")
            self.assertEqual([award["status"] for award in response.json["data"]], ["active", "pending"])
            self.assertEqual(response.json["data"][1]["id"], other_id)

        self.end_award_complaint_periods()
        contract_id = self.app.get(f"/tenders/{self.tender_id}/contracts").json["data"][0]["id"]
        activate_contract(self, self.tender_id, contract_id, owner_token, owner_token)

        with open(ACCELERATED_TARGET_DIR + "tender-complete.http", "w") as self.app.file_obj:
            response = self.app.get(f"/tenders/{self.tender_id}")
            self.assertEqual(response.json["data"]["status"], "complete")
