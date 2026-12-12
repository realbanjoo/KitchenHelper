"""Applying parsed catalog rows to the database, and reading the catalog back as rows."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from django.db import transaction

from catalog.csv_io import FoodRow, ToolRow
from catalog.models import Food, Tool


@dataclass(frozen=True)
class ApplyResult:
    """What an import did: rows created, rows changed and rows left alone."""

    created: int
    updated: int
    skipped: int


def _food_fields(row: FoodRow) -> dict[str, object]:
    fields: dict[str, object] = {
        "name_en": row.name_en,
        "name_fr": row.name_fr,
        "measure_type": row.measure_type,
        "unit": row.unit,
        "default_location": row.default_location,
        "default_shelf_life_days": row.default_shelf_life_days,
        "default_pack_size": row.default_pack_size,
        "always_available": row.always_available,
        "aisle": row.aisle,
        "essential": row.essential,
        "icon": row.icon,
    }
    return fields


def food_to_row(food: Food) -> FoodRow:
    """A catalog food as a file row (only catalog foods have a key)."""
    return FoodRow(
        key=food.key or "",
        name_en=food.name_en,
        name_fr=food.name_fr,
        measure_type=food.measure_type,
        unit=food.unit,
        default_location=food.default_location,
        default_shelf_life_days=food.default_shelf_life_days,
        default_pack_size=food.default_pack_size,
        always_available=food.always_available,
        aisle=food.aisle,
        essential=food.essential,
        icon=food.icon,
    )


_MEASURE_FIELDS = ("measure_type", "unit", "always_available")


def food_is_used(food: Food) -> bool:
    """True when stock or a recipe line refers to the food (its measure must then stay as it is)."""
    return food.stock_lines.exists() or food.recipe_lines.exists()


@transaction.atomic
def apply_foods(rows: Sequence[FoodRow], *, update_existing: bool) -> ApplyResult:
    """Add new catalog foods; change existing ones only when ``update_existing`` is true."""
    existing = {food.key: food for food in Food.objects.filter(key__in=[row.key for row in rows])}
    to_create: list[Food] = []
    updated = skipped = 0
    for row in rows:
        current = existing.get(row.key)
        if current is None:
            to_create.append(Food(key=row.key, **_food_fields(row)))
        elif update_existing:
            frozen = _MEASURE_FIELDS if food_is_used(current) else ()
            for name, value in _food_fields(row).items():
                if name not in frozen:
                    setattr(current, name, value)
            current.save()
            updated += 1
        else:
            skipped += 1
    for food in to_create:
        food.refresh_name_keys()  # bulk_create skips save()
    Food.objects.bulk_create(to_create)
    return ApplyResult(created=len(to_create), updated=updated, skipped=skipped)


@transaction.atomic
def apply_tools(rows: Sequence[ToolRow], *, update_existing: bool) -> ApplyResult:
    """Add new tools; change existing ones only when ``update_existing`` is true."""
    existing = {
        tool.key: tool
        for tool in Tool.objects.filter(household__isnull=True, key__in=[row.key for row in rows])
    }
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


def food_rows_from_db(queryset: Iterable[Food] | None = None) -> list[FoodRow]:
    """The catalog (or a selection of it) as rows, ordered by key; household foods are left out."""
    foods = Food.objects.filter(household__isnull=True) if queryset is None else queryset
    catalog = [food for food in foods if food.household_id is None]
    return [food_to_row(item) for item in sorted(catalog, key=lambda item: item.key or "")]


def tool_rows_from_db(queryset: Iterable[Tool] | None = None) -> list[ToolRow]:
    """The catalog tools (or a selection) as rows, ordered by key; household tools are left out."""
    tools = Tool.objects.filter(household__isnull=True) if queryset is None else queryset
    catalog = [tool for tool in tools if tool.key is not None]
    return [
        ToolRow(tool.key or "", tool.name_en, tool.name_fr)
        for tool in sorted(catalog, key=lambda t: t.key or "")
    ]
