"""Tests for the recipe form and its repeating rows."""

from decimal import Decimal
from typing import Any

import pytest
from django.utils import translation

from recipes import forms, services
from recipes.services import IngredientInput, RecipeInput, StepInput, ToolInput

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

D = Decimal


def bound(
    header: dict[str, str] | None = None,
    ingredients: list[dict[str, str]] | None = None,
    steps: list[str] | None = None,
    tools: list[dict[str, str]] | None = None,
) -> tuple[Any, Any, Any, Any]:
    """Build the four bound forms the way a browser posts them."""
    head = {"name": "My cake", "servings": "4", **(header or {})}
    ing_rows = ingredients if ingredients is not None else []
    step_rows = steps if steps is not None else []
    tool_rows = tools if tools is not None else []

    def management(prefix: str, count: int) -> dict[str, str]:
        return {
            f"{prefix}-TOTAL_FORMS": str(count),
            f"{prefix}-INITIAL_FORMS": "0",
            f"{prefix}-MIN_NUM_FORMS": "0",
            f"{prefix}-MAX_NUM_FORMS": "1000",
        }

    data: dict[str, str] = {
        **head,
        **management("ing", len(ing_rows)),
        **management("step", len(step_rows)),
        **management("tool", len(tool_rows)),
    }
    for index, row in enumerate(ing_rows):
        data.update({f"ing-{index}-{key}": value for key, value in row.items()})
    for index, text in enumerate(step_rows):
        data[f"step-{index}-text"] = text
    for index, row in enumerate(tool_rows):
        data.update({f"tool-{index}-{key}": value for key, value in row.items()})
    return (
        forms.RecipeForm(data),
        forms.ingredient_formset(data),
        forms.step_formset(data),
        forms.tool_formset(data),
    )


def all_valid(parts: tuple[Any, ...]) -> bool:
    return all(part.is_valid() for part in parts)


def test_a_complete_recipe_becomes_a_recipe_input_and_blank_rows_are_dropped() -> None:
    parts = bound(
        ingredients=[
            {"ingredient": "Wheat flour", "amount": "250"},
            {},  # a blank row
            {
                "ingredient": "Salt",
                "measure_quantity": "1",
                "measure_name": "pinch",
                "note": "fine",
            },
        ],
        steps=["Mix.", "", "Bake."],
        tools=[{"tool": "Pan", "required": "on"}, {"tool": "Whisk"}, {}],
        header={"prep_minutes": "10", "cook_minutes": "", "keeps_days": "2"},
    )
    assert all_valid(parts)
    data = forms.recipe_input(*parts)
    assert data == RecipeInput(
        name="My cake",
        servings=4,
        prep_minutes=10,
        cook_minutes=None,
        keeps_days=2,
        ingredients=(
            IngredientInput("Wheat flour", D(250), None, "", ""),
            IngredientInput("Salt", None, D(1), "pinch", "fine"),
        ),
        steps=(StepInput("Mix."), StepInput("Bake.")),
        tools=(ToolInput("Pan", True), ToolInput("Whisk", False)),
    )


def test_amounts_accept_a_decimal_comma_in_french() -> None:
    with translation.override("fr"):
        parts = bound(ingredients=[{"ingredient": "Farine", "amount": "1,5"}])
        assert all_valid(parts)
    assert forms.recipe_input(*parts).ingredients[0].amount == D("1.5")


@pytest.mark.parametrize(
    "header",
    [
        {"name": ""},
        {"name": "x" * 121},
        {"servings": "0"},
        {"servings": "101"},
        {"servings": "lots"},
        {"prep_minutes": "-1"},
        {"cook_minutes": "99999"},
        {"keeps_days": "400"},
    ],
)
def test_bad_header_values_are_refused(header: dict[str, str]) -> None:
    assert not bound(header=header)[0].is_valid()


@pytest.mark.parametrize(
    "row",
    [
        {"amount": "100"},  # an amount with no ingredient
        {"measure_name": "pot"},
        {"note": "to taste"},
        {"ingredient": "Flour", "amount": "lots"},
        {"ingredient": "Flour", "amount": "-5"},
        {"ingredient": "Flour", "amount": "1.2345"},
    ],
)
def test_a_half_filled_or_unreadable_ingredient_row_is_an_error(row: dict[str, str]) -> None:
    assert not bound(ingredients=[row])[1].is_valid()


def test_a_step_and_a_tool_row_with_only_secondary_data_are_errors_or_blank() -> None:
    assert bound(tools=[{"required": "on"}])[3].is_valid()  # only the checkbox: still blank
    assert all_valid(bound(steps=["   "]))  # spaces only: blank


def test_the_form_shows_the_right_number_of_empty_rows() -> None:
    assert len(forms.ingredient_formset().forms) == forms.NEW_INGREDIENT_ROWS
    assert len(forms.step_formset().forms) == forms.NEW_STEP_ROWS
    assert len(forms.tool_formset().forms) == forms.NEW_TOOL_ROWS


def test_editing_shows_the_recipes_rows_filled_in_plus_a_few_empty_ones(
    ana: Any, household: Any, flour: Any, salt: Any, pan: Any
) -> None:
    recipe = services.create_recipe(
        actor=ana,
        household=household,
        data=RecipeInput(
            "My cake",
            4,
            10,
            None,
            2,
            (
                IngredientInput("Wheat flour", D(250), D(2), "cup", "sifted"),
                IngredientInput("Salt", None),
            ),
            (StepInput("Mix."),),
            (ToolInput("Pan", False),),
        ),
    )
    with translation.override("en"):
        header, ing, steps, tools = forms.forms_for(recipe)
    assert header.initial["name"] == "My cake" and header.initial["keeps_days"] == 2
    first = ing.forms[0].initial
    assert (
        first["ingredient"],
        first["amount"],
        first["measure_quantity"],
        first["measure_name"],
    ) == (
        "Wheat flour",
        D(250),
        D(2),
        "cup",
    )
    assert ing.forms[1].initial["amount"] is None
    assert len(ing.forms) == 2 + forms.EDIT_EXTRA_INGREDIENT_ROWS
    assert (
        steps.forms[0].initial["text"] == "Mix."
        and len(steps.forms) == 1 + forms.EDIT_EXTRA_STEP_ROWS
    )
    assert tools.forms[0].initial == {"tool": "Pan", "required": False}


def test_what_the_edit_form_shows_can_be_saved_back_unchanged(
    ana: Any, household: Any, flour: Any, salt: Any, pan: Any
) -> None:
    original = RecipeInput(
        "My cake",
        4,
        10,
        30,
        2,
        (
            IngredientInput("Wheat flour", D(250), D(2), "cup", "sifted"),
            IngredientInput("Salt", None),
        ),
        (StepInput("Mix."), StepInput("Bake.")),
        (ToolInput("Pan", False),),
    )
    recipe = services.create_recipe(actor=ana, household=household, data=original)
    with translation.override("en"):
        header, ing, steps, tools = forms.forms_for(recipe)
        posted: dict[str, str] = {}
        for prefix, formset in (("ing", ing), ("step", steps), ("tool", tools)):
            posted.update(
                {
                    f"{prefix}-TOTAL_FORMS": str(len(formset.forms)),
                    f"{prefix}-INITIAL_FORMS": str(len(formset.forms)),
                    f"{prefix}-MIN_NUM_FORMS": "0",
                    f"{prefix}-MAX_NUM_FORMS": "1000",
                }
            )
            for index, form in enumerate(formset.forms):
                for key, value in form.initial.items():
                    if value not in (None, False):
                        posted[f"{prefix}-{index}-{key}"] = "on" if value is True else str(value)
        posted.update(
            {
                "name": header.initial["name"],
                "servings": "4",
                "prep_minutes": "10",
                "cook_minutes": "30",
                "keeps_days": "2",
            }
        )
        parts = (
            forms.RecipeForm(posted),
            forms.ingredient_formset(posted),
            forms.step_formset(posted),
            forms.tool_formset(posted),
        )
        assert all_valid(parts)
    assert forms.recipe_input(*parts) == original


def test_the_ingredient_and_tool_name_suggestions_are_in_the_active_language(
    ana: Any, household: Any, flour: Any, pan: Any
) -> None:
    from catalog.measures import MeasureType
    from inventory import services as inventory_services

    inventory_services.create_custom_ingredient(
        actor=ana, household=household, name="Zaatar", measure_type=MeasureType.WEIGHT
    )
    with translation.override("fr"):
        suggestions = forms.suggestions_for(household)
    assert "Farine de blé" in suggestions.ingredients and "Zaatar" in suggestions.ingredients
    assert "Poêle" in suggestions.tools and "Wheat flour" not in suggestions.ingredients


def test_forged_row_counts_are_capped() -> None:
    data = {"ing-TOTAL_FORMS": "2000", "ing-INITIAL_FORMS": "0"}
    formset = forms.ingredient_formset(data)
    assert len(formset.forms) <= services.MAX_INGREDIENT_LINES + forms.MAX_ROWS_SLACK
