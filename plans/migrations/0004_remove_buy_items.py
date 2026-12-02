"""Nobody plans a purchase any more (food-model plan, F4): planned buy items are removed.

A migration of its own because PostgreSQL cannot alter a table that has pending deferred
constraint checks from the same transaction; the next one drops the columns.
"""

import logging

from django.db import migrations

logger = logging.getLogger(__name__)


def remove_buy_items(apps, schema_editor):  # type: ignore[no-untyped-def]
    removed = apps.get_model("plans", "PlanEntry").objects.filter(kind="buy").delete()[0]
    logger.warning(
        "plans: %d planned buy items removed (shopping is recorded on the list)", removed
    )


class Migration(migrations.Migration):
    dependencies = [("plans", "0003_buy_food")]

    operations = [migrations.RunPython(remove_buy_items, migrations.RunPython.noop)]
