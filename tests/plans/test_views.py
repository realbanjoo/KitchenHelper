"""Tests for the plan pages: the list, adding, changing, removing and finishing items."""

import re
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client
from django.urls import reverse

from inventory import services as inventory_services
from plans.models import Kind, PlanEntry, Status
from recipes import services as recipe_services
from recipes.models import Recipe
from recipes.services import IngredientInput, RecipeInput, ToolInput
from tests.helpers import app_urls, planned_cook

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

D = Decimal


url = app_urls("plans")


@pytest.fixture
def bread(ana: Any, household: Any, flour: Any, pan: Any) -> Recipe:
    data = RecipeInput(
        "Pain de campagne",
        4,
        None,
        None,
        3,
        (IngredientInput("Wheat flour", D(300)),),
        (),
        (ToolInput("Pan", True),),
    )
    return recipe_services.create_recipe(actor=ana, household=household, data=data)


def planned(household: Any, recipe: Recipe | None, **fields: Any) -> PlanEntry:
    values: dict[str, Any] = {
        "household": household,
        "kind": Kind.COOK,
        "recipe": recipe,
        "title": recipe.name_en if recipe else "Pizza",
        "servings": 4,
    }
    values.update(fields)
    return PlanEntry.objects.create(**values)


# --- The plan page ---------------------------------------------------------------------------


def test_the_plan_needs_a_sign_in_and_membership(client: Client, marc: Any, household: Any) -> None:
    assert client.get(url("plan", household)).status_code == 302
    client.force_login(marc)
    assert client.get(url("plan", household)).status_code == 404


def test_an_empty_plan_explains_itself_and_offers_the_next_step(
    client: Client, ana: Any, household: Any
) -> None:
    client.force_login(ana)
    page = client.get(url("plan", household)).content.decode()
    assert "Nothing planned yet" in page and url("add", household) in page
    assert 'class="tabs"' in page and re.search(
        r'aria-current="page">(<span class="tab-icon">.*?</span>)?Plan</a>', page, re.S
    )


def test_planned_items_show_in_the_order_added_with_what_is_short_and_missing(
    client: Client, ana: Any, household: Any, bread: Recipe
) -> None:
    planned(household, bread, servings=8)
    planned_cook(household, "Pizza")
    client.force_login(ana)
    page = client.get(url("plan", household)).content.decode()
    assert page.index("Pain de campagne") < page.index("Pizza")
    assert "8 portions" in page and "Short:" in page and "600 g" in page
    assert "Missing tool: Pan" in page
    assert "See what to buy" in page and "/groceries/" in page


def test_a_long_shortage_names_the_first_two_foods_and_folds_the_rest(
    client: Client, ana: Any, household: Any, flour: Any, milk: Any, onion: Any
) -> None:
    lines = tuple(IngredientInput(name, D(5)) for name in ("Wheat flour", "Milk", "Onion"))
    data = RecipeInput("Onion tart", 4, None, None, None, lines, (), ())
    recipe = recipe_services.create_recipe(actor=ana, household=household, data=data)
    planned(household, recipe)
    client.force_login(ana)
    page = client.get(url("plan", household)).content.decode()
    shown, folded = page.split('<details class="short-list">')
    row = shown[shown.rindex("Short:") :]
    assert "Wheat flour" in row and "Milk" in row and "Onion" not in row
    assert "Show 1 more" in folded and "Onion" in folded


def test_an_item_that_is_covered_says_so(
    client: Client, ana: Any, household: Any, bread: Recipe, flour: Any, pan: Any
) -> None:
    inventory_services.add_stock(
        actor=ana,
        household=household,
        food=flour,
        amount=D(500),
        level=None,
        location="pantry",
        expiry_date=None,
    )
    planned(household, bread, servings=4)
    client.force_login(ana)
    page = client.get(url("plan", household)).content.decode()
    assert "Short:" not in page and "Covered by your stock" in page


def test_a_plan_item_offers_to_cook_it_and_nothing_to_finish_by_hand(
    client: Client, ana: Any, household: Any, bread: Recipe
) -> None:
    cook = planned(household, bread)
    client.force_login(ana)
    page = client.get(url("plan", household)).content.decode()
    assert url("cook", household, entry_id=cook.pk) in page
    assert "/done/" not in page and "/eat/" not in page


def test_recently_done_items_are_listed_apart_and_cannot_be_cooked_again(
    client: Client, ana: Any, household: Any, bread: Recipe
) -> None:
    from django.utils import timezone

    old = planned(household, bread, status=Status.DONE, done_at=timezone.now())
    client.force_login(ana)
    page = client.get(url("plan", household)).content.decode()
    assert "Recently done" in page and "Pain de campagne" in page
    assert url("cook", household, entry_id=old.pk) not in page


def test_the_plan_page_uses_a_fixed_number_of_queries(
    client: Client, ana: Any, household: Any, bread: Recipe, django_assert_max_num_queries: Any
) -> None:
    for _ in range(12):
        planned(household, bread)
    client.force_login(ana)
    client.get(url("plan", household))  # warm caches and sessions
    with django_assert_max_num_queries(22):
        client.get(url("plan", household))


# --- Adding ----------------------------------------------------------------------------------


def test_adding_starts_by_choosing_what_to_plan(client: Client, ana: Any, household: Any) -> None:
    client.force_login(ana)
    page = client.get(url("add", household)).content.decode()
    for kind in ("cook", "prep"):
        assert f"?kind={kind}" in page
    assert "?kind=stock" not in page  # eating a dish is using it in stock, not a plan item
    assert "?kind=buy" not in page  # nobody plans a purchase: shopping is recorded on the list
    assert re.search(r'<p class="crumb"><a href="[^"]*/plan/">', page)


def test_the_cook_form_suggests_recipe_names_and_takes_the_recipes_portions(
    client: Client, ana: Any, household: Any, bread: Recipe
) -> None:
    client.force_login(ana)
    page = client.get(url("add", household) + f"?kind=cook&recipe={bread.pk}").content.decode()
    assert '<datalist id="recipe-names">' in page and "Pain de campagne" in page
    assert 'value="Pain de campagne"' in page and 'value="4"' in page


def test_adding_a_cooked_recipe_saves_it_and_goes_back_to_the_plan(
    client: Client, ana: Any, household: Any, bread: Recipe
) -> None:
    client.force_login(ana)
    response = client.post(
        url("add", household) + "?kind=cook",
        {"recipe_name": "pain de campagne", "servings": "6", "note": "for friends"},
    )
    item = PlanEntry.objects.get(household=household)
    assert response["Location"] == url("plan", household)
    assert (item.kind, item.servings, item.note, item.recipe) == (
        Kind.COOK,
        6,
        "for friends",
        bread,
    )


def test_a_mistake_keeps_what_was_typed(client: Client, ana: Any, household: Any) -> None:
    client.force_login(ana)
    response = client.post(
        url("add", household) + "?kind=cook", {"recipe_name": "Unknown thing", "servings": "6"}
    )
    page = response.content.decode()
    assert response.status_code == 200 and "Unknown thing" in page and 'value="6"' in page
    assert not PlanEntry.objects.exists()


@pytest.mark.parametrize("servings", ["0", "101", "x", ""])
def test_unusable_portions_give_a_form_error(
    client: Client, ana: Any, household: Any, bread: Recipe, servings: str
) -> None:
    client.force_login(ana)
    response = client.post(
        url("add", household) + "?kind=cook",
        {"recipe_name": "Pain de campagne", "servings": servings},
    )
    assert response.status_code == 200 and not PlanEntry.objects.exists()


def test_there_is_no_buy_kind_to_plan(client: Client, ana: Any, household: Any) -> None:
    client.force_login(ana)
    page = client.get(url("add", household) + "?kind=buy").content.decode()
    assert "?kind=cook" in page and 'name="food_name"' not in page  # back to the choice
    response = client.post(
        url("add", household) + "?kind=buy", {"food_name": "Wheat flour", "quantity": "500"}
    )
    assert response["Location"] == url("add", household)
    assert not PlanEntry.objects.exists()


def test_an_unknown_kind_goes_back_to_the_chooser(client: Client, ana: Any, household: Any) -> None:
    client.force_login(ana)
    assert client.get(url("add", household) + "?kind=out").status_code == 200
    assert "?kind=cook" in client.get(url("add", household) + "?kind=out").content.decode()


def test_the_full_plan_is_reported(
    client: Client, ana: Any, household: Any, bread: Recipe, monkeypatch: pytest.MonkeyPatch
) -> None:
    from plans import services

    monkeypatch.setattr(services, "MAX_PLANNED", 1)
    planned(household, bread)
    client.force_login(ana)
    page = client.post(
        url("add", household) + "?kind=cook", {"recipe_name": "Pain de campagne", "servings": "2"}
    ).content.decode()
    assert "Your plan is full" in page


def test_outsiders_cannot_add(client: Client, marc: Any, household: Any) -> None:
    client.force_login(marc)
    assert (
        client.post(
            url("add", household) + "?kind=cook", {"recipe_name": "x", "servings": "1"}
        ).status_code
        == 404
    )


# --- Changing, removing, finishing -----------------------------------------------------------


def test_editing_shows_the_saved_values_and_saves_the_change(
    client: Client, ana: Any, household: Any, bread: Recipe
) -> None:
    item = planned(household, bread, servings=4)
    client.force_login(ana)
    page = client.get(url("edit", household, entry_id=item.pk)).content.decode()
    assert 'value="Pain de campagne"' in page and 'value="4"' in page
    assert re.search(r'<p class="crumb"><a href="[^"]*/plan/">', page)
    response = client.post(
        url("edit", household, entry_id=item.pk),
        {"recipe_name": "Pain de campagne", "servings": "8", "note": ""},
    )
    item.refresh_from_db()
    assert response["Location"] == url("plan", household) and item.servings == 8


def test_a_done_item_cannot_be_edited(
    client: Client, ana: Any, household: Any, bread: Recipe
) -> None:
    from django.utils import timezone

    item = planned(household, bread, status=Status.DONE, done_at=timezone.now())
    client.force_login(ana)
    assert client.get(url("edit", household, entry_id=item.pk)).status_code == 404


def test_another_households_item_is_a_404_everywhere(
    client: Client, ana: Any, household: Any, other_household: Any, bread: Recipe
) -> None:
    theirs = planned_cook(other_household, "Theirs")
    client.force_login(ana)
    for name in ("edit", "delete"):
        assert client.get(url(name, household, entry_id=theirs.pk)).status_code == 404
    assert client.post(url("delete", household, entry_id=theirs.pk)).status_code == 404
    assert PlanEntry.objects.filter(pk=theirs.pk).exists()


def test_removing_asks_first_and_then_removes(
    client: Client, ana: Any, household: Any, bread: Recipe
) -> None:
    item = planned(household, bread)
    client.force_login(ana)
    page = client.get(url("delete", household, entry_id=item.pk)).content.decode()
    assert "Remove" in page and PlanEntry.objects.filter(pk=item.pk).exists()
    response = client.post(url("delete", household, entry_id=item.pk))
    assert response["Location"] == url("plan", household)
    assert not PlanEntry.objects.filter(pk=item.pk).exists()


def test_the_recipe_page_offers_to_plan_it(
    client: Client, ana: Any, household: Any, bread: Recipe
) -> None:
    client.force_login(ana)
    page = client.get(
        reverse("recipes:detail", kwargs={"household_id": household.pk, "recipe_id": bread.pk})
    ).content.decode()
    assert (
        f"{url('add', household)}?kind=cook&amp;recipe={bread.pk}" in page and "Plan this" in page
    )


def test_an_item_covered_by_another_items_output_says_so(
    client: Client, ana: Any, household: Any, flour: Any
) -> None:
    from catalog.models import Food
    from recipes import services as recipe_services
    from recipes.services import IngredientInput, RecipeInput

    Food.objects.create(
        key="cooked_rice", name_en="Cooked rice", name_fr="Riz cuit", measure_type="weight",
        unit="g", default_location="fridge",
    )  # fmt: skip
    batch = recipe_services.create_recipe(
        actor=ana,
        household=household,
        data=RecipeInput(
            "Rice batch", 4, None, None, None, (IngredientInput("Wheat flour", D(10)),), (), (),
            output_food="Cooked rice", output_amount=D(600),
        ),
    )  # fmt: skip
    bowl = recipe_services.create_recipe(
        actor=ana,
        household=household,
        data=RecipeInput(
            "Rice bowl", 1, None, None, None, (IngredientInput("Cooked rice", D(150)),), (), ()
        ),
    )
    planned(household, bowl, servings=1)
    planned(household, batch, kind=Kind.PREP, servings=4)
    client.force_login(ana)
    page = client.get(url("plan", household)).content.decode()
    assert "Cooked rice: 150 g from your plan (Rice batch)" in page
    assert "Covered by your stock and your plan" in page


def test_the_kind_can_come_in_the_posted_fields_for_a_replayed_add(
    client: Client, ana: Any, household: Any, bread: Any
) -> None:
    """A change saved offline is sent to the bare address: the kind travels in the body."""
    client.force_login(ana)
    response = client.post(
        url("add", household), {"kind": "cook", "recipe_name": "Pain de campagne", "servings": "4"}
    )
    assert response.status_code == 302
    assert PlanEntry.objects.filter(household=household, kind="cook").count() == 1


def test_a_replayed_add_without_a_kind_is_refused_with_a_message(
    client: Client, ana: Any, household: Any
) -> None:
    client.force_login(ana)
    response = client.post(
        url("add", household), {"recipe_name": "x", "servings": "2"}, follow=True
    )
    assert "Choose what to plan first." in response.content.decode()
    assert PlanEntry.objects.count() == 0


def test_removing_a_planned_recipe_says_what_changes_and_offers_to_add_it_back(
    client: Client, ana: Any, household: Any, bread: Recipe
) -> None:
    entry = planned(household, bread)
    client.force_login(ana)
    confirm = client.get(url("delete", household, entry_id=entry.pk)).content.decode()
    assert "groceries list will no longer include" in confirm
    done = client.post(url("delete", household, entry_id=entry.pk), follow=True).content.decode()
    assert "Removed from the plan." in done
    assert f"recipe={bread.pk}" in done and ">Add it back<" in done


# --- The table and its filter panel ----------------------------------------------------------


def titles(page: str) -> list[str]:
    return re.findall(r'<span class="stock-name">(?:<img[^>]*>)?([^<]*)</span>', page)


def test_the_plan_is_a_table_grouped_by_kind_with_a_filter_panel(
    client: Client, ana: Any, household: Any, bread: Recipe
) -> None:
    planned(household, bread)
    planned(household, bread, kind=Kind.PREP, title="Batch rice")
    client.force_login(ana)
    page = client.get(url("plan", household)).content.decode()
    assert '<table class="stock-table plan-table"' in page and 'id="stock-filters"' in page
    assert titles(page) == ["Pain de campagne", "Batch rice"]
    assert "2 of 2 items" in page and "?item=" not in page and 'id="plan-pane"' not in page


def test_plan_filters_search_and_sort_come_from_the_address(
    client: Client, ana: Any, household: Any, bread: Recipe
) -> None:
    planned(household, bread, title="Zucchini bake")
    planned(household, bread, kind=Kind.PREP, title="Apple prep")
    client.force_login(ana)
    base = url("plan", household)
    only_prep = client.get(base + "?kind=prep").content.decode()
    assert titles(only_prep) == ["Apple prep"] and "1 of 2 items" in only_prep
    by_name = client.get(base + "?group=none&sort=name").content.decode()
    assert titles(by_name) == ["Apple prep", "Zucchini bake"]
    assert titles(client.get(base + "?q=zucc").content.decode()) == ["Zucchini bake"]
    nothing = client.get(base + "?q=nothing").content.decode()
    assert "Nothing matches these filters." in nothing and "Clear filters" in nothing


def test_the_plan_table_never_shows_another_households_items(
    client: Client, ana: Any, household: Any, other_household: Any, bread: Recipe
) -> None:
    planned(other_household, None, title="Foreign dish")
    client.force_login(ana)
    assert "Foreign dish" not in client.get(url("plan", household)).content.decode()
