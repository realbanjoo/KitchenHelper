"""Reading, validating and writing catalog CSV files.

Reading never trusts the file: every row is checked and problems are reported with their
line number. Writing escapes cells that a spreadsheet program would run as formulas.
"""

import csv
import io
import re
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from django.utils.translation import gettext as _

from catalog.icons import ICON_SLUGS
from catalog.measures import UNIT_FOR, MeasureType, StorageLocation
from catalog.models import Aisle
from core.errors import DomainError

MAX_CSV_BYTES = 2 * 1024 * 1024
MAX_NAME_LENGTH = 120
MAX_SHELF_LIFE_DAYS = 36500
MAX_DECIMAL_PLACES = 3
KEY_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_]{0,63}$")

FOOD_COLUMNS = (
    "key",
    "name_en",
    "name_fr",
    "measure_type",
    "unit",
    "default_location",
    "default_shelf_life_days",
    "default_pack_size",
    "always_available",
    "aisle",
    "essential",
    "icon",
)
# Files made before icons existed have no icon column: it is the only optional one.
REQUIRED_FOOD_COLUMNS = FOOD_COLUMNS[:-1]
TOOL_COLUMNS = ("key", "name_en", "name_fr")
# Every column is required: the catalog is complete (an old-format file is rejected, not read).

_DANGEROUS_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


class CatalogFileError(DomainError):
    """The whole file cannot be used (too big, not text, empty or missing columns)."""


@dataclass(frozen=True)
class RowError:
    """A problem with one row of a file."""

    line: int
    field: str
    message: str


@dataclass(frozen=True)
class FoodRow:
    key: str
    name_en: str
    name_fr: str
    measure_type: str
    unit: str
    default_location: str
    default_shelf_life_days: int | None
    default_pack_size: Decimal | None
    always_available: bool
    aisle: str
    essential: bool
    icon: str = ""


@dataclass(frozen=True)
class ToolRow:
    key: str
    name_en: str
    name_fr: str


@dataclass(frozen=True)
class ParseResult[T]:
    """The valid rows of a file and the problems found in the others."""

    rows: tuple[T, ...]
    errors: tuple[RowError, ...]


# --- Spreadsheet-safe cells ------------------------------------------------------------------


def sanitize_cell(value: str) -> str:
    """Prefix a quote to a cell a spreadsheet would run as a formula."""
    return "'" + value if value.startswith(_DANGEROUS_PREFIXES) else value


def unsanitize_cell(value: str) -> str:
    """Undo ``sanitize_cell`` when reading a file back."""
    if len(value) > 1 and value[0] == "'" and value[1] in "=+-@\t\r":
        return value[1:]
    return value


# --- Reading ---------------------------------------------------------------------------------


def decode_upload(data: bytes) -> str:
    """Turn uploaded bytes into text, refusing files that are too big or not UTF-8."""
    if len(data) > MAX_CSV_BYTES:
        raise CatalogFileError(_("The file is too large (the limit is 2 MB)."))
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise CatalogFileError(_("The file is not UTF-8 text.")) from error


def read_records(text: str, required: Sequence[str]) -> Iterator[tuple[int, dict[str, str] | None]]:
    """Yield (line, row) pairs; the row is None when it has the wrong number of fields."""
    if len(text.encode()) > MAX_CSV_BYTES:
        raise CatalogFileError(_("The file is too large (the limit is 2 MB)."))
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿"), newline=""))
    fields = reader.fieldnames
    if not fields:
        raise CatalogFileError(_("The file is empty."))
    missing = [column for column in required if column not in fields]
    if missing:
        raise CatalogFileError(_("Missing columns: %(columns)s") % {"columns": ", ".join(missing)})
    try:
        for record in reader:
            if None in record or None in record.values():
                yield reader.line_num, None
                continue
            row = {name: unsanitize_cell(str(value).strip()) for name, value in record.items()}
            if not any(row.values()):
                continue  # a blank line
            yield reader.line_num, row
    except csv.Error as error:  # for example a single cell larger than the csv module allows
        raise CatalogFileError(_("The file is not valid CSV.")) from error


def _check_key(row: dict[str, str], line: int, seen: set[str], errors: list[RowError]) -> None:
    key = row["key"]
    if not KEY_PATTERN.match(key):
        message = _(
            "Use lowercase letters, digits and underscores, starting with a letter or digit."
        )
        errors.append(RowError(line, "key", message))
    elif key in seen:
        errors.append(RowError(line, "key", _("This key is already used earlier in the file.")))
    seen.add(key)


def _check_names(row: dict[str, str], line: int, errors: list[RowError]) -> None:
    for field in ("name_en", "name_fr"):
        value = row[field]
        if not value:
            errors.append(RowError(line, field, _("This name is required.")))
        elif len(value) > MAX_NAME_LENGTH:
            errors.append(RowError(line, field, _("This name is too long.")))


def _whole_number(value: str, line: int, errors: list[RowError]) -> int | None:
    if not value:
        return None
    if not value.isdigit() or int(value) > MAX_SHELF_LIFE_DAYS:
        message = _("Use a whole number of days between 0 and %(max)d.")
        errors.append(
            RowError(line, "default_shelf_life_days", message % {"max": MAX_SHELF_LIFE_DAYS})
        )
        return None
    return int(value)


def _pack_size(value: str, line: int, errors: list[RowError]) -> Decimal | None:
    if not value:
        return None
    try:
        amount = Decimal(value)
        exponent = amount.normalize().as_tuple().exponent
        valid = amount.is_finite() and amount >= 0
        valid = valid and isinstance(exponent, int) and exponent >= -MAX_DECIMAL_PLACES
    except InvalidOperation:
        valid = False
    if not valid:
        message = _("Use a number of at least 0 with at most 3 decimal places.")
        errors.append(RowError(line, "default_pack_size", message))
        return None
    return amount


def _flag(value: str, line: int, errors: list[RowError], field: str = "always_available") -> bool:
    if value.lower() in ("", "false"):
        return False
    if value.lower() == "true":
        return True
    errors.append(RowError(line, field, _("Use true or false.")))
    return False


def _aisle(value: str, line: int, errors: list[RowError]) -> str:
    if value not in Aisle.values:
        message = _("Unknown aisle. Use one of: %(aisles)s.") % {"aisles": ", ".join(Aisle.values)}
        errors.append(RowError(line, "aisle", message))
    return value


def _food(line: int, row: dict[str, str], seen: set[str]) -> tuple[FoodRow | None, list[RowError]]:
    errors: list[RowError] = []
    _check_key(row, line, seen, errors)
    _check_names(row, line, errors)
    measure_type = row["measure_type"]
    try:
        expected_unit = UNIT_FOR[MeasureType(measure_type)]
    except ValueError:
        errors.append(RowError(line, "measure_type", _("Unknown measure type.")))
    else:
        if row["unit"] != expected_unit:
            message = _("The unit for this measure type is %(unit)s.") % {"unit": expected_unit}
            errors.append(RowError(line, "unit", message))
    if row["default_location"] not in {member.value for member in StorageLocation}:
        errors.append(RowError(line, "default_location", _("Unknown storage place.")))
    shelf_life = _whole_number(row["default_shelf_life_days"], line, errors)
    pack_size = _pack_size(row["default_pack_size"], line, errors)
    always_available = _flag(row["always_available"], line, errors)
    aisle = _aisle(row["aisle"], line, errors)
    essential = _flag(row["essential"], line, errors, "essential")
    icon = row.get("icon", "")
    if icon and icon not in ICON_SLUGS:
        errors.append(RowError(line, "icon", _("Unknown icon.")))
    if essential and always_available:
        errors.append(
            RowError(line, "essential", _("An always-available food cannot be essential."))
        )
    if pack_size is not None and (measure_type == MeasureType.LEVEL or always_available):
        message = _("Level and always-available foods have no pack size.")
        errors.append(RowError(line, "default_pack_size", message))
    if errors:
        return None, errors
    return (
        FoodRow(
            key=row["key"],
            name_en=row["name_en"],
            name_fr=row["name_fr"],
            measure_type=measure_type,
            unit=row["unit"],
            default_location=row["default_location"],
            default_shelf_life_days=shelf_life,
            default_pack_size=pack_size,
            always_available=always_available,
            aisle=aisle,
            essential=essential,
            icon=icon,
        ),
        [],
    )


def parse_foods(text: str) -> ParseResult[FoodRow]:
    """Read a food file; bad rows are reported and left out."""
    rows: list[FoodRow] = []
    errors: list[RowError] = []
    seen: set[str] = set()
    for line, record in read_records(text, REQUIRED_FOOD_COLUMNS):
        if record is None:
            errors.append(RowError(line, "row", _("This row has the wrong number of fields.")))
            continue
        row, row_errors = _food(line, record, seen)
        errors.extend(row_errors)
        if row is not None:
            rows.append(row)
    return ParseResult(tuple(rows), tuple(errors))


def parse_tools(text: str) -> ParseResult[ToolRow]:
    """Read a tool file; bad rows are reported and left out."""
    rows: list[ToolRow] = []
    errors: list[RowError] = []
    seen: set[str] = set()
    for line, record in read_records(text, TOOL_COLUMNS):
        if record is None:
            errors.append(RowError(line, "row", _("This row has the wrong number of fields.")))
            continue
        row_errors: list[RowError] = []
        _check_key(record, line, seen, row_errors)
        _check_names(record, line, row_errors)
        errors.extend(row_errors)
        if not row_errors:
            rows.append(ToolRow(record["key"], record["name_en"], record["name_fr"]))
    return ParseResult(tuple(rows), tuple(errors))


# --- Writing ---------------------------------------------------------------------------------


def _write(columns: Sequence[str], records: Iterable[Sequence[str]]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(columns)
    for record in records:
        writer.writerow([sanitize_cell(cell) for cell in record])
    return buffer.getvalue()


def export_foods(rows: Iterable[FoodRow]) -> str:
    """Write foods as CSV with spreadsheet-dangerous cells escaped."""
    return _write(
        FOOD_COLUMNS,
        (
            (
                row.key,
                row.name_en,
                row.name_fr,
                row.measure_type,
                row.unit,
                row.default_location,
                "" if row.default_shelf_life_days is None else str(row.default_shelf_life_days),
                ""
                if row.default_pack_size is None
                else format(row.default_pack_size.normalize(), "f"),
                "true" if row.always_available else "false",
                row.aisle,
                "true" if row.essential else "false",
                row.icon,
            )
            for row in rows
        ),
    )


def export_tools(rows: Iterable[ToolRow]) -> str:
    """Write tools as CSV with spreadsheet-dangerous cells escaped."""
    return _write(TOOL_COLUMNS, ((row.key, row.name_en, row.name_fr) for row in rows))
