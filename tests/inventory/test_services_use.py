"""Tests for the rules that take food out of stock: use, move and discard."""

from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from catalog.measures import Level
from households.errors import PermissionDeniedError
from inventory import removal, services
from inventory.errors import (
    AlreadyOutError,
    InvalidQuantityError,
    ItemNotFoundError,
    NotEnoughStockError,
)
from inventory.models import EventKind, StockEvent, StockItem

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


def stock(
    actor: Any, household: Any, ingredient: Any, amount: str | None = "500", **extra: Any
) -> StockItem:
    values: dict[str, Any] = {
        "actor": actor,
        "household": household,
        "ingredient": ingredient,
        "amount": Decimal(amount) if amount is not None else None,
        "level": None,
        "location": "pantry",
        "expiry_date": date(2027, 1, 31),
    }
    values.update(extra)
    return services.add_stock(**values)


def used(
    actor: Any, household: Any, item: StockItem, amount: str | None = None
) -> StockItem | None:
    return removal.use_stock(
        actor=actor, household=household, item=item, amount=Decimal(amount) if amount else None
    )


# --- Use -------------------------------------------------------------------------------------


def test_using_part_of_a_line_subtracts_it_and_logs_the_amount_used(
    ana: Any, household: Any, flour: Any
) -> None:
    item = stock(ana, household, flour)
    left = used(ana, household, item, "200")
    assert left is not None and left.amount == Decimal("300")
    event = StockEvent.objects.get(kind=EventKind.USED)
    assert (event.amount, event.unit, event.item_name) == (Decimal("200"), "g", "Wheat flour")


def test_using_everything_or_the_exact_remainder_removes_the_line(
    ana: Any, household: Any, flour: Any
) -> None:
    assert used(ana, household, stock(ana, household, flour)) is None
    assert used(ana, household, stock(ana, household, flour), "500") is None
    assert StockItem.objects.count() == 0
    assert StockEvent.objects.filter(kind=EventKind.USED, amount=Decimal("500")).count() == 2


def test_using_more_than_is_there_changes_nothing(ana: Any, household: Any, flour: Any) -> None:
    item = stock(ana, household, flour)
    with pytest.raises(NotEnoughStockError):
        used(ana, household, item, "501")
    item.refresh_from_db()
    assert (
        item.amount == Decimal("500")
        and not StockEvent.objects.filter(kind=EventKind.USED).exists()
    )


@pytest.mark.parametrize("amount", ["0", "-5", "1.2345"])
def test_unusable_amounts_are_refused(ana: Any, household: Any, flour: Any, amount: str) -> None:
    with pytest.raises(InvalidQuantityError):
        used(ana, household, stock(ana, household, flour), amount)


def test_a_stale_view_of_a_line_cannot_overdraw_it(ana: Any, household: Any, flour: Any) -> None:
    item = stock(ana, household, flour)
    stale = StockItem.objects.get(pk=item.pk)  # a second page opened earlier
    used(ana, household, item, "400")
    with pytest.raises(NotEnoughStockError):
        used(ana, household, stale, "400")
    assert StockItem.objects.get(pk=item.pk).amount == Decimal("100")


def test_a_level_item_steps_down_one_level_and_stays_at_out(
    ana: Any, household: Any, salt: Any
) -> None:
    item = stock(ana, household, salt, amount=None, level=Level.A_BIT)
    left = used(ana, household, item)
    assert left is not None and left.level == "almost_empty"
    out = used(ana, household, left)
    assert out is not None and out.level == "out"
    assert StockItem.objects.filter(pk=item.pk).exists()


def test_using_a_level_item_that_is_already_out_says_so_and_logs_nothing(
    ana: Any, household: Any, salt: Any
) -> None:
    item = stock(ana, household, salt, amount=None, level=Level.OUT)
    with pytest.raises(AlreadyOutError):
        used(ana, household, item)
    assert not StockEvent.objects.filter(kind=EventKind.USED).exists()


@pytest.mark.parametrize("left", ["100", "10", "1000", "1500.5"])
def test_the_not_enough_message_shows_a_plain_number_not_scientific_notation(
    ana: Any, household: Any, flour: Any, left: str
) -> None:
    item = stock(ana, household, flour, amount=left)
    with pytest.raises(NotEnoughStockError) as error:
        used(ana, household, item, "99999")
    assert f"only {left}" in str(error.value)
    with pytest.raises(NotEnoughStockError) as moving:
        removal.move_stock(
            actor=ana,
            household=household,
            item=item,
            location="cellar",
            expiry_date=None,
            portions=Decimal("99999"),
        )
    assert f"only {left}" in str(moving.value)


def test_using_a_line_of_another_household_is_refused(
    ana: Any, marc: Any, household: Any, other_household: Any, flour: Any
) -> None:
    theirs = stock(marc, other_household, flour)
    with pytest.raises(ItemNotFoundError):
        used(ana, household, theirs, "1")
    with pytest.raises(PermissionDeniedError):
        used(marc, household, stock(ana, household, flour), "1")


# --- Move ------------------------------------------------------------------------------------


def test_moving_a_whole_line_changes_its_place_and_date(
    ana: Any, household: Any, flour: Any
) -> None:
    item = stock(ana, household, flour)
    moved = removal.move_stock(
        actor=ana,
        household=household,
        item=item,
        location="freezer",
        expiry_date=date(2027, 9, 1),
        portions=None,
    )
    assert (moved.pk, moved.location, moved.expiry_date, moved.amount) == (
        item.pk,
        "freezer",
        date(2027, 9, 1),
        Decimal("500"),
    )
    assert StockEvent.objects.filter(kind=EventKind.MOVED).count() == 1


def test_moving_part_of_a_line_splits_it_without_losing_any(
    ana: Any, household: Any, flour: Any
) -> None:
    item = stock(ana, household, flour)
    moved = removal.move_stock(
        actor=ana,
        household=household,
        item=item,
        location="freezer",
        expiry_date=date(2027, 9, 1),
        portions=Decimal("200"),
    )
    item.refresh_from_db()
    assert moved.pk != item.pk
    assert (item.amount, item.location, item.expiry_date) == (
        Decimal("300"),
        "pantry",
        date(2027, 1, 31),
    )
    assert (moved.amount, moved.location, moved.expiry_date) == (
        Decimal("200"),
        "freezer",
        date(2027, 9, 1),
    )
    assert StockItem.objects.count() == 2


def test_moving_everything_as_a_portion_count_does_not_leave_an_empty_line(
    ana: Any, household: Any, flour: Any
) -> None:
    item = stock(ana, household, flour)
    moved = removal.move_stock(
        actor=ana,
        household=household,
        item=item,
        location="cellar",
        expiry_date=None,
        portions=Decimal("500"),
    )
    assert moved.pk == item.pk and StockItem.objects.count() == 1


def test_moving_more_than_there_is_or_splitting_a_level_is_refused(
    ana: Any, household: Any, flour: Any, salt: Any
) -> None:
    with pytest.raises(NotEnoughStockError):
        removal.move_stock(
            actor=ana,
            household=household,
            item=stock(ana, household, flour),
            location="cellar",
            expiry_date=None,
            portions=Decimal("501"),
        )
    level_item = stock(ana, household, salt, amount=None, level=Level.FULL)
    with pytest.raises(InvalidQuantityError):
        removal.move_stock(
            actor=ana,
            household=household,
            item=level_item,
            location="cellar",
            expiry_date=None,
            portions=Decimal(1),
        )


def test_moving_to_an_unknown_place_is_refused(ana: Any, household: Any, flour: Any) -> None:
    with pytest.raises(InvalidQuantityError):
        removal.move_stock(
            actor=ana,
            household=household,
            item=stock(ana, household, flour),
            location="attic",
            expiry_date=None,
            portions=None,
        )


# --- Discard ---------------------------------------------------------------------------------


def test_discarding_removes_the_line_and_logs_what_was_thrown_away_and_why(
    ana: Any, household: Any, flour: Any
) -> None:
    item = stock(ana, household, flour)
    removal.discard_stock(actor=ana, household=household, item=item, reason="spoiled")
    assert not StockItem.objects.exists()
    event = StockEvent.objects.get(kind=EventKind.DISCARDED)
    assert (event.reason, event.amount, event.item_name, event.item) == (
        "spoiled",
        Decimal("500"),
        "Wheat flour",
        None,
    )


def test_a_discarded_level_item_logs_its_level_and_an_unknown_reason_is_refused(
    ana: Any, household: Any, salt: Any
) -> None:
    item = stock(ana, household, salt, amount=None, level=Level.A_LOT)
    with pytest.raises(InvalidQuantityError):
        removal.discard_stock(actor=ana, household=household, item=item, reason="because")
    removal.discard_stock(actor=ana, household=household, item=item, reason="expired")
    assert StockEvent.objects.get(kind=EventKind.DISCARDED).level == "a_lot"


def test_discarding_twice_or_in_the_wrong_household_is_refused(
    ana: Any, marc: Any, household: Any, other_household: Any, flour: Any
) -> None:
    item = stock(ana, household, flour)
    with pytest.raises(ItemNotFoundError):
        removal.discard_stock(actor=marc, household=other_household, item=item, reason="other")
    removal.discard_stock(actor=ana, household=household, item=item, reason="other")
    with pytest.raises(ItemNotFoundError):
        removal.discard_stock(actor=ana, household=household, item=item, reason="other")


def test_splitting_a_line_also_respects_the_household_limit(
    ana: Any, household: Any, flour: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from inventory.errors import LimitReachedError

    item = stock(ana, household, flour)
    monkeypatch.setattr(services, "MAX_STOCK_LINES", 1)
    with pytest.raises(LimitReachedError):
        removal.move_stock(
            actor=ana,
            household=household,
            item=item,
            location="freezer",
            expiry_date=None,
            portions=Decimal("100"),
        )
    item.refresh_from_db()
    assert item.amount == Decimal("500")


def test_a_line_can_be_discarded_without_a_reason(ana: Any, household: Any, flour: Any) -> None:
    item = stock(ana, household, flour)
    removal.discard_stock(actor=ana, household=household, item=item, reason="")
    assert StockEvent.objects.get(kind=EventKind.DISCARDED).reason == ""
