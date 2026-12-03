"""The tool migrations: custom tool names become tools of their household."""

from typing import Any

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

pytestmark = [pytest.mark.integration, pytest.mark.django_db(transaction=True)]

BEFORE = [
    ("catalog", "0008_food_name_keys"),
    ("recipes", "0005_recipe_output_required"),
    ("inventory", "0011_alter_stockitem_level"),
]
AFTER = [
    ("catalog", "0009_tool_households"),
    ("recipes", "0007_recipe_tool_is_a_tool"),
    ("inventory", "0012_owned_tool_is_a_tool"),
]


def migrate(targets: list[tuple[str, str]]) -> Any:
    executor = MigrationExecutor(connection)
    executor.migrate(targets)
    executor = MigrationExecutor(connection)
    return executor.loader.project_state(targets).apps


def test_custom_names_become_one_tool_per_household_and_name() -> None:
    old = migrate(BEFORE)
    household_model = old.get_model("households", "Household")
    casa, other = (
        household_model.objects.create(name="Casa"),
        household_model.objects.create(name="B"),
    )
    old.get_model("inventory", "OwnedTool").objects.create(household=casa, custom_name="Café pot")
    old.get_model("inventory", "OwnedTool").objects.create(household=other, custom_name="Café pot")
    pan = old.get_model("catalog", "Tool").objects.create(key="pan", name_en="Pan", name_fr="Poêle")
    old.get_model("inventory", "OwnedTool").objects.create(household=casa, tool=pan)

    new = migrate(AFTER)
    owned = new.get_model("inventory", "OwnedTool").objects.select_related("tool")
    mine = set(
        (row.household_id, row.tool.name_en, row.tool.household_id)
        for row in owned
        if row.tool.household_id is not None
    )
    assert mine == {(casa.pk, "Café pot", casa.pk), (other.pk, "Café pot", other.pk)}
    assert owned.filter(household_id=casa.pk, tool__key="pan").count() == 1
