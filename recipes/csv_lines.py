"""Read the ingredient, step and tool files of the catalog recipes."""

from collections import defaultdict
from decimal import Decimal

from django.utils.translation import gettext as _

from catalog.csv_io import (
    KEY_PATTERN,
)
from recipes.csv_base import (
    LINE_COLUMNS,
    LINES_FILE,
    MAX_MEASURE,
    MAX_NOTE,
    MAX_STEP_TEXT,
    STEP_COLUMNS,
    STEPS_FILE,
    TOOL_COLUMNS,
    TOOLS_FILE,
    Errors,
    Head,
    IngredientLine,
    StepLine,
    ToolLine,
    decimal,
    flag,
    malformed,
    positions,
    records,
    unknown,
    whole,
)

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
        quantity = decimal(row["quantity"])
        if quantity is None:
            problems.append(("quantity", _("Use a number of 0 or more with at most 3 decimals.")))
    if row["measure_quantity"]:
        measure = decimal(row["measure_quantity"])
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


def read_lines(
    text: str, heads: dict[str, Head], errors: Errors
) -> dict[str, list[IngredientLine]]:
    found: dict[str, list[IngredientLine]] = defaultdict(list)
    for line, row in records(LINES_FILE, text, LINE_COLUMNS):
        if row is None:
            malformed(errors, LINES_FILE, text, line, heads)
            continue
        key = row["recipe_key"]
        if unknown(errors, LINES_FILE, line, heads, key):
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


def read_steps(text: str, heads: dict[str, Head], errors: Errors) -> dict[str, list[StepLine]]:
    found: dict[str, list[StepLine]] = defaultdict(list)
    for line, row in records(STEPS_FILE, text, STEP_COLUMNS):
        if row is None:
            malformed(errors, STEPS_FILE, text, line, heads)
            continue
        key = row["recipe_key"]
        if unknown(errors, STEPS_FILE, line, heads, key):
            continue
        number = whole(row["step"], low=1, high=1000)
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
        bad_line = positions([(s.position, s.line) for s in steps])
        if bad_line is not None:
            errors.add(
                STEPS_FILE,
                bad_line,
                "step",
                _("Steps must be numbered 1, 2, 3 without gaps or repeats."),
                key,
            )
    return found


def read_tools(text: str, heads: dict[str, Head], errors: Errors) -> dict[str, list[ToolLine]]:
    found: dict[str, list[ToolLine]] = defaultdict(list)
    for line, row in records(TOOLS_FILE, text, TOOL_COLUMNS):
        if row is None:
            malformed(errors, TOOLS_FILE, text, line, heads)
            continue
        key = row["recipe_key"]
        if unknown(errors, TOOLS_FILE, line, heads, key):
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
        required = flag(row["required"])
        if required is None:
            errors.add(TOOLS_FILE, line, "required", _("Write true or false."), key)
            ok = False
        if ok and required is not None:
            found[key].append(ToolLine(line, row["tool_key"], required))
    return found
