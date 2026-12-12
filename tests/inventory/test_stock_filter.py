"""Filtering, counting, grouping and sorting of the stock table (pure, no browser)."""

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from django.http import QueryDict

from catalog.measures import Level
from catalog.models import AISLE_ORDER
from inventory import queries, services
from inventory.defaults import expiry_status
from inventory.stock_filter import (
    StockFilter,
    expiry_bucket,
    facet_counts,
    filter_stock,
    group_rows,
)

TODAY = date(2026, 11, 30)


def params(query: str = "") -> StockFilter:
    return StockFilter.from_params(QueryDict(query))


@pytest.mark.parametrize(
    ("days", "bucket"),
    [
        (None, "none"),
        (-1, "expired"),
        (0, "soon"),
        (3, "soon"),
        (4, "fortnight"),
        (14, "fortnight"),
        (15, "later"),
    ],
)
def test_expiry_buckets(days: int | None, bucket: str) -> None:
    expiry = None if days is None else TODAY + timedelta(days=days)
    assert expiry_bucket(expiry_status(expiry, TODAY)) == bucket


def test_parsing_ignores_unknown_values_and_keeps_the_old_where_link() -> None:
    f = params("place=fridge&place=moon&expiry=soon&expiry=never&aisle=dairy_eggs&aisle=x")
    assert (f.places, f.expiry, f.aisles) == ({"fridge"}, {"soon"}, {"dairy_eggs"})
    assert params("where=freezer").places == {"freezer"}
    assert params("group=bogus&sort=bogus&density=huge").group == "aisle"
    assert params("group=place&sort=name").sort == "name"
    assert params("q=%20Lait%20 ").text == "Lait"
    assert params().is_active is False
    assert params("q=a").is_active is True


@pytest.fixture
def stocked(ana: Any, household: Any, flour: Any, milk: Any, onion: Any, salt: Any) -> list[Any]:
    def add(food: Any, days: int | None, place: str) -> None:
        services.add_stock(
            actor=ana,
            household=household,
            food=food,
            amount=None if food.measure_type == "level" else Decimal(1),
            level=Level.FULL if food.measure_type == "level" else None,
            location=place,
            expiry_date=None if days is None else TODAY + timedelta(days=days),
        )

    add(milk, -1, "fridge")
    add(onion, 2, "cellar")
    add(flour, 20, "pantry")
    add(salt, None, "pantry")
    return queries.stock_for_household(household, today=TODAY)


def labels(rows: list[Any]) -> list[str]:
    return [row.label for row in rows]


@pytest.mark.django_db
def test_filter_is_or_inside_a_facet_and_and_across_facets(stocked: list[Any]) -> None:
    assert labels(filter_stock(stocked, params("place=fridge&place=cellar"))) == ["Milk", "Onion"]
    assert labels(filter_stock(stocked, params("place=pantry&expiry=later"))) == ["Wheat flour"]
    assert labels(filter_stock(stocked, params("expiry=expired&expiry=none"))) == ["Milk", "Salt"]
    assert filter_stock(stocked, params("place=fridge&expiry=later")) == []


@pytest.mark.django_db
def test_text_search_matches_english_and_french_names_without_accents(stocked: list[Any]) -> None:
    assert labels(filter_stock(stocked, params("q=wheat"))) == ["Wheat flour"]
    assert labels(filter_stock(stocked, params("q=FARINE"))) == ["Wheat flour"]
    assert labels(filter_stock(stocked, params("q=oignon"))) == ["Onion"]
    assert filter_stock(stocked, params("q=zzz")) == []


@pytest.mark.django_db
def test_counts_apply_the_other_filters_but_not_their_own(stocked: list[Any]) -> None:
    counts = facet_counts(stocked, params("place=pantry"))
    assert counts.place == {"fridge": 1, "freezer": 0, "cellar": 1, "pantry": 2}
    assert counts.expiry["later"] == 1 and counts.expiry["none"] == 1
    assert counts.expiry["expired"] == 0  # milk is in the fridge, not the pantry
    assert counts.total == 4 and counts.shown == 2
    assert sum(counts.aisle.values()) == 2


@pytest.mark.django_db
def test_nothing_is_pinned_and_groups_follow_the_chosen_order(stocked: list[Any]) -> None:
    by_place = group_rows(stocked, params("group=place"))
    assert [(g.key, labels(g.rows)) for g in by_place.groups] == [
        ("fridge", ["Milk"]),
        ("cellar", ["Onion"]),
        ("pantry", ["Wheat flour", "Salt"]),
    ]
    by_expiry = group_rows(stocked, params("group=expiry"))
    assert [(g.key, g.label, labels(g.rows)) for g in by_expiry.groups] == [
        ("expired", "Expired", ["Milk"]),
        ("soon", "Use soon", ["Onion"]),
        ("later", "Later", ["Wheat flour"]),
        ("none", "No date", ["Salt"]),
    ]
    flat = group_rows(stocked, params("group=none&sort=name"))
    assert [g.key for g in flat.groups] == [""]
    assert labels(flat.groups[0].rows) == ["Milk", "Onion", "Salt", "Wheat flour"]


@pytest.mark.django_db
def test_groups_by_aisle_follow_the_shopping_order_and_skip_empty_ones(
    stocked: list[Any],
) -> None:
    grouped = group_rows(stocked, params())
    keys = [g.key for g in grouped.groups]
    assert keys == sorted(keys, key=list(AISLE_ORDER).index)
    assert all(g.rows for g in grouped.groups)
    assert sum(len(g.rows) for g in grouped.groups) == 4


@pytest.mark.django_db
def test_filtering_never_runs_a_query(stocked: list[Any], django_assert_num_queries: Any) -> None:
    with django_assert_num_queries(0):
        f = params("place=pantry&q=a")
        group_rows(filter_stock(stocked, f), f)
        facet_counts(stocked, f)
