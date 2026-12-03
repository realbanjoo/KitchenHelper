"""Promote a household recipe or a custom tool name into the catalog."""

from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _

from catalog.models import Tool
from core.i18n import normalize
from curation.common import (
    CurationError,
    CurationPreview,
    record,
    require_admin,
    validate_catalog_entry,
)
from inventory.models import OwnedTool
from recipes.models import Recipe, RecipeTool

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
        _("Tool: %(name)s") % {"name": line.tool}
        for line in recipe.tools.select_related("tool")
        if not line.tool.is_catalog
    ]
    return blockers


@transaction.atomic
def promote_recipe(*, actor: Any, recipe: Recipe, key: str, name_en: str, name_fr: str) -> Recipe:
    """Make a custom recipe a catalog recipe (same row, so plan items keep working)."""
    require_admin(actor)
    recipe = Recipe.objects.select_for_update().get(pk=recipe.pk)
    if recipe.is_catalog:
        raise CurationError(_("This recipe is already in the catalog."))
    blockers = recipe_blockers(recipe)
    if blockers:
        raise CurationError(
            _("Add these to the catalog first: %(list)s") % {"list": "; ".join(blockers)}
        )
    validate_catalog_entry(key=key, name_en=name_en, name_fr=name_fr, model=Recipe)
    source_name = str(recipe)
    recipe.household, recipe.key = None, key
    recipe.name_en, recipe.name_fr = name_en.strip(), name_fr.strip()
    recipe.save(update_fields=["household", "key", "name_en", "name_fr", "updated_at"])
    preview = CurationPreview(recipe_lines=recipe.ingredients.count(), households=1)
    record(actor, "promote_recipe", source_name, key, None, preview)
    return recipe


def _tool_rows(name: str) -> tuple[list[Tool], list[OwnedTool], list[RecipeTool]]:
    """Household tools called ``name``, ignoring case, accents and extra spaces, and their uses."""
    wanted = normalize(name)
    tools = [
        tool
        for tool in Tool.objects.filter(household__isnull=False)
        if wanted in (tool.name_key, tool.name_fr_key)
    ]
    owned = list(OwnedTool.objects.filter(tool__in=tools))
    used = list(RecipeTool.objects.filter(tool__in=tools))
    return tools, owned, used


def preview_promote_tool(*, name: str) -> CurationPreview:
    """How many households and recipe lines use a custom tool called ``name``."""
    tools, owned, used = _tool_rows(name)
    if not tools:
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
    require_admin(actor)
    preview = preview_promote_tool(name=name)
    tools, owned, used = _tool_rows(name)
    if existing is None:
        validate_catalog_entry(key=key, name_en=name_en, name_fr=name_fr, model=Tool)
        existing = Tool.objects.create(key=key, name_en=name_en.strip(), name_fr=name_fr.strip())
    tool = existing
    for row in owned:
        if OwnedTool.objects.filter(household_id=row.household_id, tool=tool).exists():
            row.delete()
        else:
            row.tool = tool
            row.save(update_fields=["tool"])
    for line in used:
        if RecipeTool.objects.filter(recipe_id=line.recipe_id, tool=tool).exists():
            line.delete()
        else:
            line.tool = tool
            line.save(update_fields=["tool"])
    for old in tools:
        old.delete()
    record(actor, "promote_tool", name, tool.key or "", None, preview)
    return tool
