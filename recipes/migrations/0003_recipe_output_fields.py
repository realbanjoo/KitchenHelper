"""A recipe makes a food: add the columns (empty for now; the next migration fills them)."""

from decimal import Decimal

import django.core.validators
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0004_food_households_and_portions"),
        ("recipes", "0002_recipe_lines_use_food"),
    ]

    operations = [
        migrations.AddField(
            model_name="recipe",
            name="output_food",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.RESTRICT,
                related_name="made_by",
                to="catalog.food",
            ),
        ),
        migrations.AddField(
            model_name="recipe",
            name="output_amount",
            field=models.DecimalField(
                decimal_places=3,
                max_digits=10,
                null=True,
                validators=[django.core.validators.MinValueValidator(Decimal("0.001"))],
                verbose_name="amount made",
            ),
        ),
    ]
