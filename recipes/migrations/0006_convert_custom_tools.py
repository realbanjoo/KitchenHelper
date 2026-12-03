"""Custom tool names (on owned tools and recipe tools) become tools of their household."""

from django.db import migrations

from core.i18n import normalize


def convert(apps, schema_editor):  # type: ignore[no-untyped-def]
    tool = apps.get_model("catalog", "Tool")
    owned = apps.get_model("inventory", "OwnedTool")
    lines = apps.get_model("recipes", "RecipeTool")
    made: dict[tuple[object, str], object] = {}

    def household_tool(household_id, name):  # type: ignore[no-untyped-def]
        key = normalize(name)
        found = made.get((household_id, key))
        if found is None:
            found = tool.objects.create(
                household_id=household_id,
                name_en=name,
                name_fr="",
                name_key=key,
                name_fr_key="",
            )
            made[(household_id, key)] = found
        return found

    for row in owned.objects.filter(tool__isnull=True):
        row.tool = household_tool(row.household_id, row.custom_name)
        row.custom_name = ""  # the old constraint allows a tool or a name, not both
        row.save(update_fields=["tool", "custom_name"])
    for line in lines.objects.filter(tool__isnull=True).select_related("recipe"):
        line.tool = household_tool(line.recipe.household_id, line.custom_name)
        line.custom_name = ""
        line.save(update_fields=["tool", "custom_name"])


class Migration(migrations.Migration):
    dependencies = [
        ("recipes", "0005_recipe_output_required"),
        ("inventory", "0011_alter_stockitem_level"),
        ("catalog", "0009_tool_households"),
    ]

    operations = [migrations.RunPython(convert, migrations.RunPython.noop)]
