"""Tests for the stock list: ordering, filtering, isolation and query count."""

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from django.utils import timezone, translation

from catalog.measures import Level
from inventory import queries, services
from inventory.models import StockItem

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

TODAY = date(2026, 11, 30)


def add(
    actor: Any, household: Any, ingredient: Any, days: int | None, location: str = "pantry"
) -> StockItem:
    return services.add_stock(
        actor=actor,
        household=household,
        ingredient=ingredient,
        amount=Decimal(1) if ingredient.measure_type != "level" else None,
        level=Level.FULL if ingredient.measure_type == "level" else None,
        location=location,
        expiry_date=None if days is None else TODAY + timedelta(days=days),
    )


def test_lines_are_sorted_by_expiry_with_undated_lines_last(
    ana: Any, household: Any, flour: Any, milk: Any, onion: Any, salt: Any
) -> None:
    add(ana, household, flour, 340)
    add(ana, household, milk, -1)
    add(ana, household, salt, None)
    add(ana, household, onion, 2)
    rows = queries.stock_for_household(household, today=TODAY)
    assert [row.label for row in rows] == ["Milk", "Onion", "Wheat flour", "Salt"]
    assert [row.expiry.state for row in rows] == ["expired", "soon", "ok", "none"]


def test_equal_dates_are_ordered_by_name(ana: Any, household: Any, flour: Any, milk: Any) -> None:
    add(ana, household, milk, 5)
    add(ana, household, flour, 5)
    assert [r.label for r in queries.stock_for_household(household, today=TODAY)] == [
        "Milk",
        "Wheat flour",
    ]


def test_rows_carry_the_quantity_text_and_use_the_active_language(
    ana: Any, household: Any, flour: Any, salt: Any
) -> None:
    add(ana, household, flour, 10)
    add(ana, household, salt, None)
    with translation.override("fr"):
        by_label = {
            r.label: r.quantity_text for r in queries.stock_for_household(household, today=TODAY)
        }
    assert by_label == {"Farine de blé": "1 g", "Sel": "Plein"}


def test_a_place_filter_keeps_only_that_place(
    ana: Any, household: Any, flour: Any, milk: Any
) -> None:
    add(ana, household, flour, 10, "pantry")
    add(ana, household, milk, 3, "fridge")
    assert [
        r.label for r in queries.stock_for_household(household, location="fridge", today=TODAY)
    ] == ["Milk"]
    assert queries.stock_for_household(household, location="freezer", today=TODAY) == []


def test_other_households_never_appear(
    ana: Any, marc: Any, household: Any, other_household: Any, flour: Any
) -> None:
    add(marc, other_household, flour, 10)
    assert queries.stock_for_household(household, today=TODAY) == []


def test_the_number_of_queries_does_not_grow_with_the_number_of_lines(
    ana: Any, household: Any, flour: Any, django_assert_num_queries: Any
) -> None:
    for day in range(30):
        add(ana, household, flour, day)
    with django_assert_num_queries(1):
        assert len(queries.stock_for_household(household, today=TODAY)) == 30


def test_recent_events_are_newest_first_and_limited(
    ana: Any, household: Any, other_household: Any, marc: Any, flour: Any
) -> None:
    for _ in range(5):
        add(ana, household, flour, 10)
    add(marc, other_household, flour, 10)
    events = queries.recent_events(household, limit=3)
    assert len(events) == 3
    assert all(e.household_id == household.pk for e in events)
    assert events == sorted(events, key=lambda e: (e.created_at, e.pk), reverse=True)


def test_today_defaults_to_the_local_date(ana: Any, household: Any, flour: Any) -> None:
    services.add_stock(
        actor=ana,
        household=household,
        ingredient=flour,
        amount=Decimal(1),
        level=None,
        location="pantry",
        expiry_date=timezone.localdate(),
    )
    assert queries.stock_for_household(household)[0].expiry.state == "soon"
