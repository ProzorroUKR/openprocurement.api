import unittest
from copy import deepcopy
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from cornice.errors import Errors

from openprocurement.api.context import (
    set_request,
    set_request_now,
    set_request_time_offset,
)
from openprocurement.api.procedure.errors import DataValidationError as ModelValidationError
from openprocurement.api.utils import calculate_date, get_now
from openprocurement.tender.core.constants import TenderMilestoneType
from openprocurement.tender.core.procedure.models.lot import Lot
from openprocurement.tender.core.procedure.models.tender import PostTender, Tender
from openprocurement.tender.core.procedure.validation import (
    validate_tender_milestones_required,
)
from openprocurement.tender.core.tests.utils import set_tender_lots
from openprocurement.tender.open.tests.below_threshold.base import (
    test_tender_below_data,
    test_tender_below_lots,
)

test_tender_data = deepcopy(test_tender_below_data)
del test_tender_data["procurementMethodType"]
del test_tender_data["milestones"]
test_tender_data["awardCriteria"] = "lowestCost"
test_tender_data["procurementMethod"] = "open"

test_tender_data_with_lots = set_tender_lots(
    deepcopy(test_tender_data),
    test_tender_below_lots * 2,
)


def create_tender_instance(model, data):
    request = MagicMock()
    request.registry.mongodb.get_next_sequence_value.return_value = 1
    set_request(request)
    set_request_time_offset(None)
    set_request_now(get_now())
    request.validated = {"tender": data}

    def validate():
        tender_data = PostTender.validate_data(data)
        request.validated = {"tender": tender_data}
        return model.validate_data(tender_data)

    return SimpleNamespace(validate=validate)


class MilestonesValidationError(Exception):
    def __init__(self, errors):
        super().__init__(errors)
        self.errors = errors


def check_milestones_required(data, required=True, delivery_financing=True):
    """runs the state-level milestones requirement check (models don't validate it since the models refactoring)"""
    request = MagicMock()
    request.errors = Errors()
    request.registry.mongodb.get_next_sequence_value.return_value = 1
    set_request(request)
    set_request_time_offset(None)
    set_request_now(get_now())
    tender_data = PostTender.validate_data(data)
    request.validated = {"tender": tender_data}
    with patch(
        "openprocurement.api.utils.error_handler",
        side_effect=lambda req, **_: MilestonesValidationError(list(req.errors)),
    ):
        validate_tender_milestones_required(
            request, tender_data, required=required, delivery_financing=delivery_financing
        )
    return tender_data


class TestTenderMilestones(unittest.TestCase):
    initial_tender_data = test_tender_data

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

    def test_validate_without_milestones(self):
        with (
            patch(
                "openprocurement.tender.core.procedure.validation.MILESTONES_VALIDATION_FROM",
                get_now() - timedelta(days=1),
            ),
            patch(
                "openprocurement.tender.core.procedure.validation."
                "REQUIRED_DELIVERY_AND_FINANCING_MILESTONES_VALIDATION_FROM",
                calculate_date(get_now(), timedelta(days=1)),
            ),
        ):
            with self.assertRaises(MilestonesValidationError) as e:
                check_milestones_required(self.initial_tender_data)
            self.assertEqual(
                e.exception.errors,
                [
                    {
                        "location": "body",
                        "name": "milestones",
                        "description": ["Tender should contain at least one milestone"],
                    }
                ],
            )

    def test_regression_milestones(self):
        with (
            patch(
                "openprocurement.tender.core.procedure.validation.MILESTONES_VALIDATION_FROM",
                calculate_date(get_now(), timedelta(days=1)),
            ),
            patch(
                "openprocurement.tender.core.procedure.validation."
                "REQUIRED_DELIVERY_AND_FINANCING_MILESTONES_VALIDATION_FROM",
                calculate_date(get_now(), timedelta(days=1)),
            ),
        ):
            data = check_milestones_required(self.initial_tender_data)
            self.assertNotIn("milestones", data)

    def test_validate_empty(self):
        initial_data = deepcopy(self.initial_tender_data)
        initial_data.update(milestones=[])
        with self.assertRaises(MilestonesValidationError) as e:
            check_milestones_required(initial_data)
        self.assertEqual(
            e.exception.errors,
            [
                {
                    "location": "body",
                    "name": "milestones",
                    "description": ["Tender should contain at least one milestone"],
                }
            ],
        )

    def test_validate_empty_object(self):
        initial_data = deepcopy(self.initial_tender_data)
        initial_data.update(milestones=[{}])
        tender = create_tender_instance(Tender, initial_data)

        with self.assertRaises(ModelValidationError) as e:
            tender.validate()
        self.assertEqual(
            e.exception.messages,
            {
                "milestones": [
                    {
                        "title": ["This field is required."],
                        "code": ["This field is required."],
                        "duration": ["This field is required."],
                        "percentage": ["This field is required."],
                        "type": ["This field is required."],
                        "sequenceNumber": ["This field is required."],
                    }
                ]
            },
        )

    def test_validate_incorrect_required(self):
        initial_data = deepcopy(self.initial_tender_data)
        initial_data.update(
            milestones=[
                {
                    "title": "Title",
                    "code": 1488,
                    "type": "M",
                    "duration": {"type": "type"},
                    "percentage": 0,
                    "sequenceNumber": -1,
                }
            ]
        )
        tender = create_tender_instance(Tender, initial_data)

        with self.assertRaises(ModelValidationError) as e:
            tender.validate()
        expected_types = [TenderMilestoneType.FINANCING.value, TenderMilestoneType.DELIVERY.value]
        self.maxDiff = None
        self.assertEqual(
            e.exception.messages,
            {
                "milestones": [
                    {
                        "type": ["Value must be one of {}.".format(expected_types)],
                        "duration": {
                            "type": ["Value must be one of ['working', 'calendar']."],
                            "days": ["This field is required."],
                        },
                        "percentage": ["Float value should be greater than 0."],
                        "sequenceNumber": ["Int value should be greater than 0."],
                    }
                ]
            },
        )

    def test_title_other_description_required(self):
        initial_data = deepcopy(self.initial_tender_data)
        initial_data.update(
            milestones=[
                {
                    "title": "anotherEvent",
                    "code": "prepayment",
                    "type": "financing",
                    "duration": {"days": 2, "type": "calendar"},
                    "percentage": 100,
                    "sequenceNumber": 0,
                }
            ]
        )

        tender = create_tender_instance(Tender, initial_data)
        with self.assertRaises(ModelValidationError) as e:
            tender.validate()

        self.assertEqual(e.exception.messages, {"milestones": [{"description": ["This field is required."]}]})

    def test_title_other_description_empty_invalid(self):
        initial_data = deepcopy(self.initial_tender_data)
        initial_data.update(
            milestones=[
                {
                    "title": "anotherEvent",
                    "description": "",
                    "code": "prepayment",
                    "type": "financing",
                    "duration": {"days": 2, "type": "calendar"},
                    "percentage": 100,
                    "sequenceNumber": 1,
                }
            ]
        )

        tender = create_tender_instance(Tender, initial_data)
        with self.assertRaises(ModelValidationError) as e:
            tender.validate()

        self.assertEqual(e.exception.messages, {"milestones": [{"description": ["This field is required."]}]})

    def test_validate_percentage_too_big(self):
        initial_data = deepcopy(self.initial_tender_data)
        initial_data.update(
            milestones=[
                {
                    "title": "deliveryOfGoods",
                    "code": "prepayment",
                    "type": "financing",
                    "duration": {"days": 2, "type": "calendar"},
                    "percentage": 100.000001,
                    "sequenceNumber": 2,
                }
            ]
        )

        tender = create_tender_instance(Tender, initial_data)
        with self.assertRaises(ModelValidationError) as e:
            tender.validate()

        self.assertEqual(
            e.exception.messages, {"milestones": [{"percentage": ["Float value should be less than 100."]}]}
        )

    def test_validate_percentage_sum_float_point(self):
        initial_data = deepcopy(self.initial_tender_data)
        initial_data.update(
            milestones=[
                {
                    "title": "signingTheContract",
                    "type": "delivery",
                    "duration": {"days": 2, "type": "calendar"},
                    "sequenceNumber": 1,
                    "code": "standard",
                    "percentage": 100,
                }
            ]
            + [
                {
                    "title": "deliveryOfGoods",
                    "code": "prepayment",
                    "type": "financing",
                    "duration": {"days": 2, "type": "calendar"},
                    "sequenceNumber": 2,
                    "percentage": 8.34,
                }
            ]
            * 4
            + [
                {
                    "title": "endDateOfTheReportingPeriod",
                    "code": "postpayment",
                    "type": "financing",
                    "duration": {"days": 2, "type": "calendar"},
                    "sequenceNumber": 2,
                    "percentage": 8.33,
                }
            ]
            * 8
        )

        tender = create_tender_instance(Tender, initial_data)
        tender.validate()


class TestMultiLotTenderMilestones(unittest.TestCase):
    initial_tender_data = test_tender_data_with_lots

    class MultiLotTender(Tender):
        lots: list[Lot] | None = None

    def test_validate_related_lot_not_required(self):
        initial_data = deepcopy(self.initial_tender_data)
        initial_data.update(
            milestones=[
                {
                    "title": "signingTheContract",
                    "type": "delivery",
                    "duration": {"days": 2, "type": "calendar"},
                    "sequenceNumber": 1,
                    "code": "standard",
                    "percentage": 100,
                },
                {
                    "title": "deliveryOfGoods",
                    "code": "prepayment",
                    "type": "financing",
                    "duration": {"days": 2, "type": "calendar"},
                    "percentage": 100,
                    "sequenceNumber": 2,
                },
            ]
        )

        tender = create_tender_instance(self.MultiLotTender, initial_data)
        tender.validate()

    def test_validate_related_lot_incorrect(self):
        initial_data = deepcopy(self.initial_tender_data)
        initial_data.update(
            milestones=[
                {
                    "title": "signingTheContract",
                    "type": "delivery",
                    "duration": {"days": 2, "type": "calendar"},
                    "sequenceNumber": 1,
                    "code": "standard",
                    "percentage": 100,
                },
                {
                    "title": "deliveryOfGoods",
                    "code": "prepayment",
                    "type": "financing",
                    "duration": {"days": 2, "type": "calendar"},
                    "percentage": 100,
                    "sequenceNumber": 2,
                    "relatedLot": "c" * 32,
                },
            ]
        )

        tender = create_tender_instance(self.MultiLotTender, initial_data)
        with self.assertRaises(ModelValidationError) as e:
            tender.validate()

        self.assertEqual(e.exception.messages, {"milestones": ["relatedLot should be one of the lots."]})

    def test_validate_lot_sum_success(self):
        initial_data = deepcopy(self.initial_tender_data)
        initial_data.update(
            milestones=[
                {
                    "title": "signingTheContract",
                    "type": "delivery",
                    "duration": {"days": 2, "type": "calendar"},
                    "sequenceNumber": 1,
                    "code": "standard",
                    "percentage": 100,
                    "relatedLot": initial_data["lots"][0]["id"],
                },
                {
                    "title": "deliveryOfGoods",
                    "code": "prepayment",
                    "type": "financing",
                    "duration": {"days": 2, "type": "calendar"},
                    "sequenceNumber": 2,
                    "percentage": 45.55,
                    "relatedLot": initial_data["lots"][0]["id"],
                },
                {
                    "title": "deliveryOfGoods",
                    "code": "postpayment",
                    "type": "financing",
                    "duration": {"days": 2, "type": "calendar"},
                    "sequenceNumber": 3,
                    "percentage": 54.45,
                    "relatedLot": initial_data["lots"][0]["id"],
                },
                {
                    "title": "deliveryOfGoods",
                    "code": "prepayment",
                    "type": "financing",
                    "duration": {"days": 2, "type": "calendar"},
                    "sequenceNumber": 1,
                    "percentage": 100.0,
                    "relatedLot": initial_data["lots"][1]["id"],
                },
            ]
        )

        tender = create_tender_instance(self.MultiLotTender, initial_data)
        tender.validate()

    def test_validate_lot_sum_third_success(self):
        initial_data = deepcopy(self.initial_tender_data)
        initial_data.update(
            milestones=[
                {
                    "title": "deliveryOfGoods",
                    "code": "prepayment",
                    "type": "financing",
                    "duration": {"days": 2, "type": "calendar"},
                    "sequenceNumber": 1,
                    "percentage": 33.333,
                    "relatedLot": initial_data["lots"][1]["id"],
                },
                {
                    "title": "deliveryOfGoods",
                    "code": "prepayment",
                    "type": "financing",
                    "duration": {"days": 2, "type": "calendar"},
                    "sequenceNumber": 2,
                    "percentage": 33.333,
                    "relatedLot": initial_data["lots"][1]["id"],
                },
                {
                    "title": "deliveryOfGoods",
                    "code": "prepayment",
                    "type": "financing",
                    "duration": {"days": 2, "type": "calendar"},
                    "sequenceNumber": 3,
                    "percentage": 33.334,
                    "relatedLot": initial_data["lots"][1]["id"],
                },
                {
                    "title": "signingTheContract",
                    "type": "delivery",
                    "duration": {"days": 2, "type": "calendar"},
                    "sequenceNumber": 1,
                    "code": "standard",
                    "percentage": 100,
                    "relatedLot": initial_data["lots"][0]["id"],
                },
                {
                    "title": "deliveryOfGoods",
                    "code": "postpayment",
                    "type": "financing",
                    "duration": {"days": 15, "type": "calendar"},
                    "sequenceNumber": 2,
                    "percentage": 100,
                    "relatedLot": initial_data["lots"][0]["id"],
                },
                {
                    "title": "deliveryOfGoods",
                    "code": "prepayment",
                    "type": "financing",
                    "duration": {"days": 2, "type": "calendar"},
                    "sequenceNumber": 1,
                    "percentage": 51,
                },
                {
                    "title": "deliveryOfGoods",
                    "code": "postpayment",
                    "type": "financing",
                    "duration": {"days": 15, "type": "calendar"},
                    "sequenceNumber": 2,
                    "percentage": 49,
                },
            ]
        )

        tender = create_tender_instance(self.MultiLotTender, initial_data)
        tender.validate()
