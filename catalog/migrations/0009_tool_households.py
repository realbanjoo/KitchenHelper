"""Tools can belong to a household, like foods: no key, one name."""

import django.db.models.deletion
from django.db import migrations, models

from catalog.models import KEY_VALIDATOR
from core.i18n import normalize


def fill_tool_name_keys(apps, schema_editor):  # type: ignore[no-untyped-def]
    tool = apps.get_model("catalog", "Tool")
    for row in tool.objects.all():
        row.name_key = normalize(row.name_en)
        row.name_fr_key = normalize(row.name_fr)
        row.save(update_fields=["name_key", "name_fr_key"])


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0008_food_name_keys"),
        ("households", "0001_initial"),
    ]

    operations = [
        migrations.RemoveConstraint(model_name="tool", name="tool_name_fr_not_blank"),
        migrations.AddField(
            model_name="tool",
            name="household",
            field=models.ForeignKey(
                blank=True,
                help_text="Empty for a catalog tool; set for a tool only this household sees.",
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="tools",
                to="households.household",
            ),
        ),
        migrations.AddField(
            model_name="tool",
            name="name_key",
            field=models.CharField(blank=True, editable=False, max_length=120),
        ),
        migrations.AddField(
            model_name="tool",
            name="name_fr_key",
            field=models.CharField(blank=True, editable=False, max_length=120),
        ),
        migrations.AlterField(
            model_name="tool",
            name="key",
            field=models.CharField(
                blank=True,
                help_text="Stable identifier used by recipes and catalog files. Never change it.",
                max_length=64,
                null=True,
                unique=True,
                validators=[KEY_VALIDATOR],
                verbose_name="key",
            ),
        ),
        migrations.AlterField(
            model_name="tool",
            name="name_fr",
            field=models.CharField(blank=True, max_length=120, verbose_name="French name"),
        ),
        migrations.AlterModelOptions(name="tool", options={"ordering": ["key", "name_en"]}),
        migrations.RunPython(fill_tool_name_keys, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="tool",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("household__isnull", False),
                    models.Q(("name_fr", ""), _negated=True),
                    _connector="OR",
                ),
                name="tool_catalog_name_fr_not_blank",
            ),
        ),
        migrations.AddConstraint(
            model_name="tool",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("household__isnull", True), ("key__isnull", False)),
                    models.Q(("household__isnull", False), ("key__isnull", True)),
                    _connector="OR",
                ),
                name="tool_catalog_has_key_household_has_none",
            ),
        ),
        migrations.AddConstraint(
            model_name="tool",
            constraint=models.UniqueConstraint(
                models.F("household"),
                models.F("name_key"),
                condition=models.Q(("household__isnull", False)),
                name="unique_household_tool_name",
            ),
        ),
    ]
