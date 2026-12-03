"""The household's tool list: which tools it owns, plus its own custom tools."""

import logging
from dataclasses import dataclass

from django.db import IntegrityError, transaction
from django.utils.translation import get_language
from django.utils.translation import gettext as _

from accounts.models import User
from catalog import lookup
from catalog.models import Tool
from core.i18n import normalize, pick_name
from households.models import Household
from households.services import require_member_or_admin
from inventory.errors import (
    DuplicateNameError,
    ItemNotFoundError,
    LimitReachedError,
)
from inventory.models import OwnedTool
from inventory.services import clean_name

logger = logging.getLogger(__name__)

MAX_CUSTOM_TOOLS = 200


@dataclass(frozen=True)
class ToolRow:
    """One line of the tool list. Catalog tools have a ``key``, custom ones an ``owned_id``."""

    label: str
    owned: bool
    custom: bool
    key: str | None = None
    owned_id: int | None = None


@transaction.atomic
def set_tool_owned(*, actor: User, household: Household, tool: Tool, owned: bool) -> None:
    """Mark a catalog tool as owned or not. Doing it twice changes nothing."""
    require_member_or_admin(actor=actor, household=household)
    if owned:
        OwnedTool.objects.get_or_create(household=household, tool=tool)
    else:
        OwnedTool.objects.filter(household=household, tool=tool).delete()


@transaction.atomic
def add_custom_tool(*, actor: User, household: Household, name: str) -> OwnedTool:
    """Add a tool that is not in the catalog. The household owns it by definition."""
    require_member_or_admin(actor=actor, household=household)
    cleaned = clean_name(name, missing=_("Give the tool a name."))
    owned_customs = OwnedTool.objects.filter(household=household, tool__household=household)
    if owned_customs.count() >= MAX_CUSTOM_TOOLS:
        raise LimitReachedError(_("You have as many custom tools as are allowed."))
    if lookup.tool_named(None, cleaned) is not None:
        raise DuplicateNameError(_("That tool is already in the list: tick it there."))
    # A recipe may already have made the tool; the household just owns it now.
    tool = lookup.tool_named(household, cleaned) or Tool(household=household, name_en=cleaned)
    if owned_customs.filter(tool=tool.pk).exists():
        raise DuplicateNameError(_("You already have something with this name."))
    try:
        with transaction.atomic():
            tool.save()
            return OwnedTool.objects.create(household=household, tool=tool)
    except IntegrityError:
        raise DuplicateNameError(_("You already have something with this name.")) from None


@transaction.atomic
def remove_custom_tool(*, actor: User, household: Household, tool_id: int) -> None:
    """Remove one of the household's custom tools (the tool itself goes when no recipe uses it)."""
    require_member_or_admin(actor=actor, household=household)
    owned = (
        OwnedTool.objects.filter(pk=tool_id, household=household, tool__household=household)
        .select_related("tool")
        .first()
    )
    if owned is None:
        raise ItemNotFoundError(_("That tool is not in your list."))
    tool = owned.tool
    owned.delete()
    if not tool.recipe_lines.exists():
        tool.delete()


def tools_for_household(household: Household) -> list[ToolRow]:
    """Every catalog tool (owned or not), then the household's own tools."""
    language = get_language()
    owned_ids = set(OwnedTool.objects.filter(household=household).values_list("tool_id", flat=True))
    rows = [
        ToolRow(
            label=pick_name(t.name_en, t.name_fr, language),
            owned=t.pk in owned_ids,
            custom=False,
            key=t.key,
        )
        for t in Tool.objects.filter(household__isnull=True)
    ]
    rows.sort(key=lambda row: normalize(row.label))
    custom = (
        OwnedTool.objects.filter(household=household, tool__household=household)
        .select_related("tool")
        .order_by("tool__name_en")
    )
    rows.extend(
        ToolRow(label=item.tool.name_en, owned=True, custom=True, owned_id=item.pk)
        for item in custom
    )
    return rows
