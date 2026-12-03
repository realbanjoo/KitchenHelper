"""Tests for writing and editing a custom recipe through the pages."""

from typing import Any

import pytest
from django.test import Client
from django.urls import reverse

from catalog.measures import MeasureType
from inventory import services as inventory_services
from recipes.models import Recipe
from tests.recipes.test_views import catalog_recipe, make, url

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


@pytest.fixture(autouse=True)
def catalog(flour: Any, milk: Any, salt: Any, onion: Any, pan: Any, pot: Any) -> None:
    """The catalog items the tests refer to."""


def management(prefix: str, count: int) -> dict[str, str]:
    return {
        f"{prefix}-TOTAL_FORMS": str(count),
        f"{prefix}-INITIAL_FORMS": "0",
        f"{prefix}-MIN_NUM_FORMS": "0",
        f"{prefix}-MAX_NUM_FORMS": "1000",
    }


def post_data(**overrides: str) -> dict[str, str]:
    data = {
        "name": "Crumble",
        "servings": "4",
        **management("ing", 3),
        "ing-0-food": "Wheat flour",
        "ing-0-amount": "250",
        "ing-1-food": "Salt",
        "ing-1-measure_quantity": "1",
        "ing-1-measure_name": "pinch",
        **management("step", 2),
        "step-0-text": "Mix.",
        **management("tool", 2),
        "tool-0-tool": "Pan",
        "tool-0-required": "on",
    }
    data.update(overrides)
    return data


def test_the_create_page_shows_the_form_with_suggestions(
    client: Client, ana: Any, household: Any
) -> None:
    client.force_login(ana)
    page = client.get(url("create", household)).content.decode()
    assert 'name="name"' in page and 'name="ing-TOTAL_FORMS"' in page
    assert '<datalist id="food-names">' in page and "Wheat flour" in page
    assert '<datalist id="tool-names">' in page


def test_creating_a_recipe_saves_it_and_shows_it(client: Client, ana: Any, household: Any) -> None:
    client.force_login(ana)
    response = client.post(url("create", household), post_data())
    recipe = Recipe.objects.get(household=household, name_en="Crumble")
    assert response["Location"] == url("detail", household, recipe_id=recipe.pk)
    assert recipe.ingredients.count() == 2 and recipe.steps.count() == 1
    assert recipe.tools.get().required is True


def test_the_first_button_saves_and_the_second_returns_to_a_fresh_form(
    client: Client, ana: Any, household: Any
) -> None:
    client.force_login(ana)
    page = client.get(url("create", household)).content.decode()
    assert page.index("Save recipe") < page.index("Save and add more rows")
    response = client.post(url("create", household), post_data(more="1"))
    recipe = Recipe.objects.get(household=household, name_en="Crumble")
    assert response["Location"] == url("edit", household, recipe_id=recipe.pk) + "?more=1"


def test_a_mistake_keeps_what_was_typed_and_names_the_row(
    client: Client, ana: Any, household: Any
) -> None:
    client.force_login(ana)
    response = client.post(url("create", household), post_data(**{"ing-0-food": "Unobtainium"}))
    page = response.content.decode()
    assert response.status_code == 200 and not Recipe.objects.filter(household=household).exists()
    assert "Unobtainium" in page and 'value="Crumble"' in page and "Food 1" in page
    assert "Add a food of your own" in page and "next=" in page


def test_a_form_error_keeps_the_typed_rows_too(client: Client, ana: Any, household: Any) -> None:
    client.force_login(ana)
    response = client.post(url("create", household), post_data(servings="0"))
    page = response.content.decode()
    assert response.status_code == 200 and "Mix." in page and "250" in page


def test_a_duplicate_name_is_refused(client: Client, ana: Any, household: Any) -> None:
    make(ana, household, "Crumble")
    client.force_login(ana)
    page = client.post(url("create", household), post_data()).content.decode()
    assert "already have a recipe" in page


def test_a_level_ingredient_with_an_amount_is_refused(
    client: Client, ana: Any, household: Any
) -> None:
    inventory_services.create_food(
        actor=ana, household=household, name="Spice mix", measure_type=MeasureType.LEVEL
    )
    client.force_login(ana)
    data = post_data(**{"ing-1-food": "Spice mix", "ing-1-amount": "5"})
    response = client.post(url("create", household), data)
    assert response.status_code == 200 and "by feel" in response.content.decode()
    assert not Recipe.objects.filter(household=household).exists()


def test_a_custom_ingredient_can_be_used(client: Client, ana: Any, household: Any) -> None:
    inventory_services.create_food(
        actor=ana, household=household, name="Zaatar", measure_type=MeasureType.WEIGHT
    )
    client.force_login(ana)
    client.post(
        url("create", household), post_data(**{"ing-1-food": "Zaatar", "ing-1-amount": "5"})
    )
    recipe = Recipe.objects.get(household=household)
    assert recipe.ingredients.filter(food__name_en="Zaatar").exists()


def test_editing_shows_the_saved_values_and_replaces_them(
    client: Client, ana: Any, household: Any
) -> None:
    recipe = make(ana, household)
    client.force_login(ana)
    page = client.get(url("edit", household, recipe_id=recipe.pk)).content.decode()
    assert 'value="My cake"' in page and 'value="Wheat flour"' in page and "Mix the flour." in page
    response = client.post(
        url("edit", household, recipe_id=recipe.pk),
        post_data(name="My better cake", **{"ing-0-food": "Milk", "ing-0-amount": "200"}),
    )
    recipe.refresh_from_db()
    assert response["Location"] == url("detail", household, recipe_id=recipe.pk)
    assert recipe.name_en == "My better cake" and recipe.ingredients.count() == 2


def test_a_catalog_recipe_cannot_be_edited(client: Client, ana: Any, household: Any) -> None:
    recipe = catalog_recipe()
    client.force_login(ana)
    assert client.get(url("edit", household, recipe_id=recipe.pk)).status_code == 404
    assert client.post(url("edit", household, recipe_id=recipe.pk), post_data()).status_code == 404


def test_another_households_recipe_is_not_found_and_not_changed(
    client: Client, ana: Any, marc: Any, household: Any, other_household: Any
) -> None:
    theirs = make(marc, other_household, "Theirs")
    client.force_login(ana)
    assert client.post(url("edit", household, recipe_id=theirs.pk), post_data()).status_code == 404
    theirs.refresh_from_db()
    assert theirs.name_en == "Theirs"


def test_outsiders_cannot_open_the_form(client: Client, marc: Any, household: Any) -> None:
    client.force_login(marc)
    assert client.get(url("create", household)).status_code == 404


def test_the_recipe_limit_is_reported(
    client: Client, ana: Any, household: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("recipes.validation.MAX_RECIPES", 1)
    make(ana, household, "First")
    client.force_login(ana)
    page = client.post(url("create", household), post_data()).content.decode()
    assert "as many recipes as are allowed" in page


def test_buttons_to_write_edit_and_copy_are_offered(
    client: Client, ana: Any, household: Any
) -> None:
    mine = make(ana, household)
    client.force_login(ana)
    assert url("create", household) in client.get(url("list", household)).content.decode()
    assert (
        url("edit", household, recipe_id=mine.pk)
        in client.get(url("detail", household, recipe_id=mine.pk)).content.decode()
    )


def test_copying_leads_to_the_edit_page(client: Client, ana: Any, household: Any) -> None:
    source = catalog_recipe()
    client.force_login(ana)
    response = client.post(url("copy", household, recipe_id=source.pk))
    copy = Recipe.objects.get(household=household)
    assert response["Location"] == url("edit", household, recipe_id=copy.pk)


# --- Creating a custom ingredient from the recipe form ---------------------------------------


def custom_url(household: Any, next_url: str = "") -> str:
    base = reverse("inventory:food_new", kwargs={"household_id": household.pk})
    return f"{base}?next={next_url}" if next_url else base


def test_after_creating_an_ingredient_you_go_back_to_the_safe_next_page(
    client: Client, ana: Any, household: Any
) -> None:
    client.force_login(ana)
    target = url("create", household)
    response = client.post(
        custom_url(household, target),
        {"name": "Zaatar", "measure_type": "weight", "default_location": "pantry"},
    )
    assert response["Location"] == target


@pytest.mark.parametrize(
    "evil", ["https://evil.example/", "//evil.example/", "/h/other/recipes/", "javascript:1"]
)
def test_an_unsafe_next_is_ignored(client: Client, ana: Any, household: Any, evil: str) -> None:
    client.force_login(ana)
    response = client.post(
        custom_url(household, evil),
        {"name": "Zaatar", "measure_type": "weight", "default_location": "pantry"},
    )
    assert "evil" not in response["Location"] and "add" in response["Location"]


def test_the_recipe_page_for_a_missing_custom_decimal_form_data_is_not_a_crash(
    client: Client, ana: Any, household: Any
) -> None:
    client.force_login(ana)
    data = post_data(**{"ing-TOTAL_FORMS": "abc"})
    assert client.post(url("create", household), data).status_code in (200, 400)


def test_the_more_rows_link_adds_spare_rows(client: Client, ana: Any, household: Any) -> None:
    recipe = make(ana, household)
    client.force_login(ana)
    base = url("edit", household, recipe_id=recipe.pk)
    few = client.get(base).content.decode().count('class="recipe-row"')
    more = client.get(base + "?more=1").content.decode().count('class="recipe-row"')
    assert more > few


def test_creating_an_ingredient_from_a_recipe_says_so_and_goes_back_to_the_recipe(
    client: Client, ana: Any, household: Any
) -> None:
    client.force_login(ana)
    target = url("create", household)
    page = client.get(custom_url(household, target)).content.decode()
    assert "Create food" in page and "Create and add to stock" not in page
    assert f'<a href="{target}"><span aria-hidden="true">‹</span> Your recipe</a>' in page
    plain = client.get(custom_url(household)).content.decode()
    assert "Create and add to stock" in plain and "</span> Add to stock</a>" in plain


# --- What a recipe makes ---


def test_the_form_asks_what_the_recipe_makes_and_leaving_it_empty_is_fine(
    client: Client, ana: Any, household: Any
) -> None:
    client.force_login(ana)
    page = client.get(url("create", household)).content.decode()
    assert 'name="output_food"' in page and 'name="output_amount"' in page
    client.post(url("create", household), post_data())
    recipe = Recipe.objects.get(household=household, name_en="Crumble")
    assert recipe.output_food.name_en == "Crumble" and recipe.output_amount == 4


def test_a_chosen_output_food_and_amount_are_saved_and_shown_again_when_editing(
    client: Client, ana: Any, household: Any, flour: Any
) -> None:
    client.force_login(ana)
    client.post(
        url("create", household),
        post_data(output_food="Wheat flour", output_amount="600"),
    )
    recipe = Recipe.objects.get(household=household, name_en="Crumble")
    assert (recipe.output_food, recipe.output_amount) == (flour, 600)
    page = client.get(url("edit", household, recipe_id=recipe.pk)).content.decode()
    assert 'value="Wheat flour"' in page and 'value="600"' in page


def test_a_bad_output_keeps_what_was_typed_and_says_what_is_wrong(
    client: Client, ana: Any, household: Any
) -> None:
    client.force_login(ana)
    response = client.post(
        url("create", household), post_data(output_food="Salt", output_amount="1")
    )
    page = response.content.decode()
    assert response.status_code == 200 and "cannot be made" in page
    assert not Recipe.objects.filter(household=household).exists()
