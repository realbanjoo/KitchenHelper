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
from core.i18n import normalize
from households import services as household_services
from households.errors import PermissionDeniedError
from inventory.models import OwnedTool, StockEvent, StockItem
from recipes.models import Recipe, RecipeIngredient, RecipeTool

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


def _source_rows(source: Food) -> dict[str, Any]:
    return {
        "stock": StockItem.objects.filter(food=source),
        "events": StockEvent.objects.filter(food=source),
        "lines": RecipeIngredient.objects.filter(food=source),
        "outputs": Recipe.objects.filter(output_food=source),
    }


def _usage(sources: Sequence[tuple[Food, Decimal]], target_measure: MeasureType) -> CurationPreview:
    counts = dict.fromkeys(("stock", "events", "lines", "outputs"), 0)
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
        if factor != ONE:
            problems += _rounding_problems(source, rows, factor)
    return CurationPreview(
        stock_lines=counts["stock"],
        events=counts["events"],
        recipe_lines=counts["lines"],
        recipe_outputs=counts["outputs"],
        households=len(households - {None}),
        problems=problems,
    )


def _lossy(value: Decimal, factor: Decimal) -> bool:
    """True when scaling rounds away more than 1% of the amount, or overflows the column."""
    scaled = _scaled(value, factor)
    if scaled is None or scaled >= MAX_AMOUNT or scaled == 0:
        return True
    return abs(scaled / factor - value) > value * TOLERANCE


def _rounding_problems(source: Food, rows: Mapping[str, Any], factor: Decimal) -> list[str]:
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
            if value > 0 and _lossy(value, factor):
                problems.append(
                    _("%(food)s: %(what)s would lose precision or no longer fit.")
                    % {"food": source, "what": label}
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
    named = model.objects.filter(name_en__iexact=name_en.strip())
    if model is not Tool:
        named = named.filter(household__isnull=True)
    if named.exists():
        raise CurationError(
            _("The catalog already has “%(name)s”: merge into it instead.") % {"name": name_en}
        )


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


def _move(source: Food, target: Food, factor: Decimal) -> set[int]:
    """Point everything that uses ``source`` at ``target``, converting amounts by ``factor``.

    Returns the recipes that gained a line of ``target``."""
    touched: set[int] = set()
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
        touched.add(ingredient.recipe_id)
    for recipe in rows["outputs"].select_for_update():
        recipe.output_food = target
        recipe.output_amount = _scaled(recipe.output_amount, factor)
        recipe.save(update_fields=["output_food", "output_amount", "updated_at"])
    return touched


def _sum_duplicate_lines(target: Food, recipe_ids: set[int]) -> None:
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
    changed_measure = new_measure != _measure(food)
    food.measure_type, food.unit = new_measure.value, UNIT_FOR[new_measure]
    if applied != ONE or changed_measure:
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
    return _merge_locked(actor, sources, target, factors, expected, "merge_foods")


def _merge_locked(
    actor: Any,
    sources: Sequence[Food],
    target: Food,
    factors: Mapping[int, Decimal] | None,
    expected: CurationPreview | None,
    kind: str,
) -> Food:
    """The merge itself, inside the caller's transaction, once the caller has checked who may."""
    target = Food.objects.select_for_update().get(pk=target.pk)
    locked = {
        food.pk: food
        for food in Food.objects.select_for_update().filter(pk__in=[food.pk for food in sources])
    }
    if len(locked) != len({source.pk for source in sources}):
        raise CurationError(_("One of the foods no longer exists. Check it again."))
    sources = [locked[source.pk] for source in sources]
    preview = preview_merge_foods(sources=sources, target=target, factors=factors)
    _check_unchanged(preview, expected)
    names = ", ".join(str(source) for source in sources)
    touched: set[int] = set()
    for source in sources:
        factor = _factor_for(source, _measure(target), (factors or {}).get(source.pk))
        touched |= _move(source, target, factor)
        source.delete()
    _sum_duplicate_lines(target, touched)
    only = next(iter((factors or {}).values()), None) if len(sources) == 1 else None
    _record(actor, kind, names, target.key or str(target), only, preview)
    return target


@transaction.atomic
def merge_own_food(
    *,
    actor: Any,
    household: Any,
    source: Food,
    target: Food,
    factor: Decimal | None = None,
) -> Food:
    """A member answers "yes, my food is this catalog food": same merge as the admin's, but only
    for a food that belongs to the member's own household, so only its data moves."""
    household_services.require_member_or_admin(actor=actor, household=household)
    if source.household_id != household.pk:
        raise PermissionDeniedError(_("This food does not belong to your household."))
    if not target.is_catalog or target.always_available:
        raise CurationError(_("Choose a food from the shared catalog."))
    factors = None if factor is None else {source.pk: factor}
    preview = preview_merge_foods(sources=[source], target=target, factors=factors)
    if preview.households > 1:  # a own food is used by its household only: refuse anything else
        raise CurationError(_("This food is used by another household and cannot be merged here."))
    return _merge_locked(actor, [source], target, factors, None, "merge_own_food")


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
    recipe = Recipe.objects.select_for_update().get(pk=recipe.pk)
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
    recipe.save(update_fields=["household", "key", "name_en", "name_fr", "updated_at"])
    preview = CurationPreview(recipe_lines=recipe.ingredients.count(), households=1)
    _record(actor, "promote_recipe", source_name, key, None, preview)
    return recipe


def _tool_rows(name: str) -> tuple[list[OwnedTool], list[RecipeTool]]:
    """Custom tools called ``name``, ignoring case, accents and extra spaces (as the list does)."""
    wanted = normalize(name)
    owned = [
        row
        for row in OwnedTool.objects.exclude(custom_name="")
        if normalize(row.custom_name) == wanted
    ]
    used = [
        row
        for row in RecipeTool.objects.exclude(custom_name="")
        if normalize(row.custom_name) == wanted
    ]
    return owned, used


def preview_promote_tool(*, name: str) -> CurationPreview:
    """How many households and recipe lines use a custom tool called ``name``."""
    owned, used = _tool_rows(name)
    if not owned and not used:
        raise CurationError(_("No household uses a tool called “%(name)s”.") % {"name": name})
    return CurationPreview(
        recipe_lines=len(used), households=len({row.household_id for row in owned})
    )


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
    preview = preview_promote_tool(name=name)
    owned, used = _tool_rows(name)
    if existing is None:
        _validate_catalog_entry(key=key, name_en=name_en, name_fr=name_fr, model=Tool)
        existing = Tool.objects.create(key=key, name_en=name_en.strip(), name_fr=name_fr.strip())
    tool = existing
    for row in owned:
        if OwnedTool.objects.filter(household_id=row.household_id, tool=tool).exists():
            row.delete()
        else:
            row.tool, row.custom_name = tool, ""
            row.save(update_fields=["tool", "custom_name"])
    for line in used:
        if RecipeTool.objects.filter(recipe_id=line.recipe_id, tool=tool).exists():
            line.delete()
        else:
            line.tool, line.custom_name = tool, ""
            line.save(update_fields=["tool", "custom_name"])
    _record(actor, "promote_tool", name, tool.key, None, preview)
    return tool
