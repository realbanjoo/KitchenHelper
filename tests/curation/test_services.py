"""Tests for catalog curation: promote and merge what households created themselves."""

from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest
from django.core.exceptions import PermissionDenied

from catalog.models import CatalogChange, Food, Tool
from curation import foods
from curation import services as curation
from curation.services import CurationError
from inventory.models import EventKind, OwnedTool, StockEvent, StockItem
from plans.models import PlanEntry
from recipes.models import Recipe, RecipeIngredient, RecipeTool
from tests.helpers import recipe_output

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


@pytest.fixture
def root(make_admin: Callable[..., Any]) -> Any:
    return make_admin(email="root@example.org")


def mine_tool(household: Any, name: str, *, reuse: bool = False) -> Tool:
    """A tool of the household (the one already called that when ``reuse``)."""
    if reuse:
        found = Tool.objects.filter(household=household, name_en__iexact=name).first()
        if found is not None:
            return found
    return Tool.objects.create(household=household, name_en=name)


def custom_food(household: Any, name: str = "Cheese", **fields: Any) -> Food:
    values: dict[str, Any] = {
        "measure_type": "weight",
        "unit": "g",
        "default_location": "fridge",
        **fields,
    }
    return Food.objects.create(household=household, name_en=name, **values)


def stock(household: Any, food: Food, amount: str | None = "500", **fields: Any) -> StockItem:
    values: dict[str, Any] = {"location": "fridge", **fields}
    if amount is None:
        values.setdefault("level", "full")
    else:
        values["amount"] = Decimal(amount)
    return StockItem.objects.create(household=household, food=food, **values)


def event(household: Any, food: Food, amount: str = "100") -> StockEvent:
    return StockEvent.objects.create(
        household=household,
        kind=EventKind.USED,
        food=food,
        item_name=food.name_en,
        unit=food.unit,
        amount=Decimal(amount),
    )


def recipe_with(household: Any, food: Food, quantity: str = "200", name: str = "Gratin") -> Recipe:
    recipe = Recipe.objects.create(household=household, name_en=name, **recipe_output())
    RecipeIngredient.objects.create(
        recipe=recipe, position=1, food=food, quantity=Decimal(quantity)
    )
    return recipe


def promote(root: Any, food: Food, **fields: Any) -> Food:
    values: dict[str, Any] = {"key": "cheese", "name_en": "Cheese", "name_fr": "Fromage"}
    values.update(fields)
    return curation.promote_food(actor=root, food=food, **values)


# --- Promote a food ---


def test_promote_turns_the_same_row_into_a_catalog_food(root: Any, household: Any) -> None:
    food = custom_food(household)
    line, past = stock(household, food), event(household, food)
    recipe = recipe_with(household, food)

    promoted = promote(root, food)

    assert promoted.pk == food.pk
    food.refresh_from_db()
    assert food.household_id is None and food.key == "cheese" and food.name_fr == "Fromage"
    line.refresh_from_db()
    past.refresh_from_db()
    assert (line.food_id, line.amount) == (food.pk, Decimal("500"))
    assert (past.food_id, past.amount) == (food.pk, Decimal("100"))
    assert recipe.ingredients.get().food_id == food.pk
    change = CatalogChange.objects.get()
    assert change.kind == "promote_food" and change.actor == root


def test_promote_with_a_unit_change_scales_every_amount_once(root: Any, household: Any) -> None:
    food = custom_food(household, default_pack_size=Decimal("250"))
    line, past = stock(household, food, "500"), event(household, food, "100")
    recipe = recipe_with(household, food, "200")
    recipe.output_food = food
    recipe.output_amount = Decimal("400")
    recipe.save()

    promote(root, food, measure_type="volume", factor=Decimal("2"))

    food.refresh_from_db()
    assert (food.measure_type, food.unit) == ("volume", "ml")
    assert food.default_pack_size == Decimal("500.000")
    for row, expected in ((line, "1000"), (past, "200")):
        row.refresh_from_db()
        assert row.amount == Decimal(expected)
    past.refresh_from_db()
    assert past.unit == "ml"
    assert recipe.ingredients.get().quantity == Decimal("400")
    recipe.refresh_from_db()
    assert recipe.output_amount == Decimal("800")


@pytest.mark.parametrize("factor", [None, Decimal("0"), Decimal("-1")])
def test_promote_with_a_unit_change_needs_a_positive_factor(
    root: Any, household: Any, factor: Decimal | None
) -> None:
    food = custom_food(household)
    with pytest.raises(CurationError):
        promote(root, food, measure_type="volume", factor=factor)
    food.refresh_from_db()
    assert food.household_id == household.pk


def test_promote_refuses_level_to_amount_and_back(root: Any, household: Any) -> None:
    food = custom_food(household)
    with pytest.raises(CurationError):
        promote(root, food, measure_type="level", factor=Decimal("1"))
    pinch = custom_food(household, "Pinch", measure_type="level", unit="level")
    with pytest.raises(CurationError):
        promote(root, pinch, key="pinch", measure_type="weight", factor=Decimal("1"))


@pytest.mark.parametrize(
    "fields",
    [{"key": "Bad Key"}, {"key": "flour"}, {"name_fr": ""}, {"name_en": ""}],
)
def test_promote_refuses_bad_keys_and_missing_names(
    root: Any, household: Any, flour: Food, fields: dict[str, str]
) -> None:
    with pytest.raises(CurationError):
        promote(root, custom_food(household), **fields)


def test_promote_refuses_a_catalog_food(root: Any, flour: Food) -> None:
    with pytest.raises(CurationError):
        promote(root, flour, key="flour2")


def test_promote_refuses_when_the_rounding_hits_zero(root: Any, household: Any) -> None:
    food = custom_food(household)
    stock(household, food, "0.001")
    with pytest.raises(CurationError):
        promote(root, food, measure_type="volume", factor=Decimal("0.1"))
    food.refresh_from_db()
    assert food.household_id == household.pk and food.measure_type == "weight"


def test_only_admins_can_curate(ana: Any, household: Any) -> None:
    with pytest.raises(PermissionDenied):
        promote(ana, custom_food(household))


def test_preview_counts_what_will_change_and_writes_nothing(root: Any, household: Any) -> None:
    food = custom_food(household)
    stock(household, food)
    event(household, food)
    recipe_with(household, food)

    preview = curation.preview_promote_food(food=food, measure_type="volume", factor=Decimal("2"))

    assert (preview.stock_lines, preview.events, preview.recipe_lines) == (1, 1, 1)
    assert preview.households == 1 and preview.problems == []
    food.refresh_from_db()
    assert food.household_id == household.pk and not CatalogChange.objects.exists()


def test_confirm_refuses_when_the_data_changed_after_the_preview(root: Any, household: Any) -> None:
    food = custom_food(household)
    stock(household, food)
    preview = curation.preview_promote_food(food=food)
    stock(household, food, "20")  # a household added a line meanwhile
    with pytest.raises(CurationError):
        promote(root, food, expected=preview)


# --- Merge foods ---


def test_merge_moves_every_households_data_to_the_catalog_food(
    root: Any, household: Any, other_household: Any
) -> None:
    target = Food.objects.create(
        key="cheese",
        name_en="Cheese",
        name_fr="Fromage",
        measure_type="weight",
        unit="g",
        default_location="fridge",
    )
    mine, theirs = custom_food(household, "Gruyere"), custom_food(other_household, "Fromage")
    line, other_line = stock(household, mine), stock(other_household, theirs, "50")
    past = event(other_household, theirs)
    recipe = recipe_with(household, mine)

    curation.merge_foods(actor=root, sources=[mine, theirs], target=target)

    assert not Food.objects.filter(pk__in=[mine.pk, theirs.pk]).exists()
    for row in (line, other_line, past):
        row.refresh_from_db()
        assert row.food_id == target.pk
    other_line.refresh_from_db()
    assert other_line.amount == Decimal("50")
    assert recipe.ingredients.get().food_id == target.pk
    past.refresh_from_db()
    assert past.item_name == "Fromage"  # the name as it was saved stays
    assert CatalogChange.objects.get().kind == "merge_foods"


def test_merge_converts_with_the_factor_when_units_differ(root: Any, household: Any) -> None:
    target = Food.objects.create(
        key="egg_box",
        name_en="Eggs",
        name_fr="Oeufs",
        measure_type="count",
        unit="item",
        default_location="fridge",
    )
    source = custom_food(household, "Dozen eggs", measure_type="weight", unit="g")
    stock(household, source, "600")

    with pytest.raises(CurationError):  # a factor is needed when the unit differs
        curation.merge_foods(actor=root, sources=[source], target=target)
    curation.merge_foods(
        actor=root, sources=[source], target=target, factors={source.pk: Decimal("0.02")}
    )

    assert StockItem.objects.get().amount == Decimal("12.000")


def test_merge_sums_lines_of_the_same_recipe(root: Any, household: Any, flour: Food) -> None:
    source = custom_food(household, "Flour", measure_type="weight", unit="g")
    recipe = recipe_with(household, flour, "300")
    RecipeIngredient.objects.create(recipe=recipe, position=2, food=source, quantity=Decimal("200"))

    curation.merge_foods(actor=root, sources=[source], target=flour)

    line = recipe.ingredients.get()
    assert (line.food_id, line.quantity) == (flour.pk, Decimal("500"))


def test_merge_moves_a_recipes_output(root: Any, household: Any, flour: Food) -> None:
    source = custom_food(household, "Flour")
    recipe = Recipe.objects.create(
        household=household,
        name_en="Dough",
        output_food=source,
        output_amount=Decimal("100"),
    )

    curation.merge_foods(actor=root, sources=[source], target=flour)

    recipe.refresh_from_db()
    assert recipe.output_food_id == flour.pk


def test_merge_refuses_wrong_targets_and_sources(
    root: Any, household: Any, flour: Food, milk: Food
) -> None:
    mine, other = custom_food(household), custom_food(household, "Other")
    with pytest.raises(CurationError):
        curation.merge_foods(actor=root, sources=[mine], target=other)  # target not catalog
    with pytest.raises(CurationError):
        curation.merge_foods(actor=root, sources=[milk], target=flour)  # source is catalog
    with pytest.raises(CurationError):
        curation.merge_foods(actor=root, sources=[], target=flour)


def test_merge_refuses_level_to_amount(root: Any, household: Any, flour: Food) -> None:
    pinch = custom_food(household, "Pinch", measure_type="level", unit="level")
    with pytest.raises(CurationError):
        curation.merge_foods(
            actor=root, sources=[pinch], target=flour, factors={pinch.pk: Decimal("1")}
        )


def test_merge_changes_nothing_when_it_fails_halfway(
    root: Any, household: Any, other_household: Any, flour: Food, monkeypatch: Any
) -> None:
    mine, theirs = custom_food(household), custom_food(other_household)
    line = stock(household, mine)
    mine_id, theirs_id = mine.pk, theirs.pk

    def boom(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("disk full")

    monkeypatch.setattr(foods, "record", boom)
    with pytest.raises(RuntimeError):
        curation.merge_foods(actor=root, sources=[mine, theirs], target=flour)

    line.refresh_from_db()
    assert line.food_id == mine_id and Food.objects.filter(pk=theirs_id).exists()


# --- Recipes and tools ---


def test_promote_recipe_needs_every_part_in_the_catalog(
    root: Any, household: Any, flour: Food
) -> None:
    recipe = recipe_with(household, custom_food(household))
    with pytest.raises(CurationError) as raised:
        curation.promote_recipe(
            actor=root, recipe=recipe, key="gratin", name_en="Gratin", name_fr="Gratin"
        )
    assert "Cheese" in str(raised.value)
    recipe.refresh_from_db()
    assert recipe.household_id == household.pk


def test_promote_recipe_keeps_the_row_and_plan_items(
    root: Any, household: Any, flour: Food, pan: Tool
) -> None:
    recipe = recipe_with(household, flour)
    RecipeTool.objects.create(recipe=recipe, tool=pan)
    entry = PlanEntry.objects.create(
        household=household, kind="cook", recipe=recipe, title="Gratin", servings=2
    )

    curation.promote_recipe(
        actor=root, recipe=recipe, key="gratin", name_en="Gratin", name_fr="Gratin"
    )

    recipe.refresh_from_db()
    entry.refresh_from_db()
    assert recipe.household_id is None and recipe.key == "gratin"
    assert entry.recipe_id == recipe.pk
    assert CatalogChange.objects.get().kind == "promote_recipe"


def test_promote_recipe_refuses_a_key_in_use_and_a_custom_tool(
    root: Any, household: Any, flour: Food
) -> None:
    recipe = recipe_with(household, flour)
    Recipe.objects.create(key="gratin", name_en="G", name_fr="G", **recipe_output())
    with pytest.raises(CurationError):
        curation.promote_recipe(
            actor=root, recipe=recipe, key="gratin", name_en="Gratin", name_fr="Gratin"
        )
    RecipeTool.objects.create(
        recipe=recipe, tool=Tool.objects.create(household=household, name_en="Grater")
    )
    with pytest.raises(CurationError):
        curation.promote_recipe(
            actor=root, recipe=recipe, key="gratin2", name_en="Gratin", name_fr="Gratin"
        )


def test_promote_tool_relinks_owners_and_recipe_lines(
    root: Any, household: Any, other_household: Any, flour: Food, pan: Tool
) -> None:
    OwnedTool.objects.create(household=household, tool=mine_tool(household, "Frying pan"))
    OwnedTool.objects.create(
        household=other_household, tool=mine_tool(other_household, "frying PAN")
    )
    OwnedTool.objects.create(household=other_household, tool=pan)  # already owns the catalog pan
    recipe = recipe_with(household, flour)
    RecipeTool.objects.create(recipe=recipe, tool=mine_tool(household, "Frying Pan", reuse=True))

    tool = curation.promote_tool(
        actor=root, name="Frying pan", key="frying_pan", name_en="Frying pan", name_fr="Poêle"
    )

    assert not Tool.objects.filter(household__isnull=False).exists()
    assert OwnedTool.objects.filter(household=household).get().tool_id == tool.pk
    assert OwnedTool.objects.filter(household=other_household).count() == 2
    assert recipe.tools.get().tool_id == tool.pk
    assert CatalogChange.objects.get().kind == "promote_tool"


def test_promote_tool_can_use_an_existing_catalog_tool(
    root: Any, household: Any, pan: Tool
) -> None:
    OwnedTool.objects.create(household=household, tool=mine_tool(household, "Skillet"))
    tool = curation.promote_tool(actor=root, name="Skillet", existing=pan)
    assert tool.pk == pan.pk and OwnedTool.objects.get().tool_id == pan.pk


def test_promote_tool_refuses_an_unknown_name(root: Any, pan: Tool) -> None:
    with pytest.raises(CurationError):
        curation.promote_tool(actor=root, name="Nothing", existing=pan)


# --- Review findings ---


def test_merge_rejects_a_factor_for_a_source_that_already_matches(
    root: Any, household: Any, other_household: Any, flour: Food
) -> None:
    same = custom_food(household, "Flour")
    stock(household, same, "1000")
    with pytest.raises(CurationError):
        curation.merge_foods(
            actor=root, sources=[same], target=flour, factors={same.pk: Decimal("50")}
        )
    assert StockItem.objects.get().amount == Decimal("1000")


def test_merge_only_sums_lines_of_recipes_it_touched(
    root: Any, household: Any, other_household: Any, flour: Food
) -> None:
    untouched = recipe_with(household, flour, "200", name="Dough")
    RecipeIngredient.objects.create(
        recipe=untouched, position=2, food=flour, quantity=Decimal("50"), note_en="sauce"
    )
    source = custom_food(other_household, "Flour")

    curation.merge_foods(actor=root, sources=[source], target=flour)

    assert untouched.ingredients.count() == 2


def test_preview_flags_a_conversion_that_loses_precision(root: Any, household: Any) -> None:
    food = custom_food(household)
    stock(household, food, "0.004")
    preview = curation.preview_promote_food(
        food=food, measure_type="volume", factor=Decimal("0.236588")
    )
    assert preview.problems
    big = custom_food(household, "Big")
    stock(household, big, "9999999")
    assert curation.preview_promote_food(
        food=big, measure_type="volume", factor=Decimal("1000")
    ).problems


def test_promote_with_a_new_measure_and_factor_one_updates_event_units(
    root: Any, household: Any
) -> None:
    food = custom_food(household)
    past = event(household, food)
    promote(root, food, measure_type="volume", factor=Decimal("1"))
    past.refresh_from_db()
    assert past.unit == "ml"


def test_promote_refuses_a_name_already_in_the_catalog(
    root: Any, household: Any, flour: Food
) -> None:
    with pytest.raises(CurationError):
        promote(root, custom_food(household, "Flour"), key="flour_two", name_en="wheat FLOUR")


def test_promote_tool_matches_names_like_the_list_does(
    root: Any, household: Any, other_household: Any, pan: Tool
) -> None:
    OwnedTool.objects.create(household=household, tool=mine_tool(household, "Café pot"))
    OwnedTool.objects.create(
        household=other_household, tool=mine_tool(other_household, "cafe  pot")
    )
    curation.promote_tool(actor=root, name="Café pot", existing=pan)
    assert OwnedTool.objects.filter(tool=pan).count() == 2
    with pytest.raises(CurationError):  # nothing is left under that name
        curation.preview_promote_tool(name="Café pot")
