"""Pure helpers: scale a recipe's amounts to another number of servings, for display only.

Nothing scaled is ever stored; the recipe keeps the amounts for its own servings.
"""

from decimal import ROUND_HALF_UP, Decimal

from catalog.measures import MeasureType

MAX_SERVINGS = 100
# The largest amount stock and the cook form accept (10 digits, 3 decimals). A recipe near the
# limit scaled to many portions is capped here, so its suggestion can still be saved.
MAX_SCALED_AMOUNT = Decimal("9999999.999")
STORED_PLACES = Decimal("0.001")
QUARTER = Decimal("0.25")
WHOLE_NUMBER_FROM = Decimal(20)  # weights and volumes from here up are shown as whole numbers
ONE_PLACE = Decimal("0.1")
ONE = Decimal(1)


def scale_amount(amount: Decimal, base_servings: int, wanted_servings: int) -> Decimal:
    """The amount for ``wanted_servings``, as an exact decimal with three places (capped)."""
    if base_servings < 1:
        raise ValueError("A recipe needs at least one serving to be scaled")
    scaled = (amount * wanted_servings / base_servings).quantize(STORED_PLACES, ROUND_HALF_UP)
    return min(scaled, MAX_SCALED_AMOUNT)


def tidy_amount(measure_type: MeasureType, amount: Decimal) -> Decimal:
    """Round a scaled amount the way a person would read it.

    Weights and volumes: whole numbers from 20 up, one decimal below. Whole items (and display
    measures): the nearest quarter, never showing a real amount as zero.
    """
    if measure_type in (MeasureType.WEIGHT, MeasureType.VOLUME):
        if amount >= WHOLE_NUMBER_FROM:
            return amount.quantize(ONE, ROUND_HALF_UP)
        tenths = amount.quantize(ONE_PLACE, ROUND_HALF_UP)
        if amount > 0 and tenths == 0:
            return ONE_PLACE  # a real amount is never shown as zero
        return tenths.normalize() + 0
    quarters = (amount / QUARTER).quantize(ONE, ROUND_HALF_UP) * QUARTER
    if amount > 0 and quarters == 0:
        return QUARTER
    return quarters.normalize() + 0


def clamp_servings(raw: str | None, *, default: int) -> int:
    """Servings from the address (``?servings=``), or ``default`` when missing or unreasonable."""
    text = (raw or "").strip()
    # The length guard keeps int() away from absurdly long digit strings (Python refuses them).
    if not (text.isascii() and text.isdigit()) or len(text) > len(str(MAX_SERVINGS)):
        return default
    value = int(text)
    return value if 1 <= value <= MAX_SERVINGS else default
