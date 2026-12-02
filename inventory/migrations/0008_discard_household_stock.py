"""Remove the household data that cannot be converted to foods (food-model plan, D15).

It is a migration of its own: on PostgreSQL, deleting rows that other tables point at queues
deferred constraint checks, and the schema changes of the next migration cannot run in the same
transaction. Reversing it restores nothing: restore the backup taken before deploying.
"""

import logging

from django.db import migrations

logger = logging.getLogger(__name__)


def discard_household_stock(apps, schema_editor):  # type: ignore[no-untyped-def]
    """Remove eat and bought plan items, stock, its history and the known dishes."""
    PlanEntry = apps.get_model("plans", "PlanEntry")
    StockEvent = apps.get_model("inventory", "StockEvent")
    StockItem = apps.get_model("inventory", "StockItem")
    KnownDish = apps.get_model("inventory", "KnownDish")
    counts = {
        "plan items": PlanEntry.objects.filter(kind__in=["stock", "bought"]).delete()[0],
        "stock events": StockEvent.objects.all().delete()[0],
        "stock lines": StockItem.objects.all().delete()[0],
        "known dishes": KnownDish.objects.all().delete()[0],
    }
    logger.warning("food migration discarded household data: %s", counts)


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0004_food_households_and_portions"),
        ("inventory", "0007_customingredient_aisle"),
        ("plans", "0001_initial"),
    ]

    operations = [migrations.RunPython(discard_household_stock, migrations.RunPython.noop)]
