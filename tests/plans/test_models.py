"""Tests for the plan entry model and the rule that keeps the done list short."""

from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from plans import pruning
from plans.models import Kind, PlanEntry, Status
from recipes.models import Recipe
from tests.helpers import recipe_output

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


def entry(household: Any, **fields: Any) -> PlanEntry:
    values: dict[str, Any] = {
        "household": household,
        "kind": Kind.COOK,
        "title": "Pancakes",
        "servings": 4,
    }
    values.update(fields)
    return PlanEntry.objects.create(**values)


def test_a_new_entry_is_planned_and_has_no_done_time(household: Any) -> None:
    item = entry(household)
    assert item.status == Status.PLANNED and item.done_at is None and str(item) == "Pancakes"


@pytest.mark.parametrize(
    "bad",
    [
        {"title": ""},
        {"servings": 0},
        {"servings": 101},
        {"status": Status.DONE},  # done without a time
        {"done_at": timezone.now()},  # a time without being done
    ],
)
def test_the_database_refuses_impossible_entries(household: Any, bad: dict[str, Any]) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        entry(household, **bad)


@pytest.mark.parametrize(
    "bad",
    [
        {"kind": "out"},
        {"kind": Kind.BUY, "recipe": "recipe"},
        {"kind": Kind.BUY},  # buying needs a food and an amount
        {"kind": Kind.COOK, "stock": True},
        {"kind": Kind.STOCK, "recipe": "recipe"},
    ],
)
def test_the_database_ties_each_kind_to_the_right_references(
    household: Any, ana: Any, bad: dict[str, Any]
) -> None:
    fields = dict(bad)
    if fields.pop("recipe", None):
        fields["recipe"] = Recipe.objects.create(
            **recipe_output(), key="r", name_en="R", name_fr="R", servings=1
        )
    if fields.pop("stock", None):
        from inventory import services as inventory_services

        fields["stock_item"] = inventory_services.add_dish(
            actor=ana,
            household=household,
            name="D",
            portions=Decimal(1),
            location="fridge",
            expiry_date=None,
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        entry(household, **fields)


def test_deleting_the_recipe_keeps_the_entry_and_its_title(household: Any) -> None:
    recipe = Recipe.objects.create(
        **recipe_output(), key="p", name_en="Pancakes", name_fr="Crêpes", servings=4
    )
    item = entry(household, recipe=recipe)
    recipe.delete()
    item.refresh_from_db()
    assert item.recipe is None and item.title == "Pancakes"


def test_entries_come_in_the_order_they_were_added(household: Any) -> None:
    first, second, third = (entry(household, title=name) for name in ("A", "B", "C"))
    assert list(PlanEntry.objects.filter(household=household)) == [first, second, third]


def test_deleting_a_household_deletes_its_entries(household: Any) -> None:
    entry(household)
    household.delete()
    assert not PlanEntry.objects.exists()


# --- Keeping "recently done" short ------------------------------------------------------------


def done(household: Any, title: str, minutes_ago: int) -> PlanEntry:
    when = timezone.now() - timedelta(minutes=minutes_ago)
    return entry(household, title=title, status=Status.DONE, done_at=when)


def test_only_the_most_recent_done_entries_are_kept(household: Any) -> None:
    for index in range(12):
        done(household, f"Meal {index}", minutes_ago=100 - index)
    pruning.prune_done(household, keep=10)
    kept = set(PlanEntry.objects.filter(household=household).values_list("title", flat=True))
    assert len(kept) == 10 and "Meal 0" not in kept and "Meal 1" not in kept
    assert "Meal 11" in kept


def test_pruning_never_touches_planned_entries_or_other_households(
    household: Any, other_household: Any
) -> None:
    planned = entry(household, title="Still planned")
    for index in range(3):
        done(household, f"Old {index}", minutes_ago=50 - index)
        done(other_household, f"Theirs {index}", minutes_ago=50 - index)
    pruning.prune_done(household, keep=1)
    assert PlanEntry.objects.filter(pk=planned.pk).exists()
    assert PlanEntry.objects.filter(household=household, status=Status.DONE).count() == 1
    assert PlanEntry.objects.filter(household=other_household).count() == 3


def test_a_household_with_few_done_entries_loses_none(household: Any) -> None:
    done(household, "One", 5)
    pruning.prune_done(household, keep=10)
    assert PlanEntry.objects.filter(household=household).count() == 1
    assert Decimal(1) == 1
