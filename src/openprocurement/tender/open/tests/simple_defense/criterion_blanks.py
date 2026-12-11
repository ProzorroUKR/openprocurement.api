from datetime import timedelta
from unittest import mock

from openprocurement.api.utils import (
    calculate_date,
    get_first_revision_date,
    get_now,
)


def delete_requirement_evidence(self):
    response = self.app.post_json(
        "/tenders/{}/criteria/{}/requirement_groups/{}/requirements/{}/evidences?acc_token={}".format(
            self.tender_id, self.criteria_id, self.rg_id, self.requirement_id, self.tender_token
        ),
        {"data": self.get_evidence_data()},
    )
    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    evidence_id = response.json["data"]["id"]

    base_request_path = "/tenders/{}/criteria/{}/requirement_groups/{}/requirements/{}/evidences".format(
        self.tender_id, self.criteria_id, self.rg_id, self.requirement_id
    )

    response = self.app.delete("{}/{}?acc_token={}".format(base_request_path, evidence_id, self.tender_token))

    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")

    response = self.app.get(
        "/tenders/{}/criteria/{}/requirement_groups/{}/requirements/{}/evidences".format(
            self.tender_id, self.criteria_id, self.rg_id, self.requirement_id
        ),
    )
    self.assertEqual(response.status, "200 OK")
    self.assertEqual(response.content_type, "application/json")
    self.assertEqual(len(response.json["data"]), 0)

    response = self.app.post_json(
        "/tenders/{}/criteria/{}/requirement_groups/{}/requirements/{}/evidences?acc_token={}".format(
            self.tender_id, self.criteria_id, self.rg_id, self.requirement_id, self.tender_token
        ),
        {"data": self.get_evidence_data()},
    )

    self.assertEqual(response.status, "201 Created")
    self.assertEqual(response.content_type, "application/json")
    evidence_id = response.json["data"]["id"]

    self.set_status("active.tendering")

    with mock.patch(
        "openprocurement.tender.core.procedure.state.tender_details.CRITERION_REQUIREMENT_STATUSES_FROM",
        get_now() - timedelta(days=1),
    ):
        response = self.app.delete(
            "{}/{}?acc_token={}".format(base_request_path, evidence_id, self.tender_token),
            status=403,
        )
        self.assertEqual(response.status, "403 Forbidden")
        self.assertEqual(response.content_type, "application/json")
        self.assertEqual(response.json["status"], "error")
        self.assertEqual(
            response.json["errors"],
            [
                {
                    "description": "Can't delete object if tender not in "
                    "['draft', 'draft.pending', 'draft.stage2'] statuses",
                    "location": "body",
                    "name": "data",
                }
            ],
        )

        self.set_status("active.auction")
        with mock.patch(
            "openprocurement.tender.core.procedure.state.tender_details.CRITERION_REQUIREMENT_STATUSES_FROM",
            calculate_date(get_now(), timedelta(days=1)),
        ):
            response = self.app.delete(
                "{}/{}?acc_token={}".format(base_request_path, evidence_id, self.tender_token),
                status=403,
            )
            self.assertEqual(response.status, "403 Forbidden")
            self.assertEqual(response.content_type, "application/json")
            self.assertEqual(response.json["status"], "error")
            self.assertEqual(
                response.json["errors"],
                [
                    {
                        "description": "Can't delete object if tender not in "
                        "['draft', 'draft.pending', 'draft.stage2', 'active.tendering'] statuses",
                        "location": "body",
                        "name": "data",
                    }
                ],
            )
            with mock.patch(
                "openprocurement.tender.core.procedure.state.tender_details.CRITERION_REQUIREMENT_STATUSES_FROM",
                # before the creation of the tender (the date the rules of the tender are chosen by)
                get_first_revision_date(self.mongodb.tenders.get(self.tender_id)) - timedelta(days=1),
            ):
                response = self.app.delete(
                    "{}/{}?acc_token={}".format(base_request_path, evidence_id, self.tender_token),
                    status=403,
                )
                self.assertEqual(response.status, "403 Forbidden")
                self.assertEqual(response.content_type, "application/json")
                self.assertEqual(response.json["status"], "error")
                self.assertEqual(
                    response.json["errors"],
                    [
                        {
                            "description": "Can't delete object if tender not in "
                            "['draft', 'draft.pending', 'draft.stage2'] statuses",
                            "location": "body",
                            "name": "data",
                        }
                    ],
                )
