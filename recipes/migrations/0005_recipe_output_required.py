"""Every recipe has an output now: make the columns required."""

from decimal import Decimal

import django.core.validators
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("recipes", "0004_recipe_output_data")]

    operations = [
        migrations.AlterField(
            model_name="recipe",
            name="output_food",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.RESTRICT,
                related_name="made_by",
                to="catalog.food",
            ),
        ),
        migrations.AlterField(
            model_name="recipe",
            name="output_amount",
            field=models.DecimalField(
                decimal_places=3,
                max_digits=10,
                validators=[django.core.validators.MinValueValidator(Decimal("0.001"))],
                verbose_name="amount made",
            ),
        ),
        migrations.AddConstraint(
            model_name="recipe",
            constraint=models.CheckConstraint(
                condition=models.Q(("output_amount__gt", 0)),
                name="recipe_output_amount_positive",
            ),
        ),
    ]
