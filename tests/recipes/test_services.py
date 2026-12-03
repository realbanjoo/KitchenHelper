"""Tests for custom recipe rules: resolving names, line rules, create, edit, delete, copy."""

from decimal import Decimal
from typing import Any

import pytest
from django.utils import translation

from catalog.measures import MeasureType
from catalog.models import Food
from households.errors import PermissionDeniedError
from inventory import services as inventory_services
from recipes import copying, services, validation
from recipes.errors import (
    InvalidRecipeError,
    LimitReachedError,
    RecipeNotFoundError,
    UnknownFoodError,
)
from recipes.models import Recipe
from recipes.services import IngredientInput, RecipeInput, StepInput, ToolInput
from tests.helpers import recipe_output

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

D = Decimal


def line(text: str, amount: str | None = "100", **extra: Any) -> IngredientInput:
    return IngredientInput(
        food=text,
        amount=D(amount) if amount is not None else None,
        measure_quantity=extra.get("measure_quantity"),
        measure_name=extra.get("measure_name", ""),
        note=extra.get("note", ""),
    )


def recipe_input(**overrides: Any) -> RecipeInput:
    values: dict[str, Any] = {
        "name": "My cake",
        "servings": 6,
        "prep_minutes": 15,
        "cook_minutes": 40,
        "keeps_days": 3,
        "ingredients": (line("Wheat flour", "250"), line("Milk", "200"), line("Salt", None)),
        "steps": (StepInput("Mix everything."), StepInput("Bake it.")),
        "tools": (ToolInput("Pan", True),),
    }
    values.update(overrides)
    return RecipeInput(**values)


def create(actor: Any, household: Any, **overrides: Any) -> Recipe:
    return services.create_recipe(actor=actor, household=household, data=recipe_input(**overrides))


@pytest.fixture(autouse=True)
def catalog(flour: Any, milk: Any, salt: Any, water: Any, onion: Any, pan: Any, pot: Any) -> None:
    """The catalog items the tests refer to by name."""


# --- Resolving typed names -------------------------------------------------------------------


@pytest.mark.parametrize(
    "text", ["Wheat flour", "wheat FLOUR", "Farine de blé", "farine de ble", "  farine   de blé "]
)
def test_an_ingredient_is_found_by_either_name_ignoring_case_and_accents(
    household: Any, flour: Any, text: str
) -> None:
    assert validation.Names(household).food(text) == flour


def test_a_households_custom_ingredient_is_found_but_another_households_is_not(
    ana: Any, marc: Any, household: Any, other_household: Any
) -> None:
    mine = inventory_services.create_food(
        actor=ana, household=household, name="Zaatar", measure_type=MeasureType.WEIGHT
    )
    inventory_services.create_food(
        actor=marc, household=other_household, name="Secret sauce", measure_type=MeasureType.VOLUME
    )
    assert validation.Names(household).food("zaatar") == mine
    with pytest.raises(UnknownFoodError):
        validation.Names(household).food("Secret sauce")


def test_the_catalog_wins_when_a_custom_item_has_the_same_name(
    ana: Any, household: Any, flour: Any
) -> None:
    from catalog.models import Food

    # The service refuses this name now, but a clash can still exist (a catalog seeded later).
    Food.objects.create(
        household=household,
        name_en="Wheat flour",
        measure_type="count",
        unit="item",
        default_location="pantry",
    )
    assert validation.Names(household).food("Wheat flour") == flour


def test_an_unknown_or_empty_name_is_an_error_that_names_what_was_typed(household: Any) -> None:
    with pytest.raises(UnknownFoodError, match="Unobtainium"):
        validation.Names(household).food("Unobtainium")
    with pytest.raises(UnknownFoodError):
        validation.Names(household).food("   ")


def test_always_available_ingredients_like_water_can_be_used_in_recipes(
    ana: Any, household: Any
) -> None:
    recipe = create(ana, household, ingredients=(line("Water", "500"),))
    assert recipe.ingredients.get().food.key == "water"


def test_tools_are_found_by_name_and_unknown_names_become_the_households_own(
    ana: Any, household: Any, pan: Any
) -> None:
    recipe = create(ana, household, tools=(ToolInput("poêle", True), ToolInput("Mandoline", False)))
    by_name = {t.tool.name_en: t for t in recipe.tools.select_related("tool")}
    assert by_name[pan.name_en].required is True and by_name[pan.name_en].tool == pan
    mandoline = by_name["Mandoline"]
    assert mandoline.required is False and mandoline.tool.household_id == household.pk


# --- Creating --------------------------------------------------------------------------------


def test_a_recipe_is_created_with_its_lines_in_order(ana: Any, household: Any) -> None:
    recipe = create(ana, household)
    assert (recipe.household_id, recipe.key, recipe.name_en, recipe.servings) == (
        household.pk,
        None,
        "My cake",
        6,
    )
    assert (recipe.prep_minutes, recipe.cook_minutes, recipe.keeps_days) == (15, 40, 3)
    lines = list(recipe.ingredients.order_by("position"))
    assert [(i.position, i.food.key, i.quantity) for i in lines] == [
        (1, "flour", D(250)),
        (2, "milk", D(200)),
        (3, "salt", None),
    ]
    assert [s.text_en for s in recipe.steps.order_by("position")] == ["Mix everything.", "Bake it."]


def test_a_display_measure_and_a_note_are_stored_on_the_line(ana: Any, household: Any) -> None:
    recipe = create(
        ana,
        household,
        ingredients=(
            line("Wheat flour", "225", measure_quantity=D(3), measure_name="pot", note="sifted"),
        ),
    )
    stored = recipe.ingredients.get()
    assert (stored.measure_quantity, stored.measure_en, stored.note_en) == (D(3), "pot", "sifted")


def test_a_recipe_may_have_no_lines_steps_or_tools(ana: Any, household: Any) -> None:
    recipe = create(
        ana,
        household,
        ingredients=(),
        steps=(),
        tools=(),
        prep_minutes=None,
        cook_minutes=None,
        keeps_days=None,
    )
    assert recipe.pk and not recipe.ingredients.exists()


@pytest.mark.parametrize("name", ["", "   "])
def test_a_recipe_needs_a_name(ana: Any, household: Any, name: str) -> None:
    with pytest.raises(InvalidRecipeError):
        create(ana, household, name=name)


@pytest.mark.parametrize("servings", [0, 101, -2])
def test_servings_must_be_between_1_and_100(ana: Any, household: Any, servings: int) -> None:
    with pytest.raises(InvalidRecipeError, match="servings"):
        create(ana, household, servings=servings)


def test_names_are_unique_per_household_ignoring_case(
    ana: Any, marc: Any, household: Any, other_household: Any
) -> None:
    create(ana, household)
    create(marc, other_household)  # another household may reuse the name
    with pytest.raises(InvalidRecipeError, match="already have"):
        create(ana, household, name="MY CAKE")


def test_outsiders_cannot_create_but_admins_can(marc: Any, household: Any, make_admin: Any) -> None:
    with pytest.raises(PermissionDeniedError):
        create(marc, household)
    assert create(make_admin(), household).household_id == household.pk


# --- The rules for lines ---------------------------------------------------------------------


@pytest.mark.parametrize("amount", [None, "0", "-5", "1.2345", "99999999"])
def test_an_amount_ingredient_needs_a_sensible_amount(
    ana: Any, household: Any, amount: str | None
) -> None:
    with pytest.raises(InvalidRecipeError, match="Food 1"):
        create(ana, household, ingredients=(line("Wheat flour", amount),))


def test_a_level_ingredient_cannot_have_an_amount(ana: Any, household: Any) -> None:
    with pytest.raises(InvalidRecipeError, match="Salt"):
        create(ana, household, ingredients=(line("Salt", "5"),))


@pytest.mark.parametrize(
    "extra",
    [
        {"measure_quantity": D(3)},  # an amount without a name
        {"measure_name": "pot"},  # a name without an amount
        {"measure_quantity": D(0), "measure_name": "pot"},
        {"measure_quantity": D(-1), "measure_name": "pot"},
    ],
)
def test_a_display_measure_needs_both_an_amount_and_a_name(
    ana: Any, household: Any, extra: dict[str, Any]
) -> None:
    with pytest.raises(InvalidRecipeError):
        create(ana, household, ingredients=(line("Wheat flour", "100", **extra),))


def test_a_level_ingredient_may_carry_a_display_measure(ana: Any, household: Any) -> None:
    recipe = create(
        ana,
        household,
        ingredients=(line("Salt", None, measure_quantity=D("0.5"), measure_name="pot"),),
    )
    assert recipe.ingredients.get().measure_quantity == D("0.5")


def test_an_unknown_ingredient_is_reported_with_its_line_number(ana: Any, household: Any) -> None:
    with pytest.raises(UnknownFoodError, match="Food 2"):
        create(ana, household, ingredients=(line("Wheat flour"), line("Dragon egg")))
    assert not Recipe.objects.exists()  # nothing half saved


@pytest.mark.parametrize("steps", [(StepInput("   "),), (StepInput("x" * 1001),)])
def test_steps_need_text_within_the_limit(
    ana: Any, household: Any, steps: tuple[StepInput, ...]
) -> None:
    with pytest.raises(InvalidRecipeError, match="Step 1"):
        create(ana, household, steps=steps)


def test_long_names_and_notes_are_refused(ana: Any, household: Any) -> None:
    with pytest.raises(InvalidRecipeError):
        create(ana, household, name="x" * 121)
    with pytest.raises(InvalidRecipeError, match="Food 1"):
        create(ana, household, ingredients=(line("Wheat flour", note="n" * 201),))
    with pytest.raises(InvalidRecipeError, match="Food 1"):
        create(
            ana,
            household,
            ingredients=(line("Wheat flour", measure_quantity=D(1), measure_name="m" * 61),),
        )


def test_lines_and_recipes_are_capped(
    ana: Any, household: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(validation, "MAX_FOOD_LINES", 2)
    monkeypatch.setattr(validation, "MAX_STEPS", 1)
    monkeypatch.setattr(validation, "MAX_TOOL_LINES", 1)
    monkeypatch.setattr(validation, "MAX_RECIPES", 1)
    with pytest.raises(LimitReachedError):
        create(ana, household, ingredients=(line("Wheat flour"), line("Milk"), line("Onion", "1")))
    with pytest.raises(LimitReachedError):
        create(ana, household, steps=(StepInput("a"), StepInput("b")))
    with pytest.raises(LimitReachedError):
        create(ana, household, tools=(ToolInput("Pan", True), ToolInput("Pot", True)))
    small = {"ingredients": (line("Wheat flour"),), "steps": (StepInput("a"),), "tools": ()}
    create(ana, household, **small)
    with pytest.raises(LimitReachedError):
        create(ana, household, name="Another", **small)


def test_the_same_ingredient_may_appear_on_two_lines(ana: Any, household: Any) -> None:
    recipe = create(
        ana,
        household,
        ingredients=(line("Wheat flour", "200"), line("Wheat flour", "50", note="to dust")),
    )
    assert recipe.ingredients.count() == 2


# --- Editing, deleting, copying --------------------------------------------------------------


def test_updating_replaces_the_lines_and_keeps_the_recipe(ana: Any, household: Any) -> None:
    recipe = create(ana, household)
    updated = services.update_recipe(
        actor=ana,
        household=household,
        recipe=recipe,
        data=recipe_input(
            name="Better cake", servings=8, ingredients=(line("Milk", "300"),), steps=(), tools=()
        ),
    )
    assert updated.pk == recipe.pk and updated.name_en == "Better cake" and updated.servings == 8
    assert [i.food.key for i in updated.ingredients.all()] == ["milk"]
    assert not updated.steps.exists() and not updated.tools.exists()


def test_a_failed_update_changes_nothing(ana: Any, household: Any) -> None:
    recipe = create(ana, household)
    with pytest.raises(UnknownFoodError):
        services.update_recipe(
            actor=ana,
            household=household,
            recipe=recipe,
            data=recipe_input(name="Changed", ingredients=(line("Dragon egg"),)),
        )
    recipe.refresh_from_db()
    assert recipe.name_en == "My cake" and recipe.ingredients.count() == 3


def test_a_recipe_can_keep_its_own_name_but_not_take_another_recipes(
    ana: Any, household: Any
) -> None:
    first = create(ana, household)
    second = create(ana, household, name="Pancakes")
    services.update_recipe(actor=ana, household=household, recipe=first, data=recipe_input())
    with pytest.raises(InvalidRecipeError, match="already have"):
        services.update_recipe(
            actor=ana, household=household, recipe=second, data=recipe_input(name="my CAKE")
        )


def test_catalog_recipes_and_other_households_recipes_cannot_be_edited_or_deleted(
    ana: Any, marc: Any, household: Any, other_household: Any
) -> None:
    catalog_recipe = Recipe.objects.create(
        **recipe_output(), key="pancakes", name_en="Pancakes", name_fr="Crêpes", servings=4
    )
    theirs = create(marc, other_household)
    for target in (catalog_recipe, theirs):
        with pytest.raises(RecipeNotFoundError):
            services.update_recipe(
                actor=ana, household=household, recipe=target, data=recipe_input()
            )
        with pytest.raises(RecipeNotFoundError):
            services.delete_recipe(actor=ana, household=household, recipe=target)
    assert Recipe.objects.count() == 2


def test_deleting_removes_the_recipe_and_its_lines(ana: Any, household: Any) -> None:
    recipe = create(ana, household)
    services.delete_recipe(actor=ana, household=household, recipe=recipe)
    assert not Recipe.objects.exists()
    with pytest.raises(RecipeNotFoundError):
        services.delete_recipe(actor=ana, household=household, recipe=recipe)


def test_outsiders_cannot_edit_or_delete(ana: Any, marc: Any, household: Any) -> None:
    recipe = create(ana, household)
    with pytest.raises(PermissionDeniedError):
        services.delete_recipe(actor=marc, household=household, recipe=recipe)
    with pytest.raises(PermissionDeniedError):
        services.update_recipe(actor=marc, household=household, recipe=recipe, data=recipe_input())


def make_catalog_recipe(flour: Any, salt: Any, pan: Any) -> Recipe:
    from recipes.models import RecipeIngredient, RecipeStep, RecipeTool

    recipe = Recipe.objects.create(
        **recipe_output(),
        key="pancakes",
        name_en="Pancakes",
        name_fr="Crêpes",
        servings=4,
        prep_minutes=10,
        keeps_days=2,
    )
    RecipeIngredient.objects.create(
        recipe=recipe,
        position=1,
        food=flour,
        quantity=D(250),
        measure_quantity=D(2),
        measure_en="cup",
        measure_fr="tasse",
        note_en="sifted",
        note_fr="tamisée",
    )
    RecipeIngredient.objects.create(recipe=recipe, position=2, food=salt)
    RecipeStep.objects.create(recipe=recipe, position=1, text_en="Mix.", text_fr="Mélanger.")
    RecipeTool.objects.create(recipe=recipe, tool=pan, required=True)
    return recipe


def test_copying_a_catalog_recipe_makes_an_editable_copy_in_the_active_language(
    ana: Any, household: Any, flour: Any, salt: Any, pan: Any
) -> None:
    original = make_catalog_recipe(flour, salt, pan)
    with translation.override("fr"):
        copy = services.copy_to_household(actor=ana, household=household, recipe=original)
    assert (copy.household_id, copy.key, copy.name_en) == (household.pk, None, "Crêpes (copie)")
    assert (copy.servings, copy.prep_minutes, copy.keeps_days) == (4, 10, 2)
    first, second = copy.ingredients.order_by("position")
    assert (first.food_id, first.quantity, first.measure_en, first.note_en) == (
        flour.pk,
        D(250),
        "tasse",
        "tamisée",
    )
    assert (second.food_id, second.quantity) == (salt.pk, None)
    assert copy.steps.get().text_en == "Mélanger."
    assert copy.tools.get().tool_id == pan.pk
    assert Recipe.objects.get(pk=original.pk).ingredients.count() == 2  # the original is untouched


def test_copies_get_numbered_names_and_own_recipes_can_be_copied(
    ana: Any, household: Any, flour: Any, salt: Any, pan: Any
) -> None:
    original = make_catalog_recipe(flour, salt, pan)
    with translation.override("en"):
        first = services.copy_to_household(actor=ana, household=household, recipe=original)
        second = services.copy_to_household(actor=ana, household=household, recipe=original)
        third = services.copy_to_household(actor=ana, household=household, recipe=first)
    assert [first.name_en, second.name_en, third.name_en] == [
        "Pancakes (copy)",
        "Pancakes (copy 2)",
        "Pancakes (copy) (copy)",
    ]


def test_another_households_recipe_cannot_be_copied_and_the_cap_applies(
    ana: Any, marc: Any, household: Any, other_household: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    theirs = create(marc, other_household)
    with pytest.raises(RecipeNotFoundError):
        services.copy_to_household(actor=ana, household=household, recipe=theirs)
    mine = create(ana, household)
    monkeypatch.setattr(validation, "MAX_RECIPES", 1)
    with pytest.raises(LimitReachedError):
        services.copy_to_household(actor=ana, household=household, recipe=mine)


def test_ingredients_in_use_are_never_lost_when_a_recipe_is_deleted(
    ana: Any, household: Any, flour: Any
) -> None:
    recipe = create(ana, household)
    services.delete_recipe(actor=ana, household=household, recipe=recipe)
    assert Food.objects.filter(pk=flour.pk).exists()


def test_a_double_tapped_copy_picks_the_next_free_name_instead_of_failing(
    ana: Any, household: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = Recipe.objects.create(
        **recipe_output(), key="p", name_en="Pancakes", name_fr="Crêpes", servings=4
    )
    taken = services.copy_to_household(actor=ana, household=household, recipe=source)
    real = copying._copy_name
    names = iter([taken.name_en])  # the first guess was taken by the other tap a moment ago
    monkeypatch.setattr(copying, "_copy_name", lambda h, n: next(names, None) or real(h, n))
    second = services.copy_to_household(actor=ana, household=household, recipe=source)
    assert second.name_en != taken.name_en and second.household == household


def test_a_tool_listed_twice_is_needed_if_either_row_says_so(
    ana: Any, household: Any, flour: Any, pan: Any
) -> None:
    data = RecipeInput(
        "Two pans",
        2,
        None,
        None,
        None,
        (IngredientInput("Wheat flour", Decimal(100)),),
        (),
        (ToolInput("Pan", False), ToolInput("Pan", True)),
    )
    recipe = services.create_recipe(actor=ana, household=household, data=data)
    assert recipe.tools.get().required is True


# --- What a recipe makes (food-model plan, F2) ---


def test_a_recipe_without_an_output_makes_a_dish_named_like_it(ana: Any, household: Any) -> None:
    recipe = services.create_recipe(
        actor=ana, household=household, data=recipe_input(name="My cake", servings=6)
    )
    food = recipe.output_food
    assert (food.household, food.name_en, food.measure_type) == (household, "My cake", "portions")
    assert recipe.output_amount == Decimal(6)  # one portion per serving


def test_two_recipes_do_not_share_a_dish_unless_they_share_a_name(ana: Any, household: Any) -> None:
    first = services.create_recipe(actor=ana, household=household, data=recipe_input(name="Soup"))
    second = services.create_recipe(actor=ana, household=household, data=recipe_input(name="Stew"))
    assert first.output_food != second.output_food


def test_a_recipe_can_make_any_food_in_its_unit(ana: Any, household: Any, flour: Any) -> None:
    recipe = services.create_recipe(
        actor=ana,
        household=household,
        data=recipe_input(
            name="Flour mix", output_food="farine de blé", output_amount=Decimal(600)
        ),
    )
    assert (recipe.output_food, recipe.output_amount) == (flour, Decimal(600))


@pytest.mark.parametrize(
    ("food", "amount", "message"),
    [
        ("Salt", Decimal(1), "cannot be made"),  # by level
        ("Water", Decimal(1), "cannot be made"),  # always at hand
        ("Wheat flour", None, "amount made"),
        ("Wheat flour", Decimal(0), "amount made"),
    ],
)
def test_an_output_that_cannot_be_made_or_has_no_amount_is_refused(
    ana: Any,
    household: Any,
    flour: Any,
    salt: Any,
    water: Any,
    food: str,
    amount: Any,
    message: str,
) -> None:
    with pytest.raises(InvalidRecipeError, match=message):
        services.create_recipe(
            actor=ana,
            household=household,
            data=recipe_input(output_food=food, output_amount=amount),
        )


def test_an_unknown_output_food_is_named_in_the_error(ana: Any, household: Any) -> None:
    with pytest.raises(UnknownFoodError, match="Unobtainium"):
        services.create_recipe(
            actor=ana,
            household=household,
            data=recipe_input(output_food="Unobtainium", output_amount=Decimal(1)),
        )
    assert not Recipe.objects.exists()  # nothing was created, not even the default dish


def test_editing_keeps_the_dish_the_recipe_already_makes_even_when_it_is_renamed(
    ana: Any, household: Any
) -> None:
    recipe = services.create_recipe(actor=ana, household=household, data=recipe_input(name="Soup"))
    dish = recipe.output_food
    services.update_recipe(
        actor=ana, household=household, recipe=recipe, data=recipe_input(name="Better soup")
    )
    recipe.refresh_from_db()
    assert recipe.output_food == dish


def test_editing_can_change_what_the_recipe_makes(ana: Any, household: Any, flour: Any) -> None:
    recipe = services.create_recipe(actor=ana, household=household, data=recipe_input())
    services.update_recipe(
        actor=ana,
        household=household,
        recipe=recipe,
        data=recipe_input(output_food="Wheat flour", output_amount=Decimal(300)),
    )
    recipe.refresh_from_db()
    assert (recipe.output_food, recipe.output_amount) == (flour, Decimal(300))


def test_a_copy_makes_the_same_food_as_the_original(ana: Any, household: Any) -> None:
    catalog = Recipe.objects.create(
        key="pie", name_en="Pie", name_fr="Tarte", servings=4, **recipe_output(output_amount=8)
    )
    copy = services.copy_to_household(actor=ana, household=household, recipe=catalog)
    assert (copy.output_food, copy.output_amount) == (catalog.output_food, Decimal(8))
