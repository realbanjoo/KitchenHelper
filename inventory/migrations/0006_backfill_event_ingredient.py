"""Link existing history events to their catalog ingredient, where that is certain."""

from collections import defaultdict
from typing import Any

from django.db import migrations

BATCH = 500
PORTION_UNIT = "portion"


def link_events(apps: Any, schema_editor: Any) -> None:
    """Set ``StockEvent.ingredient`` from the stock line, else from a name that is unambiguous.

    A name is used only when it matches exactly one catalog ingredient (English or French name,
    ignoring case), the event is not about a dish, and the household has no custom ingredient
    with that name. Anything else is left alone: it keeps the name as saved.
    """
    StockEvent = apps.get_model("inventory", "StockEvent")
    Ingredient = apps.get_model("catalog", "Ingredient")
    CustomIngredient = apps.get_model("inventory", "CustomIngredient")

    by_name: dict[str, set[int]] = defaultdict(set)
    for pk, name_en, name_fr in Ingredient.objects.values_list("pk", "name_en", "name_fr"):
        by_name[name_en.casefold()].add(pk)
        by_name[name_fr.casefold()].add(pk)
    unique = {name: next(iter(pks)) for name, pks in by_name.items() if len(pks) == 1}

    custom: dict[int, set[str]] = defaultdict(set)
    for household_id, name in CustomIngredient.objects.values_list("household_id", "name"):
        custom[household_id].add(name.casefold())

    pending = []
    events = (
        StockEvent.objects.filter(ingredient__isnull=True)
        .select_related("item")
        .iterator(chunk_size=BATCH)
    )
    for event in events:
        found = event.item.ingredient_id if event.item is not None else None
        if found is None and event.unit != PORTION_UNIT:
            key = event.item_name.casefold()
            if key not in custom[event.household_id]:
                found = unique.get(key)
        if found is not None:
            event.ingredient_id = found
            pending.append(event)
        if len(pending) >= BATCH:
            StockEvent.objects.bulk_update(pending, ["ingredient"])
            pending = []
    if pending:
        StockEvent.objects.bulk_update(pending, ["ingredient"])


class Migration(migrations.Migration):
    dependencies = [("inventory", "0005_stockevent_ingredient")]

    operations = [migrations.RunPython(link_events, migrations.RunPython.noop)]
