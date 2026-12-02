"""Check that a catalog folder is complete, without starting the app.

    uv run python scripts/check_catalog.py starter-catalog

Prints every problem and exits with 1 when there is one. The same checks run in the test suite on
``starter-catalog/``, so the catalog repository can be checked the same way before it is deployed.
"""

import os
import sys
from pathlib import Path

import django

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "kitchenhelper.settings")
django.setup()

from catalog.csv_io import parse_foods, parse_tools  # noqa: E402
from catalog.measures import MeasureType  # noqa: E402
from recipes.csv_io import parse_recipe_files  # noqa: E402

REQUIRED_FILES = (
    "foods.csv",
    "tools.csv",
    "recipes.csv",
    "recipe_ingredients.csv",
    "recipe_steps.csv",
    "recipe_tools.csv",
)


def check(folder: Path) -> list[str]:
    """Every problem found in the folder, as readable lines (empty when the catalog is complete)."""
    problems: list[str] = []
    texts: dict[str, str] = {}
    for name in REQUIRED_FILES:
        path = folder / name
        if path.exists():
            texts[name] = path.read_text(encoding="utf-8")
        else:
            problems.append(f"{name}: file is missing")
    if problems:
        return problems
    foods = parse_foods(texts["foods.csv"])
    tools = parse_tools(texts["tools.csv"])
    bundle = parse_recipe_files(
        recipes=texts["recipes.csv"],
        ingredients=texts["recipe_ingredients.csv"],
        steps=texts["recipe_steps.csv"],
        tools=texts["recipe_tools.csv"],
    )
    for label, errors in (("foods.csv", foods.errors), ("tools.csv", tools.errors)):
        problems.extend(f"{label} line {e.line} {e.field}: {e.message}" for e in errors)
    problems.extend(f"{e.field} line {e.line}: {e.message}" for e in bundle.errors)
    by_key = {row.key: row for row in foods.rows}
    tool_keys = {row.key for row in tools.rows}
    for recipe in bundle.recipes:
        if not recipe.ingredients:
            problems.append(f"recipe {recipe.key}: has no food lines")
        output = by_key.get(recipe.output_food_key)
        if output is None:
            problems.append(f"recipe {recipe.key}: unknown output food {recipe.output_food_key}")
        elif output.measure_type == MeasureType.LEVEL or output.always_available:
            problems.append(f"recipe {recipe.key}: {recipe.output_food_key} cannot be made")
        for line in recipe.ingredients:
            food = by_key.get(line.food_key)
            if food is None:
                problems.append(f"recipe {recipe.key}: unknown food {line.food_key}")
            elif food.measure_type == MeasureType.LEVEL and line.quantity is not None:
                problems.append(f"recipe {recipe.key}: {line.food_key} is by level, so no amount")
        for tool in recipe.tools:
            if tool.tool_key not in tool_keys:
                problems.append(f"recipe {recipe.key}: unknown tool {tool.tool_key}")
    return problems


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    problems = check(Path(argv[1]))
    for problem in problems:
        print(problem)
    print("catalog complete" if not problems else f"{len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
