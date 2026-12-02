"""A food can belong to a household (no key, one name); portions become a measure type."""

import django.core.validators
import django.db.models.deletion
import django.db.models.functions.text
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0003_rename_ingredient_to_food"),
        ("households", "0001_initial"),
    ]

    operations = [
        migrations.RemoveConstraint(model_name="food", name="ingredient_name_en_not_blank"),
        migrations.RemoveConstraint(model_name="food", name="ingredient_name_fr_not_blank"),
        migrations.AlterModelOptions(name="food", options={"ordering": ["key", "name_en"]}),
        migrations.AddField(
            model_name="food",
            name="household",
            field=models.ForeignKey(
                blank=True,
                help_text="Empty for a catalog food; set for a food only this household sees.",
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="foods",
                to="households.household",
            ),
        ),
        migrations.AlterField(
            model_name="food",
            name="key",
            field=models.CharField(
                blank=True,
                help_text="Stable identifier used by recipes and catalog files. Never change it.",
                max_length=64,
                null=True,
                unique=True,
                validators=[
                    django.core.validators.RegexValidator(
                        "^[a-z0-9][a-z0-9_]{0,63}$",
                        message="Use lowercase letters, digits and underscores, starting with a letter or digit.",
                    )
                ],
                verbose_name="key",
            ),
        ),
        migrations.AlterField(
            model_name="food",
            name="name_en",
            field=models.CharField(blank=True, max_length=120, verbose_name="English name"),
        ),
        migrations.AlterField(
            model_name="food",
            name="name_fr",
            field=models.CharField(blank=True, max_length=120, verbose_name="French name"),
        ),
        migrations.AlterField(
            model_name="food",
            name="measure_type",
            field=models.CharField(
                choices=[
                    ("weight", "Weight"),
                    ("volume", "Volume"),
                    ("count", "Count"),
                    ("portions", "Portions"),
                    ("level", "Level"),
                ],
                max_length=10,
                verbose_name="measured by",
            ),
        ),
        migrations.AddConstraint(
            model_name="food",
            constraint=models.CheckConstraint(
                condition=models.Q(("name_en", ""), _negated=True)
                | models.Q(("name_fr", ""), _negated=True),
                name="food_has_a_name",
            ),
        ),
        migrations.AddConstraint(
            model_name="food",
            constraint=models.CheckConstraint(
                condition=models.Q(("household__isnull", False))
                | (
                    models.Q(("name_en", ""), _negated=True)
                    & models.Q(("name_fr", ""), _negated=True)
                    & models.Q(("key__isnull", False))
                ),
                name="catalog_food_has_key_and_both_names",
            ),
        ),
        migrations.AddConstraint(
            model_name="food",
            constraint=models.CheckConstraint(
                condition=models.Q(("household__isnull", True)) | models.Q(("key__isnull", True)),
                name="household_food_has_no_key",
            ),
        ),
        migrations.AddConstraint(
            model_name="food",
            constraint=models.UniqueConstraint(
                django.db.models.functions.text.Lower("name_en"),
                models.F("household"),
                condition=models.Q(("household__isnull", False)),
                name="unique_household_food_name",
            ),
        ),
    ]
