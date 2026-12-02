"""Ingredients become foods: the same rows (ids kept), a new name for the model and its table."""

from django.db import migrations


class Migration(migrations.Migration):
    # The rename waits for every migration that still refers to catalog.ingredient.
    dependencies = [
        ("catalog", "0002_ingredient_aisle"),
        ("inventory", "0007_customingredient_aisle"),
        ("recipes", "0001_initial"),
    ]

    operations = [migrations.RenameModel(old_name="Ingredient", new_name="Food")]
