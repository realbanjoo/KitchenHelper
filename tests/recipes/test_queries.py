"""Tests for what the recipe pages read: the list, the filters and the scaled detail."""

from decimal import Decimal
from typing import Any

import pytest
from django.utils import translation

from inventory import tools as inventory_tools
from recipes import queries, services
from recipes.errors import RecipeNotFoundError
from recipes.models import Recipe, RecipeIngredient, RecipeStep, RecipeTool
from recipes.services import IngredientInput, RecipeInput, StepInput, ToolInput
from tests.helpers import recipe_output

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

D = Decimal


@pytest.fixture(autouse=True)
def catalog(flour: Any, milk: Any, salt: Any, onion: Any, pan: Any, pot: Any) -> None:
    """The catalog items the tests refer to."""


def make(actor: Any, household: Any, name: str = "My cake", **overrides: Any) -> Recipe:
    values: dict[str, Any] = {
        "name": name,
        "servings": 4,
        "prep_minutes": 10,
        "cook_minutes": 30,
        "keeps_days": 2,
        "ingredients": (
            IngredientInput("Wheat flour", D(400)),
            IngredientInput("Onion", D(1)),
            IngredientInput("Salt", None, measure_quantity=D(1), measure_name="pinch"),
        ),
        "steps": (StepInput("Mix."), StepInput("Bake.")),
        "tools": (ToolInput("Pan", True), ToolInput("Pot", False)),
    }
    values.update(overrides)
    return services.create_recipe(actor=actor, household=household, data=RecipeInput(**values))


def catalog_recipe(
    name_en: str = "Pancakes", name_fr: str = "Crêpes", key: str = "pancakes"
) -> Recipe:
    return Recipe.objects.create(
        **recipe_output(), key=key, name_en=name_en, name_fr=name_fr, servings=4
    )


# --- The list --------------------------------------------------------------------------------


def test_the_list_holds_catalog_recipes_and_only_this_households_own(
    ana: Any, marc: Any, household: Any, other_household: Any
) -> None:
    catalog_recipe()
    make(ana, household, "Mine")
    make(marc, other_household, "Theirs")
    rows = queries.recipes_for_household(household)
    assert [(r.label, r.mine) for r in rows] == [("Mine", True), ("Pancakes", False)]


def test_the_scope_filter_and_the_active_language(ana: Any, household: Any) -> None:
    catalog_recipe()
    make(ana, household, "Mine")
    assert [r.label for r in queries.recipes_for_household(household, scope="mine")] == ["Mine"]
    assert [r.label for r in queries.recipes_for_household(household, scope="catalog")] == [
        "Pancakes"
    ]
    with translation.override("fr"):
        assert [r.label for r in queries.recipes_for_household(household, scope="catalog")] == [
            "Crêpes"
        ]


def test_search_ignores_case_accents_and_language(household: Any, ana: Any) -> None:
    catalog_recipe()
    make(ana, household, "Lemon tart")

    def labels(q: str) -> list[str]:
        return [r.label for r in queries.recipes_for_household(household, query=q)]

    assert labels("CREPES") == ["Pancakes"]
    assert labels("pancak") == ["Pancakes"]
    assert labels("lemon") == ["Lemon tart"]
    assert labels("zzz") == []
    assert len(labels("")) == 2


def test_the_list_needs_one_query(household: Any, ana: Any, django_assert_num_queries: Any) -> None:
    for number in range(20):
        catalog_recipe(f"Dish {number}", f"Plat {number}", f"dish_{number}")
    with django_assert_num_queries(1):
        assert len(queries.recipes_for_household(household)) == 20


# --- The detail ------------------------------------------------------------------------------


def test_the_detail_shows_amounts_in_the_ingredients_own_unit(ana: Any, household: Any) -> None:
    recipe = make(ana, household)
    with translation.override("en"):
        detail = queries.recipe_detail(household, recipe.pk, None)
    assert (detail.label, detail.servings, detail.base_servings, detail.mine) == (
        "My cake",
        4,
        4,
        True,
    )
    assert [(i.label, i.amount_text) for i in detail.lines] == [
        ("Wheat flour", "400 g"),
        ("Onion", "1 piece"),
        ("Salt", ""),
    ]
    assert detail.lines[2].measure_text == "1 pinch"
    assert detail.steps == ("Mix.", "Bake.")


def test_changing_the_servings_scales_amounts_and_measures(ana: Any, household: Any) -> None:
    recipe = make(
        ana,
        household,
        ingredients=(
            IngredientInput("Wheat flour", D(225), measure_quantity=D(3), measure_name="pot"),
        ),
    )
    with translation.override("en"):
        detail = queries.recipe_detail(household, recipe.pk, "2")
    line = detail.lines[0]
    assert (detail.servings, line.amount_text, line.measure_text) == (2, "113 g", "1.5 pot")


@pytest.mark.parametrize("raw", ["0", "-1", "abc", "1000", "", None, "²"])
def test_odd_servings_fall_back_to_the_recipes_own(
    ana: Any, household: Any, raw: str | None
) -> None:
    recipe = make(ana, household)
    assert queries.recipe_detail(household, recipe.pk, raw).servings == 4


def test_the_detail_is_in_the_active_language_for_catalog_recipes(
    household: Any, flour: Any, pan: Any
) -> None:
    recipe = catalog_recipe()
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
    RecipeStep.objects.create(recipe=recipe, position=1, text_en="Mix.", text_fr="Mélanger.")
    with translation.override("fr"):
        detail = queries.recipe_detail(household, recipe.pk, None)
    line = detail.lines[0]
    assert (detail.label, line.label, line.measure_text, line.note) == (
        "Crêpes",
        "Farine de blé",
        "2 tasse",
        "tamisée",
    )
    assert detail.steps == ("Mélanger.",) and detail.mine is False


def test_tools_show_whether_the_household_owns_them_and_missing_required_ones_are_listed(
    ana: Any, household: Any, pan: Any, pot: Any
) -> None:
    recipe = make(
        ana,
        household,
        tools=(ToolInput("Pan", True), ToolInput("Pot", True), ToolInput("Whisk", False)),
    )
    inventory_tools.set_tool_owned(actor=ana, household=household, tool=pan, owned=True)
    with translation.override("en"):
        detail = queries.recipe_detail(household, recipe.pk, None)
    assert [(t.label, t.required, t.owned) for t in detail.tools] == [
        ("Pan", True, True),
        ("Pot", True, False),
        ("Whisk", False, False),
    ]
    assert detail.missing_required == ("Pot",)


def test_a_custom_tool_name_matches_a_custom_tool_the_household_owns(
    ana: Any, household: Any
) -> None:
    recipe = make(ana, household, tools=(ToolInput("Mandoline", True),))
    assert queries.recipe_detail(household, recipe.pk, None).tools[0].owned is False
    inventory_tools.add_custom_tool(actor=ana, household=household, name="  mandoline ")
    detail = queries.recipe_detail(household, recipe.pk, None)
    assert detail.tools[0].owned is True and detail.missing_required == ()


def test_another_households_recipe_is_not_found(
    ana: Any, marc: Any, household: Any, other_household: Any
) -> None:
    theirs = make(marc, other_household)
    with pytest.raises(RecipeNotFoundError):
        queries.recipe_detail(household, theirs.pk, None)
    with pytest.raises(RecipeNotFoundError):
        queries.recipe_detail(household, 999999, None)


def test_the_detail_query_count_does_not_grow_with_the_lines(
    ana: Any, household: Any, django_assert_max_num_queries: Any
) -> None:
    many = tuple(IngredientInput("Wheat flour", D(10)) for _ in range(40))
    recipe = make(ana, household, ingredients=many, steps=tuple(StepInput("x") for _ in range(30)))
    with django_assert_max_num_queries(5):
        assert len(queries.recipe_detail(household, recipe.pk, None).lines) == 40


def test_unused_tool_rows_cost_nothing(ana: Any, household: Any) -> None:
    recipe = make(ana, household, tools=())
    assert RecipeTool.objects.count() == 0
    assert queries.recipe_detail(household, recipe.pk, None).tools == ()


def test_tool_status_covers_several_recipes_in_a_constant_number_of_queries(
    ana: Any, household: Any, flour: Any, pan: Any, pot: Any, django_assert_num_queries: Any
) -> None:
    from recipes import queries
    from recipes.services import IngredientInput, RecipeInput, ToolInput

    recipes = []
    for index in range(3):
        data = RecipeInput(
            f"Dish {index}",
            2,
            None,
            None,
            None,
            (IngredientInput("Wheat flour", D(100)),),
            (),
            (ToolInput("Pan", True), ToolInput("Pot", False), ToolInput("Whisk", True)),
        )
        recipes.append(services.create_recipe(actor=ana, household=household, data=data))
    with django_assert_num_queries(2):
        status = queries.tool_status(household, recipes)
    first = status[recipes[0].pk]
    assert [(t.label, t.required, t.owned) for t in first] == [
        ("Pan", True, False),
        ("Pot", False, False),
        ("Whisk", True, False),
    ]
    assert set(status) == {r.pk for r in recipes}
