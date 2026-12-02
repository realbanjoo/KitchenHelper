"""The remove-stock-kind migrations: planned "eat from stock" items are deleted, cooking stays."""

from typing import Any

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

pytestmark = [pytest.mark.integration, pytest.mark.django_db(transaction=True)]

BEFORE = [("plans", "0005_remove_buy_columns")]
AFTER = [("plans", "0007_remove_stock_item_column")]


def migrate(targets: list[tuple[str, str]]) -> Any:
    executor = MigrationExecutor(connection)
    executor.migrate(targets)
    executor = MigrationExecutor(connection)
    return executor.loader.project_state(targets).apps


def test_eat_from_stock_items_are_removed_and_the_column_dropped() -> None:
    old = migrate(BEFORE)
    household = old.get_model("households", "Household").objects.create(name="Casa")
    entries = old.get_model("plans", "PlanEntry").objects
    entries.create(household=household, kind="stock", title="Lasagne", servings=2)
    entries.create(household=household, kind="prep", title="Batch", servings=4)

    new = migrate(AFTER)
    kept = new.get_model("plans", "PlanEntry").objects.all()
    assert [(e.kind, e.title) for e in kept] == [("prep", "Batch")]
    assert not hasattr(kept[0], "stock_item_id")
    migrate([("plans", "0007_remove_stock_item_column")])
