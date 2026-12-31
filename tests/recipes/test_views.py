"""Tests for the recipe pages: list, detail, copy and delete."""

from decimal import Decimal
from typing import Any

import pytest
from django.test import Client
from django.urls import reverse

from inventory import tools as inventory_tools
from recipes import queries, services, validation
from recipes.models import Recipe
from recipes.services import IngredientInput, RecipeInput, StepInput, ToolInput
from tests.helpers import app_urls, recipe_output

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

D = Decimal


@pytest.fixture(autouse=True)
def catalog(flour: Any, milk: Any, salt: Any, onion: Any, pan: Any, pot: Any) -> None:
    """The catalog items the tests refer to."""


url = app_urls("recipes")


def make(actor: Any, household: Any, name: str = "My cake", **overrides: Any) -> Recipe:
    values: dict[str, Any] = {
        "name": name,
        "servings": 4,
        "prep_minutes": 10,
        "cook_minutes": 30,
        "keeps_days": 2,
        "ingredients": (
            IngredientInput("Wheat flour", D(400)),
            IngredientInput("Salt", None, measure_quantity=D(1), measure_name="pinch"),
        ),
        "steps": (StepInput("Mix the flour."), StepInput("Bake it.")),
        "tools": (ToolInput("Pan", True), ToolInput("Pot", False)),
    }
    values.update(overrides)
    return services.create_recipe(actor=actor, household=household, data=RecipeInput(**values))


def catalog_recipe() -> Recipe:
    return Recipe.objects.create(
        **recipe_output(), key="pancakes", name_en="Pancakes", name_fr="Crêpes", servings=4
    )


# --- The list --------------------------------------------------------------------------------


def test_the_list_needs_a_sign_in(client: Client, household: Any) -> None:
    response = client.get(url("list", household))
    assert response.status_code == 302 and response["Location"].startswith(
        reverse("accounts:login")
    )


def test_members_see_catalog_recipes_and_their_own_as_whole_card_links(
    client: Client, ana: Any, household: Any
) -> None:
    catalog = catalog_recipe()
    mine = make(ana, household)
    client.force_login(ana)
    page = client.get(url("list", household)).content.decode()
    for recipe in (catalog, mine):
        assert (
            f'<a class="card card-link" href="{url("detail", household, recipe_id=recipe.pk)}?back='
            in page
        )
    assert "Pancakes" in page and "My cake" in page
    assert page.index("My cake") < page.index("Pancakes")


def test_another_households_recipes_are_never_listed_and_outsiders_get_a_404(
    client: Client, ana: Any, marc: Any, household: Any, other_household: Any
) -> None:
    make(marc, other_household, "Secret stew")
    client.force_login(ana)
    assert "Secret stew" not in client.get(url("list", household)).content.decode()
    assert client.get(url("list", other_household)).status_code == 404


def test_admins_can_open_any_households_recipes(
    client: Client, make_admin: Any, household: Any, other_household: Any
) -> None:
    client.force_login(make_admin())
    assert client.get(url("list", household)).status_code == 200
    assert client.get(url("list", other_household)).status_code == 200


def test_the_scope_chips_and_the_search_narrow_the_list(
    client: Client, ana: Any, household: Any
) -> None:
    catalog_recipe()
    make(ana, household)
    client.force_login(ana)
    mine = client.get(url("list", household) + "?scope=mine").content.decode()
    assert "My cake" in mine and "Pancakes" not in mine
    found = client.get(url("list", household) + "?q=CREPES").content.decode()
    assert "Pancakes" in found and "My cake" not in found
    assert 'value="CREPES"' in found
    none = client.get(url("list", household) + "?q=zzz").content.decode()
    assert "No recipe matches" in none


def test_an_unknown_scope_or_a_very_long_search_never_breaks_the_page(
    client: Client, ana: Any, household: Any
) -> None:
    client.force_login(ana)
    assert client.get(url("list", household) + "?scope=nonsense").status_code == 200
    page = client.get(url("list", household) + "?q=" + "a" * 5000)
    assert page.status_code == 200


def test_the_list_has_friendly_empty_states(client: Client, ana: Any, household: Any) -> None:
    client.force_login(ana)
    page = client.get(url("list", household) + "?scope=mine").content.decode()
    assert 'class="empty-state"' in page


# --- The detail ------------------------------------------------------------------------------


def test_the_list_shows_a_picture_and_the_total_time_with_one_query_for_the_recipes(
    client: Client, ana: Any, household: Any, django_assert_num_queries: Any
) -> None:
    make(ana, household)  # 10 minutes of preparation, 30 of cooking
    client.force_login(ana)
    page = client.get(url("list", household)).content.decode()
    row = page.split('<div class="card-grid recipe-list"')[1].split("</a>")[0]
    assert 'class="food-icon"' in row and "40 min" in row
    with django_assert_num_queries(1):
        rows = queries.recipes_for_household(household)
        assert all(found.icon for found in rows)


def test_the_detail_shows_amounts_steps_times_and_keeps_days(
    client: Client, ana: Any, household: Any
) -> None:
    recipe = make(ana, household)
    client.force_login(ana)
    page = client.get(url("detail", household, recipe_id=recipe.pk)).content.decode()
    assert "400 g" in page and "Wheat flour" in page
    assert "1 pinch" in page and "Salt" in page
    assert "Mix the flour." in page and "Bake it." in page
    assert "<dd>10</dd>" in page and "<dd>30</dd>" in page and "<dd>2</dd>" in page


def test_the_servings_link_scale_the_amounts_and_odd_values_are_ignored(
    client: Client, ana: Any, household: Any
) -> None:
    recipe = make(ana, household)
    client.force_login(ana)
    base = url("detail", household, recipe_id=recipe.pk)
    scaled = client.get(base + "?servings=2").content.decode()
    assert "200 g" in scaled and "0.5 pinch" in scaled
    assert f'href="{base}?servings=3"' in scaled and f'href="{base}?servings=1"' in scaled
    for odd in ("0", "abc", "100000", "%C2%B2"):
        assert "400 g" in client.get(base + f"?servings={odd}").content.decode()


def test_a_missing_required_tool_is_a_warning_and_an_optional_one_is_quiet(
    client: Client, ana: Any, household: Any, pan: Any
) -> None:
    recipe = make(ana, household)
    client.force_login(ana)
    page = client.get(url("detail", household, recipe_id=recipe.pk)).content.decode()
    assert "tool-missing" in page and "Missing" in page and "Pan" in page
    assert reverse("inventory:tools", kwargs={"household_id": household.pk}) in page
    inventory_tools.set_tool_owned(actor=ana, household=household, tool=pan, owned=True)
    again = client.get(url("detail", household, recipe_id=recipe.pk)).content.decode()
    assert "tool-missing" not in again and "Owned" in again


def test_copy_is_offered_on_catalog_recipes_and_delete_on_own_recipes_only(
    client: Client, ana: Any, household: Any
) -> None:
    catalog = catalog_recipe()
    mine = make(ana, household)
    client.force_login(ana)
    on_catalog = client.get(url("detail", household, recipe_id=catalog.pk)).content.decode()
    on_mine = client.get(url("detail", household, recipe_id=mine.pk)).content.decode()
    assert url("copy", household, recipe_id=catalog.pk) in on_catalog
    assert url("delete", household, recipe_id=catalog.pk) not in on_catalog
    assert url("delete", household, recipe_id=mine.pk) in on_mine


def test_another_households_recipe_and_an_unknown_one_are_a_404(
    client: Client, ana: Any, marc: Any, household: Any, other_household: Any
) -> None:
    theirs = make(marc, other_household)
    client.force_login(ana)
    assert client.get(url("detail", household, recipe_id=theirs.pk)).status_code == 404
    assert client.get(url("detail", other_household, recipe_id=theirs.pk)).status_code == 404
    assert client.get(url("detail", household, recipe_id=999999)).status_code == 404


def test_catalog_recipes_are_shown_in_the_active_language(
    client: Client, ana: Any, household: Any, flour: Any
) -> None:
    recipe = catalog_recipe()
    ana.language = "fr"
    ana.save()
    client.force_login(ana)
    assert "Crêpes" in client.get(url("detail", household, recipe_id=recipe.pk)).content.decode()


# --- Copy ------------------------------------------------------------------------------------


def test_copying_a_catalog_recipe_makes_my_own_and_shows_it(
    client: Client, ana: Any, household: Any
) -> None:
    catalog = catalog_recipe()
    client.force_login(ana)
    response = client.post(url("copy", household, recipe_id=catalog.pk))
    copy = Recipe.objects.get(household=household)
    assert copy.name_en == "Pancakes (copy)"
    assert response["Location"] == url("edit", household, recipe_id=copy.pk)
    assert "Copied" in client.get(response["Location"]).content.decode()


def test_copy_needs_post_and_never_copies_another_households_recipe(
    client: Client, ana: Any, marc: Any, household: Any, other_household: Any
) -> None:
    theirs = make(marc, other_household)
    mine = make(ana, household)
    client.force_login(ana)
    assert client.get(url("copy", household, recipe_id=mine.pk)).status_code == 405
    assert client.post(url("copy", household, recipe_id=theirs.pk)).status_code == 404
    assert Recipe.objects.filter(household=household).count() == 1


def test_a_copy_that_hits_the_limit_shows_a_message(
    client: Client, ana: Any, household: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    catalog = catalog_recipe()
    monkeypatch.setattr(validation, "MAX_RECIPES", 0)
    client.force_login(ana)
    page = client.post(url("copy", household, recipe_id=catalog.pk), follow=True).content.decode()
    assert "as many recipes as are allowed" in page
    assert not Recipe.objects.filter(household=household).exists()


# --- Delete ----------------------------------------------------------------------------------


def test_deleting_asks_first_and_then_removes_the_recipe(
    client: Client, ana: Any, household: Any
) -> None:
    recipe = make(ana, household)
    client.force_login(ana)
    target = url("delete", household, recipe_id=recipe.pk)
    page = client.get(target).content.decode()
    assert "My cake" in page and f'action="{target}"' in page
    assert Recipe.objects.filter(pk=recipe.pk).exists()
    response = client.post(target)
    assert response["Location"] == url("list", household)
    assert not Recipe.objects.filter(pk=recipe.pk).exists()


def test_catalog_and_foreign_recipes_cannot_be_deleted(
    client: Client, ana: Any, marc: Any, household: Any, other_household: Any
) -> None:
    catalog = catalog_recipe()
    theirs = make(marc, other_household)
    client.force_login(ana)
    for recipe in (catalog, theirs):
        assert client.get(url("delete", household, recipe_id=recipe.pk)).status_code == 404
        assert client.post(url("delete", household, recipe_id=recipe.pk)).status_code == 404
    assert Recipe.objects.count() == 2


def test_the_detail_says_what_the_recipe_makes_scaled_to_the_servings(
    client: Client, ana: Any, household: Any
) -> None:
    recipe = make(ana, household)
    client.force_login(ana)
    base = url("detail", household, recipe_id=recipe.pk)
    assert "Makes 4 portions" in client.get(base).content.decode()
    assert "Makes 8 portions" in client.get(base + "?servings=8").content.decode()


def test_the_detail_has_a_facts_strip(client: Client, ana: Any, household: Any) -> None:
    recipe = make(ana, household)
    client.force_login(ana)
    page = client.get(url("detail", household, recipe_id=recipe.pk)).content.decode()
    strip = page.split('<dl class="recipe-facts">')[1].split("</dl>")[0]
    assert "<dt>Preparation (min)</dt><dd>10</dd>" in strip
    assert "<dt>Cooking (min)</dt><dd>30</dd>" in strip
    assert "<dt>Keeps (days)</dt><dd>2</dd>" in strip
    assert "<dt>Ingredients</dt>" in strip


def test_a_field_error_in_the_recipe_form_is_linked_to_its_input(
    client: Client, ana: Any, household: Any
) -> None:
    client.force_login(ana)
    page = client.post(url("create", household), {"name": "", "servings": "4"}).content.decode()
    assert 'aria-describedby="id_name_error"' in page
    assert 'id="id_name_error"' in page
