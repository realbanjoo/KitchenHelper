"""Tests for cooking an item: the pre-filled suggestion and the one-transaction confirmation."""

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from django.utils import timezone

from catalog.measures import Level
from households.errors import PermissionDeniedError
from inventory import services as inventory_services
from inventory.models import EventKind, StockEvent, StockItem
from plans import cooking
from plans.cooking import CookInput, ExtraLine, StoredOutput
from plans.errors import AlreadyDoneError, EntryNotFoundError, InvalidEntryError
from plans.models import Kind, PlanEntry, Status
from recipes import services as recipe_services
from recipes.models import Recipe
from recipes.services import IngredientInput, RecipeInput

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

D = Decimal
TODAY = date(2026, 12, 1)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(timezone, "localdate", lambda *a, **k: TODAY)


@pytest.fixture
def pancakes(ana: Any, household: Any, flour: Any, milk: Any, salt: Any) -> Recipe:
    data = RecipeInput(
        "Pancakes",
        4,
        None,
        None,
        3,
        (
            IngredientInput("Wheat flour", D(200)),
            IngredientInput("Milk", D(500)),
            IngredientInput("Salt", None),
        ),
        (),
        (),
    )
    return recipe_services.create_recipe(actor=ana, household=household, data=data)


def planned(household: Any, recipe: Recipe, kind: str = Kind.COOK, servings: int = 4) -> PlanEntry:
    return PlanEntry.objects.create(
        household=household, kind=kind, recipe=recipe, title=recipe.name_en, servings=servings
    )


def put(
    actor: Any, household: Any, ingredient: Any, amount: str | None, level: Any = None
) -> StockItem:
    return inventory_services.add_stock(
        actor=actor,
        household=household,
        food=ingredient,
        amount=D(amount) if amount else None,
        level=level,
        location="pantry",
        expiry_date=date(2027, 1, 1),
    )


def stocked(household: Any, ingredient: Any) -> Decimal:
    rows = StockItem.objects.filter(household=household, food=ingredient)
    return sum((row.amount or D(0) for row in rows), D(0))


def line_ids(recipe: Recipe) -> dict[str, int]:
    return {line.food.name_en: line.pk for line in recipe.ingredients.select_related("food")}


def cooked(actor: Any, household: Any, entry: PlanEntry, **kw: Any) -> cooking.CookResult:
    values: dict[str, Any] = {"servings_cooked": entry.servings}
    values.update(kw)
    return cooking.cook_entry(
        actor=actor, household=household, entry=entry, data=CookInput(**values)
    )


# --- The suggestion --------------------------------------------------------------------------


def test_the_suggestion_scales_the_recipe_and_shows_what_stock_holds(
    ana: Any, household: Any, pancakes: Recipe, flour: Any
) -> None:
    put(ana, household, flour, "300")
    entry = planned(household, pancakes, servings=8)
    suggestion = cooking.cook_suggestion(household, entry)
    by_label = {line.label: line for line in suggestion.lines}
    assert by_label["Wheat flour"].amount == D(400) and by_label["Wheat flour"].in_stock == D(300)
    assert by_label["Milk"].amount == D(1000) and by_label["Milk"].in_stock == D(0)
    assert by_label["Salt"].amount is None and by_label["Salt"].is_level


def test_cooking_for_a_different_number_of_portions_changes_the_suggestion(
    household: Any, pancakes: Recipe
) -> None:
    entry = planned(household, pancakes, servings=4)
    suggestion = cooking.cook_suggestion(household, entry, servings=2)
    assert {line.label: line.amount for line in suggestion.lines}["Wheat flour"] == D(100)
    assert suggestion.servings == 2


def test_a_meal_prep_suggests_storing_every_portion_in_the_fridge_until_the_keeps_date(
    household: Any, pancakes: Recipe
) -> None:
    entry = planned(household, pancakes, kind=Kind.PREP, servings=8)
    output = cooking.cook_suggestion(household, entry).output
    assert (output.keep, output.location, output.expiry_date) == (
        D(8),
        "fridge",
        TODAY + timedelta(days=3),
    )


def test_a_plain_cook_suggests_storing_nothing(household: Any, pancakes: Recipe) -> None:
    entry = planned(household, pancakes, kind=Kind.COOK, servings=4)
    assert cooking.cook_suggestion(household, entry).output.keep == 0


def test_a_recipe_without_keeps_days_suggests_no_expiry(
    ana: Any, household: Any, flour: Any
) -> None:
    data = RecipeInput(
        "Plain", 2, None, None, None, (IngredientInput("Wheat flour", D(10)),), (), ()
    )
    recipe = recipe_services.create_recipe(actor=ana, household=household, data=data)
    entry = planned(household, recipe, kind=Kind.PREP, servings=2)
    assert cooking.cook_suggestion(household, entry).output.expiry_date is None


# --- Confirming ------------------------------------------------------------------------------


def test_accepting_the_suggestion_subtracts_exactly_the_recipe_and_logs_it_as_accepted(
    ana: Any, household: Any, pancakes: Recipe, flour: Any, milk: Any
) -> None:
    put(ana, household, flour, "800")
    put(ana, household, milk, "2000")
    entry = planned(household, pancakes)
    ids = line_ids(pancakes)
    result = cooked(
        ana, household, entry, food_amounts={ids["Wheat flour"]: D(200), ids["Milk"]: D(500)}
    )
    assert (stocked(household, flour), stocked(household, milk)) == (D(600), D(1500))
    assert [(line.label, line.text) for line in result.taken] == [
        ("Wheat flour", "200 g"),
        ("Milk", "500 ml"),
    ]
    entry.refresh_from_db()
    assert entry.status == Status.DONE
    flags = StockEvent.objects.filter(kind=EventKind.USED).values_list(
        "accepted_default", flat=True
    )
    assert set(flags) == {True}


def test_a_changed_amount_is_applied_and_logged_as_not_the_default(
    ana: Any, household: Any, pancakes: Recipe, flour: Any
) -> None:
    put(ana, household, flour, "800")
    entry = planned(household, pancakes)
    cooked(ana, household, entry, food_amounts={line_ids(pancakes)["Wheat flour"]: D(150)})
    assert stocked(household, flour) == D(650)
    assert StockEvent.objects.get(kind=EventKind.USED).accepted_default is False


def test_a_line_left_empty_or_at_zero_is_skipped(
    ana: Any, household: Any, pancakes: Recipe, flour: Any, milk: Any
) -> None:
    put(ana, household, flour, "800")
    put(ana, household, milk, "1000")
    ids = line_ids(pancakes)
    cooked(
        ana,
        household,
        planned(household, pancakes),
        food_amounts={ids["Wheat flour"]: D(0), ids["Milk"]: None},
    )
    assert (stocked(household, flour), stocked(household, milk)) == (D(800), D(1000))


def test_short_stock_takes_what_exists_reports_the_rest_and_does_not_block(
    ana: Any, household: Any, pancakes: Recipe, flour: Any
) -> None:
    put(ana, household, flour, "100")
    entry = planned(household, pancakes)
    result = cooked(ana, household, entry, food_amounts={line_ids(pancakes)["Wheat flour"]: D(200)})
    assert [(line.label, line.text) for line in result.missing] == [("Wheat flour", "100 g")]
    assert stocked(household, flour) == D(0)
    entry.refresh_from_db()
    assert entry.status == Status.DONE


def test_a_ticked_level_line_steps_down_once_and_an_unticked_one_does_not(
    ana: Any, household: Any, pancakes: Recipe, salt: Any
) -> None:
    put(ana, household, salt, None, level=Level.FULL)
    salt_line = line_ids(pancakes)["Salt"]
    cooked(ana, household, planned(household, pancakes), level_steps=frozenset())
    assert StockItem.objects.get(household=household).level == Level.FULL
    cooked(ana, household, planned(household, pancakes), level_steps=frozenset({salt_line}))
    assert StockItem.objects.get(household=household).level == Level.A_LOT


def test_a_ticked_level_with_nothing_in_stock_is_reported_not_raised(
    ana: Any, household: Any, pancakes: Recipe
) -> None:
    salt_line = line_ids(pancakes)["Salt"]
    result = cooked(
        ana, household, planned(household, pancakes), level_steps=frozenset({salt_line})
    )
    assert [line.label for line in result.missing] == ["Salt"]


def test_other_stock_lines_can_be_used_and_are_clamped_to_what_they_hold(
    ana: Any, household: Any, pancakes: Recipe
) -> None:
    lasagne = inventory_services.add_dish(
        actor=ana,
        household=household,
        name="Rice leftovers",
        portions=D(3),
        location="fridge",
        expiry_date=None,
    )
    result = cooked(
        ana, household, planned(household, pancakes), extra_lines=(ExtraLine(lasagne.pk, D(5)),)
    )
    assert [(line.label, line.text) for line in result.extras] == [("Rice leftovers", "3 portions")]
    assert [(line.label, line.text) for line in result.missing] == [
        ("Rice leftovers", "2 portions")
    ]
    assert not StockItem.objects.filter(pk=lasagne.pk).exists()


def test_an_extra_line_that_is_gone_or_not_yours_is_reported_without_failing(
    ana: Any, marc: Any, household: Any, other_household: Any, pancakes: Recipe
) -> None:
    theirs = inventory_services.add_dish(
        actor=marc,
        household=other_household,
        name="Theirs",
        portions=D(3),
        location="fridge",
        expiry_date=None,
    )
    result = cooked(
        ana,
        household,
        planned(household, pancakes),
        extra_lines=(ExtraLine(theirs.pk, D(1)), ExtraLine(999999, D(1))),
    )
    assert result.extras == () and len(result.missing) == 2
    assert StockItem.objects.get(pk=theirs.pk).amount == D(3)


def test_a_meal_prep_stores_the_portions_with_their_recipe_and_expiry(
    ana: Any, household: Any, pancakes: Recipe
) -> None:
    entry = planned(household, pancakes, kind=Kind.PREP, servings=8)
    suggestion = cooking.cook_suggestion(household, entry)
    cooked(
        ana, household, entry, stored=(StoredOutput(D(8), "fridge", suggestion.output.expiry_date),)
    )
    dish = StockItem.objects.get(household=household, food__measure_type="portions")
    assert (
        dish.display_name,
        dish.amount,
        dish.location,
        dish.expiry_date,
        dish.source_recipe,
    ) == (
        "Pancakes",
        D(8),
        "fridge",
        TODAY + timedelta(days=3),
        pancakes,
    )


def test_prepared_portions_can_be_split_between_places(
    ana: Any, household: Any, pancakes: Recipe
) -> None:
    entry = planned(household, pancakes, kind=Kind.PREP, servings=8)
    result = cooked(
        ana,
        household,
        entry,
        stored=(
            StoredOutput(D(5), "fridge", TODAY + timedelta(days=3)),
            StoredOutput(D(3), "freezer", TODAY + timedelta(days=90)),
            StoredOutput(D(0), "pantry", None),  # a row left at zero stores nothing
        ),
    )
    places = dict(
        StockItem.objects.filter(food__measure_type="portions").values_list("location", "amount")
    )
    assert places == {"fridge": D(5), "freezer": D(3)}
    assert [line.text for line in result.stored] == ["5 portions", "3 portions"]


# --- Refusals and safety ---------------------------------------------------------------------


def test_cooking_twice_is_refused_and_takes_nothing_the_second_time(
    ana: Any, household: Any, pancakes: Recipe, flour: Any
) -> None:
    put(ana, household, flour, "800")
    entry = planned(household, pancakes)
    amounts = {line_ids(pancakes)["Wheat flour"]: D(200)}
    cooked(ana, household, entry, food_amounts=amounts)
    with pytest.raises(AlreadyDoneError):
        cooked(ana, household, entry, food_amounts=amounts)
    assert stocked(household, flour) == D(600)


def test_bad_input_changes_nothing(ana: Any, household: Any, pancakes: Recipe, flour: Any) -> None:
    put(ana, household, flour, "800")
    entry = planned(household, pancakes, kind=Kind.PREP)
    ids = line_ids(pancakes)
    with pytest.raises(InvalidEntryError):
        cooked(
            ana,
            household,
            entry,
            food_amounts={ids["Wheat flour"]: D(200)},
            stored=(StoredOutput(D(4), "attic", None),),
        )
    assert stocked(household, flour) == D(800)
    entry.refresh_from_db()
    assert (
        entry.status == Status.PLANNED
        and not StockItem.objects.filter(food__measure_type="portions").exists()
    )


@pytest.mark.parametrize(
    "bad",
    [
        {"servings_cooked": 0},
        {"servings_cooked": 101},
        {"food_amounts": {987654: D(1)}},
        {"food_amounts": {0: D(-1)}},
        {"level_steps": frozenset({987654})},
        {"stored": tuple(StoredOutput(D(1), "fridge", None) for _ in range(4))},
        {"stored": (StoredOutput(D(-1), "fridge", None),)},
        {"extra_lines": tuple(ExtraLine(1, D(1)) for _ in range(11))},
        {"extra_lines": (ExtraLine(1, D(-1)),)},
    ],
)
def test_impossible_input_is_refused(
    household: Any, pancakes: Recipe, ana: Any, bad: dict[str, Any]
) -> None:
    entry = planned(household, pancakes)
    if "food_amounts" in bad and 0 in bad["food_amounts"]:
        bad = {"food_amounts": {line_ids(pancakes)["Wheat flour"]: D(-1)}}
    with pytest.raises(InvalidEntryError):
        cooked(ana, household, entry, **bad)


def test_only_cook_and_prep_items_with_a_recipe_can_be_cooked(
    ana: Any, household: Any, pancakes: Recipe
) -> None:
    bought = PlanEntry.objects.create(
        household=household, kind=Kind.BOUGHT, title="Pizza", servings=1
    )
    with pytest.raises(InvalidEntryError):
        cooked(ana, household, bought)
    orphan = planned(household, pancakes)
    pancakes.delete()
    orphan.refresh_from_db()
    with pytest.raises(InvalidEntryError, match="removed"):
        cooked(ana, household, orphan)


def test_another_households_item_is_not_found(
    ana: Any, marc: Any, household: Any, other_household: Any, pancakes: Recipe, flour: Any
) -> None:
    theirs = PlanEntry.objects.create(
        household=other_household, kind=Kind.COOK, recipe=pancakes, title="x", servings=2
    )
    with pytest.raises(EntryNotFoundError):
        cooked(ana, household, theirs)


def test_outsiders_cannot_cook(marc: Any, household: Any, pancakes: Recipe) -> None:
    with pytest.raises(PermissionDeniedError):
        cooked(marc, household, planned(household, pancakes))


def test_a_level_step_skips_a_line_that_is_already_out_and_uses_one_with_stock(
    ana: Any, household: Any, pancakes: Recipe, salt: Any
) -> None:
    out = inventory_services.add_stock(
        actor=ana,
        household=household,
        food=salt,
        amount=None,
        level=Level.OUT,
        location="pantry",
        expiry_date=date(2026, 12, 5),
    )
    plenty = inventory_services.add_stock(
        actor=ana,
        household=household,
        food=salt,
        amount=None,
        level=Level.FULL,
        location="pantry",
        expiry_date=date(2027, 6, 1),
    )
    result = cooked(
        ana,
        household,
        planned(household, pancakes),
        level_steps=frozenset({line_ids(pancakes)["Salt"]}),
    )
    out.refresh_from_db()
    plenty.refresh_from_db()
    assert (out.level, plenty.level) == (Level.OUT, Level.A_LOT)
    assert [line.label for line in result.taken] == ["Salt"] and result.missing == ()


def test_a_level_step_uses_the_earliest_expiring_line_and_undated_lines_last(
    ana: Any, household: Any, pancakes: Recipe, salt: Any
) -> None:
    undated = inventory_services.add_stock(
        actor=ana,
        household=household,
        food=salt,
        amount=None,
        level=Level.FULL,
        location="pantry",
        expiry_date=None,
    )
    dated = inventory_services.add_stock(
        actor=ana,
        household=household,
        food=salt,
        amount=None,
        level=Level.FULL,
        location="pantry",
        expiry_date=date(2027, 1, 1),
    )
    cooked(
        ana,
        household,
        planned(household, pancakes),
        level_steps=frozenset({line_ids(pancakes)["Salt"]}),
    )
    undated.refresh_from_db()
    dated.refresh_from_db()
    assert (dated.level, undated.level) == (Level.A_LOT, Level.FULL)


def test_an_extra_level_line_that_is_already_out_is_reported_not_raised(
    ana: Any, household: Any, pancakes: Recipe, salt: Any
) -> None:
    out = inventory_services.add_stock(
        actor=ana,
        household=household,
        food=salt,
        amount=None,
        level=Level.OUT,
        location="pantry",
        expiry_date=None,
    )
    entry = planned(household, pancakes)
    result = cooked(ana, household, entry, extra_lines=(ExtraLine(out.pk, D(1)),))
    assert [line.label for line in result.missing] == ["Salt"]
    entry.refresh_from_db()
    assert entry.status == Status.DONE


# --- A recipe that makes a food measured another way (food-model plan, F2) -------------------


@pytest.fixture
def rice_batch(ana: Any, household: Any, flour: Any) -> Recipe:
    """Makes 600 g of a catalog food, "Cooked rice", for 4 servings; the food keeps 3 days."""
    from catalog.models import Food

    Food.objects.create(
        key="cooked_rice", name_en="Cooked rice", name_fr="Riz cuit", measure_type="weight",
        unit="g", default_location="fridge", default_shelf_life_days=3,
    )  # fmt: skip
    data = RecipeInput(
        "Rice batch", 4, None, None, None, (IngredientInput("Wheat flour", D(200)),), (), (),
        output_food="Cooked rice", output_amount=D(600),
    )  # fmt: skip
    return recipe_services.create_recipe(actor=ana, household=household, data=data)


def test_the_output_is_scaled_to_the_portions_cooked_in_the_foods_unit(
    household: Any, rice_batch: Recipe
) -> None:
    entry = planned(household, rice_batch, kind=Kind.PREP, servings=8)
    output = cooking.cook_suggestion(household, entry).output
    assert (output.food.key, output.made, output.keep, output.location) == (
        "cooked_rice", D(1200), D(1200), "fridge",
    )  # fmt: skip
    assert output.expiry_date == TODAY + timedelta(days=3)  # the food's own shelf life
    plain = planned(household, rice_batch, kind=Kind.COOK, servings=2)
    assert cooking.cook_suggestion(household, plain).output.keep == 0
    assert cooking.cook_suggestion(household, plain).output.made == D(300)


def test_cooking_a_recipe_stores_the_amount_of_the_food_it_makes(
    ana: Any, household: Any, rice_batch: Recipe
) -> None:
    entry = planned(household, rice_batch, kind=Kind.PREP, servings=8)
    result = cooked(
        ana, household, entry, stored=(StoredOutput(D(1000), "fridge", TODAY + timedelta(days=3)),)
    )
    lot = StockItem.objects.get(household=household, food__key="cooked_rice")
    assert (lot.amount, lot.location, lot.source_recipe) == (D(1000), "fridge", rice_batch)
    assert [line.text for line in result.stored] == ["1 kg"]
    event = StockEvent.objects.get(item=lot)
    assert (event.kind, event.unit, event.amount) == (EventKind.PREPARED, "g", D(1000))


def test_what_was_made_can_be_split_and_a_zero_row_stores_nothing(
    ana: Any, household: Any, rice_batch: Recipe
) -> None:
    entry = planned(household, rice_batch, kind=Kind.PREP, servings=4)
    cooked(
        ana, household, entry,
        stored=(
            StoredOutput(D(400), "fridge", None),
            StoredOutput(D(200), "freezer", None),
            StoredOutput(D(0), "pantry", None),
        ),
    )  # fmt: skip
    places = dict(
        StockItem.objects.filter(food__key="cooked_rice").values_list("location", "amount")
    )
    assert places == {"fridge": D(400), "freezer": D(200)}


def test_cooked_food_is_then_available_to_other_recipes(
    ana: Any, household: Any, rice_batch: Recipe, flour: Any
) -> None:
    from catalog.models import Food
    from plans import coverage

    entry = planned(household, rice_batch, kind=Kind.PREP, servings=4)
    cooked(ana, household, entry, stored=(StoredOutput(D(600), "fridge", None),))
    rice = Food.objects.get(key="cooked_rice")
    assert coverage.stock_of(household).amounts[coverage.stock_key(rice.pk)] == D(600)
