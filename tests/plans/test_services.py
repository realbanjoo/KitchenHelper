"""Tests for the planning rules: add, change and remove items, mark them done, eat from stock."""

from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from django.utils import translation

from households.errors import PermissionDeniedError
from inventory import services as inventory_services
from inventory.models import StockItem
from plans import services
from plans.errors import (
    AlreadyDoneError,
    EntryNotFoundError,
    InvalidEntryError,
    LimitReachedError,
)
from plans.models import Kind, PlanEntry, Status
from plans.services import EntryInput
from recipes import services as recipe_services
from recipes.models import Recipe
from recipes.services import IngredientInput, RecipeInput
from tests.helpers import recipe_output

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

D = Decimal


@pytest.fixture
def bread(ana: Any, household: Any, flour: Any) -> Recipe:
    data = RecipeInput(
        "Pain de campagne", 4, None, None, None, (IngredientInput("Wheat flour", D(300)),), (), ()
    )
    return recipe_services.create_recipe(actor=ana, household=household, data=data)


def cook(name: str = "Pain de campagne", portions: int = 4, **kw: Any) -> EntryInput:
    return EntryInput(kind=Kind.COOK, recipe_name=name, servings=portions, **kw)


def add(actor: Any, household: Any, data: EntryInput) -> PlanEntry:
    return services.create_entry(actor=actor, household=household, data=data)


def dish(actor: Any, household: Any, portions: str = "4") -> StockItem:
    return inventory_services.add_dish(
        actor=actor,
        household=household,
        name="Lasagne",
        portions=D(portions),
        location="fridge",
        expiry_date=date(2027, 1, 1),
    )


# --- Adding ----------------------------------------------------------------------------------


def test_a_cook_item_resolves_the_recipe_by_name_in_either_language_without_accents(
    ana: Any, household: Any, bread: Recipe
) -> None:
    item = add(ana, household, cook("pain de campagne"))
    assert (item.recipe, item.title, item.servings, item.kind) == (
        bread,
        "Pain de campagne",
        4,
        Kind.COOK,
    )
    assert item.created_by == ana and item.status == Status.PLANNED
    catalog = Recipe.objects.create(
        **recipe_output(), key="cr", name_en="Pancakes", name_fr="Crêpes", servings=4
    )
    assert add(ana, household, cook("crepes")).recipe == catalog
    with translation.override("fr"):
        assert add(ana, household, cook("PANCAKES")).title == "Crêpes"


def test_a_meal_prep_item_needs_a_recipe_too(ana: Any, household: Any, bread: Recipe) -> None:
    item = add(
        ana, household, EntryInput(kind=Kind.PREP, recipe_name="Pain de campagne", servings=8)
    )
    assert item.kind == Kind.PREP and item.servings == 8


def test_an_unknown_recipe_is_refused_with_a_message(ana: Any, household: Any) -> None:
    with pytest.raises(InvalidEntryError, match="Soufflé"):
        add(ana, household, cook("Soufflé"))


def test_another_households_recipe_cannot_be_planned(
    ana: Any, marc: Any, household: Any, other_household: Any, flour: Any
) -> None:
    data = RecipeInput(
        "Secret", 2, None, None, None, (IngredientInput("Wheat flour", D(1)),), (), ()
    )
    recipe_services.create_recipe(actor=marc, household=other_household, data=data)
    with pytest.raises(InvalidEntryError):
        add(ana, household, cook("Secret"))


@pytest.mark.parametrize("portions", [0, -1, 101])
def test_portions_must_be_between_one_and_a_hundred(
    ana: Any, household: Any, bread: Recipe, portions: int
) -> None:
    with pytest.raises(InvalidEntryError):
        add(ana, household, cook(portions=portions))


def test_a_bought_meal_is_free_text(ana: Any, household: Any) -> None:
    item = add(
        ana,
        household,
        EntryInput(kind=Kind.BOUGHT, free_text="  Pizza  ", servings=2, note="from the deli"),
    )
    assert (item.title, item.recipe, item.note) == ("Pizza", None, "from the deli")


@pytest.mark.parametrize("text", ["", "   ", "x" * 121])
def test_a_bought_meal_needs_a_sensible_name(ana: Any, household: Any, text: str) -> None:
    with pytest.raises(InvalidEntryError):
        add(ana, household, EntryInput(kind=Kind.BOUGHT, free_text=text, servings=1))


def test_a_note_cannot_be_too_long(ana: Any, household: Any, bread: Recipe) -> None:
    with pytest.raises(InvalidEntryError):
        add(ana, household, cook(note="n" * 201))


def test_eating_from_stock_names_a_dish_line_of_this_household(ana: Any, household: Any) -> None:
    line = dish(ana, household)
    item = add(ana, household, EntryInput(kind=Kind.STOCK, stock_item_id=line.pk, servings=2))
    assert (item.title, item.stock_item) == ("Lasagne", line)


def test_only_dish_lines_of_this_household_can_be_planned_from_stock(
    ana: Any, marc: Any, household: Any, other_household: Any, flour: Any
) -> None:
    theirs = dish(marc, other_household)
    with pytest.raises(InvalidEntryError):
        add(ana, household, EntryInput(kind=Kind.STOCK, stock_item_id=theirs.pk, servings=1))
    ingredient_line = inventory_services.add_stock(
        actor=ana,
        household=household,
        food=flour,
        amount=D(5),
        level=None,
        location="pantry",
        expiry_date=None,
    )
    with pytest.raises(InvalidEntryError):
        add(
            ana,
            household,
            EntryInput(kind=Kind.STOCK, stock_item_id=ingredient_line.pk, servings=1),
        )


def test_an_unknown_kind_is_refused(ana: Any, household: Any) -> None:
    with pytest.raises(InvalidEntryError):
        add(ana, household, EntryInput(kind="out", free_text="Restaurant", servings=2))


def test_the_plan_holds_a_limited_number_of_planned_items(
    ana: Any, household: Any, bread: Recipe, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(services, "MAX_PLANNED", 2)
    add(ana, household, cook())
    add(ana, household, cook())
    with pytest.raises(LimitReachedError):
        add(ana, household, cook())


def test_done_items_do_not_count_against_the_limit(
    ana: Any, household: Any, bread: Recipe, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(services, "MAX_PLANNED", 1)
    first = add(ana, household, EntryInput(kind=Kind.BOUGHT, free_text="Pizza", servings=1))
    services.mark_done(actor=ana, household=household, entry=first)
    add(ana, household, cook())


def test_outsiders_cannot_plan(marc: Any, household: Any, bread: Recipe) -> None:
    with pytest.raises(PermissionDeniedError):
        add(marc, household, cook())


# --- Changing and removing -------------------------------------------------------------------


def test_an_item_can_be_changed_while_it_is_planned(
    ana: Any, household: Any, bread: Recipe
) -> None:
    item = add(ana, household, cook())
    changed = services.update_entry(
        actor=ana, household=household, entry=item, data=cook(portions=6, note="for friends")
    )
    assert (changed.servings, changed.note, changed.pk) == (6, "for friends", item.pk)


def test_a_done_item_cannot_be_changed_but_can_be_deleted(ana: Any, household: Any) -> None:
    item = add(ana, household, EntryInput(kind=Kind.BOUGHT, free_text="Pizza", servings=1))
    done = services.mark_done(actor=ana, household=household, entry=item)
    with pytest.raises(AlreadyDoneError):
        services.update_entry(
            actor=ana,
            household=household,
            entry=done,
            data=EntryInput(kind=Kind.BOUGHT, free_text="Pasta", servings=1),
        )
    services.delete_entry(actor=ana, household=household, entry=done)
    assert not PlanEntry.objects.exists()


def test_another_households_entry_cannot_be_changed_or_deleted(
    ana: Any, marc: Any, household: Any, other_household: Any, bread: Recipe
) -> None:
    theirs = PlanEntry.objects.create(
        household=other_household, kind=Kind.BOUGHT, title="Theirs", servings=1
    )
    with pytest.raises(EntryNotFoundError):
        services.delete_entry(actor=ana, household=household, entry=theirs)
    with pytest.raises(EntryNotFoundError):
        services.update_entry(actor=ana, household=household, entry=theirs, data=cook())
    assert PlanEntry.objects.filter(pk=theirs.pk).exists()


# --- Done and eaten --------------------------------------------------------------------------


def test_a_bought_meal_is_marked_done_without_touching_stock(ana: Any, household: Any) -> None:
    item = add(ana, household, EntryInput(kind=Kind.BOUGHT, free_text="Pizza", servings=2))
    done = services.mark_done(actor=ana, household=household, entry=item)
    assert done.status == Status.DONE and done.done_at is not None
    assert not StockItem.objects.exists()


def test_marking_done_twice_is_refused(ana: Any, household: Any) -> None:
    item = add(ana, household, EntryInput(kind=Kind.BOUGHT, free_text="Pizza", servings=2))
    services.mark_done(actor=ana, household=household, entry=item)
    with pytest.raises(AlreadyDoneError):
        services.mark_done(actor=ana, household=household, entry=item)


def test_cook_items_are_not_marked_done_this_way(ana: Any, household: Any, bread: Recipe) -> None:
    item = add(ana, household, cook())
    with pytest.raises(InvalidEntryError):
        services.mark_done(actor=ana, household=household, entry=item)


def test_the_done_list_is_kept_short(
    ana: Any, household: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from plans import pruning

    monkeypatch.setattr(pruning, "KEEP_DONE", 2)
    monkeypatch.setattr(services, "KEEP_DONE", 2)
    for index in range(4):
        item = add(
            ana, household, EntryInput(kind=Kind.BOUGHT, free_text=f"Meal {index}", servings=1)
        )
        services.mark_done(actor=ana, household=household, entry=item)
    assert PlanEntry.objects.filter(household=household, status=Status.DONE).count() == 2


def test_eating_from_stock_uses_the_planned_portions_and_marks_it_done(
    ana: Any, household: Any
) -> None:
    line = dish(ana, household, "4")
    item = add(ana, household, EntryInput(kind=Kind.STOCK, stock_item_id=line.pk, servings=3))
    result = services.eat_from_stock(actor=ana, household=household, entry=item)
    line.refresh_from_db()
    assert (result.eaten, result.missing) == (D(3), D(0)) and line.amount == D(1)
    item.refresh_from_db()
    assert item.status == Status.DONE


def test_eating_takes_what_is_left_and_never_blocks(ana: Any, household: Any) -> None:
    line = dish(ana, household, "2")
    item = add(ana, household, EntryInput(kind=Kind.STOCK, stock_item_id=line.pk, servings=5))
    result = services.eat_from_stock(actor=ana, household=household, entry=item)
    assert (result.eaten, result.missing) == (D(2), D(3))
    assert not StockItem.objects.filter(pk=line.pk).exists()


def test_eating_a_different_number_of_portions_than_planned(ana: Any, household: Any) -> None:
    line = dish(ana, household, "4")
    item = add(ana, household, EntryInput(kind=Kind.STOCK, stock_item_id=line.pk, servings=3))
    result = services.eat_from_stock(actor=ana, household=household, entry=item, portions=D(1))
    assert result.eaten == D(1)


def test_a_dish_that_has_gone_cannot_be_eaten(ana: Any, household: Any) -> None:
    line = dish(ana, household)
    item = add(ana, household, EntryInput(kind=Kind.STOCK, stock_item_id=line.pk, servings=1))
    line.delete()
    item.refresh_from_db()
    with pytest.raises(InvalidEntryError):
        services.eat_from_stock(actor=ana, household=household, entry=item)


def test_eating_twice_is_refused(ana: Any, household: Any) -> None:
    line = dish(ana, household)
    item = add(ana, household, EntryInput(kind=Kind.STOCK, stock_item_id=line.pk, servings=1))
    services.eat_from_stock(actor=ana, household=household, entry=item)
    with pytest.raises(AlreadyDoneError):
        services.eat_from_stock(actor=ana, household=household, entry=item)


def test_only_stock_items_are_eaten(ana: Any, household: Any, bread: Recipe) -> None:
    item = add(ana, household, cook())
    with pytest.raises(InvalidEntryError):
        services.eat_from_stock(actor=ana, household=household, entry=item)


def test_when_a_household_recipe_and_a_catalog_recipe_share_a_name_the_households_wins(
    ana: Any, household: Any, flour: Any
) -> None:
    Recipe.objects.create(
        **recipe_output(), key="cr", name_en="Pancakes", name_fr="Crêpes", servings=4
    )
    mine = recipe_services.create_recipe(
        actor=ana,
        household=household,
        data=RecipeInput(
            "Pancakes", 2, None, None, None, (IngredientInput("Wheat flour", D(1)),), (), ()
        ),
    )
    assert add(ana, household, cook("pancakes")).recipe == mine
