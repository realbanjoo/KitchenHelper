"""Read the four catalog recipe files into validated recipe data.

A recipe is kept only when every row that belongs to it is valid; one bad line drops that recipe
and is reported with its file, line and field, while the other recipes still load. A file with
missing columns (or an unreadable one) is rejected whole.
"""

import csv
import io
import re
from collections import defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from django.utils.translation import gettext as _

from catalog.csv_io import (
    KEY_PATTERN,
    MAX_NAME_LENGTH,
    CatalogFileError,
    RowError,
    read_records,
)
from recipes.scaling import MAX_SERVINGS

RECIPES_FILE = "recipes.csv"
LINES_FILE = "recipe_ingredients.csv"
STEPS_FILE = "recipe_steps.csv"
TOOLS_FILE = "recipe_tools.csv"
RECIPE_COLUMNS = (
    "key",
    "name_en",
    "name_fr",
    "servings",
    "prep_minutes",
    "cook_minutes",
    "keeps_days",
    "output_food_key",
    "output_amount",
)
LINE_COLUMNS = (
    "recipe_key",
    "food_key",
    "quantity",
    "measure_quantity",
    "measure_en",
    "measure_fr",
    "note_en",
    "note_fr",
)
STEP_COLUMNS = ("recipe_key", "step", "text_en", "text_fr")
TOOL_COLUMNS = ("recipe_key", "tool_key", "required")
MAX_MINUTES = 1440
MAX_KEEPS_DAYS = 365
MAX_STEP_TEXT = 1000
MAX_NOTE = 200
MAX_MEASURE = 60
MAX_AMOUNT = Decimal(10**7)
MAX_DECIMAL_PLACES = 3
_TRUE = {"true", "yes", "1"}
_FALSE = {"false", "no", "0"}


@dataclass(frozen=True)
class IngredientLine:
    line: int
    position: int
    food_key: str
    quantity: Decimal | None
    measure_quantity: Decimal | None
    measure_en: str
    measure_fr: str
    note_en: str
    note_fr: str


@dataclass(frozen=True)
class StepLine:
    line: int
    position: int
    text_en: str
    text_fr: str


@dataclass(frozen=True)
class ToolLine:
    line: int
    tool_key: str
    required: bool


@dataclass(frozen=True)
class RecipeData:
    line: int
    key: str
    name_en: str
    name_fr: str
    servings: int
    prep_minutes: int | None
    cook_minutes: int | None
    keeps_days: int | None
    output_food_key: str
    output_amount: Decimal
    ingredients: tuple[IngredientLine, ...]
    steps: tuple[StepLine, ...]
    tools: tuple[ToolLine, ...]


@dataclass(frozen=True)
class BundleResult:
    recipes: tuple[RecipeData, ...]
    errors: tuple[RowError, ...]


def _records(
    filename: str, text: str, columns: Sequence[str]
) -> Iterator[tuple[int, dict[str, str] | None]]:
    """Like ``read_records``, but a problem with the whole file names the file."""
    try:
        yield from read_records(text, columns)
    except CatalogFileError as error:
        raise CatalogFileError(f"{filename}: {error}") from error


@dataclass(frozen=True)
class _Head:
    """The recipe row itself, before its lines are attached."""

    line: int
    name_en: str
    name_fr: str
    servings: int
    prep_minutes: int | None
    cook_minutes: int | None
    keeps_days: int | None
    output_food_key: str
    output_amount: Decimal


class _Errors:
    """Collects row errors, remembering which recipe each belongs to."""

    def __init__(self) -> None:
        self.all: list[RowError] = []
        self.by_recipe: dict[str, int] = defaultdict(int)

    def add(self, filename: str, line: int, field: str, message: str, recipe: str | None) -> None:
        self.all.append(RowError(line, f"{filename}:{field}", message))
        if recipe is not None:
            self.by_recipe[recipe] += 1


def _whole(value: str, *, low: int, high: int) -> int | None:
    if not (value.isascii() and value.isdigit()):
        return None
    number = int(value)
    return number if low <= number <= high else None


def _optional_whole(value: str, *, high: int) -> tuple[int | None, bool]:
    """(number, ok). A blank is fine and gives None."""
    if not value:
        return None, True
    number = _whole(value, low=0, high=high)
    return number, number is not None


DECIMAL_TEXT = re.compile(r"^[0-9]{1,10}(\.[0-9]{1,3})?$")


def _decimal(value: str) -> Decimal | None:
    if not DECIMAL_TEXT.match(value):
        return None
    try:
        number = Decimal(value)
    except InvalidOperation:
        return None
    if not number.is_finite() or number < 0 or number >= MAX_AMOUNT:
        return None
    exponent = number.normalize().as_tuple().exponent
    if isinstance(exponent, int) and exponent < -MAX_DECIMAL_PLACES:
        return None
    return number


def _flag(value: str) -> bool | None:
    lowered = value.strip().lower()
    if lowered in _TRUE:
        return True
    return False if lowered in _FALSE else None


def _positions(lines: Sequence[tuple[int, int]]) -> int | None:
    """The line of the first problem if the step numbers are not exactly 1, 2, 3...; else None."""
    for expected, (number, line) in enumerate(sorted(lines), start=1):
        if number != expected:
            return line
    return None


def parse_recipe_files(*, recipes: str, ingredients: str, steps: str, tools: str) -> BundleResult:
    """Read the four files. Raises ``CatalogFileError`` for a file that cannot be read at all."""
    errors = _Errors()
    heads = _read_recipes(recipes, errors)
    lines = _read_lines(ingredients, heads, errors)
    step_rows = _read_steps(steps, heads, errors)
    tool_rows = _read_tools(tools, heads, errors)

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


def _read_recipes(text: str, errors: _Errors) -> dict[str, _Head]:
    heads: dict[str, _Head] = {}
    for line, row in _records(RECIPES_FILE, text, RECIPE_COLUMNS):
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
        servings = _whole(row["servings"], low=1, high=MAX_SERVINGS)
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
            number, ok = _optional_whole(row[field], high=high)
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
        output_amount = _decimal(row["output_amount"])
        if output_amount is None or output_amount <= 0 or output_amount >= MAX_AMOUNT:
            errors.add(
                RECIPES_FILE,
                line,
                "output_amount",
                _("Give the amount made, above zero, in the unit of that food."),
                key,
            )
        heads[key] = _Head(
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


def _unknown(
    errors: _Errors,
    filename: str,
    line: int,
    heads: dict[str, _Head],
    key: str,
) -> bool:
    if key in heads:
        return False
    errors.add(
        filename,
        line,
        "recipe_key",
        _("This recipe is not in %(file)s.") % {"file": RECIPES_FILE},
        None,
    )
    return True


def _first_fields(text: str) -> dict[int, str]:
    """The first cell of every row, by the line the row ends on (used to blame a broken row)."""
    reader = csv.reader(io.StringIO(text.lstrip("\ufeff"), newline=""))
    found: dict[int, str] = {}
    try:
        for record in reader:
            found[reader.line_num] = record[0].strip() if record else ""
    except csv.Error:
        pass
    return found


def _malformed(
    errors: _Errors, filename: str, text: str, line: int, heads: dict[str, _Head]
) -> None:
    """Report a row with the wrong number of fields, and drop the recipe it belongs to."""
    key = _first_fields(text).get(line, "")
    message = _("This row has the wrong number of fields.")
    if key in heads:
        errors.add(filename, line, "row", message, key)
    else:
        errors.all.append(RowError(line, f"{filename}:row", message))


_LENGTH_LIMITS = (
    ("measure_en", MAX_MEASURE),
    ("measure_fr", MAX_MEASURE),
    ("note_en", MAX_NOTE),
    ("note_fr", MAX_NOTE),
)


def _line_values(
    row: dict[str, str],
) -> tuple[Decimal | None, Decimal | None, list[tuple[str, str]]]:
    """The quantity and display measure of a food row, and the problems with the row."""
    problems: list[tuple[str, str]] = []
    if not KEY_PATTERN.match(row["food_key"]):
        problems.append(("food_key", _("Use lowercase letters, digits and underscores.")))
    quantity = measure = None
    if row["quantity"]:
        quantity = _decimal(row["quantity"])
        if quantity is None:
            problems.append(("quantity", _("Use a number of 0 or more with at most 3 decimals.")))
    if row["measure_quantity"]:
        measure = _decimal(row["measure_quantity"])
        if measure is None:
            problems.append(
                ("measure_quantity", _("Use a number of 0 or more with at most 3 decimals."))
            )
        elif measure == 0:
            problems.append(
                ("measure_quantity", _("The measure amount must be greater than zero."))
            )
    named = bool(row["measure_en"] or row["measure_fr"])
    if row["measure_quantity"] and not named:
        problems.append(("measure_en", _("Give the measure a name (for example pot).")))
    if named and not row["measure_quantity"]:
        problems.append(("measure_quantity", _("Give the amount of the measure.")))
    for field, high in _LENGTH_LIMITS:
        if len(row[field]) > high:
            problems.append((field, _("Keep it under %(max)d characters.") % {"max": high}))
    return quantity, measure, problems


def _read_lines(
    text: str, heads: dict[str, _Head], errors: _Errors
) -> dict[str, list[IngredientLine]]:
    found: dict[str, list[IngredientLine]] = defaultdict(list)
    for line, row in _records(LINES_FILE, text, LINE_COLUMNS):
        if row is None:
            _malformed(errors, LINES_FILE, text, line, heads)
            continue
        key = row["recipe_key"]
        if _unknown(errors, LINES_FILE, line, heads, key):
            continue
        quantity, measure, problems = _line_values(row)
        for field, message in problems:
            errors.add(LINES_FILE, line, field, message, key)
        if problems:
            continue
        found[key].append(
            IngredientLine(
                line,
                len(found[key]) + 1,
                row["food_key"],
                quantity,
                measure,
                row["measure_en"],
                row["measure_fr"],
                row["note_en"],
                row["note_fr"],
            )
        )
    return found


def _read_steps(text: str, heads: dict[str, _Head], errors: _Errors) -> dict[str, list[StepLine]]:
    found: dict[str, list[StepLine]] = defaultdict(list)
    for line, row in _records(STEPS_FILE, text, STEP_COLUMNS):
        if row is None:
            _malformed(errors, STEPS_FILE, text, line, heads)
            continue
        key = row["recipe_key"]
        if _unknown(errors, STEPS_FILE, line, heads, key):
            continue
        number = _whole(row["step"], low=1, high=1000)
        if number is None:
            errors.add(
                STEPS_FILE, line, "step", _("The step must be a whole number, 1 or more."), key
            )
            continue
        ok = True
        for field in ("text_en", "text_fr"):
            if not row[field] or len(row[field]) > MAX_STEP_TEXT:
                errors.add(
                    STEPS_FILE,
                    line,
                    field,
                    _("Text of 1 to %(max)d characters is required.") % {"max": MAX_STEP_TEXT},
                    key,
                )
                ok = False
        if ok:
            found[key].append(StepLine(line, number, row["text_en"], row["text_fr"]))
    for key, steps in found.items():
        bad_line = _positions([(s.position, s.line) for s in steps])
        if bad_line is not None:
            errors.add(
                STEPS_FILE,
                bad_line,
                "step",
                _("Steps must be numbered 1, 2, 3 without gaps or repeats."),
                key,
            )
    return found


def _read_tools(text: str, heads: dict[str, _Head], errors: _Errors) -> dict[str, list[ToolLine]]:
    found: dict[str, list[ToolLine]] = defaultdict(list)
    for line, row in _records(TOOLS_FILE, text, TOOL_COLUMNS):
        if row is None:
            _malformed(errors, TOOLS_FILE, text, line, heads)
            continue
        key = row["recipe_key"]
        if _unknown(errors, TOOLS_FILE, line, heads, key):
            continue
        ok = True
        if not KEY_PATTERN.match(row["tool_key"]):
            errors.add(
                TOOLS_FILE,
                line,
                "tool_key",
                _("Use lowercase letters, digits and underscores."),
                key,
            )
            ok = False
        elif any(t.tool_key == row["tool_key"] for t in found[key]):
            errors.add(
                TOOLS_FILE, line, "tool_key", _("This tool is listed twice for the recipe."), key
            )
            ok = False
        required = _flag(row["required"])
        if required is None:
            errors.add(TOOLS_FILE, line, "required", _("Write true or false."), key)
            ok = False
        if ok and required is not None:
            found[key].append(ToolLine(line, row["tool_key"], required))
    return found
