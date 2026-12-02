"""Recipe lines point at a food. Lines that used a household's custom ingredient are removed."""

import logging

import django.db.models.deletion
from django.db import migrations, models

logger = logging.getLogger(__name__)


def discard_custom_lines(apps, schema_editor):  # type: ignore[no-untyped-def]
    """Custom ingredients are gone and are not converted (food-model plan, D15)."""
    RecipeIngredient = apps.get_model("recipes", "RecipeIngredient")
    removed = RecipeIngredient.objects.filter(custom_ingredient__isnull=False).delete()[0]
    logger.warning("food migration removed %d recipe lines using custom ingredients", removed)


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0004_food_households_and_portions"),
        ("inventory", "0008_stock_of_food"),
        ("recipes", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(discard_custom_lines, migrations.RunPython.noop),
        migrations.RemoveConstraint(
            model_name="recipeingredient", name="recipe_line_one_ingredient"
        ),
        migrations.RemoveField(model_name="recipeingredient", name="custom_ingredient"),
        migrations.RenameField(
            model_name="recipeingredient", old_name="ingredient", new_name="food"
        ),
        migrations.AlterField(
            model_name="recipeingredient",
            name="food",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.RESTRICT,
                related_name="recipe_lines",
                to="catalog.food",
            ),
        ),
    ]
