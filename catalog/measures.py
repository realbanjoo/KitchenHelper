"""The quantity model: how amounts of food are measured and stored.

Every food has exactly one measure type and therefore one unit. Stock, recipes, plans
and grocery lists all use that same unit for that food, so amounts compare directly.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import TYPE_CHECKING

from django.utils.translation import gettext_lazy as _

if TYPE_CHECKING:  # a development-only package: never import it at runtime
    from django_stubs_ext import StrOrPromise

MAX_DECIMAL_PLACES = 3


class MeasureType(StrEnum):
    """How a food is measured."""

    WEIGHT = "weight"  # grams
    VOLUME = "volume"  # millilitres
    COUNT = "count"  # whole items (fractions allowed, such as 0.25 of a garlic head)
    PORTIONS = "portions"  # cooked dishes: portions (fractions allowed, such as half a portion)
    LEVEL = "level"  # by feel: salt, spices, oil


UNIT_FOR: Mapping[MeasureType, str] = MappingProxyType(
    {
        MeasureType.WEIGHT: "g",
        MeasureType.VOLUME: "ml",
        MeasureType.COUNT: "item",
        MeasureType.PORTIONS: "portion",
        MeasureType.LEVEL: "level",
    }
)


class StorageLocation(StrEnum):
    """The fixed list of places food is kept."""

    FRIDGE = "fridge"
    FREEZER = "freezer"
    CELLAR = "cellar"
    PANTRY = "pantry"


class Level(StrEnum):
    """How much is left of something measured by feel, from full to out."""

    FULL = "full"
    A_LOT = "a_lot"
    A_BIT = "a_bit"
    ALMOST_EMPTY = "almost_empty"
    OUT = "out"


LOCATION_LABELS: Mapping[StorageLocation, StrOrPromise] = {
    StorageLocation.FRIDGE: _("Fridge"),
    StorageLocation.FREEZER: _("Freezer"),
    StorageLocation.CELLAR: _("Cellar"),
    StorageLocation.PANTRY: _("Pantry"),
}
LOCATION_CHOICES = [(place.value, LOCATION_LABELS[place]) for place in StorageLocation]

LEVEL_LABELS: Mapping[Level, StrOrPromise] = {
    Level.FULL: _("Full"),
    Level.A_LOT: _("A lot left"),
    Level.A_BIT: _("A bit left"),
    Level.ALMOST_EMPTY: _("Almost empty"),
    Level.OUT: _("Out"),
}
LEVEL_CHOICES = [(level.value, LEVEL_LABELS[level]) for level in Level]


# The steps are a proposal in the PRD; keeping them in this one tuple makes them easy to change.
LEVELS: tuple[Level, ...] = (
    Level.FULL,
    Level.A_LOT,
    Level.A_BIT,
    Level.ALMOST_EMPTY,
    Level.OUT,
)


def step_down(level: Level) -> Level:
    """Return the next lower level; "out" stays "out"."""
    position = LEVELS.index(level)
    return LEVELS[min(position + 1, len(LEVELS) - 1)]


def step_up(level: Level) -> Level:
    """Return the next higher level; "full" stays "full"."""
    return LEVELS[max(LEVELS.index(level) - 1, 0)]


# What one tap on − or + changes, per measure type (stored units: g, ml, pieces, portions).
# Weights and volumes use a bigger step from 1 kg or 1 l up. A proposal: it lives only here.
_SMALL_STEP = {
    "weight": Decimal(50),
    "volume": Decimal(100),
    "count": Decimal(1),
    "portions": Decimal(1),
}
_BIG_STEP = Decimal(250)
_BIG_FROM = Decimal(1000)


def step_amount(measure_type: MeasureType, current: Decimal) -> Decimal:
    """The amount one tap on − or + moves, for a line currently holding ``current``."""
    if measure_type in (MeasureType.WEIGHT, MeasureType.VOLUME) and current >= _BIG_FROM:
        return _BIG_STEP
    return _SMALL_STEP[measure_type.value]


@dataclass(frozen=True)
class Quantity:
    """An amount of one food: a number for weight, volume, count and portions, a level otherwise."""

    measure_type: MeasureType
    amount: Decimal | None = None
    level: Level | None = None

    def __post_init__(self) -> None:
        if self.measure_type is MeasureType.LEVEL:
            if self.level is None:
                raise ValueError("A level quantity needs a level")
            if self.amount is not None:
                raise ValueError("A level quantity has no amount")
            return
        if self.level is not None:
            raise ValueError("Only level quantities have a level")
        if self.amount is None:
            raise ValueError("This measure type needs an amount")
        if not self.amount.is_finite():
            raise ValueError("The amount must be a finite number")
        if self.amount < 0:
            raise ValueError("The amount cannot be negative")
        exponent = self.amount.normalize().as_tuple().exponent
        if isinstance(exponent, int) and exponent < -MAX_DECIMAL_PLACES:
            raise ValueError(f"The amount has more than {MAX_DECIMAL_PLACES} decimal places")

    @property
    def unit(self) -> str:
        return UNIT_FOR[self.measure_type]
