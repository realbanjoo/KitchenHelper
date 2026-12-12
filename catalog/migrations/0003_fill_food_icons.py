"""Give the catalog foods that were seeded before icons existed the icon the starter file names."""

import csv
from pathlib import Path

from django.db import migrations

STARTER = Path(__file__).resolve().parents[2] / "starter-catalog" / "foods.csv"


def fill_icons(apps, schema_editor):  # type: ignore[no-untyped-def]
    if not STARTER.exists():
        return
    food = apps.get_model("catalog", "Food")
    with STARTER.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row.get("icon"):
                food.objects.filter(key=row["key"], icon="").update(icon=row["icon"])


class Migration(migrations.Migration):
    dependencies = [("catalog", "0002_food_icon")]

    operations = [migrations.RunPython(fill_icons, migrations.RunPython.noop)]
