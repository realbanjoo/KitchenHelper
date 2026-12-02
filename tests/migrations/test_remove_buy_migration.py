"""The remove-buy migrations: planned buy items are deleted, other plan items survive."""

from typing import Any

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

pytestmark = [pytest.mark.integration, pytest.mark.django_db(transaction=True)]

BEFORE = [("plans", "0003_buy_food")]
AFTER = [("plans", "0005_remove_buy_columns")]


def migrate(targets: list[tuple[str, str]]) -> Any:
    executor = MigrationExecutor(connection)
    executor.migrate(targets)
    executor = MigrationExecutor(connection)
    return executor.loader.project_state(targets).apps


def test_buy_items_are_removed_and_the_columns_dropped() -> None:
    old = migrate(BEFORE)
    household = old.get_model("households", "Household").objects.create(name="Casa")
    food = old.get_model("catalog", "Food").objects.create(
        household=household,
        name_en="Pizza",
        measure_type="portions",
        unit="portion",
        default_location="fridge",
    )
    entries = old.get_model("plans", "PlanEntry").objects
    entries.create(
        household=household, kind="buy", title="Pizza", servings=1, food=food, quantity=2
    )
    entries.create(household=household, kind="cook", title="Soup", servings=2)

    new = migrate(AFTER)
    kept = new.get_model("plans", "PlanEntry").objects.all()
    assert [(e.kind, e.title) for e in kept] == [("cook", "Soup")]
    assert not hasattr(kept[0], "food_id") and not hasattr(kept[0], "quantity")
    migrate([("plans", "0005_remove_buy_columns")])
