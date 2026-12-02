"""The buy-food migrations: bought meals are removed, other plan items survive."""

from typing import Any

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

pytestmark = [pytest.mark.integration, pytest.mark.django_db(transaction=True)]

BEFORE = [("plans", "0001_initial")]
AFTER = [("plans", "0003_buy_food")]


def migrate(targets: list[tuple[str, str]]) -> Any:
    executor = MigrationExecutor(connection)
    executor.migrate(targets)
    executor = MigrationExecutor(connection)
    return executor.loader.project_state(targets).apps


def test_bought_meals_are_removed_and_the_other_items_are_kept() -> None:
    old = migrate(BEFORE)
    household = old.get_model("households", "Household").objects.create(name="Casa")
    entries = old.get_model("plans", "PlanEntry").objects
    entries.create(household=household, kind="bought", title="Pizza", servings=2)
    entries.create(household=household, kind="cook", title="Soup", servings=2)

    new = migrate(AFTER)
    kept = new.get_model("plans", "PlanEntry").objects.all()
    assert [(e.kind, e.title, e.food_id, e.quantity) for e in kept] == [
        ("cook", "Soup", None, None)
    ]
