"""Planning rules: add, change and remove planned items.

Cooking has its own module (``plans.cooking``), which also finishes the item. Nothing here
changes stock.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from django.db import transaction
from django.db.models import Q
from django.utils import translation
from django.utils.translation import gettext as _

from accounts.models import User
from core import clock
from core.i18n import normalize
from households.models import Household
from households.services import require_member_or_admin
from plans.errors import (
    AlreadyDoneError,
    EntryNotFoundError,
    InvalidEntryError,
    LimitReachedError,
)
from plans.models import (
    MAX_NOTE_LENGTH,
    MAX_PORTIONS,
    Kind,
    PlanEntry,
    Status,
)
from plans.pruning import KEEP_DONE, prune_done
from recipes.models import Recipe

logger = logging.getLogger(__name__)

MAX_PLANNED = 60
RECIPE_KINDS = (Kind.COOK, Kind.PREP)


@dataclass(frozen=True)
class EntryInput:
    """What the form sends for one planned item."""

    kind: str
    servings: int = 1
    recipe_name: str = ""
    note: str = ""


@dataclass(frozen=True)
class _Fields:
    kind: str
    recipe: Recipe | None
    title: str
    servings: int
    note: str


def _resolve_recipe(household: Household, text: str) -> Recipe:
    wanted = normalize(text)
    if wanted:
        visible = Recipe.objects.filter(Q(household__isnull=True) | Q(household=household))
        # On a name clash the household's own recipe wins over the catalog's, on every database.
        for recipe in sorted(visible, key=lambda found: (found.household_id is None, found.pk)):
            if wanted in (normalize(recipe.name_en), normalize(recipe.name_fr)):
                return recipe
    raise InvalidEntryError(
        _("“%(name)s” is not one of your recipes. Pick one from the suggestions.")
        % {"name": text.strip()}
    )


def _validated(household: Household, data: EntryInput) -> _Fields:
    if data.kind not in Kind.values:
        raise InvalidEntryError(_("Choose what to plan."))
    if not 1 <= data.servings <= MAX_PORTIONS:
        raise InvalidEntryError(
            _("Portions must be between 1 and %(max)d.") % {"max": MAX_PORTIONS}
        )
    note = data.note.strip()
    if len(note) > MAX_NOTE_LENGTH:
        raise InvalidEntryError(
            _("Keep the note under %(max)d characters.") % {"max": MAX_NOTE_LENGTH}
        )
    recipe = _resolve_recipe(household, data.recipe_name)
    title = recipe.name_for(translation.get_language())
    return _Fields(data.kind, recipe, title, data.servings, note)


def _locked(household: Household, entry: PlanEntry) -> PlanEntry:
    try:
        return PlanEntry.objects.select_for_update().get(pk=entry.pk, household=household)
    except PlanEntry.DoesNotExist:
        raise EntryNotFoundError(_("That item is no longer in your plan.")) from None


def planned_entry(household: Household, entry: PlanEntry) -> PlanEntry:
    current = _locked(household, entry)
    if current.status == Status.DONE:
        raise AlreadyDoneError(_("This item is already done."))
    return current


@transaction.atomic
def create_entry(*, actor: User, household: Household, data: EntryInput) -> PlanEntry:
    require_member_or_admin(actor=actor, household=household)
    fields = _validated(household, data)
    Household.objects.select_for_update().get(pk=household.pk)  # so two adds cannot both fit
    planned = PlanEntry.objects.filter(household=household, status=Status.PLANNED).count()
    if planned >= MAX_PLANNED:
        raise LimitReachedError(_("Your plan is full: cook or remove something first."))
    entry = PlanEntry.objects.create(
        household=household,
        kind=fields.kind,
        recipe=fields.recipe,
        title=fields.title,
        servings=fields.servings,
        note=fields.note,
        created_by=actor,
    )
    logger.info("plan item added", extra={"household_id": str(household.pk), "entry_id": entry.pk})
    return entry


@transaction.atomic
def update_entry(
    *, actor: User, household: Household, entry: PlanEntry, data: EntryInput
) -> PlanEntry:
    require_member_or_admin(actor=actor, household=household)
    current = planned_entry(household, entry)
    fields = _validated(household, data)
    current.kind, current.recipe = fields.kind, fields.recipe
    current.title, current.servings, current.note = fields.title, fields.servings, fields.note
    current.save()
    return current


@transaction.atomic
def delete_entry(*, actor: User, household: Household, entry: PlanEntry) -> None:
    require_member_or_admin(actor=actor, household=household)
    _locked(household, entry).delete()
    logger.info("plan item removed", extra={"household_id": str(household.pk)})


def finish(household: Household, entry: PlanEntry) -> PlanEntry:
    """Mark a locked, planned entry done and keep the done list short (same transaction)."""
    entry.status = Status.DONE
    entry.done_at = clock.action_time()
    entry.save(update_fields=["status", "done_at"])
    prune_done(household, keep=KEEP_DONE)
    return entry
