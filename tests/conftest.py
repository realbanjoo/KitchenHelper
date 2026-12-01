"""Shared test setup and fixtures."""

import itertools
from collections.abc import Callable, Iterator
from decimal import Decimal
from typing import Any

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.utils import translation

from catalog.models import Ingredient, Tool
from households import services as household_services

DEFAULT_PASSWORD = "correct-horse-battery-staple"  # test placeholder, not a real secret


@pytest.fixture(scope="session", autouse=True)
def compiled_translations() -> Iterator[None]:
    """Compile the French message catalogue once so translated text can be tested."""
    call_command("compilemessages", verbosity=0)
    yield


@pytest.fixture(autouse=True)
def clear_cache() -> None:
    """Rate limit counters live in the cache; start every test with none."""
    cache.clear()


@pytest.fixture(autouse=True)
def reset_language() -> Iterator[None]:
    """A request made with a French cookie leaves French active in the thread: undo it."""
    yield
    translation.deactivate_all()
    translation.activate("en")


@pytest.fixture(autouse=True)
def fast_password_hashing(settings: Any) -> None:
    """Use a quick hasher in tests; production keeps Django's strong default."""
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture
def default_password() -> str:
    return DEFAULT_PASSWORD


@pytest.fixture
def make_user(db: None) -> Callable[..., Any]:
    """Create users with unique emails; extra keyword arguments set model fields."""
    counter = itertools.count(1)

    def _make(
        email: str | None = None,
        display_name: str = "Test User",
        password: str = DEFAULT_PASSWORD,
        **extra: Any,
    ) -> Any:
        number = next(counter)
        return get_user_model().objects.create_user(
            email=email or f"user{number}@example.org",
            display_name=display_name,
            password=password,
            **extra,
        )

    return _make


@pytest.fixture
def make_admin(make_user: Callable[..., Any]) -> Callable[..., Any]:
    """Create an admin (staff and superuser)."""

    def _make(**extra: Any) -> Any:
        return make_user(is_staff=True, is_superuser=True, **extra)

    return _make


# --- Households and catalog items shared by the app tests ---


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
