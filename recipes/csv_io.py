"""Read the four catalog recipe files into validated recipe data.

A recipe is kept only when every row that belongs to it is valid; one bad line drops that recipe
and is reported with its file, line and field, while the other recipes still load. A file with
missing columns (or an unreadable one) is rejected whole.
"""

from decimal import Decimal

from django.utils.translation import gettext as _

from catalog.csv_io import (
    KEY_PATTERN,
    MAX_NAME_LENGTH,
    RowError,
)
from recipes.csv_base import (
    MAX_AMOUNT,
    MAX_KEEPS_DAYS,
    MAX_MINUTES,
    RECIPE_COLUMNS,
    RECIPES_FILE,
    BundleResult,
    Errors,
    Head,
    RecipeData,
    decimal,
    optional_whole,
    records,
    whole,
)
from recipes.csv_lines import read_lines, read_steps, read_tools
from recipes.scaling import MAX_SERVINGS


def parse_recipe_files(*, recipes: str, ingredients: str, steps: str, tools: str) -> BundleResult:
    """Read the four files. Raises ``CatalogFileError`` for a file that cannot be read at all."""
    errors = Errors()
    heads = _read_recipes(recipes, errors)
    lines = read_lines(ingredients, heads, errors)
    step_rows = read_steps(steps, heads, errors)
    tool_rows = read_tools(tools, heads, errors)

    kept: list[RecipeData] = []
    for key, head in heads.items():
        if errors.by_recipe.get(key):
            continue
        kept.append(
            RecipeData(
                line=head.line,
                key=key,
                name_en=head.name_en,
                name_fr=head.name_fr,
                servings=head.servings,
                prep_minutes=head.prep_minutes,
                cook_minutes=head.cook_minutes,
                keeps_days=head.keeps_days,
                output_food_key=head.output_food_key,
                output_amount=head.output_amount,
                ingredients=tuple(lines.get(key, ())),
                steps=tuple(sorted(step_rows.get(key, ()), key=lambda s: s.position)),
                tools=tuple(tool_rows.get(key, ())),
            )
        )
    return BundleResult(tuple(kept), tuple(errors.all))


def _read_recipes(text: str, errors: Errors) -> dict[str, Head]:
    heads: dict[str, Head] = {}
    for line, row in records(RECIPES_FILE, text, RECIPE_COLUMNS):
        if row is None:
            errors.all.append(
                RowError(line, f"{RECIPES_FILE}:row", _("This row has the wrong number of fields."))
            )
            continue
        key = row["key"]
        if not KEY_PATTERN.match(key):
            errors.add(
                RECIPES_FILE, line, "key", _("Use lowercase letters, digits and underscores."), None
            )
            continue
        if key in heads:
            errors.add(RECIPES_FILE, line, "key", _("This key is used twice."), key)
            continue
        for field in ("name_en", "name_fr"):
            if not row[field] or len(row[field]) > MAX_NAME_LENGTH:
                errors.add(
                    RECIPES_FILE,
                    line,
                    field,
                    _("A name of 1 to %(max)d characters is required.") % {"max": MAX_NAME_LENGTH},
                    key,
                )
        servings = whole(row["servings"], low=1, high=MAX_SERVINGS)
        if servings is None:
            errors.add(
                RECIPES_FILE,
                line,
                "servings",
                _("Servings must be a whole number from 1 to %(max)d.") % {"max": MAX_SERVINGS},
                key,
            )
        times: dict[str, int | None] = {}
        for field, high in (
            ("prep_minutes", MAX_MINUTES),
            ("cook_minutes", MAX_MINUTES),
            ("keeps_days", MAX_KEEPS_DAYS),
        ):
            number, ok = optional_whole(row[field], high=high)
            times[field] = number
            if not ok:
                errors.add(
                    RECIPES_FILE,
                    line,
                    field,
                    _("Use a whole number from 0 to %(max)d, or leave it empty.") % {"max": high},
                    key,
                )
        output_key = row["output_food_key"]
        if not KEY_PATTERN.match(output_key):
            errors.add(
                RECIPES_FILE,
                line,
                "output_food_key",
                _("Use the key of the food this recipe makes."),
                key,
            )
        output_amount = decimal(row["output_amount"])
        if output_amount is None or output_amount <= 0 or output_amount >= MAX_AMOUNT:
            errors.add(
                RECIPES_FILE,
                line,
                "output_amount",
                _("Give the amount made, above zero, in the unit of that food."),
                key,
            )
        heads[key] = Head(
            line=line,
            name_en=row["name_en"],
            name_fr=row["name_fr"],
            servings=servings if servings is not None else 0,
            prep_minutes=times["prep_minutes"],
            cook_minutes=times["cook_minutes"],
            keeps_days=times["keeps_days"],
            output_food_key=output_key,
            output_amount=output_amount if output_amount is not None else Decimal(0),
        )
    return heads
