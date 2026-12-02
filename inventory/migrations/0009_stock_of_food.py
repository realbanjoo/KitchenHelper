"""Stock lines and history point at a food. Ingredients, custom ingredients and dishes merge.

The household data that cannot be converted was removed by the previous migration (decision D15
of the food-model plan). The tables are empty here, so the new required column can be added.
"""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0004_food_households_and_portions"),
        ("inventory", "0008_discard_household_stock"),
    ]

    operations = [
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
