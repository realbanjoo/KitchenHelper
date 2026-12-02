"""A change made offline is dated when it was made, within limits."""

from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client
from django.utils import timezone

from core import clock
from inventory import services as inventory_services
from inventory.models import StockEvent
from tests.helpers import app_urls

pytestmark = pytest.mark.integration
inventory = app_urls("inventory")


def ms(moment: Any) -> str:
    return str(int(moment.timestamp() * 1000))


@pytest.mark.parametrize(
    ("offset", "kept"),
    [
        (timedelta(hours=-3), True),
        (timedelta(days=-13), True),
        (timedelta(days=-15), False),  # too old
        (timedelta(minutes=10), False),  # in the future
    ],
)
def test_only_recent_past_times_are_believed(offset: timedelta, kept: bool) -> None:
    moment = timezone.now() + offset
    parsed = clock.parse_occurred_at(ms(moment))
    assert (parsed is not None) is kept


@pytest.mark.parametrize("raw", ["", "soon", "-5", "1e99", "99999999999999999999"])
def test_nonsense_is_ignored(raw: str) -> None:
    assert clock.parse_occurred_at(raw) is None


@pytest.fixture
def line(ana: Any, household: Any, flour: Any) -> Any:
    return inventory_services.add_stock(
        actor=ana,
        household=household,
        food=flour,
        amount=Decimal(500),
        level=None,
        location="pantry",
        expiry_date=None,
    )


def test_a_replayed_use_is_dated_when_it_was_made(
    client: Client, ana: Any, household: Any, line: Any
) -> None:
    client.force_login(ana)
    made = timezone.now() - timedelta(hours=5)
    client.post(
        inventory("used", household, item_id=line.pk),
        {"amount": "100", "kh_occurred_at": ms(made)},
        HTTP_X_KH_REPLAY="1",
    )
    event = StockEvent.objects.filter(kind="used").latest("id")
    assert abs(event.created_at - made) < timedelta(seconds=2)


def test_an_online_post_cannot_backdate(
    client: Client, ana: Any, household: Any, line: Any
) -> None:
    client.force_login(ana)
    made = timezone.now() - timedelta(hours=5)
    client.post(
        inventory("used", household, item_id=line.pk),
        {"amount": "100", "kh_occurred_at": ms(made)},
    )
    event = StockEvent.objects.filter(kind="used").latest("id")
    assert abs(event.created_at - timezone.now()) < timedelta(seconds=5)


def test_a_future_time_falls_back_to_now(
    client: Client, ana: Any, household: Any, line: Any
) -> None:
    client.force_login(ana)
    client.post(
        inventory("used", household, item_id=line.pk),
        {"amount": "100", "kh_occurred_at": ms(timezone.now() + timedelta(days=2))},
    )
    event = StockEvent.objects.filter(kind="used").latest("id")
    assert abs(event.created_at - timezone.now()) < timedelta(seconds=5)


def test_the_time_does_not_leak_into_the_next_request(
    client: Client, ana: Any, household: Any, line: Any
) -> None:
    client.force_login(ana)
    made = timezone.now() - timedelta(hours=5)
    client.post(
        inventory("used", household, item_id=line.pk),
        {"amount": "100", "kh_occurred_at": ms(made)},
        HTTP_X_KH_REPLAY="1",
    )
    client.post(inventory("used", household, item_id=line.pk), {"amount": "50"})
    event = StockEvent.objects.filter(kind="used").latest("id")
    assert abs(event.created_at - timezone.now()) < timedelta(seconds=5)
