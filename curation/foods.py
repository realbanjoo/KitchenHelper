"""Promote household foods into the catalog, and merge foods into one."""

from collections.abc import Mapping, Sequence
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _

from catalog.measures import UNIT_FOR, MeasureType
from catalog.models import Food
from curation.common import (
    ONE,
    CurationError,
    CurationPreview,
    check_unchanged,
    factor_for,
    measure,
    move,
    record,
    require_admin,
    scale_value,
    sum_duplicate_lines,
    usage,
    validate_catalog_entry,
)
from households import services as household_services
from households.errors import PermissionDeniedError

# --- Foods ---


def preview_promote_food(
    *, food: Food, measure_type: str | None = None, factor: Decimal | None = None
) -> CurationPreview:
    """What promoting ``food`` (optionally with a new measure) would change."""
    if food.is_catalog:
        raise CurationError(_("This food is already in the catalog."))
    new_measure = MeasureType(measure_type) if measure_type else measure(food)
    return usage([(food, factor_for(food, new_measure, factor))], new_measure)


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
    require_admin(actor)
    food = Food.objects.select_for_update().get(pk=food.pk)
    preview = preview_promote_food(food=food, measure_type=measure_type, factor=factor)
    validate_catalog_entry(key=key, name_en=name_en, name_fr=name_fr, model=Food)
    check_unchanged(preview, expected)
    new_measure = MeasureType(measure_type) if measure_type else measure(food)
    applied = factor_for(food, new_measure, factor)
    source_name = str(food)
    changed_measure = new_measure != measure(food)
    food.measure_type, food.unit = new_measure.value, UNIT_FOR[new_measure]
    if applied != ONE or changed_measure:
        move(food, food, applied)
        food.default_pack_size = scale_value(food.default_pack_size, applied)
    food.household, food.key = None, key
    food.name_en, food.name_fr = name_en.strip(), name_fr.strip()
    if aisle:
        food.aisle = aisle
    food.save()
    record(actor, "promote_food", source_name, key, applied if applied != ONE else None, preview)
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
        pairs.append((source, factor_for(source, measure(target), (factors or {}).get(source.pk))))
    return usage(pairs, measure(target))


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
    require_admin(actor)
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
    check_unchanged(preview, expected)
    names = ", ".join(str(source) for source in sources)
    touched: set[int] = set()
    for source in sources:
        factor = factor_for(source, measure(target), (factors or {}).get(source.pk))
        touched |= move(source, target, factor)
        source.delete()
    sum_duplicate_lines(target, touched)
    only = next(iter((factors or {}).values()), None) if len(sources) == 1 else None
    record(actor, kind, names, target.key or str(target), only, preview)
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
