"""``{% food_icon food %}``: the picture of a food, always decorative (the name sits beside it)."""

from typing import Any

from django import template
from django.templatetags.static import static
from django.utils.html import format_html
from django.utils.safestring import SafeString

from catalog.icons import BASKET, icon_for_food

register = template.Library()


@register.simple_tag
def food_icon(value: Any = None) -> SafeString:
    """An ``<img>`` for a Food, an icon slug, or (when empty) the basket.

    ``alt`` is empty on purpose: every list prints the food's name next to the icon.
    """
    if isinstance(value, str):
        slug = value or BASKET
    elif value is None:
        slug = BASKET
    else:
        slug = icon_for_food(value)
    return format_html(
        '<img class="food-icon" src="{}" alt="" width="40" height="40" loading="lazy" '
        'decoding="async">',
        static(f"core/foods/{slug}.webp"),
    )
