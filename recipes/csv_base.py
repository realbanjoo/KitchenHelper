"""Shared by the recipe file readers: columns, limits, plain data and value parsing."""

import csv
import io
import re
from collections import defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from django.utils.translation import gettext as _

from catalog.csv_io import (
    CatalogFileError,
    RowError,
    read_records,
)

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
TRUE = {"true", "yes", "1"}
FALSE = {"false", "no", "0"}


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


def records(
    filename: str, text: str, columns: Sequence[str]
) -> Iterator[tuple[int, dict[str, str] | None]]:
    """Like ``read_records``, but a problem with the whole file names the file."""
    try:
        yield from read_records(text, columns)
    except CatalogFileError as error:
        raise CatalogFileError(f"{filename}: {error}") from error


@dataclass(frozen=True)
class Head:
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


class Errors:
    """Collects row errors, remembering which recipe each belongs to."""

    def __init__(self) -> None:
        self.all: list[RowError] = []
        self.by_recipe: dict[str, int] = defaultdict(int)

    def add(self, filename: str, line: int, field: str, message: str, recipe: str | None) -> None:
        self.all.append(RowError(line, f"{filename}:{field}", message))
        if recipe is not None:
            self.by_recipe[recipe] += 1


def whole(value: str, *, low: int, high: int) -> int | None:
    if not (value.isascii() and value.isdigit()):
        return None
    number = int(value)
    return number if low <= number <= high else None


def optional_whole(value: str, *, high: int) -> tuple[int | None, bool]:
    """(number, ok). A blank is fine and gives None."""
    if not value:
        return None, True
    number = whole(value, low=0, high=high)
    return number, number is not None


DECIMAL_TEXT = re.compile(r"^[0-9]{1,10}(\.[0-9]{1,3})?$")


def decimal(value: str) -> Decimal | None:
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


def flag(value: str) -> bool | None:
    lowered = value.strip().lower()
    if lowered in TRUE:
        return True
    return False if lowered in FALSE else None


def positions(lines: Sequence[tuple[int, int]]) -> int | None:
    """The line of the first problem if the step numbers are not exactly 1, 2, 3...; else None."""
    for expected, (number, line) in enumerate(sorted(lines), start=1):
        if number != expected:
            return line
    return None


def unknown(
    errors: Errors,
    filename: str,
    line: int,
    heads: dict[str, Head],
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


def first_fields(text: str) -> dict[int, str]:
    """The first cell of every row, by the line the row ends on (used to blame a broken row)."""
    reader = csv.reader(io.StringIO(text.lstrip("\ufeff"), newline=""))
    found: dict[int, str] = {}
    try:
        for record in reader:
            found[reader.line_num] = record[0].strip() if record else ""
    except csv.Error:
        pass
    return found


def malformed(errors: Errors, filename: str, text: str, line: int, heads: dict[str, Head]) -> None:
    """Report a row with the wrong number of fields, and drop the recipe it belongs to."""
    key = first_fields(text).get(line, "")
    message = _("This row has the wrong number of fields.")
    if key in heads:
        errors.add(filename, line, "row", message, key)
    else:
        errors.all.append(RowError(line, f"{filename}:row", message))
