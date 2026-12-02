import unittest
from copy import deepcopy
from datetime import timedelta
from unittest import mock

from openprocurement.api.constants import RATIONALE_TYPES_DECREE_1178
from openprocurement.api.tests.base import snitch
from openprocurement.api.utils import get_now
from openprocurement.tender.core.tests.utils import activate_contract
from openprocurement.tender.limited.tests.base import (
    BaseTenderWebTest,
    test_lots,
    test_tender_negotiation_config,
    test_tender_negotiation_data,
)
from openprocurement.tender.open.tests.below_threshold.base import (
    test_tender_below_draft_complaint,
    test_tender_below_supplier,
)
from openprocurement.tender.limited.tests.tender_blanks import tender_items_related_product
from openprocurement.tender.limited.procedure.state.tender_details import (
    NegotiatedWithoutPriorNoticeTenderDetailsState,
)
from openprocurement.tender.open.tests.below_threshold.tender_blanks import validate_procurement_entity_kind

test_tender_negotiated_without_prior_notice_data = deepcopy(test_tender_negotiation_data)
test_tender_negotiated_without_prior_notice_data["procurementMethodType"] = "negotiatedWithoutPriorNotice"
test_tender_negotiated_without_prior_notice_data["procedure"] = {"accelerated": False}
test_tender_negotiated_without_prior_notice_data["causeDetails"] = {
    "code": "twiceUnsuccessful",
    "title": "chupacabra",
    "scheme": "LAW4888",
}
test_tender_negotiated_without_prior_notice_data["lots"] = [{**deepcopy(test_lots[0]), "id": "c" * 32}]
for item in test_tender_negotiated_without_prior_notice_data["items"]:
    item["relatedLot"] = "c" * 32

test_tender_negotiated_without_prior_notice_config = deepcopy(test_tender_negotiation_config)
test_tender_negotiated_without_prior_notice_config["hasAwardingOrder"] = False
test_tender_negotiated_without_prior_notice_config["awardComplainDuration"] = 10

test_other_supplier = deepcopy(test_tender_below_supplier)
test_other_supplier["identifier"]["id"] = "00037257"
test_other_supplier["name"] = "Інший учасник переговорів"


class BaseNegotiatedWithoutPriorNoticeWebTest(BaseTenderWebTest):
    initial_data = test_tender_negotiated_without_prior_notice_data
    initial_config = test_tender_negotiated_without_prior_notice_config
    initial_status = "draft"

    def setUp(self):
        super().setUp()
        self.create_tender()

    def tender_url(self, path=""):
        return f"/tenders/{self.tender_id}{path}?acc_token={self.tender_token}"

    def create_award(self, supplier=None, lot_id=None, status=201):
        data = {
            "suppliers": [supplier or test_tender_below_supplier],
            "value": {"amount": 469, "currency": "UAH", "valueAddedTaxIncluded": False},
        }
        data["lotID"] = lot_id or self.initial_data["lots"][0]["id"]
        response = self.app.post_json(self.tender_url("/awards"), {"data": data}, status=status)
        return response.json["data"] if status == 201 else response

    def patch_award(self, award_id, data, status=200):
        return self.app.patch_json(self.tender_url(f"/awards/{award_id}"), {"data": data}, status=status)

    def activate_award(self, award_id, status=200, sign=True):
        if sign:
            self.add_sign_doc(self.tender_id, self.tender_token, docs_url=f"/awards/{award_id}/documents")
        return self.patch_award(
            award_id,
            {"status": "active", "qualified": True, "description": "the best offer"},
            status=status,
        )

    def publish(self, award_id):
        notice = self.add_sign_doc(self.tender_id, self.tender_token).json["data"]
        response = self.activate_award(award_id)
        self.assertEqual(response.json["data"]["status"], "active")
        return notice

    def get_tender(self):
        return self.app.get(f"/tenders/{self.tender_id}").json["data"]

    def end_award_complaint_periods(self):
        tender = self.mongodb.tenders.get(self.tender_id)
        for award in tender["awards"]:
            if award.get("complaintPeriod"):
                award["complaintPeriod"]["endDate"] = award["complaintPeriod"]["startDate"]
        self.mongodb.tenders.save(tender)


class NegotiatedWithoutPriorNoticeTenderTest(BaseNegotiatedWithoutPriorNoticeWebTest):
    allowed_proc_entity_kinds = ("authority", "general", "special", "defense")

    test_validate_procurement_entity_kind = snitch(validate_procurement_entity_kind)

    def test_create_tender(self):
        tender = self.get_tender()
        self.assertEqual(tender["status"], "draft")
        self.assertEqual(tender["procurementMethodType"], "negotiatedWithoutPriorNotice")
        self.assertEqual(tender["procurementMethod"], "limited")
        self.assertEqual(
            tender["causeDetails"],
            {
                "code": "twiceUnsuccessful",
                "title": "chupacabra",
                "title_en": "Open bidding or bidding with limited participation was cancelled, including partially "
                "(by lot), due to failure to submit any tender offer",
                "scheme": "LAW4888",
                "legislation": [
                    {
                        "version": "2026-05-27",
                        "scheme": "LAW4888",
                        "identifier": {
                            "id": "4888-IX",
                            "legalName": 'Закон України "Про публічні закупівлі"',
                            "legalName_en": 'Law of Ukraine "On Public Procurement"',
                            "uri": "https://zakon.rada.gov.ua/laws/show/4888-20#n1499",
                        },
                        "type": "NATIONAL_LEGISLATION",
                        "article": "Пункт 1 частини 1 статті 51",
                        "article_en": "Clause 1 part 1 article 51",
                    }
                ],
            },
        )
        self.assertEqual(tender["procedure"], {"accelerated": False})

    def test_create_tender_invalid_procedure(self):
        data = deepcopy(self.initial_data)
        del data["procedure"]
        response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
        self.assertEqual(
            response.json["errors"],
            [{"location": "body", "name": "procedure", "description": ["This field is required."]}],
        )

        for procedure, name, description in (
            ("yes", "procedure", "'yes' is not of type 'object'"),
            ({}, "procedure", "'accelerated' is a required property"),
            ({"accelerated": "yes"}, "procedure.accelerated", "'yes' is not of type 'boolean'"),
        ):
            data["procedure"] = procedure
            response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
            self.assertEqual(response.json["errors"], [{"location": "body", "name": name, "description": description}])

        response = self.app.patch_json(self.tender_url(), {"data": {"procedure": {"accelerated": True}}}, status=422)
        self.assertEqual(
            response.json["errors"], [{"location": "body", "name": "procedure", "description": "Rogue field"}]
        )

    def test_create_tender_accelerated(self):
        data = deepcopy(self.initial_data)
        data["procedure"] = {"accelerated": True}
        response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
        self.assertEqual(
            response.json["errors"],
            [
                {
                    "location": "body",
                    "name": "config.awardComplainDuration",
                    "description": "10 is not one of [5]",
                }
            ],
        )

        config = deepcopy(self.initial_config)
        config["awardComplainDuration"] = 5
        response = self.app.post_json("/tenders", {"data": self.initial_data, "config": config}, status=422)
        self.assertEqual(response.json["errors"][0]["description"], "5 is not one of [10]")

        data["causeDetails"]["code"] = "urgentNecessity"
        response = self.app.post_json("/tenders", {"data": data, "config": config})
        self.assertEqual(response.json["data"]["procedure"], {"accelerated": True})
        self.assertEqual(response.json["config"]["awardComplainDuration"], 5)

        response = self.app.post_json(
            "/tenders",
            {"data": {**data, "procedure": {"accelerated": False}}, "config": self.initial_config},
            status=422,
        )
        self.assertEqual(
            response.json["errors"],
            [
                {
                    "location": "body",
                    "name": "causeDetails",
                    "description": {"code": ["Value is not allowed for procedure.accelerated False."]},
                }
            ],
        )

        response = self.app.patch_json(
            self.tender_url(),
            {"data": {"causeDetails": {"code": "urgentNecessity", "title": "chupacabra"}}},
            status=422,
        )
        self.assertEqual(response.json["errors"][0]["name"], "causeDetails")

    def test_cause_details_fields(self):
        data = deepcopy(self.initial_data)
        del data["causeDetails"]["title"]
        response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
        self.assertEqual(
            response.json["errors"],
            [{"location": "body", "name": "causeDetails", "description": {"title": ["This field is required."]}}],
        )

        data = deepcopy(self.initial_data)
        data["causeDetails"]["description"] = "chupacabra"
        response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
        self.assertEqual(
            response.json["errors"],
            [{"location": "body", "name": "causeDetails", "description": {"description": "Rogue field"}}],
        )

        data = deepcopy(self.initial_data)
        data["causeDetails"]["scheme"] = "LAW922"
        response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
        self.assertEqual(response.json["errors"][0]["name"], "causeDetails")

    def test_create_tender_before_law_4888(self):
        module = "openprocurement.tender.core.procedure.validation"
        with (
            mock.patch(f"{module}.LAW_4888_PROCUREMENT_METHOD_TYPES_ENABLED", ["negotiatedWithoutPriorNotice"]),
            mock.patch(f"{module}.LAW_4888_TENDERS_FROM", get_now() + timedelta(days=1)),
            mock.patch(f"{module}.SANDBOX_MODE", False),
        ):
            response = self.app.post_json(
                "/tenders", {"data": self.initial_data, "config": self.initial_config}, status=403
            )
        self.assertEqual(
            response.json["errors"][0]["description"],
            "Forbidden to create tender with procurementMethodType negotiatedWithoutPriorNotice",
        )

    def test_create_tender_invalid_config(self):
        config = deepcopy(self.initial_config)
        config["hasAwardingOrder"] = True
        response = self.app.post_json("/tenders", {"data": self.initial_data, "config": config}, status=422)
        self.assertEqual(response.json["errors"][0]["name"], "config.hasAwardingOrder")

        config = deepcopy(self.initial_config)
        config["awardComplainDuration"] = 3
        response = self.app.post_json("/tenders", {"data": self.initial_data, "config": config}, status=422)
        self.assertEqual(response.json["errors"][0]["name"], "config.awardComplainDuration")

    def test_create_tender_invalid_cause(self):
        data = deepcopy(self.initial_data)
        data["causeDetails"]["code"] = "tenderDecisionAppeal"
        response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
        self.assertEqual(response.json["errors"][0]["name"], "causeDetails")

        data = deepcopy(self.initial_data)
        data["cause"] = "twiceUnsuccessful"
        response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config}, status=422)
        self.assertEqual(response.json["errors"], [{"location": "body", "name": "cause", "description": "Rogue field"}])

    def test_lots_required(self):
        data = deepcopy(self.initial_data)
        items = data.pop("items")
        del data["lots"]
        response = self.app.post_json("/tenders", {"data": data, "config": self.initial_config})
        self.tender_id, self.tender_token = response.json["data"]["id"], response.json["access"]["token"]

        award = {
            "suppliers": [test_tender_below_supplier],
            "value": {"amount": 469, "currency": "UAH", "valueAddedTaxIncluded": False},
        }
        items_error = [{"location": "body", "name": "items", "description": ["This field is required."]}]
        response = self.app.post_json(self.tender_url("/awards"), {"data": award}, status=422)
        self.assertEqual(response.json["errors"], items_error)

        lot_id = self.app.post_json(self.tender_url("/lots"), {"data": deepcopy(test_lots[0])}).json["data"]["id"]
        award["lotID"] = lot_id
        response = self.app.post_json(self.tender_url("/awards"), {"data": award}, status=422)
        self.assertEqual(response.json["errors"], items_error)

        for item in items:
            del item["relatedLot"]
        self.app.patch_json(self.tender_url(), {"data": {"items": items}})
        response = self.app.post_json(self.tender_url("/awards"), {"data": award}, status=422)
        self.assertEqual(
            response.json["errors"],
            [{"location": "body", "name": "item.relatedLot", "description": "This field is required"}],
        )

        for item in items:
            item["relatedLot"] = lot_id
        self.app.patch_json(self.tender_url(), {"data": {"items": items}})
        self.create_award(lot_id=lot_id)

        with mock.patch.object(NegotiatedWithoutPriorNoticeTenderDetailsState, "on_activation") as on_activation:
            self.create_award(supplier=test_other_supplier, lot_id=lot_id)
        on_activation.assert_not_called()
        response = self.app.patch_json(self.tender_url(), {"data": {"items": items}}, status=403)
        self.assertEqual(
            response.json["errors"][0]["description"], "Can't update tender when there is at least one award."
        )

    def test_patch_tender_status_forbidden(self):
        for status in ("active", "active.awarded"):
            response = self.app.patch_json(self.tender_url(), {"data": {"status": status}}, status=422)
            self.assertEqual(response.json["errors"][0]["name"], "status")


class NegotiatedWithoutPriorNoticeAwardTest(BaseNegotiatedWithoutPriorNoticeWebTest):
    def test_awards_flow(self):
        winner = self.create_award()
        other = self.create_award(supplier=test_other_supplier)
        self.assertEqual(winner["status"], "pending")
        self.assertIn("period", winner)

        response = self.patch_award(other["id"], {"status": "considered", "description": "too expensive"}, status=403)
        self.assertEqual(
            response.json["errors"][0]["description"],
            "Can't update award status to considered in current (draft) tender status",
        )

        self.add_sign_doc(self.tender_id, self.tender_token, docs_url=f"/awards/{winner['id']}/documents")
        response = self.activate_award(winner["id"], status=422, sign=False)
        self.assertEqual(
            response.json["errors"][0]["description"],
            "Document with type 'notice' and format pkcs7-signature is required",
        )

        notice = self.add_sign_doc(self.tender_id, self.tender_token).json["data"]
        self.activate_award(winner["id"], sign=False)
        tender = self.get_tender()
        self.assertEqual(tender["status"], "active.awarded")
        self.assertEqual(tender["noticePublicationDate"], notice["datePublished"])
        self.assertEqual(len(tender["contracts"]), 1)
        self.assertEqual(tender["contracts"][0]["awardID"], winner["id"])
        self.assertIn("complaintPeriod", tender["awards"][0])

        response = self.create_award(supplier=deepcopy(test_other_supplier) | {"name": "Третій"}, status=403)
        self.assertEqual(
            response.json["errors"][0]["description"],
            "Can't create award in current (active.awarded) tender status",
        )

        response = self.patch_award(other["id"], {"status": "unsuccessful", "qualified": False}, status=422)
        self.assertEqual(response.json["errors"][0]["name"], "status")

        response = self.activate_award(other["id"], status=422)
        self.assertEqual(
            response.json["errors"][0]["description"],
            "Can't activate award as tender already has active award for this lot",
        )

        response = self.patch_award(other["id"], {"status": "considered", "description": "too expensive"})
        self.assertEqual(response.json["data"]["status"], "considered")
        self.assertNotIn("complaintPeriod", response.json["data"])

        for status in ("pending", "cancelled"):
            response = self.patch_award(other["id"], {"status": status}, status=403)
            self.assertEqual(
                response.json["errors"][0]["description"], "Can't update award in current (considered) status"
            )

        response = self.app.post_json(
            f"/tenders/{self.tender_id}/awards/{other['id']}/complaints",
            {"data": test_tender_below_draft_complaint},
            status=403,
        )
        self.assertEqual(
            response.json["errors"][0]["description"],
            "Can add complaint only in complaintPeriod",
        )
        response = self.app.post_json(
            f"/tenders/{self.tender_id}/awards/{winner['id']}/complaints",
            {"data": test_tender_below_draft_complaint},
        )
        self.assertEqual(response.status, "201 Created")

    def test_one_decision_in_draft(self):
        winner = self.create_award()
        self.patch_award(winner["id"], {"description": "pending awards can be edited in draft"})
        response = self.create_award(supplier=test_other_supplier)
        self.publish(winner["id"])
        response = self.app.get(f"/tenders/{self.tender_id}/awards")
        self.assertEqual([a["status"] for a in response.json["data"]], ["active", "pending"])

    def test_cancel_winner(self):
        winner = self.create_award()
        other = self.create_award(supplier=test_other_supplier)
        self.publish(winner["id"])

        response = self.patch_award(winner["id"], {"status": "cancelled"})
        self.assertEqual(response.json["data"]["status"], "cancelled")

        tender = self.get_tender()
        self.assertEqual(tender["status"], "active.awarded")
        self.assertEqual([a["status"] for a in tender["awards"]], ["cancelled", "pending"])
        self.assertEqual(tender["contracts"][0]["status"], "cancelled")

        self.activate_award(other["id"])
        tender = self.get_tender()
        self.assertEqual(len(tender["contracts"]), 2)
        self.assertEqual(tender["contracts"][1]["awardID"], other["id"])

    def test_award_extension_milestone(self):
        winner = self.create_award()
        other = self.create_award(supplier=test_other_supplier)
        milestone = {"code": "extensionPeriod", "description": "Обгрунтування продовження строків"}

        response = self.app.post_json(
            self.tender_url(f"/awards/{other['id']}/milestones"), {"data": milestone}, status=403
        )
        self.assertEqual(
            response.json["errors"][0]["description"],
            "Can't update award in current (draft) tender status",
        )

        self.publish(winner["id"])
        response = self.app.post_json(self.tender_url(f"/awards/{other['id']}/milestones"), {"data": milestone})
        self.assertEqual(response.status, "201 Created")
        award = self.app.get(f"/tenders/{self.tender_id}/awards/{other['id']}").json["data"]
        self.assertEqual(award["period"]["endDate"], response.json["data"]["dueDate"])

        response = self.app.post_json(
            self.tender_url(f"/awards/{other['id']}/milestones"),
            {"data": {"code": "24h", "description": "24h"}},
            status=422,
        )
        self.assertEqual(
            response.json["errors"][0]["description"], [{"milestones": ["Forbidden to add milestone with code 24h"]}]
        )

    def test_complete_tender(self):
        winner = self.create_award()
        other = self.create_award(supplier=test_other_supplier)
        self.publish(winner["id"])
        self.patch_award(other["id"], {"status": "considered", "description": "too expensive"})

        self.end_award_complaint_periods()
        contract_id = self.get_tender()["contracts"][0]["id"]
        activate_contract(self, self.tender_id, contract_id, self.tender_token, self.tender_token)
        self.assertEqual(self.get_tender()["status"], "complete")
        contract = self.app.get(f"/contracts/{contract_id}").json["data"]
        self.assertEqual(contract["contractChangeRationaleTypes"].keys(), RATIONALE_TYPES_DECREE_1178.keys())


class NegotiatedWithoutPriorNoticeLotAwardTest(BaseNegotiatedWithoutPriorNoticeWebTest):
    initial_data = deepcopy(test_tender_negotiated_without_prior_notice_data)
    initial_data["lots"] += deepcopy(test_lots)

    def test_awards_flow(self):
        lot_1, lot_2 = (lot["id"] for lot in self.get_tender()["lots"])
        winner_1 = self.create_award(lot_id=lot_1)
        other_1 = self.create_award(supplier=test_other_supplier, lot_id=lot_1)
        winner_2 = self.create_award(lot_id=lot_2)

        self.publish(winner_1["id"])
        self.assertEqual(self.get_tender()["status"], "active.awarded")

        self.activate_award(winner_2["id"])
        response = self.activate_award(other_1["id"], status=422)
        self.assertEqual(
            response.json["errors"][0]["description"],
            "Can't activate award as tender already has active award for this lot",
        )

        self.patch_award(other_1["id"], {"status": "considered", "description": "too expensive"})

        self.end_award_complaint_periods()
        contracts = {c["awardID"]: c["id"] for c in self.get_tender()["contracts"]}
        activate_contract(self, self.tender_id, contracts[winner_1["id"]], self.tender_token, self.tender_token)
        tender = self.get_tender()
        self.assertEqual([lot["status"] for lot in tender["lots"]], ["complete", "active"])
        self.assertEqual(tender["status"], "active.awarded")

        activate_contract(self, self.tender_id, contracts[winner_2["id"]], self.tender_token, self.tender_token)
        tender = self.get_tender()
        self.assertEqual([lot["status"] for lot in tender["lots"]], ["complete", "complete"])
        self.assertEqual(tender["status"], "complete")


class NegotiatedWithoutPriorNoticeCancellationTest(BaseNegotiatedWithoutPriorNoticeWebTest):
    def setUp(self):
        super().setUp()
        self.publish(self.create_award()["id"])
        self.end_award_complaint_periods()

    def test_cancellation_reasons(self):
        cancellation = {"reason": "cancellation reason", "reasonType": "forceMajeure"}
        response = self.app.post_json(self.tender_url("/cancellations"), {"data": cancellation}, status=422)
        self.assertEqual(
            response.json["errors"][0]["description"],
            [
                "Value must be one of ['noObjectiveness', 'unFixable', 'noDemand', 'expensesCut', "
                "'dateViolation', 'noLocalization']"
            ],
        )

        cancellation["reasonType"] = "dateViolation"
        response = self.app.post_json(self.tender_url("/cancellations"), {"data": cancellation})
        self.assertEqual(response.status, "201 Created")
        self.assertEqual(response.json["data"]["reasonType"], "dateViolation")


class NegotiatedWithoutPriorNoticeItemsMarketObjectsTest(BaseNegotiatedWithoutPriorNoticeWebTest):
    initial_data = deepcopy(test_tender_negotiated_without_prior_notice_data)
    items_related_product_mixed_cpv_error = "CPV class of items (0913, 3319) should be identical"

    test_tender_items_related_product = snitch(tender_items_related_product)


def suite():
    suite = unittest.TestSuite()
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(NegotiatedWithoutPriorNoticeTenderTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(NegotiatedWithoutPriorNoticeAwardTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(NegotiatedWithoutPriorNoticeLotAwardTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(NegotiatedWithoutPriorNoticeCancellationTest))
    suite.addTest(unittest.defaultTestLoader.loadTestsFromTestCase(NegotiatedWithoutPriorNoticeItemsMarketObjectsTest))
    return suite


if __name__ == "__main__":
    unittest.main(defaultTest="suite")
