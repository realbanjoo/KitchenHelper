"""Recipe lines point at a food. Lines that used a household's custom ingredient are removed."""

import logging

import django.db.models.deletion
from django.db import migrations, models

logger = logging.getLogger(__name__)


def discard_recipes_using_custom_ingredients(apps, schema_editor):  # type: ignore[no-untyped-def]
    """Household recipes that use a custom ingredient cannot be converted: remove them whole.

    Custom ingredients are gone (food-model plan, D15). A recipe with some of its lines missing
    would cook the wrong thing, so the recipe and the plan items for it go.
    """
    Recipe = apps.get_model("recipes", "Recipe")
    PlanEntry = apps.get_model("plans", "PlanEntry")
    affected = Recipe.objects.filter(ingredients__custom_ingredient__isnull=False).distinct()
    ids = list(affected.values_list("pk", flat=True))
    plan_items = PlanEntry.objects.filter(recipe_id__in=ids).delete()[0]
    recipes = Recipe.objects.filter(pk__in=ids).delete()[0]
    logger.warning(
        "food migration removed %d recipes using custom ingredients and %d plan items",
        len(ids),
        plan_items,
    )
    logger.debug("rows deleted with the recipes: %d", recipes)


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0004_food_households_and_portions"),
        ("inventory", "0009_stock_of_food"),
        ("plans", "0001_initial"),
        ("recipes", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(discard_recipes_using_custom_ingredients, migrations.RunPython.noop),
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
