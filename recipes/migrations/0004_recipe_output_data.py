"""Give every recipe an output (food-model plan, F2).

Household recipes get a household food named like the recipe, counted in portions, for their
stated servings. Catalog recipes cannot be converted (their outputs come from the catalog files):
they are removed, with the plan items that point at them, and loaded again by the next seeding.
This is a migration of its own because PostgreSQL cannot alter a table that has pending
deferred constraint checks from the same transaction.
"""

import logging

from django.db import migrations

logger = logging.getLogger(__name__)


def fill_outputs(apps, schema_editor):  # type: ignore[no-untyped-def]
    Recipe = apps.get_model("recipes", "Recipe")
    Food = apps.get_model("catalog", "Food")
    PlanEntry = apps.get_model("plans", "PlanEntry")

    catalog = Recipe.objects.filter(household__isnull=True)
    ids = list(catalog.values_list("pk", flat=True))
    plan_items = PlanEntry.objects.filter(recipe_id__in=ids).delete()[0]
    Recipe.objects.filter(pk__in=ids).delete()

    for recipe in Recipe.objects.filter(household__isnull=False, output_food__isnull=True):
        name = (recipe.name_en or recipe.name_fr)[:100]
        label = name
        food = None
        for attempt in range(1, 50):
            found = Food.objects.filter(household_id=recipe.household_id, name_en__iexact=label)
            existing = found.first()
            if existing is None:
                shared = Food.objects.filter(
                    household__isnull=True, name_en__iexact=label, measure_type="portions"
                ).first()
                if shared is not None:
                    food = shared
                    break
                food = Food.objects.create(
                    household_id=recipe.household_id,
                    name_en=label,
                    measure_type="portions",
                    unit="portion",
                    default_location="fridge",
                )
                break
            if existing.measure_type == "portions":
                food = existing
                break
            label = f"{name} (dish{'' if attempt == 1 else f' {attempt}'})"
        if food is None:  # every name was taken: a numbered one cannot clash
            food = Food.objects.create(
                household_id=recipe.household_id,
                name_en=f"{name} (dish {recipe.pk})",
                measure_type="portions",
                unit="portion",
                default_location="fridge",
            )
        recipe.output_food_id = food.pk
        recipe.output_amount = recipe.servings
        recipe.save(update_fields=["output_food", "output_amount"])
    logger.warning(
        "recipe outputs: %d catalog recipes removed (loaded again by seeding), %d plan items",
        len(ids),
        plan_items,
    )


class Migration(migrations.Migration):
    dependencies = [
        ("plans", "0001_initial"),
        ("recipes", "0003_recipe_output_fields"),
    ]

    operations = [migrations.RunPython(fill_outputs, migrations.RunPython.noop)]
