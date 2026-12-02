"""Ingredients become foods: the same rows (ids kept), a new name for the model and its table."""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("catalog", "0002_ingredient_aisle")]

    operations = [migrations.RenameModel(old_name="Ingredient", new_name="Food")]
