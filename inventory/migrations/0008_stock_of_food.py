"""Stock lines and history point at a food. Ingredients, custom ingredients and dishes merge.

There is no conversion of existing households' data (decision D15 of the food-model plan): the
stock, its history, the known dishes and the plan items that point at stock are removed, then the
tables are reshaped. The catalog is untouched and is seeded again from the new catalog files.
"""

import logging

import django.db.models.deletion
from django.db import migrations, models

logger = logging.getLogger(__name__)


def discard_household_stock(apps, schema_editor):  # type: ignore[no-untyped-def]
    """Remove what cannot be converted: eat and bought plan items, stock, history, known dishes."""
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

    operations = [
        migrations.RunPython(discard_household_stock, migrations.RunPython.noop),
        migrations.RemoveConstraint(model_name="stockitem", name="stock_kind_references"),
        migrations.RemoveField(model_name="stockitem", name="kind"),
        migrations.RemoveField(model_name="stockitem", name="ingredient"),
        migrations.RemoveField(model_name="stockitem", name="custom_ingredient"),
        migrations.RemoveField(model_name="stockitem", name="name"),
        migrations.AddField(
            model_name="stockitem",
            name="food",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.RESTRICT,
                related_name="stock_lines",
                to="catalog.food",
            ),
        ),
        migrations.AlterField(
            model_name="stockitem",
            name="food",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.RESTRICT,
                related_name="stock_lines",
                to="catalog.food",
            ),
        ),
        migrations.RemoveField(model_name="stockevent", name="ingredient"),
        migrations.AddField(
            model_name="stockevent",
            name="food",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="+",
                to="catalog.food",
            ),
        ),
    ]
