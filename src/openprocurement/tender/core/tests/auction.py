from datetime import datetime
from unittest.mock import Mock

import pytest

from openprocurement.api.constants import AUCTION_DAY_END, AUCTION_DAY_START
from openprocurement.api.context import (
    set_request,
    set_request_now,
    set_request_time_offset,
)
from openprocurement.tender.core.procedure.state.auction import ShouldStartAfterMixin


@pytest.mark.parametrize(
    "now,tender_period_end,expected_should_start_after,expected_auction_date",
    (
        (
            "2025-01-10T09:00:00+02:00",
            "2025-01-17T00:00:00+02:00",
            "2025-01-17T00:00:00+02:00",
            "2025-01-17",
        ),
        (
            "2025-01-10T09:00:00+02:00",
            "2025-01-18T00:00:04.857084+02:00",
            "2025-01-19T00:00:00+02:00",
            "2025-01-20",
        ),
    ),
)
def test_validation_before_release(
    now: str,
    tender_period_end: str,
    expected_should_start_after: str,
    expected_auction_date: str,
):
    set_request(Mock())
    set_request_time_offset(None)
    set_request_now(datetime.fromisoformat(now))

    auction_period = {}
    tender = {
        "config": {
            "hasAuction": True,
            "hasPrequalification": False,
        },
        "status": "active.tendering",  # active.auction active.pre-qualification.stand-still
        "lots": [{"id": "1", "status": "active", "auctionPeriod": auction_period}],
        "tenderPeriod": {
            "endDate": tender_period_end,
        },
    }

    state_instance = ShouldStartAfterMixin()
    state_instance.count_lot_bids_number = Mock(return_value=3)

    state_instance.calc_auction_periods(tender)

    assert auction_period["shouldStartAfter"] == expected_should_start_after
    assert auction_period["startDate"].startswith(expected_auction_date)

    auction_start = datetime.fromisoformat(auction_period["startDate"])
    assert AUCTION_DAY_START <= auction_start.time() < AUCTION_DAY_END


@pytest.mark.parametrize(
    "should_start_after,start_date,new_should_start_after,expected_start_date",
    (
        (
            "2025-03-16T00:00:00+02:00",
            "2025-03-17T10:33:00+02:00",
            "2025-03-17T00:00:00+02:00",  # move later than previous but still earlier startDate
            "2025-03-17T10:33:00+02:00",
        ),
        (
            "2025-03-16T00:00:00+02:00",
            "2025-03-17T10:33:00+02:00",
            "2025-03-18T00:00:00+02:00",  # move later than startDate, so startDate is updated
            "2025-03-18",
        ),
        (
            "2025-03-16T00:00:00+02:00",
            "2025-03-17T10:33:00+02:00",
            "2025-03-15T00:00:00+02:00",  # move a little earlier, so startDate is not updated
            "2025-03-17T10:33:00+02:00",
        ),
        (
            "2025-03-16T00:00:00+02:00",
            "2025-03-17T10:33:00+02:00",
            "2025-03-13T00:00:00+02:00",  # move much earlier, so startDate is updated
            "2025-03-13",
        ),
        (
            "2025-03-11T00:00:00+02:00",
            "2025-03-12T21:00:00+02:00",  # startDate is a little bit in the past, waiting for auction results, so startDate is not updated yet
            "2025-03-11T00:00:00+02:00",  # not changed
            "2025-03-12T21:00:00+02:00",
        ),
        (
            "2025-03-10T00:00:00+02:00",
            "2025-03-10T10:33:00+02:00",  # startDate is in the past, so startDate is updated and set in future
            "2025-03-11T00:00:00+02:00",  # not changed
            "2025-03-13",
        ),
    ),
)
def test_update_auction_period_start_dates(
    should_start_after: str,
    start_date: str,
    new_should_start_after: str,
    expected_start_date: str,
):
    set_request(Mock())
    set_request_time_offset(None)
    set_request_now(datetime.fromisoformat("2025-03-12T21:57:00+02:00"))
    period = {
        "shouldStartAfter": should_start_after,
        "startDate": start_date,
    }

    state_instance = ShouldStartAfterMixin()
    state_instance.update_auction_period_start_dates(
        period=period, should_start_after=new_should_start_after, number_of_bids=3, quick=False
    )

    assert period["shouldStartAfter"] == new_should_start_after
    assert period["startDate"].startswith(expected_start_date), period
