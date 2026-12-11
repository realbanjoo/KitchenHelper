"""Which picture a food gets: one 3D icon per catalog food key, else its aisle's icon.

The pictures are Microsoft Fluent UI Emoji 3D (MIT, licence in
``core/static/core/foods/LICENSE-fluentui-emoji.txt``), resized to 96 px WebP in
``core/static/core/foods/<slug>.webp``. Icons follow the food's stable ``key``, so English and
French show the same picture. A food without an icon of its own (a household food, or a catalog
food with no good match) shows its aisle icon, and a free-text grocery item that matches no food
shows a basket. Nothing here touches the database except ``icon_for_name``.
"""

from typing import Any

BASKET = "basket"

ICON_BY_KEY: dict[str, str] = {
    "almonds": "peanuts",
    "apple": "red-apple",
    "avocado": "avocado",
    "bacon_lardons": "bacon",
    "baguette": "baguette-bread",
    "banana": "banana",
    "basil_fresh": "herb",
    "bay_leaves": "herb",
    "bell_pepper": "bell-pepper",
    "bread_sliced": "bread",
    "broccoli": "broccoli",
    "butter": "butter",
    "cabbage": "leafy-green",
    "carrot": "carrot",
    "cauliflower": "broccoli",
    "celery": "leafy-green",
    "cheese_grated": "cheese-wedge",
    "cheese_hard": "cheese-wedge",
    "cheese_omelette": "egg",
    "chicken_breast": "poultry-leg",
    "chicken_curry": "curry-rice",
    "chickpeas_canned": "canned-food",
    "chili_con_carne": "pot-of-food",
    "chili_flakes": "hot-pepper",
    "chili_pepper": "hot-pepper",
    "cocoa_powder": "chocolate-bar",
    "coconut_milk": "coconut",
    "cod_fillet": "fish",
    "coffee": "hot-beverage",
    "cooked_pasta": "spaghetti",
    "cooked_rice": "cooked-rice",
    "coriander_fresh": "herb",
    "corn_canned": "ear-of-corn",
    "couscous": "steaming-bowl",
    "creme_fraiche": "bowl-with-spoon",
    "crepes": "pancakes",
    "cucumber": "cucumber",
    "dark_chocolate": "chocolate-bar",
    "eggplant": "eggplant",
    "eggs": "egg",
    "fennel": "herb",
    "flour": "sheaf-of-rice",
    "frozen_berries": "blueberries",
    "frozen_shrimp": "shrimp",
    "garlic": "garlic",
    "ginger": "ginger-root",
    "green_beans": "beans",
    "ground_beef": "cut-of-meat",
    "ham": "cut-of-meat",
    "herbes_de_provence": "herb",
    "honey": "honey-pot",
    "jam": "jar",
    "kidney_beans_canned": "canned-food",
    "leek": "leafy-green",
    "leek_potato_soup": "bowl-with-spoon",
    "lemon": "lemon",
    "lentil_soup": "bowl-with-spoon",
    "lentils": "beans",
    "lettuce": "leafy-green",
    "milk": "glass-of-milk",
    "milk_uht": "glass-of-milk",
    "mozzarella": "cheese-wedge",
    "mushroom": "brown-mushroom",
    "olive_oil": "olive",
    "onion": "onion",
    "orange": "tangerine",
    "oregano": "herb",
    "paprika": "hot-pepper",
    "parmesan": "cheese-wedge",
    "parsley_fresh": "herb",
    "pasta": "spaghetti",
    "pear": "pear",
    "potato": "potato",
    "potato_gratin": "pot-of-food",
    "puff_pastry": "croissant",
    "quiche_lorraine": "pie",
    "raisins": "grapes",
    "ratatouille": "pot-of-food",
    "rice": "sheaf-of-rice",
    "rolled_oats": "bowl-with-spoon",
    "salmon_fillet": "fish",
    "salt": "salt",
    "sausage": "hot-dog",
    "shallot": "onion",
    "shortcrust_pastry": "pie",
    "spaghetti_bolognese": "spaghetti",
    "spinach": "leafy-green",
    "strawberry": "strawberry",
    "sweet_potato": "roasted-sweet-potato",
    "tea_bags": "teacup-without-handle",
    "thyme_dried": "herb",
    "tomato": "tomato",
    "tomato_mozzarella_salad": "green-salad",
    "tomato_passata": "tomato",
    "tomato_paste": "tomato",
    "tomatoes_canned": "canned-food",
    "tortilla_wraps": "flatbread",
    "tuna_canned": "canned-food",
    "walnuts": "chestnut",
    "water": "potable-water",
    "yogurt_cake": "shortcake",
    "yogurt_plain": "bowl-with-spoon",
    "zucchini": "cucumber",
}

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


def icon_slug(key: str | None, aisle: str | None) -> str:
    """The icon file name (without extension) for a food key and aisle."""
    if key and key in ICON_BY_KEY:
        return ICON_BY_KEY[key]
    return AISLE_ICON.get(aisle or "", AISLE_ICON["other"])


def icon_for_food(food: Any) -> str:
    """The icon slug of a ``catalog.Food`` (or anything with ``key`` and ``aisle``)."""
    return icon_slug(getattr(food, "key", None), getattr(food, "aisle", None))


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
