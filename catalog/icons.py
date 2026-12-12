"""Which picture a food gets: its own icon (``Food.icon``, set in ``foods.csv``), else its aisle's.

The pictures are Microsoft Fluent UI Emoji 3D (MIT, licence in
``core/static/core/foods/LICENSE-fluentui-emoji.txt``), resized to 96 px WebP in
``core/static/core/foods/<slug>.webp``. The icon is data on the food, so English and French show
the same picture. A food without one (a household food, or a catalog food with no good match)
shows its aisle icon, and a free-text grocery item that matches no food shows a basket. Nothing
here touches the database except ``icon_for_name``.
"""

from typing import Any

BASKET = "basket"

ICON_SLUGS: frozenset[str] = frozenset(
    {
        "avocado",
        "bacon",
        "baguette-bread",
        "banana",
        "basket",
        "beans",
        "bell-pepper",
        "blueberries",
        "bowl-with-spoon",
        "bread",
        "broccoli",
        "brown-mushroom",
        "butter",
        "canned-food",
        "carrot",
        "cheese-wedge",
        "chestnut",
        "chocolate-bar",
        "coconut",
        "cooked-rice",
        "croissant",
        "cucumber",
        "curry-rice",
        "cut-of-meat",
        "ear-of-corn",
        "egg",
        "eggplant",
        "fish",
        "flatbread",
        "fork-and-knife-with-plate",
        "garlic",
        "ginger-root",
        "glass-of-milk",
        "grapes",
        "green-salad",
        "herb",
        "honey-pot",
        "hot-beverage",
        "hot-dog",
        "hot-pepper",
        "ice",
        "jar",
        "leafy-green",
        "lemon",
        "olive",
        "onion",
        "pancakes",
        "peanuts",
        "pear",
        "pie",
        "pot-of-food",
        "potable-water",
        "potato",
        "poultry-leg",
        "red-apple",
        "roasted-sweet-potato",
        "salt",
        "sheaf-of-rice",
        "shortcake",
        "shrimp",
        "spaghetti",
        "steaming-bowl",
        "strawberry",
        "tangerine",
        "teacup-without-handle",
        "tomato",
    }
)

AISLE_ICON: dict[str, str] = {
    "produce": "leafy-green",
    "bakery": "bread",
    "meat_fish": "cut-of-meat",
    "dairy_eggs": "glass-of-milk",
    "pantry": "jar",
    "drinks": "teacup-without-handle",
    "frozen": "ice",
    "other": "fork-and-knife-with-plate",
}


def icon_slug(icon: str | None, aisle: str | None) -> str:
    """The icon file name (without extension): the food's own icon, else its aisle's."""
    if icon and icon in ICON_SLUGS:
        return icon
    return AISLE_ICON.get(aisle or "", AISLE_ICON["other"])


def icon_for_food(food: Any) -> str:
    """The icon slug of a ``catalog.Food`` (or anything with ``icon`` and ``aisle``)."""
    return icon_slug(getattr(food, "icon", None), getattr(food, "aisle", None))


def _singulars(name: str) -> list[str]:
    """The typed name, then crude singulars, so "Tomates" and "Tomatoes" reach "Tomate"."""
    text = name.strip()
    forms = [text]
    for ending in ("es", "s", "x"):
        if text.lower().endswith(ending) and len(text) > len(ending) + 2:
            forms.append(text[: -len(ending)])
    return forms


def icon_for_name(household: Any, name: str) -> str:
    """The icon of the food a typed name means in ``household`` (either language), else a basket."""
    from catalog.lookup import food_named

    for form in _singulars(name):
        food = food_named(household, form)
        if food is not None:
            return icon_for_food(food)
    return BASKET
