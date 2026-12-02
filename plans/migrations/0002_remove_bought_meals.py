"""Bought meals become "buy food" items (food-model plan, F3): the old ones are removed.

A migration of its own because PostgreSQL cannot alter a table that has pending deferred
constraint checks from the same transaction.
"""

import logging

from django.db import migrations

logger = logging.getLogger(__name__)


def remove_bought(apps, schema_editor):  # type: ignore[no-untyped-def]
    removed = apps.get_model("plans", "PlanEntry").objects.filter(kind="bought").delete()[0]
    logger.warning("plans: %d bought-meal items removed (they are food to buy now)", removed)


class Migration(migrations.Migration):
    dependencies = [("plans", "0001_initial")]

    operations = [migrations.RunPython(remove_bought, migrations.RunPython.noop)]
