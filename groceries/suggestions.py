"""What to suggest buying for a shortage: whole packs, a usual place, a usual expiry.

Pure functions with no database, so they are easy to test.
"""

from __future__ import annotations

from datetime import date
from decimal import ROUND_CEILING, Decimal

from catalog.measures import MeasureType
from inventory.defaults import Suggestion, plain_decimal, suggest_shopped

ONE = Decimal(1)


def _round_up(value: Decimal) -> Decimal:
    return value.to_integral_value(rounding=ROUND_CEILING)


def suggest_purchase(
    *,
    measure_type: MeasureType,
    missing: Decimal | None,
    default_location: str,
    default_shelf_life_days: int | None,
    default_pack_size: Decimal | None,
    today: date,
) -> Suggestion:
    """The purchase to propose for a shortage.

    With a usual pack size it is the smallest number of packs that covers the shortage; without
    one, the shortage rounded up to a whole unit. A level ingredient is bought as "full".
    """
    base = suggest_shopped(
        measure_type=measure_type,
        default_location=default_location,
        default_shelf_life_days=default_shelf_life_days,
        default_pack_size=default_pack_size,
        today=today,
    )
    if measure_type is MeasureType.LEVEL or missing is None:
        return base
    if default_pack_size is not None and default_pack_size > 0:
        packs = max(ONE, _round_up(missing / default_pack_size))
        amount = default_pack_size * packs
    else:
        amount = max(ONE, _round_up(missing))
    return Suggestion(plain_decimal(amount), None, base.location, base.expiry)
