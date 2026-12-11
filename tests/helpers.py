"""Helpers shared by test modules."""

import itertools
import subprocess
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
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


def run_command(
    args: Sequence[str],
    *,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
    input_text: str | None = None,
    check: bool = False,
) -> subprocess.CompletedProcess[str]:
    """Run a command the test itself builds (never user input) and capture its text output."""
    return subprocess.run(  # noqa: S603 - the tests pass a fixed argument list
        list(args), cwd=cwd, env=env, input=input_text, capture_output=True, text=True, check=check
    )
