"""What every curation step shares: errors, the preview, scaling and moving rows."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.core.exceptions import PermissionDenied, ValidationError
from django.utils.translation import gettext as _

from catalog.measures import MeasureType
from catalog.models import KEY_VALIDATOR, CatalogChange, Food, Tool
from core.errors import DomainError
from inventory.models import StockEvent, StockItem
from recipes.models import Recipe, RecipeIngredient

PRECISION = Decimal("0.001")
ONE = Decimal(1)
TOLERANCE = Decimal("0.01")
MAX_AMOUNT = Decimal(10) ** 7  # columns hold ten digits, three of them decimals


class CurationError(DomainError):
    """A curation step cannot be done; the message says why."""


@dataclass(frozen=True)
class CurationPreview:
    """What a step would change. Compared again at confirm time to catch changes in between."""

    stock_lines: int = 0
    events: int = 0
    recipe_lines: int = 0
    recipe_outputs: int = 0
    households: int = 0
    problems: list[str] = field(default_factory=list)

    def token(self) -> str:
        """The counts as text, carried by the confirm form to detect changes since the preview."""
        counts = (
            self.stock_lines,
            self.events,
            self.recipe_lines,
            self.recipe_outputs,
            self.households,
        )
        return ",".join(str(count) for count in counts)

    @classmethod
    def from_token(cls, token: str) -> "CurationPreview | None":
        try:
            numbers = [int(part) for part in token.split(",")]
            stock, events, lines, outputs, households = numbers
            return cls(stock, events, lines, outputs, households, [])
        except (TypeError, ValueError):
            return None


def require_admin(actor: Any) -> None:
    if not getattr(actor, "is_superuser", False):
        raise PermissionDenied


def scale_value(value: Decimal | None, factor: Decimal) -> Decimal | None:
    if value is None:
        return None
    return (value * factor).quantize(PRECISION, rounding=ROUND_HALF_UP)


def measure(food: Food) -> MeasureType:
    return MeasureType(food.measure_type)


def factor_for(source: Food, target_measure: MeasureType, supplied: Decimal | None) -> Decimal:
    """The multiplier from the source's unit to the target's, or a CurationError."""
    if supplied is not None and supplied <= 0:
        raise CurationError(_("The conversion factor must be greater than zero."))
    source_measure = measure(source)
    if source_measure == target_measure:
        if supplied is not None:
            raise CurationError(
                _("%(name)s already has the right unit: leave the conversion empty.")
                % {"name": source}
            )
        return ONE
    if MeasureType.LEVEL in (source_measure, target_measure):
        raise CurationError(
            _("%(name)s cannot change between a level and an amount.") % {"name": source}
        )
    if supplied is None:
        raise CurationError(
            _("%(name)s changes unit: enter how many target units one source unit makes.")
            % {"name": source}
        )
    return supplied


def source_rows(source: Food) -> dict[str, Any]:
    return {
        "stock": StockItem.objects.filter(food=source),
        "events": StockEvent.objects.filter(food=source),
        "lines": RecipeIngredient.objects.filter(food=source),
        "outputs": Recipe.objects.filter(output_food=source),
    }


def usage(sources: Sequence[tuple[Food, Decimal]], target_measure: MeasureType) -> CurationPreview:
    counts = dict.fromkeys(("stock", "events", "lines", "outputs"), 0)
    households: set[Any] = set()
    problems: list[str] = []
    for source, factor in sources:
        if source.household_id is not None:
            households.add(source.household_id)
        rows = source_rows(source)
        for name, queryset in rows.items():
            counts[name] += queryset.count()
        households.update(rows["stock"].values_list("household_id", flat=True))
        households.update(rows["events"].values_list("household_id", flat=True))
        households.update(rows["lines"].values_list("recipe__household_id", flat=True))
        if factor != ONE:
            problems += rounding_problems(source, rows, factor)
    return CurationPreview(
        stock_lines=counts["stock"],
        events=counts["events"],
        recipe_lines=counts["lines"],
        recipe_outputs=counts["outputs"],
        households=len(households - {None}),
        problems=problems,
    )


def lossy(value: Decimal, factor: Decimal) -> bool:
    """True when scaling rounds away more than 1% of the amount, or overflows the column."""
    scaled = scale_value(value, factor)
    if scaled is None or scaled >= MAX_AMOUNT or scaled == 0:
        return True
    return abs(scaled / factor - value) > value * TOLERANCE


def rounding_problems(source: Food, rows: Mapping[str, Any], factor: Decimal) -> list[str]:
    """Amounts that would lose precision when scaled, or no longer fit the column."""
    problems: list[str] = []
    checks = (
        ("stock", "amount", _("a stock line")),
        ("lines", "quantity", _("a recipe line")),
        ("outputs", "output_amount", _("the amount a recipe makes")),
    )
    for name, column, label in checks:
        for value in (
            rows[name].exclude(**{f"{column}__isnull": True}).values_list(column, flat=True)
        ):
            if value > 0 and lossy(value, factor):
                problems.append(
                    _("%(food)s: %(what)s would lose precision or no longer fit.")
                    % {"food": source, "what": label}
                )
                break
    return problems


def check_unchanged(preview: CurationPreview, expected: CurationPreview | None) -> None:
    if preview.problems:
        raise CurationError(" ".join(preview.problems))
    if expected is not None and expected != preview:
        raise CurationError(_("The data changed since the preview. Check it again."))


def validate_catalog_entry(*, key: str, name_en: str, name_fr: str, model: Any) -> None:
    if not name_en.strip() or not name_fr.strip():
        raise CurationError(_("Both an English and a French name are needed."))
    try:
        KEY_VALIDATOR(key)
    except ValidationError as error:
        raise CurationError(" ".join(error.messages)) from error
    if model.objects.filter(key=key).exists():
        raise CurationError(_("The key “%(key)s” is already used.") % {"key": key})
    named = model.objects.filter(name_en__iexact=name_en.strip())
    if model is not Tool:
        named = named.filter(household__isnull=True)
    if named.exists():
        raise CurationError(
            _("The catalog already has “%(name)s”: merge into it instead.") % {"name": name_en}
        )


def record(
    actor: Any,
    kind: str,
    source: str,
    target: str,
    factor: Decimal | None,
    preview: CurationPreview,
) -> None:
    counts = {k: v for k, v in vars(preview).items() if k != "problems"}
    CatalogChange.objects.create(
        actor=actor, kind=kind, source=source, target=target, factor=factor, counts=counts
    )


def move(source: Food, target: Food, factor: Decimal) -> set[int]:
    """Point everything that uses ``source`` at ``target``, converting amounts by ``factor``.

    Returns the recipes that gained a line of ``target``."""
    touched: set[int] = set()
    rows = source_rows(source)
    for line in rows["stock"].select_for_update():
        line.food, line.amount = target, scale_value(line.amount, factor)
        line.save(update_fields=["food", "amount", "updated_at"])
    for past in rows["events"].select_for_update():
        past.food, past.amount, past.unit = target, scale_value(past.amount, factor), target.unit
        past.save(update_fields=["food", "amount", "unit"])
    for ingredient in rows["lines"].select_for_update():
        ingredient.food, ingredient.quantity = target, scale_value(ingredient.quantity, factor)
        ingredient.save(update_fields=["food", "quantity"])
        touched.add(ingredient.recipe_id)
    for recipe in rows["outputs"].select_for_update():
        recipe.output_food = target
        recipe.output_amount = scale_value(recipe.output_amount, factor)
        recipe.save(update_fields=["output_food", "output_amount", "updated_at"])
    return touched


def sum_duplicate_lines(target: Food, recipe_ids: set[int]) -> None:
    """A recipe that gained a line of ``target`` and now holds it twice gets the amounts added.

    Only the recipes touched by the merge are looked at, and a sum that would not fit the
    column leaves both lines as they are."""
    seen: dict[int, RecipeIngredient] = {}
    lines = RecipeIngredient.objects.filter(food=target, recipe_id__in=recipe_ids)
    for line in lines.order_by("recipe_id", "position"):
        first = seen.get(line.recipe_id)
        if first is None:
            seen[line.recipe_id] = line
            continue
        if first.quantity is not None and line.quantity is not None:
            if first.quantity + line.quantity >= MAX_AMOUNT:
                continue
            first.quantity += line.quantity
            first.save(update_fields=["quantity"])
        line.delete()
