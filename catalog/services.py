"""Applying parsed catalog rows to the database, and reading the catalog back as rows."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from django.db import transaction

from catalog.csv_io import IngredientRow, ToolRow
from catalog.models import Aisle, Ingredient, Tool


@dataclass(frozen=True)
class ApplyResult:
    """What an import did: rows created, rows changed and rows left alone."""

    created: int
    updated: int
    skipped: int


def _ingredient_fields(row: IngredientRow) -> dict[str, object]:
    fields: dict[str, object] = {
        "name_en": row.name_en,
        "name_fr": row.name_fr,
        "measure_type": row.measure_type,
        "unit": row.unit,
        "default_location": row.default_location,
        "default_shelf_life_days": row.default_shelf_life_days,
        "default_pack_size": row.default_pack_size,
        "always_available": row.always_available,
    }
    if row.aisle is not None:  # a file without the aisle column leaves aisles alone
        fields["aisle"] = row.aisle
    return fields


def ingredient_to_row(ingredient: Ingredient) -> IngredientRow:
    return IngredientRow(
        key=ingredient.key,
        name_en=ingredient.name_en,
        name_fr=ingredient.name_fr,
        measure_type=ingredient.measure_type,
        unit=ingredient.unit,
        default_location=ingredient.default_location,
        default_shelf_life_days=ingredient.default_shelf_life_days,
        default_pack_size=ingredient.default_pack_size,
        always_available=ingredient.always_available,
        aisle=ingredient.aisle,
    )


@transaction.atomic
def apply_ingredients(
    rows: Sequence[IngredientRow], *, update_existing: bool, fill_blank_aisle: bool = False
) -> ApplyResult:
    """Add new ingredients; change existing ones only when ``update_existing`` is true.

    ``fill_blank_aisle`` (used by seeding) also gives an existing ingredient the file's aisle when
    it is still "other", so catalogs seeded before aisles existed get them. A deliberate choice
    of another aisle is never overwritten; setting "other" on purpose is not told apart from unset.
    """
    existing = {
        ingredient.key: ingredient
        for ingredient in Ingredient.objects.filter(key__in=[row.key for row in rows])
    }
    to_create: list[Ingredient] = []
    updated = skipped = 0
    for row in rows:
        current = existing.get(row.key)
        if current is None:
            to_create.append(Ingredient(key=row.key, **_ingredient_fields(row)))
        elif update_existing:
            for name, value in _ingredient_fields(row).items():
                setattr(current, name, value)
            current.save()
            updated += 1
        else:
            skipped += 1
            if (
                fill_blank_aisle
                and current.aisle == Aisle.OTHER
                and row.aisle not in (None, Aisle.OTHER)
            ):
                current.aisle = row.aisle
                current.save(update_fields=["aisle", "updated_at"])
    Ingredient.objects.bulk_create(to_create)
    return ApplyResult(created=len(to_create), updated=updated, skipped=skipped)


@transaction.atomic
def apply_tools(rows: Sequence[ToolRow], *, update_existing: bool) -> ApplyResult:
    """Add new tools; change existing ones only when ``update_existing`` is true."""
    existing = {tool.key: tool for tool in Tool.objects.filter(key__in=[row.key for row in rows])}
    to_create: list[Tool] = []
    updated = skipped = 0
    for row in rows:
        current = existing.get(row.key)
        if current is None:
            to_create.append(Tool(key=row.key, name_en=row.name_en, name_fr=row.name_fr))
        elif update_existing:
            current.name_en, current.name_fr = row.name_en, row.name_fr
            current.save()
            updated += 1
        else:
            skipped += 1
    Tool.objects.bulk_create(to_create)
    return ApplyResult(created=len(to_create), updated=updated, skipped=skipped)


def ingredient_rows_from_db(queryset: Iterable[Ingredient] | None = None) -> list[IngredientRow]:
    """The catalog (or a selection of it) as rows, ordered by key."""
    ingredients = Ingredient.objects.all() if queryset is None else queryset
    return [ingredient_to_row(item) for item in sorted(ingredients, key=lambda item: item.key)]


def tool_rows_from_db(queryset: Iterable[Tool] | None = None) -> list[ToolRow]:
    """The tools (or a selection of them) as rows, ordered by key."""
    tools = Tool.objects.all() if queryset is None else queryset
    return [
        ToolRow(tool.key, tool.name_en, tool.name_fr) for tool in sorted(tools, key=lambda t: t.key)
    ]
