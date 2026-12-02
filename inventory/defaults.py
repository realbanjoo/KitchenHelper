"""Pure helpers: how amounts are shown, when food expires, and what a new entry starts with.

Nothing here touches the database, so everything can be tested without one.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from django.utils.formats import number_format
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext

from catalog.measures import Level, MeasureType, StorageLocation

# "Expiring soon" means this many days or fewer left (decision D6 in the plan).
EXPIRING_SOON_DAYS = 3
KILO = Decimal(1000)

LEVEL_LABELS = {
    Level.FULL: _("Full"),
    Level.A_LOT: _("A lot left"),
    Level.A_BIT: _("A bit left"),
    Level.ALMOST_EMPTY: _("Almost empty"),
    Level.OUT: _("Out"),
}

ExpiryState = Literal["expired", "soon", "ok", "none"]


def plain_decimal(value: Decimal) -> Decimal:
    """The same number without trailing zeros (1000.000 becomes 1000), safe to show in a form."""
    return Decimal(format(value.normalize(), "f"))


def level_label(level: Level) -> str:
    """The words for a level, in the active language."""
    return str(LEVEL_LABELS[level])


def format_number(value: Decimal) -> str:
    """A number without trailing zeros, with the active language's decimal separator."""
    plain = format(value.normalize(), "f")
    return number_format(Decimal(plain), use_l10n=True)


def _plural_index(amount: Decimal) -> int:
    return int(amount) if amount == amount.to_integral_value() else 2


def format_quantity(measure_type: MeasureType, amount: Decimal | None, level: Level | None) -> str:
    """Show a stored quantity the way people read it (1500 g as 1.5 kg)."""
    if measure_type is MeasureType.LEVEL:
        return level_label(level) if level is not None else ""
    if amount is None:
        return ""
    if measure_type is MeasureType.WEIGHT:
        return (
            f"{format_number(amount / KILO)} kg" if amount >= KILO else f"{format_number(amount)} g"
        )
    if measure_type is MeasureType.VOLUME:
        return (
            f"{format_number(amount / KILO)} l" if amount >= KILO else f"{format_number(amount)} ml"
        )
    if measure_type is MeasureType.PORTIONS:
        return format_portions(amount)
    text = ngettext("%(n)s piece", "%(n)s pieces", _plural_index(amount))
    return text % {"n": format_number(amount)}


def format_portions(portions: Decimal) -> str:
    """Show a number of dish portions."""
    text = ngettext("%(n)s portion", "%(n)s portions", _plural_index(portions))
    return text % {"n": format_number(portions)}


@dataclass(frozen=True)
class ExpiryStatus:
    """Where a date stands: expired, soon, fine, or not given. ``days`` is signed."""

    state: ExpiryState
    days: int | None


def expiry_status(
    expiry: date | None, today: date, soon_days: int = EXPIRING_SOON_DAYS
) -> ExpiryStatus:
    if expiry is None:
        return ExpiryStatus("none", None)
    days = (expiry - today).days
    if days < 0:
        return ExpiryStatus("expired", days)
    return ExpiryStatus("soon" if days <= soon_days else "ok", days)


@dataclass(frozen=True)
class Suggestion:
    """The values a new entry starts with, so most entries are one tap."""

    amount: Decimal | None
    level: Level | None
    location: StorageLocation
    expiry: date | None


def suggest_shopped(
    *,
    measure_type: MeasureType,
    default_location: str,
    default_shelf_life_days: int | None,
    default_pack_size: Decimal | None,
    today: date,
) -> Suggestion:
    """Defaults for an item that was just bought, from the food's definition."""
    amount: Decimal | None
    level: Level | None = None
    if measure_type is MeasureType.LEVEL:
        amount, level = None, Level.FULL
    elif measure_type is MeasureType.COUNT:
        amount = plain_decimal(default_pack_size) if default_pack_size is not None else Decimal(1)
    else:
        amount = plain_decimal(default_pack_size) if default_pack_size is not None else None
    expiry = None
    if default_shelf_life_days is not None:
        expiry = today + timedelta(days=default_shelf_life_days)
    return Suggestion(amount, level, StorageLocation(default_location), expiry)


def suggest_dish() -> Suggestion:
    """Defaults for a dish: one portion in the fridge, no date (it is entered by hand)."""
    return Suggestion(Decimal(1), None, StorageLocation.FRIDGE, None)


def is_default(
    suggestion: Suggestion,
    *,
    amount: Decimal | None,
    level: Level | None,
    location: str,
    expiry_date: date | None,
) -> bool:
    """True when the submitted values are exactly the suggested ones (the one-tap case)."""
    return (
        amount == suggestion.amount
        and level == suggestion.level
        and location == suggestion.location.value
        and expiry_date == suggestion.expiry
    )
