"""Tests for the rules that put food into stock."""

from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from catalog.measures import Level, MeasureType
from catalog.models import Food
from households.errors import PermissionDeniedError
from inventory import services
from inventory.errors import (
    AlwaysAvailableError,
    DuplicateNameError,
    InvalidQuantityError,
    ItemNotFoundError,
    LimitReachedError,
)
from inventory.models import EventKind, StockEvent, StockItem

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

EXPIRY = date(2027, 1, 31)


def add(actor: Any, household: Any, ingredient: Any, **overrides: Any) -> StockItem:
    values: dict[str, Any] = {
        "actor": actor,
        "household": household,
        "food": ingredient,
        "amount": Decimal("500"),
        "level": None,
        "location": "pantry",
        "expiry_date": EXPIRY,
        "accepted_default": False,
    }
    values.update(overrides)
    return services.add_stock(**values)


def test_weight_volume_and_count_lines_hold_an_amount(
    ana: Any, household: Any, flour: Any, milk: Any, onion: Any
) -> None:
    for ingredient, amount in ((flour, "500"), (milk, "1000"), (onion, "3")):
        item = add(ana, household, ingredient, amount=Decimal(amount))
        assert (item.amount, item.level, item.household_id) == (Decimal(amount), "", household.pk)


def test_a_level_ingredient_holds_a_level_and_no_amount(
    ana: Any, household: Any, salt: Any
) -> None:
    item = add(ana, household, salt, amount=None, level=Level.A_LOT, expiry_date=None)
    assert (item.amount, item.level) == (None, "a_lot")


def test_adding_writes_a_shopped_event_with_whether_the_default_was_kept(
    ana: Any, household: Any, flour: Any
) -> None:
    add(ana, household, flour, accepted_default=True)
    event = StockEvent.objects.get()
    assert (event.kind, event.accepted_default, event.amount, event.unit, event.actor) == (
        EventKind.SHOPPED,
        True,
        Decimal("500"),
        "g",
        ana,
    )
    assert event.item_name == "Wheat flour"


@pytest.mark.parametrize(
    "amount", [Decimal(0), Decimal(-1), Decimal("1.2345"), Decimal("99999999"), None]
)
def test_bad_amounts_are_refused_with_a_clear_message(
    ana: Any, household: Any, flour: Any, amount: Decimal | None
) -> None:
    with pytest.raises(InvalidQuantityError):
        add(ana, household, flour, amount=amount)
    assert StockItem.objects.count() == 0


def test_a_level_ingredient_needs_a_level_and_an_amount_ingredient_refuses_one(
    ana: Any, household: Any, salt: Any, flour: Any
) -> None:
    with pytest.raises(InvalidQuantityError):
        add(ana, household, salt, amount=Decimal(1), level=None)
    with pytest.raises(InvalidQuantityError):
        add(ana, household, flour, amount=Decimal(1), level=Level.FULL)


def test_always_available_ingredients_are_never_kept_in_stock(
    ana: Any, household: Any, water: Any
) -> None:
    with pytest.raises(AlwaysAvailableError):
        add(ana, household, water)


def test_an_unknown_location_is_refused(ana: Any, household: Any, flour: Any) -> None:
    with pytest.raises(InvalidQuantityError):
        add(ana, household, flour, location="attic")


def test_outsiders_cannot_add_but_admins_can(
    marc: Any, household: Any, flour: Any, make_admin: Any
) -> None:
    with pytest.raises(PermissionDeniedError):
        add(marc, household, flour)
    assert add(make_admin(), household, flour).household_id == household.pk


def test_a_household_food_can_be_stocked_only_in_its_own_household(
    ana: Any, marc: Any, household: Any, other_household: Any
) -> None:
    custom = services.create_food(
        actor=marc, household=other_household, name="Zaatar", measure_type=MeasureType.WEIGHT
    )
    with pytest.raises(ItemNotFoundError):
        add(ana, household, custom, amount=Decimal(80))
    item = add(marc, other_household, custom, amount=Decimal(80))
    assert item.food == custom


def test_creating_a_food_sets_the_unit_from_its_type(ana: Any, household: Any) -> None:
    custom = services.create_food(
        actor=ana,
        household=household,
        name="  Chili oil ",
        measure_type=MeasureType.VOLUME,
        default_location="cellar",
        default_shelf_life_days=180,
    )
    assert (
        custom.name_en,
        custom.unit,
        custom.default_location,
        custom.default_shelf_life_days,
    ) == (
        "Chili oil",
        "ml",
        "cellar",
        180,
    )


def test_food_names_must_be_new_and_non_empty(ana: Any, household: Any) -> None:
    services.create_food(
        actor=ana, household=household, name="Zaatar", measure_type=MeasureType.WEIGHT
    )
    with pytest.raises(DuplicateNameError):
        services.create_food(
            actor=ana, household=household, name=" zaatar ", measure_type=MeasureType.COUNT
        )
    with pytest.raises(InvalidQuantityError):
        services.create_food(
            actor=ana, household=household, name="   ", measure_type=MeasureType.COUNT
        )
    assert Food.objects.filter(household=household).count() == 1


def test_adding_a_dish_stores_portions_of_a_household_food_of_that_name(
    ana: Any, household: Any
) -> None:
    dish = services.add_dish(
        actor=ana,
        household=household,
        name=" Pad thai ",
        portions=Decimal(2),
        location="fridge",
        expiry_date=EXPIRY,
    )
    assert (dish.display_name, dish.amount) == ("Pad thai", Decimal(2))
    assert dish.food.measure_type == "portions" and dish.food.household == household
    again = services.add_dish(
        actor=ana,
        household=household,
        name="PAD THAI",
        portions=Decimal(1),
        location="freezer",
        expiry_date=None,
    )
    assert again.food == dish.food  # the same food, not a second one
    assert Food.objects.filter(household=household).count() == 1


def test_a_dish_needs_a_name_and_a_positive_number_of_portions(ana: Any, household: Any) -> None:
    for name, portions in (("", Decimal(1)), ("Soup", Decimal(0)), ("Soup", Decimal("-2"))):
        with pytest.raises(InvalidQuantityError):
            services.add_dish(
                actor=ana,
                household=household,
                name=name,
                portions=portions,
                location="fridge",
                expiry_date=None,
            )


def test_editing_changes_the_line_and_logs_it(ana: Any, household: Any, flour: Any) -> None:
    item = add(ana, household, flour)
    edited = services.edit_stock(
        actor=ana,
        household=household,
        item=item,
        amount=Decimal("750"),
        level=None,
        location="cellar",
        expiry_date=date(2027, 6, 1),
        note="opened",
    )
    assert (edited.amount, edited.location, edited.expiry_date, edited.note) == (
        Decimal("750"),
        "cellar",
        date(2027, 6, 1),
        "opened",
    )
    assert StockEvent.objects.filter(kind=EventKind.EDITED).count() == 1


def test_editing_cannot_reach_another_households_line(
    ana: Any, marc: Any, household: Any, other_household: Any, flour: Any
) -> None:
    theirs = add(marc, other_household, flour)
    with pytest.raises(ItemNotFoundError):
        services.edit_stock(
            actor=ana,
            household=household,
            item=theirs,
            amount=Decimal(1),
            level=None,
            location="pantry",
            expiry_date=None,
            note="",
        )


def test_names_and_notes_have_a_server_side_length_limit(
    ana: Any, household: Any, flour: Any
) -> None:
    too_long = "x" * (services.MAX_NAME_LENGTH + 1)
    with pytest.raises(InvalidQuantityError):
        services.create_food(
            actor=ana, household=household, name=too_long, measure_type=MeasureType.WEIGHT
        )
    with pytest.raises(InvalidQuantityError):
        services.add_dish(
            actor=ana,
            household=household,
            name=too_long,
            portions=Decimal(1),
            location="fridge",
            expiry_date=None,
        )
    item = add(ana, household, flour)
    with pytest.raises(InvalidQuantityError):
        services.edit_stock(
            actor=ana,
            household=household,
            item=item,
            amount=Decimal(1),
            level=None,
            location="pantry",
            expiry_date=None,
            note="n" * (services.MAX_NOTE_LENGTH + 1),
        )


def test_a_household_cannot_grow_without_limit(
    ana: Any, household: Any, flour: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(services, "MAX_STOCK_LINES", 2)
    monkeypatch.setattr(services, "MAX_HOUSEHOLD_FOODS", 2)
    add(ana, household, flour)
    services.add_dish(
        actor=ana,
        household=household,
        name="Soup",
        portions=Decimal(1),
        location="fridge",
        expiry_date=None,
    )
    with pytest.raises(LimitReachedError):
        add(ana, household, flour)
    with pytest.raises(LimitReachedError):
        services.add_dish(
            actor=ana,
            household=household,
            name="Stew",
            portions=Decimal(1),
            location="fridge",
            expiry_date=None,
        )
    services.create_food(
        actor=ana, household=household, name="Zaatar", measure_type=MeasureType.WEIGHT
    )
    with pytest.raises(LimitReachedError):
        services.create_food(
            actor=ana, household=household, name="Sumac", measure_type=MeasureType.WEIGHT
        )


def test_a_dish_created_by_a_concurrent_request_is_reused_not_an_error(
    ana: Any, household: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = services.create_food
    calls = []

    def racing(**kwargs: Any) -> Any:
        if not calls:  # another request creates the same food just before ours
            calls.append(1)
            real(actor=ana, household=household, name="Pad thai", measure_type=MeasureType.PORTIONS)
            raise DuplicateNameError("already there")
        return real(**kwargs)

    monkeypatch.setattr(services, "create_food", racing)
    services.add_dish(
        actor=ana,
        household=household,
        name="pad thai",
        portions=Decimal(2),
        location="fridge",
        expiry_date=None,
    )
    assert Food.objects.filter(household=household).count() == 1


# --- Names of foods and dishes: clashes never block cooking or shopping ---


def test_a_dish_whose_name_is_a_food_measured_another_way_gets_a_dish_suffix(
    ana: Any, household: Any
) -> None:
    services.create_food(
        actor=ana, household=household, name="Pesto", measure_type=MeasureType.WEIGHT
    )
    dish = services.add_dish(
        actor=ana,
        household=household,
        name="Pesto",
        portions=Decimal(2),
        location="fridge",
        expiry_date=None,
    )
    assert dish.food.name_en == "Pesto (dish)" and dish.food.measure_type == "portions"
    again = services.add_dish(
        actor=ana,
        household=household,
        name="pesto",
        portions=Decimal(1),
        location="fridge",
        expiry_date=None,
    )
    assert again.food == dish.food  # reused, not a third food


def test_a_food_of_your_own_cannot_copy_a_catalog_name_in_either_language(
    ana: Any, household: Any, flour: Any
) -> None:
    for name in ("wheat flour", "FARINE DE BLÉ".replace("É", "é")):
        with pytest.raises(DuplicateNameError):
            services.create_food(
                actor=ana, household=household, name=name, measure_type=MeasureType.WEIGHT
            )


def test_a_dish_named_like_a_catalog_dish_uses_the_catalog_food(ana: Any, household: Any) -> None:
    lasagne = Food.objects.create(
        key="lasagne", name_en="Lasagne", name_fr="Lasagnes", measure_type="portions",
        unit="portion", default_location="fridge",
    )  # fmt: skip
    dish = services.add_dish(
        actor=ana,
        household=household,
        name="lasagnes",
        portions=Decimal(2),
        location="fridge",
        expiry_date=None,
    )
    assert dish.food == lasagne


def test_dishes_do_not_count_against_the_limit_of_foods_a_household_can_create(
    ana: Any, household: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(services, "MAX_HOUSEHOLD_FOODS", 1)
    services.create_food(
        actor=ana, household=household, name="Zaatar", measure_type=MeasureType.WEIGHT
    )
    services.add_dish(
        actor=ana,
        household=household,
        name="Soup",
        portions=Decimal(1),
        location="fridge",
        expiry_date=None,
    )
