"""Template filters for bilingual catalog names."""

from typing import Protocol

from django import template
from django.utils import translation

from core.i18n import pick_name

register = template.Library()


class HasBilingualName(Protocol):
    """Anything with an English and a French name (catalog ingredients, tools, recipes)."""

    name_en: str
    name_fr: str


@register.filter
def localized_name(item: HasBilingualName) -> str:
    """Show an object's French or English name according to the active language."""
    return pick_name(item.name_en, item.name_fr, translation.get_language())
