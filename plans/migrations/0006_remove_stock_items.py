"""Nobody plans eating a stored dish any more (F4b): those planned items are removed.

A migration of its own because PostgreSQL cannot alter a table that has pending deferred
constraint checks from the same transaction; the next one drops the column.
"""

import logging

from django.db import migrations

logger = logging.getLogger(__name__)


def remove_stock_items(apps, schema_editor):  # type: ignore[no-untyped-def]
    removed = apps.get_model("plans", "PlanEntry").objects.filter(kind="stock").delete()[0]
    logger.warning("plans: %d planned 'eat from stock' items removed", removed)


class Migration(migrations.Migration):
    dependencies = [("plans", "0005_remove_buy_columns")]

    operations = [migrations.RunPython(remove_stock_items, migrations.RunPython.noop)]
