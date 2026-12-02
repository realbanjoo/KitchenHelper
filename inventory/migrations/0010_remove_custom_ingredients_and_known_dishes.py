"""Custom ingredients and known dishes are foods now: drop their tables."""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("inventory", "0009_stock_of_food"),
        ("recipes", "0002_recipe_lines_use_food"),
    ]

    operations = [
        migrations.DeleteModel(name="CustomIngredient"),
        migrations.DeleteModel(name="KnownDish"),
    ]
