"""Shared fixtures for inventory tests: a household and a few catalog ingredients."""

from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest

from catalog.models import Ingredient, Tool
from households import services as household_services


@pytest.fixture
def ana(make_user: Callable[..., Any]) -> Any:
    return make_user(email="ana@example.org", display_name="Ana")


@pytest.fixture
def marc(make_user: Callable[..., Any]) -> Any:
    return make_user(email="marc@example.org", display_name="Marc")


@pytest.fixture
def household(ana: Any) -> Any:
    return household_services.create_household(creator=ana, name="Casa Dupont")


@pytest.fixture
def other_household(marc: Any) -> Any:
    return household_services.create_household(creator=marc, name="Chez Marc")


def _ingredient(key: str, en: str, fr: str, measure: str, unit: str, **extra: Any) -> Ingredient:
    values: dict[str, Any] = {
        "name_en": en,
        "name_fr": fr,
        "measure_type": measure,
        "unit": unit,
        "default_location": "pantry",
    }
    values.update(extra)
    return Ingredient.objects.create(key=key, **values)


@pytest.fixture
def flour(db: None) -> Ingredient:
    return _ingredient(
        "flour",
        "Wheat flour",
        "Farine de blé",
        "weight",
        "g",
        default_shelf_life_days=365,
        default_pack_size=Decimal("1000"),
    )


@pytest.fixture
def milk(db: None) -> Ingredient:
    return _ingredient(
        "milk",
        "Milk",
        "Lait",
        "volume",
        "ml",
        default_location="fridge",
        default_shelf_life_days=7,
        default_pack_size=Decimal("1000"),
    )


@pytest.fixture
def onion(db: None) -> Ingredient:
    return _ingredient("onion", "Onion", "Oignon", "count", "item", default_shelf_life_days=30)


@pytest.fixture
def salt(db: None) -> Ingredient:
    return _ingredient("salt", "Salt", "Sel", "level", "level")


@pytest.fixture
def water(db: None) -> Ingredient:
    return _ingredient("water", "Water", "Eau", "volume", "ml", always_available=True)


@pytest.fixture
def pan(db: None) -> Tool:
    return Tool.objects.create(key="pan", name_en="Pan", name_fr="Poêle")


@pytest.fixture
def pot(db: None) -> Tool:
    return Tool.objects.create(key="pot", name_en="Pot", name_fr="Casserole")
