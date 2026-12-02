"""Helpers shared by test modules."""

import itertools
from collections.abc import Callable
from typing import Any

from django.urls import reverse


def household_url(name: str, household: Any, **kwargs: Any) -> str:
    """The address of a household page: ``household_url("recipes:list", household)``."""
    return reverse(name, kwargs={"household_id": household.pk, **kwargs})


def app_urls(namespace: str) -> Callable[..., str]:
    """``url("list", household)`` for one app: ``url = app_urls("recipes")``."""

    def url(name: str, household: Any, **kwargs: Any) -> str:
        return household_url(f"{namespace}:{name}", household, **kwargs)

    return url


_OUTPUTS = itertools.count(1)


def recipe_output(**fields: Any) -> dict[str, Any]:
    """Keyword arguments giving a ``Recipe`` the output every recipe needs: ``**recipe_output()``.

    A new catalog food counted in portions, and an amount of 4.
    """
    from catalog.models import Food

    number = next(_OUTPUTS)
    food = Food.objects.create(
        key=f"test_output_{number}",
        name_en=f"Test dish {number}",
        name_fr=f"Plat d'essai {number}",
        measure_type="portions",
        unit="portion",
        default_location="fridge",
    )
    return {"output_food": food, "output_amount": 4, **fields}


def planned_cook(household: Any, name: str = "Gratin", **fields: Any) -> Any:
    """A planned "cook" item for a new household recipe with no ingredients."""
    from plans.models import Kind, PlanEntry
    from recipes.models import Recipe

    recipe = Recipe.objects.create(household=household, name_en=name, **recipe_output())
    values: dict[str, Any] = {
        "household": household,
        "kind": Kind.COOK,
        "recipe": recipe,
        "title": name,
        "servings": 2,
    }
    values.update(fields)
    return PlanEntry.objects.create(**values)


def bare_stock_entry(household: Any, name: str = "Dish", **fields: Any) -> Any:
    """A planned "eat from stock" item that points at no stock line."""
    from plans.models import Kind, PlanEntry

    values: dict[str, Any] = {
        "household": household,
        "kind": Kind.STOCK,
        "title": name,
        "servings": 1,
    }
    values.update(fields)
    return PlanEntry.objects.create(**values)
