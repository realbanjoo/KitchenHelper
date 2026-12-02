"""Catalog curation: turn what households created themselves into shared catalog entries.

Every operation has a ``preview_*`` that counts what would change without writing, and a
confirm step that runs in one transaction. Admins only. Conversions cannot be undone, so each
step leaves a ``CatalogChange`` record.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from catalog.measures import UNIT_FOR, MeasureType
from catalog.models import KEY_VALIDATOR, CatalogChange, Food, Tool
from core.errors import DomainError
from inventory.models import OwnedTool, StockEvent, StockItem
from plans.models import PlanEntry
from recipes.models import Recipe, RecipeIngredient, RecipeTool

PRECISION = Decimal("0.001")
ONE = Decimal(1)


class CurationError(DomainError):
    """A curation step cannot be done; the message says why."""


@dataclass(frozen=True)
class CurationPreview:
    """What a step would change. Compared again at confirm time to catch changes in between."""

    stock_lines: int = 0
    events: int = 0
    recipe_lines: int = 0
    recipe_outputs: int = 0
    plan_entries: int = 0
    households: int = 0
    problems: list[str] = field(default_factory=list)

    def token(self) -> str:
        """The counts as text, carried by the confirm form to detect changes since the preview."""
        counts = (
            self.stock_lines,
            self.events,
            self.recipe_lines,
            self.recipe_outputs,
            self.plan_entries,
            self.households,
        )
        return ",".join(str(count) for count in counts)

    @classmethod
    def from_token(cls, token: str) -> "CurationPreview | None":
        try:
            numbers = [int(part) for part in token.split(",")]
            stock, events, lines, outputs, plan, households = numbers
            return cls(stock, events, lines, outputs, plan, households, [])
        except (TypeError, ValueError):
            return None


def _require_admin(actor: Any) -> None:
    if not getattr(actor, "is_superuser", False):
        raise PermissionDenied


def _scaled(value: Decimal | None, factor: Decimal) -> Decimal | None:
    if value is None:
        return None
    return (value * factor).quantize(PRECISION, rounding=ROUND_HALF_UP)


def _measure(food: Food) -> MeasureType:
    return MeasureType(food.measure_type)


def _factor_for(source: Food, target_measure: MeasureType, supplied: Decimal | None) -> Decimal:
    """The multiplier from the source's unit to the target's, or a CurationError."""
    if supplied is not None and supplied <= 0:
        raise CurationError(_("The conversion factor must be greater than zero."))
    source_measure = _measure(source)
    if source_measure == target_measure:
        return supplied if supplied is not None else ONE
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


def _source_rows(source: Food) -> dict[str, Any]:
    return {
        "stock": StockItem.objects.filter(food=source),
        "events": StockEvent.objects.filter(food=source),
        "lines": RecipeIngredient.objects.filter(food=source),
        "outputs": Recipe.objects.filter(output_food=source),
        "plan": PlanEntry.objects.filter(food=source),
    }


def _usage(sources: Sequence[tuple[Food, Decimal]], target_measure: MeasureType) -> CurationPreview:
    counts = dict.fromkeys(("stock", "events", "lines", "outputs", "plan"), 0)
    households: set[Any] = set()
    problems: list[str] = []
    for source, factor in sources:
        if source.household_id is not None:
            households.add(source.household_id)
        rows = _source_rows(source)
        for name, queryset in rows.items():
            counts[name] += queryset.count()
        households.update(rows["stock"].values_list("household_id", flat=True))
        households.update(rows["events"].values_list("household_id", flat=True))
        households.update(rows["lines"].values_list("recipe__household_id", flat=True))
        households.update(rows["plan"].values_list("household_id", flat=True))
        if factor != ONE:
            problems += _rounding_problems(source, rows, factor)
    return CurationPreview(
        stock_lines=counts["stock"],
        events=counts["events"],
        recipe_lines=counts["lines"],
        recipe_outputs=counts["outputs"],
        plan_entries=counts["plan"],
        households=len(households - {None}),
        problems=problems,
    )


def _rounding_problems(source: Food, rows: Mapping[str, Any], factor: Decimal) -> list[str]:
    """Amounts that would round to zero where zero is not allowed."""
    problems: list[str] = []
    checks = (
        ("stock", "amount", _("a stock line")),
        ("lines", "quantity", _("a recipe line")),
        ("outputs", "output_amount", _("the amount a recipe makes")),
        ("plan", "quantity", _("a planned item")),
    )
    for name, column, label in checks:
        for value in (
            rows[name].exclude(**{f"{column}__isnull": True}).values_list(column, flat=True)
        ):
            if value > 0 and _scaled(value, factor) == 0:
                problems.append(
                    _("%(food)s: %(what)s would round to zero.") % {"food": source, "what": label}
                )
                break
    return problems


def _check_unchanged(preview: CurationPreview, expected: CurationPreview | None) -> None:
    if preview.problems:
        raise CurationError(" ".join(preview.problems))
    if expected is not None and expected != preview:
        raise CurationError(_("The data changed since the preview. Check it again."))


def _validate_catalog_entry(*, key: str, name_en: str, name_fr: str, model: Any) -> None:
    if not name_en.strip() or not name_fr.strip():
        raise CurationError(_("Both an English and a French name are needed."))
    try:
        KEY_VALIDATOR(key)
    except ValidationError as error:
        raise CurationError(" ".join(error.messages)) from error
    if model.objects.filter(key=key).exists():
        raise CurationError(_("The key “%(key)s” is already used.") % {"key": key})


def _record(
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


def _move(source: Food, target: Food, factor: Decimal) -> None:
    """Point everything that uses ``source`` at ``target``, converting amounts by ``factor``."""
    rows = _source_rows(source)
    for line in rows["stock"].select_for_update():
        line.food, line.amount = target, _scaled(line.amount, factor)
        line.save(update_fields=["food", "amount", "updated_at"])
    for past in rows["events"].select_for_update():
        past.food, past.amount, past.unit = target, _scaled(past.amount, factor), target.unit
        past.save(update_fields=["food", "amount", "unit"])
    for ingredient in rows["lines"].select_for_update():
        ingredient.food, ingredient.quantity = target, _scaled(ingredient.quantity, factor)
        ingredient.save(update_fields=["food", "quantity"])
    for recipe in rows["outputs"].select_for_update():
        recipe.output_food = target
        recipe.output_amount = _scaled(recipe.output_amount, factor)
        recipe.save(update_fields=["output_food", "output_amount", "updated_at"])
    for entry in rows["plan"].select_for_update():
        entry.food, entry.quantity = target, _scaled(entry.quantity, factor)
        entry.save(update_fields=["food", "quantity"])


def _sum_duplicate_lines(target: Food) -> None:
    """A recipe that now holds the target food twice gets one line with the amounts added."""
    seen: dict[int, RecipeIngredient] = {}
    for line in RecipeIngredient.objects.filter(food=target).order_by("recipe_id", "position"):
        first = seen.get(line.recipe_id)
        if first is None:
            seen[line.recipe_id] = line
            continue
        if first.quantity is not None and line.quantity is not None:
            first.quantity += line.quantity
            first.save(update_fields=["quantity"])
        line.delete()


# --- Foods ---


def preview_promote_food(
    *, food: Food, measure_type: str | None = None, factor: Decimal | None = None
) -> CurationPreview:
    """What promoting ``food`` (optionally with a new measure) would change."""
    if food.is_catalog:
        raise CurationError(_("This food is already in the catalog."))
    new_measure = MeasureType(measure_type) if measure_type else _measure(food)
    return _usage([(food, _factor_for(food, new_measure, factor))], new_measure)


@transaction.atomic
def promote_food(
    *,
    actor: Any,
    food: Food,
    key: str,
    name_en: str,
    name_fr: str,
    measure_type: str | None = None,
    factor: Decimal | None = None,
    aisle: str | None = None,
    expected: CurationPreview | None = None,
) -> Food:
    """Make a household food a catalog food. Its id stays, so nothing that uses it moves."""
    _require_admin(actor)
    food = Food.objects.select_for_update().get(pk=food.pk)
    preview = preview_promote_food(food=food, measure_type=measure_type, factor=factor)
    _validate_catalog_entry(key=key, name_en=name_en, name_fr=name_fr, model=Food)
    _check_unchanged(preview, expected)
    new_measure = MeasureType(measure_type) if measure_type else _measure(food)
    applied = _factor_for(food, new_measure, factor)
    source_name = str(food)
    food.measure_type, food.unit = new_measure.value, UNIT_FOR[new_measure]
    if applied != ONE:
        _move(food, food, applied)
        food.default_pack_size = _scaled(food.default_pack_size, applied)
    food.household, food.key = None, key
    food.name_en, food.name_fr = name_en.strip(), name_fr.strip()
    if aisle:
        food.aisle = aisle
    food.save()
    _record(actor, "promote_food", source_name, key, applied if applied != ONE else None, preview)
    return food


def preview_merge_foods(
    *, sources: Sequence[Food], target: Food, factors: Mapping[int, Decimal] | None = None
) -> CurationPreview:
    """What merging household foods ``sources`` into the catalog food ``target`` would change."""
    if not target.is_catalog:
        raise CurationError(_("A food can only be merged into a catalog food."))
    if not sources:
        raise CurationError(_("Choose at least one food to merge."))
    pairs: list[tuple[Food, Decimal]] = []
    for source in sources:
        if source.is_catalog:
            raise CurationError(_("Only household foods can be merged into the catalog."))
        pairs.append(
            (source, _factor_for(source, _measure(target), (factors or {}).get(source.pk)))
        )
    return _usage(pairs, _measure(target))


@transaction.atomic
def merge_foods(
    *,
    actor: Any,
    sources: Sequence[Food],
    target: Food,
    factors: Mapping[int, Decimal] | None = None,
    expected: CurationPreview | None = None,
) -> Food:
    """Move several households' own foods into one catalog food, then delete the sources."""
    _require_admin(actor)
    preview = preview_merge_foods(sources=sources, target=target, factors=factors)
    _check_unchanged(preview, expected)
    target = Food.objects.select_for_update().get(pk=target.pk)
    names = ", ".join(str(source) for source in sources)
    for source in sources:
        _move(source, target, _factor_for(source, _measure(target), (factors or {}).get(source.pk)))
        source.delete()
    _sum_duplicate_lines(target)
    only = next(iter((factors or {}).values()), None) if len(sources) == 1 else None
    _record(actor, "merge_foods", names, target.key or str(target), only, preview)
    return target


# --- Recipes and tools ---


def recipe_blockers(recipe: Recipe) -> list[str]:
    """What keeps a custom recipe from being promoted: parts that are not in the catalog yet."""
    blockers = [
        _("Food: %(name)s") % {"name": line.food}
        for line in recipe.ingredients.select_related("food")
        if not line.food.is_catalog
    ]
    if not recipe.output_food.is_catalog:
        blockers.append(_("Food made: %(name)s") % {"name": recipe.output_food})
    blockers += [
        _("Tool: %(name)s") % {"name": line.custom_name}
        for line in recipe.tools.exclude(custom_name="")
    ]
    return blockers


@transaction.atomic
def promote_recipe(*, actor: Any, recipe: Recipe, key: str, name_en: str, name_fr: str) -> Recipe:
    """Make a custom recipe a catalog recipe (same row, so plan items keep working)."""
    _require_admin(actor)
    if recipe.is_catalog:
        raise CurationError(_("This recipe is already in the catalog."))
    blockers = recipe_blockers(recipe)
    if blockers:
        raise CurationError(
            _("Add these to the catalog first: %(list)s") % {"list": "; ".join(blockers)}
        )
    _validate_catalog_entry(key=key, name_en=name_en, name_fr=name_fr, model=Recipe)
    source_name = str(recipe)
    recipe.household, recipe.key = None, key
    recipe.name_en, recipe.name_fr = name_en.strip(), name_fr.strip()
    recipe.save()
    preview = CurationPreview(recipe_lines=recipe.ingredients.count(), households=1)
    _record(actor, "promote_recipe", source_name, key, None, preview)
    return recipe


@transaction.atomic
def promote_tool(
    *,
    actor: Any,
    name: str,
    key: str = "",
    name_en: str = "",
    name_fr: str = "",
    existing: Tool | None = None,
) -> Tool:
    """Link every household's custom tool called ``name`` to one catalog tool."""
    _require_admin(actor)
    owned = OwnedTool.objects.filter(custom_name__iexact=name)
    used = RecipeTool.objects.filter(custom_name__iexact=name)
    if not owned.exists() and not used.exists():
        raise CurationError(_("No household uses a tool called “%(name)s”.") % {"name": name})
    if existing is None:
        _validate_catalog_entry(key=key, name_en=name_en, name_fr=name_fr, model=Tool)
        existing = Tool.objects.create(key=key, name_en=name_en.strip(), name_fr=name_fr.strip())
    tool = existing
    preview = CurationPreview(
        recipe_lines=used.count(),
        households=owned.values("household_id").distinct().count(),
    )
    for row in owned.select_for_update():
        if OwnedTool.objects.filter(household_id=row.household_id, tool=tool).exists():
            row.delete()
        else:
            row.tool, row.custom_name = tool, ""
            row.save(update_fields=["tool", "custom_name"])
    for line in used.select_for_update():
        if RecipeTool.objects.filter(recipe_id=line.recipe_id, tool=tool).exists():
            line.delete()
        else:
            line.tool, line.custom_name = tool, ""
            line.save(update_fields=["tool", "custom_name"])
    _record(actor, "promote_tool", name, tool.key, None, preview)
    return tool
