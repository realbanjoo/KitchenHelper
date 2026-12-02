"""Tests for reading the four catalog recipe files."""

from decimal import Decimal
from pathlib import Path

import pytest

from catalog.csv_io import CatalogFileError
from recipes.csv_io import parse_recipe_files

pytestmark = pytest.mark.unit

STARTER = Path(__file__).resolve().parents[2] / "starter-catalog"

RECIPES = (
    "key,name_en,name_fr,servings,prep_minutes,cook_minutes,keeps_days,"
    "output_food_key,output_amount\n"
)
LINES = "recipe_key,food_key,quantity,measure_quantity,measure_en,measure_fr,note_en,note_fr\n"
STEPS = "recipe_key,step,text_en,text_fr\n"
TOOLS = "recipe_key,tool_key,required\n"

GOOD_RECIPE = "pancakes,Pancakes,Crêpes,4,10,20,2,pancakes,4\n"
GOOD_LINE = "pancakes,flour,250,,,,,\n"
GOOD_STEP = 'pancakes,1,"Mix.","Mélanger."\n'
GOOD_TOOL = "pancakes,pan,true\n"


def parse(
    recipes: str = GOOD_RECIPE,
    lines: str = GOOD_LINE,
    steps: str = GOOD_STEP,
    tools: str = GOOD_TOOL,
):
    return parse_recipe_files(
        recipes=RECIPES + recipes,
        ingredients=LINES + lines,
        steps=STEPS + steps,
        tools=TOOLS + tools,
    )


def starter(name: str) -> str:
    return (STARTER / f"{name}.csv").read_text(encoding="utf-8")


def test_the_starter_files_parse_with_no_errors_and_fourteen_recipes() -> None:
    result = parse_recipe_files(
        recipes=starter("recipes"),
        ingredients=starter("recipe_ingredients"),
        steps=starter("recipe_steps"),
        tools=starter("recipe_tools"),
    )
    assert result.errors == ()
    assert len(result.recipes) == 14
    assert sum(len(r.ingredients) for r in result.recipes) == 104
    assert sum(len(r.steps) for r in result.recipes) == 48
    assert sum(len(r.tools) for r in result.recipes) == 60


def test_a_good_recipe_becomes_typed_data_with_positions() -> None:
    recipe = parse().recipes[0]
    assert (recipe.key, recipe.name_fr, recipe.servings) == ("pancakes", "Crêpes", 4)
    assert (recipe.prep_minutes, recipe.cook_minutes, recipe.keeps_days) == (10, 20, 2)
    line = recipe.ingredients[0]
    assert (line.position, line.food_key, line.quantity) == (1, "flour", Decimal(250))
    assert (recipe.steps[0].position, recipe.steps[0].text_fr) == (1, "Mélanger.")
    assert (recipe.tools[0].tool_key, recipe.tools[0].required) == ("pan", True)


def test_a_display_measure_and_a_level_line_without_an_amount_are_read() -> None:
    lines = GOOD_LINE + "pancakes,milk,,3,pot,pot,,\n" + "pancakes,salt,,,,,a pinch,une pincée\n"
    recipe = parse(lines=lines).recipes[0]
    measure, salt = recipe.ingredients[1], recipe.ingredients[2]
    assert (measure.quantity, measure.measure_quantity, measure.measure_en) == (
        None,
        Decimal(3),
        "pot",
    )
    assert (salt.quantity, salt.note_fr) == (None, "une pincée")


@pytest.mark.parametrize(
    ("kind", "bad", "field"),
    [
        ("recipes", "pancakes,,Crêpes,4,10,20,2,pancakes,4\n", "recipes.csv:name_en"),
        ("recipes", "pancakes,Pancakes,,4,10,20,2,pancakes,4\n", "recipes.csv:name_fr"),
        ("recipes", "pancakes,Pancakes,Crêpes,0,10,20,2,pancakes,4\n", "recipes.csv:servings"),
        ("recipes", "pancakes,Pancakes,Crêpes,101,10,20,2,pancakes,4\n", "recipes.csv:servings"),
        ("recipes", "pancakes,Pancakes,Crêpes,four,10,20,2,pancakes,4\n", "recipes.csv:servings"),
        (
            "recipes",
            "pancakes,Pancakes,Crêpes,4,soon,20,2,pancakes,4\n",
            "recipes.csv:prep_minutes",
        ),
        ("recipes", "pancakes,Pancakes,Crêpes,4,10,20,-1,pancakes,4\n", "recipes.csv:keeps_days"),
        ("lines", "pancakes,flour,lots,,,,,\n", "recipe_ingredients.csv:quantity"),
        ("lines", "pancakes,flour,-5,,,,,\n", "recipe_ingredients.csv:quantity"),
        ("lines", "pancakes,flour,1.2345,,,,,\n", "recipe_ingredients.csv:quantity"),
        ("lines", "pancakes,flour,250,3,,,,\n", "recipe_ingredients.csv:measure_en"),
        ("lines", "pancakes,flour,250,,pot,pot,,\n", "recipe_ingredients.csv:measure_quantity"),
        ("lines", "pancakes,Bad Key,250,,,,,\n", "recipe_ingredients.csv:food_key"),
        ("steps", 'pancakes,1,"Mix.",\n', "recipe_steps.csv:text_fr"),
        ("steps", 'pancakes,one,"Mix.","Mélanger."\n', "recipe_steps.csv:step"),
        ("tools", "pancakes,pan,maybe\n", "recipe_tools.csv:required"),
        ("tools", "pancakes,pan,\n", "recipe_tools.csv:required"),
    ],
)
def test_a_bad_value_drops_its_recipe_and_is_reported_with_file_line_and_field(
    kind: str, bad: str, field: str
) -> None:
    other = "omelette,Omelette,Omelette,2,5,5,1,omelette,2\n"
    other_line = "omelette,eggs,3,,,,,\n"
    kwargs = {"recipes": GOOD_RECIPE + other, "lines": GOOD_LINE + other_line}
    if kind == "recipes":
        kwargs["recipes"] = bad + other
    elif kind == "lines":
        kwargs["lines"] = bad + other_line
    elif kind == "steps":
        kwargs["steps"] = bad
    else:
        kwargs["tools"] = bad
    result = parse(**kwargs)
    assert [e.field for e in result.errors] == [field]
    assert result.errors[0].line == 2  # the first data row, after the header
    assert [r.key for r in result.recipes] == ["omelette"]


def test_an_invalid_key_is_reported_and_its_lines_become_unknown_recipe_errors() -> None:
    result = parse(recipes="Bad Key,Pancakes,Crêpes,4,10,20,2,pancakes,4\n")
    assert result.recipes == ()
    assert sorted(e.field for e in result.errors) == [
        "recipe_ingredients.csv:recipe_key",
        "recipe_steps.csv:recipe_key",
        "recipe_tools.csv:recipe_key",
        "recipes.csv:key",
    ]


def test_every_problem_is_reported_not_just_the_first() -> None:
    result = parse(
        recipes=GOOD_RECIPE,
        lines="pancakes,flour,lots,,,,,\npancakes,eggs,-1,,,,,\n",
    )
    assert len(result.errors) == 2 and result.recipes == ()


def test_lines_for_an_unknown_recipe_are_reported() -> None:
    result = parse(
        lines=GOOD_LINE + "ghost,flour,100,,,,,\n",
        steps=GOOD_STEP + 'ghost,1,"x","y"\n',
        tools=GOOD_TOOL + "ghost,pan,true\n",
    )
    assert sorted(e.field for e in result.errors) == [
        "recipe_ingredients.csv:recipe_key",
        "recipe_steps.csv:recipe_key",
        "recipe_tools.csv:recipe_key",
    ]
    assert [r.key for r in result.recipes] == ["pancakes"]


def test_steps_must_be_numbered_one_two_three() -> None:
    gap = 'pancakes,1,"a","b"\npancakes,3,"c","d"\n'
    assert [e.field for e in parse(steps=gap).errors] == ["recipe_steps.csv:step"]
    duplicate = 'pancakes,1,"a","b"\npancakes,1,"c","d"\n'
    assert [e.field for e in parse(steps=duplicate).errors] == ["recipe_steps.csv:step"]


def test_steps_given_out_of_order_are_sorted() -> None:
    order = 'pancakes,2,"second","deuxième"\npancakes,1,"first","premier"\n'
    steps = parse(steps=order).recipes[0].steps
    assert [(s.position, s.text_en) for s in steps] == [(1, "first"), (2, "second")]


def test_duplicate_recipe_keys_and_duplicate_tools_are_reported() -> None:
    assert [e.field for e in parse(recipes=GOOD_RECIPE + GOOD_RECIPE).errors] == ["recipes.csv:key"]
    assert [e.field for e in parse(tools=GOOD_TOOL + GOOD_TOOL).errors] == [
        "recipe_tools.csv:tool_key"
    ]


def test_a_recipe_without_lines_is_allowed_but_not_without_a_name() -> None:
    result = parse(lines="", steps="", tools="")
    assert result.errors == () and result.recipes[0].ingredients == ()


def test_a_file_with_missing_columns_is_rejected_whole() -> None:
    with pytest.raises(CatalogFileError, match="recipe_ingredients.csv: .*recipe_key"):
        parse_recipe_files(
            recipes=RECIPES + GOOD_RECIPE,
            ingredients="food_key,quantity\nflour,1\n",
            steps=STEPS,
            tools=TOOLS,
        )
    with pytest.raises(CatalogFileError):
        parse_recipe_files(recipes="", ingredients=LINES, steps=STEPS, tools=TOOLS)


@pytest.mark.parametrize(
    ("kwargs"),
    [
        {"lines": "pancakes,flour,250,,,,,,extra\n"},
        {"steps": 'pancakes,1,"Mix.","Mélanger.",extra\n'},
        {"tools": "pancakes,pan,true,extra\n"},
    ],
)
def test_a_row_with_too_many_fields_drops_the_recipe_it_names(kwargs: dict[str, str]) -> None:
    result = parse(**kwargs)
    assert result.recipes == () and len(result.errors) == 1
    assert "wrong number of fields" in result.errors[0].message


@pytest.mark.parametrize("quantity", ["1_0", "1e2", "٣", "1.2345"])
def test_amounts_must_be_plain_numbers(quantity: str) -> None:
    result = parse(lines=f"pancakes,flour,{quantity},,,,,\n")
    assert result.recipes == () and result.errors


def test_a_zero_display_measure_is_refused() -> None:
    result = parse(lines="pancakes,flour,250,0,pot,pot,,\n")
    assert result.recipes == () and "greater than zero" in result.errors[0].message


# --- What a recipe makes ---


def test_a_recipe_file_without_the_output_columns_is_rejected() -> None:
    old = "key,name_en,name_fr,servings,prep_minutes,cook_minutes,keeps_days\n"
    with pytest.raises(CatalogFileError, match="output_food_key, output_amount"):
        parse_recipe_files(
            recipes=old + "pancakes,Pancakes,Crêpes,4,10,20,2\n",
            ingredients=LINES + GOOD_LINE,
            steps=STEPS + GOOD_STEP,
            tools=TOOLS + GOOD_TOOL,
        )


def test_the_output_is_read() -> None:
    recipe = parse(recipes="rice,Rice,Riz,4,2,15,3,cooked_rice,600\n", lines="", steps="", tools="")
    assert (recipe.recipes[0].output_food_key, recipe.recipes[0].output_amount) == (
        "cooked_rice",
        Decimal(600),
    )


@pytest.mark.parametrize(
    ("row", "field"),
    [
        ("pancakes,Pancakes,Crêpes,4,10,20,2,Bad Key,4\n", "recipes.csv:output_food_key"),
        ("pancakes,Pancakes,Crêpes,4,10,20,2,,4\n", "recipes.csv:output_food_key"),
        ("pancakes,Pancakes,Crêpes,4,10,20,2,pancakes,0\n", "recipes.csv:output_amount"),
        ("pancakes,Pancakes,Crêpes,4,10,20,2,pancakes,lots\n", "recipes.csv:output_amount"),
        ("pancakes,Pancakes,Crêpes,4,10,20,2,pancakes,\n", "recipes.csv:output_amount"),
    ],
)
def test_a_bad_output_drops_the_recipe_and_is_reported(row: str, field: str) -> None:
    result = parse(recipes=row, lines="", steps="", tools="")
    assert result.recipes == () and [e.field for e in result.errors] == [field]
