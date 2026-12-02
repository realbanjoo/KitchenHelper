"""Tests for recording shopping: what was confirmed reaches stock, all or nothing."""

from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from django.utils import timezone

from catalog.measures import Level
from groceries import queries, services
from groceries.errors import InvalidShoppingError, StaleListError
from groceries.services import BoughtIngredient, ShoppingInput
from households.errors import PermissionDeniedError
from inventory import services as inventory_services
from inventory.errors import InvalidQuantityError
from inventory.models import EventKind, OwnedTool, StockEvent, StockItem
from plans.models import Kind, PlanEntry, Status
from recipes.services import IngredientInput, ToolInput
from tests.groceries.helpers import plan, recipe

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

D = Decimal
TODAY = date(2026, 12, 1)
LATER = date(2027, 6, 1)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(timezone, "localdate", lambda *a, **k: TODAY)


def bread(ana: Any, household: Any, *tools: ToolInput) -> Any:
    return recipe(ana, household, "Bread", (IngredientInput("Wheat flour", D(300)),), tools)


def record(ana: Any, household: Any, **parts: Any) -> services.ShoppingResult:
    return services.record_shopping(actor=ana, household=household, data=ShoppingInput(**parts))


def lots(household: Any, ingredient: Any) -> list[StockItem]:
    return list(StockItem.objects.filter(household=household, food=ingredient).order_by("id"))


# --- Ingredients -----------------------------------------------------------------------------


def test_a_confirmed_purchase_becomes_a_stock_lot_and_leaves_the_list(
    ana: Any, household: Any, flour: Any
) -> None:
    plan(household, bread(ana, household))
    line = queries.grocery_list(household).ingredients[0]
    result = record(
        ana,
        household,
        ingredients=(
            BoughtIngredient(line.key, line.suggestion.amount, "pantry", line.suggestion.expiry),
        ),
    )
    (lot,) = lots(household, flour)
    assert (lot.amount, lot.location, lot.expiry_date) == (D(1000), "pantry", date(2027, 12, 1))
    assert [(r.label, r.text) for r in result.ingredients] == [("Wheat flour", "1 kg")]
    assert queries.grocery_list(household).ingredients == ()  # 1000 g now covers the 300 g


def test_accepting_the_suggestion_is_logged_and_changing_it_is_too(
    ana: Any, household: Any, flour: Any
) -> None:
    plan(household, bread(ana, household))
    line = queries.grocery_list(household).ingredients[0]
    record(
        ana,
        household,
        ingredients=(
            BoughtIngredient(line.key, line.suggestion.amount, "pantry", line.suggestion.expiry),
        ),
    )
    flags = list(
        StockEvent.objects.filter(kind=EventKind.SHOPPED).values_list("accepted_default", flat=True)
    )
    assert flags == [True]


def test_an_edited_purchase_is_logged_as_not_the_default(
    ana: Any, household: Any, flour: Any
) -> None:
    plan(household, bread(ana, household))
    line = queries.grocery_list(household).ingredients[0]
    record(ana, household, ingredients=(BoughtIngredient(line.key, D(500), "fridge", LATER),))
    assert StockEvent.objects.get(kind=EventKind.SHOPPED).accepted_default is False
    (lot,) = lots(household, flour)
    assert (lot.amount, lot.location, lot.expiry_date) == (D(500), "fridge", LATER)


def test_buying_less_than_needed_leaves_the_rest_on_the_list(
    ana: Any, household: Any, flour: Any
) -> None:
    plan(household, bread(ana, household))
    line = queries.grocery_list(household).ingredients[0]
    record(ana, household, ingredients=(BoughtIngredient(line.key, D(100), "pantry", None),))
    (left,) = queries.grocery_list(household).ingredients
    assert left.missing == D(200)


def test_a_level_ingredient_that_was_out_is_renewed_not_duplicated(
    ana: Any, household: Any, salt: Any
) -> None:
    inventory_services.add_stock(
        actor=ana,
        household=household,
        food=salt,
        amount=None,
        level=Level.OUT,
        location="pantry",
        expiry_date=None,
    )
    line = queries.grocery_list(household).running_out[0]
    record(ana, household, ingredients=(BoughtIngredient(line.key, None, "cellar", LATER),))
    (lot,) = lots(household, salt)
    assert (lot.level, lot.location, lot.expiry_date) == (Level.FULL, "cellar", LATER)
    assert queries.grocery_list(household).running_out == ()


def test_a_level_ingredient_with_no_lot_gets_a_new_full_lot(
    ana: Any, household: Any, salt: Any
) -> None:
    plan(household, recipe(ana, household, "Salty", (IngredientInput("Salt", None),)))
    line = queries.grocery_list(household).ingredients[0]
    record(ana, household, ingredients=(BoughtIngredient(line.key, None, "pantry", None),))
    assert [lot.level for lot in lots(household, salt)] == [Level.FULL]


def test_an_amount_for_a_level_ingredient_is_refused(ana: Any, household: Any, salt: Any) -> None:
    plan(household, recipe(ana, household, "Salty", (IngredientInput("Salt", None),)))
    line = queries.grocery_list(household).ingredients[0]
    with pytest.raises(InvalidShoppingError):
        record(ana, household, ingredients=(BoughtIngredient(line.key, D(5), "pantry", None),))


# --- Buy items and tools ---------------------------------------------------------------------


def buy_item(household: Any, food: Any, amount: str, **fields: Any) -> PlanEntry:
    return plan(
        household, None, kind=Kind.BUY, title=food.name_en, servings=1,
        food=food, quantity=D(amount), **fields,
    )  # fmt: skip


def test_buying_a_planned_food_adds_stock_and_finishes_the_plan_item(
    ana: Any, household: Any, flour: Any
) -> None:
    item = buy_item(household, flour, "500")
    line = queries.grocery_list(household).ingredients[0]
    assert (line.label, line.missing, line.needed_for) == ("Wheat flour", D(500), ("Wheat flour",))
    record(ana, household, ingredients=(BoughtIngredient(line.key, D(500), "pantry", LATER),))
    (lot,) = lots(household, flour)
    assert (lot.amount, lot.location, lot.expiry_date) == (D(500), "pantry", LATER)
    item.refresh_from_db()
    assert item.status == Status.DONE
    assert queries.grocery_list(household).ingredients == ()


def test_a_planned_purchase_adds_to_what_a_recipe_is_short_of(
    ana: Any, household: Any, flour: Any
) -> None:
    plan(household, bread(ana, household))  # needs 300 g
    buy_item(household, flour, "200")
    (line,) = queries.grocery_list(household).ingredients
    assert line.missing == D(500) and set(line.needed_for) == {"Bread", "Wheat flour"}


def test_a_catalog_tool_becomes_owned_and_a_custom_tool_is_added(
    ana: Any, household: Any, flour: Any, pan: Any
) -> None:
    bread_r = bread(ana, household, ToolInput("Pan", True), ToolInput("Mandoline", True))
    plan(household, bread_r)
    tokens = tuple(tool.token for tool in queries.grocery_list(household).tools)
    assert tokens == ("c:mandoline", "pan")
    record(ana, household, tools=tokens)
    assert OwnedTool.objects.filter(household=household, tool=pan).exists()
    assert OwnedTool.objects.filter(household=household, custom_name="Mandoline").exists()
    assert queries.grocery_list(household).tools == ()


# --- Refusals and safety ---------------------------------------------------------------------


def test_an_item_that_is_not_on_the_list_is_refused_and_nothing_else_is_applied(
    ana: Any, household: Any, flour: Any
) -> None:
    plan(household, bread(ana, household))
    line = queries.grocery_list(household).ingredients[0]
    with pytest.raises(StaleListError):
        record(
            ana,
            household,
            ingredients=(
                BoughtIngredient(line.key, D(500), "pantry", None),
                BoughtIngredient("f:999999", D(1), "pantry", None),
            ),
        )
    assert lots(household, flour) == []


def test_a_custom_ingredient_of_another_household_is_refused(
    ana: Any, marc: Any, household: Any, other_household: Any
) -> None:
    from catalog.measures import MeasureType

    theirs = inventory_services.create_food(
        actor=marc, household=other_household, name="Secret", measure_type=MeasureType.WEIGHT
    )
    with pytest.raises(StaleListError):
        record(
            ana, household, ingredients=(BoughtIngredient(f"f:{theirs.pk}", D(1), "pantry", None),)
        )
    assert not StockItem.objects.exists()


def test_buying_twice_applies_it_once(ana: Any, household: Any, flour: Any) -> None:
    plan(household, bread(ana, household))
    line = queries.grocery_list(household).ingredients[0]
    data = ShoppingInput(ingredients=(BoughtIngredient(line.key, D(1000), "pantry", None),))
    services.record_shopping(actor=ana, household=household, data=data)
    with pytest.raises(StaleListError):
        services.record_shopping(actor=ana, household=household, data=data)
    assert [lot.amount for lot in lots(household, flour)] == [D(1000)]


def test_one_failing_line_rolls_everything_back(
    ana: Any, household: Any, flour: Any, salt: Any
) -> None:
    plan(household, bread(ana, household))
    plan(household, recipe(ana, household, "Salty", (IngredientInput("Salt", None),)))
    pizza = buy_item(household, flour, "100")
    listed = {line.label: line for line in queries.grocery_list(household).ingredients}
    with pytest.raises(InvalidQuantityError):
        record(
            ana,
            household,
            ingredients=(
                BoughtIngredient(listed["Salt"].key, None, "pantry", None),
                BoughtIngredient(listed["Wheat flour"].key, D(-5), "pantry", None),
            ),
        )
    assert not StockItem.objects.exists()
    pizza.refresh_from_db()
    assert pizza.status == Status.PLANNED


def test_a_full_stock_rolls_back_the_whole_trip(
    ana: Any, household: Any, flour: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(inventory_services, "MAX_STOCK_LINES", 0)
    plan(household, bread(ana, household))
    line = queries.grocery_list(household).ingredients[0]
    with pytest.raises(Exception, match="full"):
        record(ana, household, ingredients=(BoughtIngredient(line.key, D(1000), "pantry", None),))
    assert not StockItem.objects.exists()


def test_a_trip_is_limited_in_size(
    ana: Any, household: Any, flour: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(services, "MAX_LINES", 1)
    plan(household, bread(ana, household))
    line = queries.grocery_list(household).ingredients[0]
    two = (BoughtIngredient(line.key, D(1), "pantry", None),) * 2
    with pytest.raises(InvalidShoppingError):
        record(ana, household, ingredients=two)


def test_outsiders_cannot_record_shopping(marc: Any, household: Any) -> None:
    with pytest.raises(PermissionDeniedError):
        services.record_shopping(actor=marc, household=household, data=ShoppingInput())


def test_an_empty_trip_changes_nothing(ana: Any, household: Any) -> None:
    result = record(ana, household)
    assert result.ingredients == result.tools == ()
    assert PlanEntry.objects.count() == 0


def test_a_smaller_purchase_leaves_the_plan_item_planned(
    ana: Any, household: Any, flour: Any
) -> None:
    item = buy_item(household, flour, "500")
    line = queries.grocery_list(household).ingredients[0]
    record(ana, household, ingredients=(BoughtIngredient(line.key, D(100), "pantry", None),))
    item.refresh_from_db()
    assert item.status == Status.PLANNED and item.quantity == D(400)  # the rest is still to buy
    assert queries.grocery_list(household).ingredients[0].missing == D(400)
