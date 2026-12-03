"""Find a food by the name someone typed: the one rule, shared by every caller.

Names are compared by their stored keys (no case, no accents, one space), in either language.
The catalog comes first: a household food named like a catalog food is the catalog's.
"""

from typing import Any

from django.db.models import F, Q

from catalog.models import Food, Tool, visible_foods, visible_tools
from core.i18n import normalize


def food_named(household: Any | None, name: str) -> Food | None:
    """The food ``name`` means for ``household`` (None: the catalog only), or None."""
    key = normalize(name)
    if not key:
        return None
    foods = Food.objects.filter(Q(name_key=key) | Q(name_fr_key=key))
    scope = visible_foods(household) if household is not None else Q(household__isnull=True)
    return foods.filter(scope).order_by(F("household").asc(nulls_first=True), "pk").first()


def household_food_named(household: Any, name: str) -> Food | None:
    """This household's own food with that name, or None."""
    key = normalize(name)
    if not key:
        return None
    return Food.objects.filter(household=household, name_key=key).first()


def tool_named(household: Any | None, name: str) -> Tool | None:
    """The tool ``name`` means for ``household`` (None: the catalog only), or None."""
    key = normalize(name)
    if not key:
        return None
    tools = Tool.objects.filter(Q(name_key=key) | Q(name_fr_key=key))
    scope = visible_tools(household) if household is not None else Q(household__isnull=True)
    return tools.filter(scope).order_by(F("household").asc(nulls_first=True), "pk").first()
