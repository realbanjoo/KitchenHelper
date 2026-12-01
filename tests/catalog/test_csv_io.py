"""Tests for reading and writing catalog CSV files."""

from decimal import Decimal
from pathlib import Path

import pytest

from catalog.csv_io import (
    INGREDIENT_COLUMNS,
    MAX_CSV_BYTES,
    TOOL_COLUMNS,
    CatalogFileError,
    IngredientRow,
    ToolRow,
    decode_upload,
    export_ingredients,
    export_tools,
    parse_ingredients,
    parse_tools,
    sanitize_cell,
    unsanitize_cell,
)

pytestmark = pytest.mark.unit

STARTER = Path(__file__).resolve().parents[2] / "starter-catalog"
HEADER = ",".join(INGREDIENT_COLUMNS[:-1])  # files without the optional aisle column
GOOD = "flour,Wheat flour,Farine de blé,weight,g,pantry,365,1000,false"


def ingredients(*lines: str) -> str:
    return "\n".join([HEADER, *lines]) + "\n"


def test_the_starter_ingredient_file_parses_without_errors() -> None:
    result = parse_ingredients((STARTER / "ingredients.csv").read_text(encoding="utf-8"))
    assert result.errors == ()
    keys = {row.key for row in result.rows}
    assert len(result.rows) >= 100
    assert {"flour", "water", "salt", "cooked_rice"} <= keys


def test_the_starter_tool_file_parses_without_errors() -> None:
    result = parse_tools((STARTER / "tools.csv").read_text(encoding="utf-8"))
    assert result.errors == ()
    assert len(result.rows) >= 20


def test_a_good_row_becomes_a_typed_row() -> None:
    row = parse_ingredients(ingredients(GOOD)).rows[0]
    assert row == IngredientRow(
        key="flour",
        name_en="Wheat flour",
        name_fr="Farine de blé",
        measure_type="weight",
        unit="g",
        default_location="pantry",
        default_shelf_life_days=365,
        default_pack_size=Decimal("1000"),
        always_available=False,
    )


def test_empty_optional_cells_become_none_and_always_available_defaults_to_false() -> None:
    text = f"{','.join(INGREDIENT_COLUMNS[:-2])}\nsalt,Salt,Sel,level,level,pantry,,\n"
    row = parse_ingredients(text).rows[0]
    assert (row.default_shelf_life_days, row.default_pack_size, row.always_available) == (
        None,
        None,
        False,
    )


@pytest.mark.parametrize(
    ("line", "field"),
    [
        ("flour,Wheat flour,Farine de blé,weight,g,attic,365,1000,false", "default_location"),
        ("flour,Wheat flour,Farine de blé,weight,ml,pantry,365,1000,false", "unit"),
        ("flour,Wheat flour,Farine de blé,mass,g,pantry,365,1000,false", "measure_type"),
        ("flour,Wheat flour,,weight,g,pantry,365,1000,false", "name_fr"),
        ("flour,,Farine,weight,g,pantry,365,1000,false", "name_en"),
        ("flour,Wheat flour,Farine,weight,g,pantry,soon,1000,false", "default_shelf_life_days"),
        ("flour,Wheat flour,Farine,weight,g,pantry,-5,1000,false", "default_shelf_life_days"),
        ("flour,Wheat flour,Farine,weight,g,pantry,365,1.2345,false", "default_pack_size"),
        ("flour,Wheat flour,Farine,weight,g,pantry,365,lots,false", "default_pack_size"),
        ("flour,Wheat flour,Farine,weight,g,pantry,365,1000,maybe", "always_available"),
        ("salt,Salt,Sel,level,level,pantry,,500,false", "default_pack_size"),
        ("Bad Key!,Wheat flour,Farine,weight,g,pantry,365,1000,false", "key"),
        (",Wheat flour,Farine,weight,g,pantry,365,1000,false", "key"),
    ],
)
def test_a_bad_row_is_reported_with_its_line_and_field_and_left_out(line: str, field: str) -> None:
    result = parse_ingredients(ingredients(GOOD.replace("flour", "rice", 1), line))
    assert [row.key for row in result.rows] == ["rice"]
    assert len(result.errors) == 1
    assert (result.errors[0].line, result.errors[0].field) == (3, field)


def test_a_row_with_the_wrong_number_of_fields_is_reported() -> None:
    result = parse_ingredients(ingredients("flour,Wheat flour"))
    assert result.rows == ()
    assert result.errors[0].field == "row"


def test_a_repeated_key_is_reported_on_its_second_line() -> None:
    result = parse_ingredients(ingredients(GOOD, GOOD))
    assert len(result.rows) == 1
    assert (result.errors[0].line, result.errors[0].field) == (3, "key")


def test_blank_lines_are_ignored() -> None:
    assert len(parse_ingredients(ingredients(GOOD, "", " , , ,")).rows) == 1


def test_a_missing_column_rejects_the_whole_file_and_names_it() -> None:
    with pytest.raises(CatalogFileError, match="name_fr"):
        parse_ingredients("key,name_en\nflour,Flour\n")


def test_an_empty_file_is_rejected() -> None:
    with pytest.raises(CatalogFileError):
        parse_tools("")


def test_windows_line_endings_and_extra_columns_are_tolerated() -> None:
    text = "key,name_en,name_fr,note\r\npan,Pan,Poêle,x\r\n"
    assert [row.key for row in parse_tools(text).rows] == ["pan"]


def test_uploads_are_decoded_as_utf8_with_or_without_a_byte_order_mark() -> None:
    assert decode_upload("é".encode()) == "é"
    assert decode_upload(b"\xef\xbb\xbfkey") == "key"


def test_uploads_that_are_too_big_or_not_text_are_rejected() -> None:
    with pytest.raises(CatalogFileError, match="too large"):
        decode_upload(b"a" * (MAX_CSV_BYTES + 1))
    with pytest.raises(CatalogFileError, match="UTF-8"):
        decode_upload(b"\xff\xfe\x00bad")


@pytest.mark.parametrize("value", ["=SUM(A1)", "+1", "-cmd", "@sum", "\tTab", "\rCR"])
def test_cells_that_a_spreadsheet_would_run_are_escaped_and_restored(value: str) -> None:
    safe = sanitize_cell(value)
    assert safe.startswith("'")
    assert unsanitize_cell(safe) == value


@pytest.mark.parametrize("value", ["Onion", "", "'quoted'", "12"])
def test_ordinary_cells_are_left_alone(value: str) -> None:
    assert sanitize_cell(value) == value
    assert unsanitize_cell(value) == value


def test_exporting_and_importing_ingredients_loses_nothing() -> None:
    original = parse_ingredients((STARTER / "ingredients.csv").read_text(encoding="utf-8")).rows
    again = parse_ingredients(export_ingredients(original))
    assert again.errors == ()
    assert again.rows == original


def test_exporting_and_importing_tools_loses_nothing() -> None:
    original = parse_tools((STARTER / "tools.csv").read_text(encoding="utf-8")).rows
    assert parse_tools(export_tools(original)).rows == original


def test_an_export_escapes_dangerous_names_and_still_round_trips() -> None:
    row = ToolRow(key="evil", name_en="=HYPERLINK(1)", name_fr="@x")
    text = export_tools([row])
    assert "'=HYPERLINK(1)" in text
    assert text.splitlines()[0] == ",".join(TOOL_COLUMNS)
    assert parse_tools(text).rows == (row,)


def test_a_cell_larger_than_the_csv_module_allows_is_a_file_error_not_a_crash() -> None:
    huge = "x" * 200_000
    with pytest.raises(CatalogFileError, match="not valid CSV"):
        parse_tools(f"key,name_en,name_fr\npan,{huge},Poele\n")


# --- The optional aisle column ---


def test_a_file_without_the_aisle_column_gives_the_other_aisle() -> None:
    (row,) = parse_ingredients(ingredients(GOOD)).rows
    assert row.aisle == "other"


def test_an_aisle_is_read_and_exported_again() -> None:
    header = ",".join(INGREDIENT_COLUMNS)
    text = f"{header}\n{GOOD},pantry\n"
    (row,) = parse_ingredients(text).rows
    assert row.aisle == "pantry"
    exported = export_ingredients([row])
    assert exported.splitlines()[0] == header and exported.splitlines()[1].endswith(",pantry")
    assert parse_ingredients(exported).rows == (row,)


def test_an_unknown_aisle_is_reported_with_its_line() -> None:
    header = ",".join(INGREDIENT_COLUMNS)
    result = parse_ingredients(f"{header}\n{GOOD},aisle3\n")
    assert result.rows == ()
    assert [(error.line, error.field) for error in result.errors] == [(2, "aisle")]


def test_every_starter_ingredient_has_an_aisle_but_a_few() -> None:
    result = parse_ingredients((STARTER / "ingredients.csv").read_text(encoding="utf-8"))
    unplaced = {row.key for row in result.rows if row.aisle == "other"}
    assert unplaced == {"water", "cooked_rice", "cooked_pasta"}
