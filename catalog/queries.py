"""What a phone keeps for offline use: a small list of foods, never the whole catalog."""

import hashlib
import json
from typing import Any

from django.db.models import Q

from catalog.models import Food, visible_foods

WORKING_SET_LIMIT = 600
_FIELDS = (
    "id",
    "name_en",
    "name_fr",
    "measure_type",
    "unit",
    "aisle",
    "default_location",
    "default_shelf_life_days",
    "default_pack_size",
    "always_available",
    "household_id",
    "essential",
)


def _used_food_ids(household: Any) -> set[int]:
    """Catalog foods this household has used: stock, history, recipes it owns or planned."""
    from inventory.models import StockEvent, StockItem
    from recipes.models import Recipe, RecipeIngredient

    ids = set(StockItem.objects.filter(household=household).values_list("food_id", flat=True))
    ids |= set(
        StockEvent.objects.filter(household=household, food__isnull=False)
        .values_list("food_id", flat=True)
        .distinct()
    )
    recipes = Recipe.objects.filter(Q(household=household) | Q(plan_entries__household=household))
    ids |= set(
        RecipeIngredient.objects.filter(recipe__in=recipes).values_list("food_id", flat=True)
    )
    ids |= set(recipes.values_list("output_food_id", flat=True))
    return ids


def _entry(food: dict[str, Any]) -> dict[str, Any]:
    pack = food["default_pack_size"]
    return {
        "id": food["id"],
        "name_en": food["name_en"],
        "name_fr": food["name_fr"],
        "measure_type": food["measure_type"],
        "unit": food["unit"],
        "aisle": food["aisle"],
        "default_location": food["default_location"],
        "default_shelf_life_days": food["default_shelf_life_days"],
        "default_pack_size": None if pack is None else format(pack.normalize(), "f"),
        "always_available": food["always_available"],
        "custom": food["household_id"] is not None,
        "essential": food["essential"],
    }


def working_set(household: Any, *, limit: int = WORKING_SET_LIMIT) -> list[dict[str, Any]]:
    """The foods a phone saves: used foods, the household's own, and the essentials.

    Own and used foods are never dropped; essentials fill what is left under ``limit``.
    """
    used_ids = _used_food_ids(household)
    keep = Food.objects.filter(visible_foods(household)).filter(
        Q(household=household) | Q(pk__in=used_ids)
    )
    keep_rows = list(keep.values(*_FIELDS).order_by("name_en", "pk"))
    room = max(limit - len(keep_rows), 0)
    essentials = (
        Food.objects.filter(household__isnull=True, essential=True)
        .exclude(pk__in=used_ids)
        .values(*_FIELDS)
        .order_by("name_en", "pk")[:room]
    )
    rows = sorted([*keep_rows, *essentials], key=lambda r: (r["name_en"].lower(), r["id"]))
    return [_entry(row) for row in rows]


def working_set_digest(entries: list[dict[str, Any]]) -> str:
    """A short hash of the list, used as its ETag."""
    payload = json.dumps(entries, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(payload).hexdigest()[:32]
