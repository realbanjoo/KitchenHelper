"""Tests for the cook and eat pages: pre-filled, editable, and only applied on confirmation."""

import re
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from django.conf import settings
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from catalog.measures import Level
from inventory import services as inventory_services
from inventory.models import StockItem
from plans.models import Kind, PlanEntry, Status
from recipes import services as recipe_services
from recipes.models import Recipe
from recipes.services import IngredientInput, RecipeInput

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

D = Decimal
TODAY = date(2026, 12, 1)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(timezone, "localdate", lambda *a, **k: TODAY)


def url(name: str, household: Any, entry: Any) -> str:
    return reverse(f"plans:{name}", kwargs={"household_id": household.pk, "entry_id": entry.pk})


def plan_url(household: Any) -> str:
    return reverse("plans:plan", kwargs={"household_id": household.pk})


@pytest.fixture
def pancakes(ana: Any, household: Any, flour: Any, milk: Any, salt: Any) -> Recipe:
    data = RecipeInput(
        "Pancakes",
        4,
        None,
        None,
        3,
        (
            IngredientInput("Wheat flour", D(200)),
            IngredientInput("Milk", D(500)),
            IngredientInput("Salt", None),
        ),
        (),
        (),
    )
    return recipe_services.create_recipe(actor=ana, household=household, data=data)


def planned(household: Any, recipe: Recipe, kind: str = Kind.COOK, servings: int = 4) -> PlanEntry:
    return PlanEntry.objects.create(
        household=household, kind=kind, recipe=recipe, title=recipe.name_en, servings=servings
    )


def put(actor: Any, household: Any, ingredient: Any, amount: str) -> None:
    inventory_services.add_stock(
        actor=actor,
        household=household,
        food=ingredient,
        amount=D(amount),
        level=None,
        location="pantry",
        expiry_date=date(2027, 1, 1),
    )


def ids(recipe: Recipe) -> dict[str, int]:
    return {line.food.name_en: line.pk for line in recipe.ingredients.select_related("food")}


def total(household: Any, ingredient: Any) -> Decimal:
    rows = StockItem.objects.filter(household=household, food=ingredient)
    return sum((row.amount or D(0) for row in rows), D(0))


def signature(recipe: Recipe) -> str:
    """What the form sends back to prove it was built from the recipe as it is now."""
    return ",".join(str(line.pk) for line in recipe.ingredients.order_by("position"))


def post_data(recipe: Recipe, **overrides: str) -> dict[str, str]:
    line = ids(recipe)
    data = {
        "servings_cooked": "4",
        "lines": signature(recipe),
        f"amount_{line['Wheat flour']}": "200",
        f"amount_{line['Milk']}": "500",
    }
    data.update(overrides)
    return data


# --- The page --------------------------------------------------------------------------------


def test_the_page_is_pre_filled_from_the_recipe_and_shows_what_stock_holds(
    client: Client, ana: Any, household: Any, pancakes: Recipe, flour: Any
) -> None:
    put(ana, household, flour, "300")
    entry = planned(household, pancakes, servings=8)
    client.force_login(ana)
    page = client.get(url("cook", household, entry)).content.decode()
    line = ids(pancakes)
    assert f'name="amount_{line["Wheat flour"]}"' in page and 'value="400"' in page
    assert 'value="1000"' in page and "In stock: 300 g" in page and "In stock: 0 ml" in page
    assert f'name="level_{line["Salt"]}"' in page and "One level lower" in page
    assert re.search(r'<p class="crumb"><a href="[^"]*/plan/">', page)
    assert "Mark as cooked" in page and page.count('class="button"') == 0


def test_changing_the_portions_cooked_rescales_the_amounts(
    client: Client, ana: Any, household: Any, pancakes: Recipe
) -> None:
    entry = planned(household, pancakes, servings=4)
    client.force_login(ana)
    page = client.get(url("cook", household, entry) + "?servings=2").content.decode()
    assert 'value="100"' in page and 'name="servings_cooked" value="2"' in page
    bad = client.get(url("cook", household, entry) + "?servings=banana").content.decode()
    assert 'value="200"' in bad


def test_a_meal_prep_suggests_storing_every_portion_a_plain_cook_none(
    client: Client, ana: Any, household: Any, pancakes: Recipe
) -> None:
    client.force_login(ana)
    prep = planned(household, pancakes, kind=Kind.PREP, servings=8)
    page = client.get(url("cook", household, prep)).content.decode()
    assert 'name="stored_amount_0"' in page and 'value="8"' in page
    assert f'value="{TODAY + timedelta(days=3)}"' in page
    plain = client.get(url("cook", household, planned(household, pancakes))).content.decode()
    assert re.search(
        r'name="stored_amount_0"[^>]*value="0"|value="0"[^>]*name="stored_amount_0"', plain
    )


def test_the_page_uses_a_fixed_number_of_queries(
    client: Client, ana: Any, household: Any, pancakes: Recipe, django_assert_max_num_queries: Any
) -> None:
    entry = planned(household, pancakes)
    client.force_login(ana)
    client.get(url("cook", household, entry))
    with django_assert_max_num_queries(20):
        client.get(url("cook", household, entry))


# --- Confirming ------------------------------------------------------------------------------


def test_confirming_the_suggestion_subtracts_the_recipe_and_finishes_the_item(
    client: Client, ana: Any, household: Any, pancakes: Recipe, flour: Any, milk: Any
) -> None:
    put(ana, household, flour, "800")
    put(ana, household, milk, "2000")
    entry = planned(household, pancakes)
    client.force_login(ana)
    response = client.post(url("cook", household, entry), post_data(pancakes), follow=True)
    assert (total(household, flour), total(household, milk)) == (D(600), D(1500))
    entry.refresh_from_db()
    assert entry.status == Status.DONE
    page = response.content.decode()
    assert "Wheat flour 200 g" in page and "Milk 500 ml" in page


def test_the_cook_can_edit_an_amount_and_skip_a_line(
    client: Client, ana: Any, household: Any, pancakes: Recipe, flour: Any, milk: Any
) -> None:
    put(ana, household, flour, "800")
    put(ana, household, milk, "2000")
    line = ids(pancakes)
    entry = planned(household, pancakes)
    client.force_login(ana)
    client.post(
        url("cook", household, entry),
        post_data(
            pancakes, **{f"amount_{line['Wheat flour']}": "150", f"amount_{line['Milk']}": ""}
        ),
    )
    assert (total(household, flour), total(household, milk)) == (D(650), D(2000))


def test_a_decimal_comma_is_accepted_in_french(
    client: Client, ana: Any, household: Any, pancakes: Recipe, flour: Any
) -> None:
    put(ana, household, flour, "800")
    line = ids(pancakes)
    entry = planned(household, pancakes)
    client.force_login(ana)
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = "fr"
    client.post(
        url("cook", household, entry),
        post_data(pancakes, **{f"amount_{line['Wheat flour']}": "1,5"}),
    )
    assert total(household, flour) == D("798.5")


def test_short_stock_never_blocks_and_the_message_says_what_was_missing(
    client: Client, ana: Any, household: Any, pancakes: Recipe, flour: Any
) -> None:
    put(ana, household, flour, "100")
    entry = planned(household, pancakes)
    client.force_login(ana)
    page = client.post(
        url("cook", household, entry), post_data(pancakes), follow=True
    ).content.decode()
    entry.refresh_from_db()
    assert entry.status == Status.DONE and total(household, flour) == D(0)
    assert "Not in stock" in page and "Wheat flour 100 g" in page


def test_level_extra_and_stored_rows_are_applied(
    client: Client, ana: Any, household: Any, pancakes: Recipe, salt: Any
) -> None:
    inventory_services.add_stock(
        actor=ana,
        household=household,
        food=salt,
        amount=None,
        level=Level.FULL,
        location="pantry",
        expiry_date=None,
    )
    leftovers = inventory_services.add_dish(
        actor=ana,
        household=household,
        name="Rice",
        portions=D(3),
        location="fridge",
        expiry_date=None,
    )
    entry = planned(household, pancakes, kind=Kind.PREP, servings=8)
    client.force_login(ana)
    data = post_data(
        pancakes,
        servings_cooked="8",
        **{
            f"level_{ids(pancakes)['Salt']}": "on",
            "extra_item_0": str(leftovers.pk),
            "extra_amount_0": "1",
            "stored_amount_0": "5",
            "stored_location_0": "fridge",
            "stored_expiry_0": "2026-12-04",
            "stored_amount_1": "3",
            "stored_location_1": "freezer",
            "stored_expiry_1": "2027-03-01",
        },
    )
    client.post(url("cook", household, entry), data)
    assert StockItem.objects.get(household=household, food=salt).level == Level.A_LOT
    leftovers.refresh_from_db()
    assert leftovers.amount == D(2)
    stored = dict(
        StockItem.objects.filter(source_recipe=pancakes).values_list("location", "amount")
    )
    assert stored == {"fridge": D(5), "freezer": D(3)}
    assert StockItem.objects.filter(household=household, food__measure_type="portions").count() == 3


def test_a_mistake_keeps_what_was_typed_and_changes_nothing(
    client: Client, ana: Any, household: Any, pancakes: Recipe, flour: Any
) -> None:
    put(ana, household, flour, "800")
    entry = planned(household, pancakes, kind=Kind.PREP)
    client.force_login(ana)
    data = post_data(pancakes, stored_amount_0="4", stored_location_0="attic")
    response = client.post(url("cook", household, entry), data)
    page = response.content.decode()
    assert response.status_code == 200 and 'value="4"' in page
    assert total(household, flour) == D(800)
    entry.refresh_from_db()
    assert entry.status == Status.PLANNED


def test_an_extra_line_without_an_amount_is_a_form_error(
    client: Client, ana: Any, household: Any, pancakes: Recipe
) -> None:
    dish = inventory_services.add_dish(
        actor=ana,
        household=household,
        name="Rice",
        portions=D(3),
        location="fridge",
        expiry_date=None,
    )
    entry = planned(household, pancakes)
    client.force_login(ana)
    response = client.post(
        url("cook", household, entry), post_data(pancakes, extra_item_0=str(dish.pk))
    )
    assert response.status_code == 200 and "Give an amount" in response.content.decode()


def test_cooking_twice_is_refused_and_takes_nothing_the_second_time(
    client: Client, ana: Any, household: Any, pancakes: Recipe, flour: Any
) -> None:
    put(ana, household, flour, "800")
    entry = planned(household, pancakes)
    client.force_login(ana)
    client.post(url("cook", household, entry), post_data(pancakes))
    again = client.get(url("cook", household, entry), follow=True)
    assert again.redirect_chain[-1][0] == plan_url(household)
    assert "already done" in again.content.decode()
    client.post(url("cook", household, entry), post_data(pancakes))
    assert total(household, flour) == D(600)


def test_only_members_can_cook_and_only_their_own_items(
    client: Client, ana: Any, marc: Any, household: Any, other_household: Any, pancakes: Recipe
) -> None:
    mine = planned(household, pancakes)
    theirs = PlanEntry.objects.create(
        household=other_household, kind=Kind.COOK, recipe=pancakes, title="x", servings=2
    )
    client.force_login(marc)
    assert client.get(url("cook", household, mine)).status_code == 404
    client.force_login(ana)
    assert client.get(url("cook", household, theirs)).status_code == 404


def test_a_removed_recipe_or_a_wrong_kind_goes_back_to_the_plan_with_a_message(
    client: Client, ana: Any, household: Any, pancakes: Recipe
) -> None:
    orphan = planned(household, pancakes)
    bought = PlanEntry.objects.create(
        household=household, kind=Kind.BOUGHT, title="Pizza", servings=1
    )
    pancakes.delete()
    client.force_login(ana)
    for entry in (orphan, bought):
        response = client.get(url("cook", household, entry), follow=True)
        assert response.redirect_chain[-1][0] == plan_url(household)
        assert (
            "cannot be cooked" in response.content.decode()
            or "Only a recipe" in response.content.decode()
        )


# --- Eating from stock -----------------------------------------------------------------------


@pytest.fixture
def lasagne(ana: Any, household: Any) -> StockItem:
    return inventory_services.add_dish(
        actor=ana,
        household=household,
        name="Lasagne",
        portions=D(4),
        location="fridge",
        expiry_date=date(2027, 1, 1),
    )


def stock_entry(household: Any, line: StockItem, servings: int = 2) -> PlanEntry:
    return PlanEntry.objects.create(
        household=household, kind=Kind.STOCK, stock_item=line, title="Lasagne", servings=servings
    )


def test_the_eat_page_offers_the_planned_portions_and_eating_uses_them(
    client: Client, ana: Any, household: Any, lasagne: StockItem
) -> None:
    entry = stock_entry(household, lasagne, 2)
    client.force_login(ana)
    page = client.get(url("eat", household, entry)).content.decode()
    assert "Lasagne" in page and 'value="2"' in page and "Mark as eaten" in page
    assert re.search(r'<p class="crumb"><a href="[^"]*/plan/">', page)
    client.post(url("eat", household, entry), {"portions": "3"})
    lasagne.refresh_from_db()
    entry.refresh_from_db()
    assert lasagne.amount == D(1) and entry.status == Status.DONE


def test_eating_more_than_is_left_takes_what_is_left_and_says_so(
    client: Client, ana: Any, household: Any, lasagne: StockItem
) -> None:
    entry = stock_entry(household, lasagne, 2)
    client.force_login(ana)
    page = client.post(
        url("eat", household, entry), {"portions": "9"}, follow=True
    ).content.decode()
    assert not StockItem.objects.filter(pk=lasagne.pk).exists()
    assert "Not in stock" in page


@pytest.mark.parametrize("portions", ["0", "-1", "x", ""])
def test_unusable_portions_keep_the_form_open(
    client: Client, ana: Any, household: Any, lasagne: StockItem, portions: str
) -> None:
    entry = stock_entry(household, lasagne)
    client.force_login(ana)
    response = client.post(url("eat", household, entry), {"portions": portions})
    assert response.status_code == 200
    lasagne.refresh_from_db()
    assert lasagne.amount == D(4)


def test_eating_is_for_stock_items_of_this_household_only(
    client: Client, ana: Any, household: Any, other_household: Any, pancakes: Recipe
) -> None:
    cook_entry = planned(household, pancakes)
    theirs = PlanEntry.objects.create(
        household=other_household, kind=Kind.BOUGHT, title="x", servings=1
    )
    client.force_login(ana)
    assert client.get(url("eat", household, theirs)).status_code == 404
    response = client.get(url("eat", household, cook_entry), follow=True)
    assert response.redirect_chain[-1][0] == plan_url(household)


def test_a_recipe_edited_while_the_form_was_open_is_not_cooked_from_stale_fields(
    client: Client, ana: Any, household: Any, pancakes: Recipe, flour: Any
) -> None:
    put(ana, household, flour, "800")
    entry = planned(household, pancakes)
    client.force_login(ana)
    stale = post_data(pancakes)
    data = RecipeInput(
        "Pancakes",
        4,
        None,
        None,
        3,
        (IngredientInput("Wheat flour", D(250)), IngredientInput("Milk", D(500))),
        (),
        (),
    )
    recipe_services.update_recipe(actor=ana, household=household, recipe=pancakes, data=data)
    response = client.post(url("cook", household, entry), stale, follow=True)
    assert response.redirect_chain[-1][0].startswith(url("cook", household, entry))
    assert "recipe changed" in response.content.decode()
    entry.refresh_from_db()
    assert entry.status == Status.PLANNED and total(household, flour) == D(800)


def test_a_post_without_the_line_signature_is_treated_as_stale(
    client: Client, ana: Any, household: Any, pancakes: Recipe, flour: Any
) -> None:
    put(ana, household, flour, "800")
    entry = planned(household, pancakes)
    client.force_login(ana)
    data = post_data(pancakes)
    del data["lines"]
    client.post(url("cook", household, entry), data)
    entry.refresh_from_db()
    assert entry.status == Status.PLANNED and total(household, flour) == D(800)


def test_the_form_carries_the_line_signature(
    client: Client, ana: Any, household: Any, pancakes: Recipe
) -> None:
    client.force_login(ana)
    page = client.get(url("cook", household, planned(household, pancakes))).content.decode()
    assert f'name="lines" value="{signature(pancakes)}"' in page


def test_eating_something_already_done_goes_back_with_a_message(
    client: Client, ana: Any, household: Any, lasagne: StockItem
) -> None:
    entry = stock_entry(household, lasagne)
    client.force_login(ana)
    client.post(url("eat", household, entry), {"portions": "1"})
    again = client.get(url("eat", household, entry), follow=True)
    assert again.redirect_chain[-1][0] == plan_url(household)
    assert "already done" in again.content.decode()


# --- One form: changing the portions recalculates without losing what was typed ---------------


def test_changing_the_portions_and_saving_recalculates_instead_of_cooking(
    client: Client, ana: Any, household: Any, pancakes: Recipe, flour: Any
) -> None:
    put(ana, household, flour, "800")
    entry = planned(household, pancakes)
    client.force_login(ana)
    data = post_data(pancakes, servings_cooked="8", suggested_for="4")
    response = client.post(url("cook", household, entry), data)
    page = response.content.decode()
    entry.refresh_from_db()
    assert response.status_code == 200 and entry.status == Status.PLANNED
    assert total(household, flour) == D(800)
    assert 'value="400"' in page and "Amounts updated for 8 portions" in page
    assert 'name="suggested_for" value="8"' in page


def test_the_update_button_recalculates_and_keeps_the_other_edits(
    client: Client, ana: Any, household: Any, pancakes: Recipe, salt: Any
) -> None:
    dish = inventory_services.add_dish(
        actor=ana,
        household=household,
        name="Rice",
        portions=D(3),
        location="fridge",
        expiry_date=None,
    )
    entry = planned(household, pancakes, kind=Kind.PREP, servings=4)
    client.force_login(ana)
    data = post_data(
        pancakes,
        servings_cooked="6",
        suggested_for="6",
        update="1",
        extra_item_0=str(dish.pk),
        extra_amount_0="2",
        stored_amount_0="4",
        **{f"level_{ids(pancakes)['Salt']}": "on"},
    )
    page = client.post(url("cook", household, entry), data).content.decode()
    assert f'<option value="{dish.pk}" selected>' in page
    assert 'value="2"' in page and "checked" in page
    entry.refresh_from_db()
    assert entry.status == Status.PLANNED


def test_for_a_meal_prep_the_stored_amount_follow_the_portions_unless_the_cook_changed_them(
    client: Client, ana: Any, household: Any, pancakes: Recipe
) -> None:
    entry = planned(household, pancakes, kind=Kind.PREP, servings=4)
    client.force_login(ana)
    follow = post_data(pancakes, servings_cooked="6", suggested_for="4", stored_amount_0="4")
    page = client.post(url("cook", household, entry), follow).content.decode()
    assert re.search(r'name="stored_amount_0"[^>]*value="6"', page)
    edited = post_data(pancakes, servings_cooked="6", suggested_for="4", stored_amount_0="2")
    page = client.post(url("cook", household, entry), edited).content.decode()
    assert re.search(r'name="stored_amount_0"[^>]*value="2"', page)


def test_errors_open_the_hidden_sections_and_a_summary_says_what_to_do(
    client: Client, ana: Any, household: Any, pancakes: Recipe
) -> None:
    dish = inventory_services.add_dish(
        actor=ana,
        household=household,
        name="Rice",
        portions=D(3),
        location="fridge",
        expiry_date=None,
    )
    entry = planned(household, pancakes)
    client.force_login(ana)
    data = post_data(
        pancakes, extra_item_2=str(dish.pk), stored_amount_2="5", stored_location_2="attic"
    )
    page = client.post(url("cook", household, entry), data).content.decode()
    assert "Please fix the highlighted fields" in page
    assert re.search(r'<details class="section other-stock"[^>]* open', page)
    assert re.search(r'<details class="split-rows"[^>]* open', page)


def test_a_stock_line_without_an_amount_and_an_amount_without_a_line_are_both_errors(
    client: Client, ana: Any, household: Any, pancakes: Recipe
) -> None:
    entry = planned(household, pancakes)
    client.force_login(ana)
    page = client.post(
        url("cook", household, entry), post_data(pancakes, extra_amount_1="3")
    ).content.decode()
    assert "Pick a stock line" in page


def test_the_rows_of_the_form_are_told_apart_for_screen_readers(
    client: Client, ana: Any, household: Any, pancakes: Recipe
) -> None:
    client.force_login(ana)
    page = client.get(url("cook", household, planned(household, pancakes))).content.decode()
    assert page.count("<legend") >= 6 and "Other stock 2" in page and "place 3" in page


# --- The plan page and the add form ----------------------------------------------------------


def test_a_planned_dish_that_left_stock_is_explained_and_cannot_be_edited_blind(
    client: Client, ana: Any, household: Any, lasagne: StockItem
) -> None:
    entry = stock_entry(household, lasagne)
    lasagne.delete()
    client.force_login(ana)
    plan = client.get(plan_url(household)).content.decode()
    assert "no longer in your stock" in plan
    edit = client.get(url("edit", household, entry)).content.decode()
    assert '<option value="" selected>' in edit and "—" in edit


def test_plan_this_carries_the_servings_being_viewed(
    client: Client, ana: Any, household: Any, pancakes: Recipe
) -> None:
    client.force_login(ana)
    detail = reverse(
        "recipes:detail", kwargs={"household_id": household.pk, "recipe_id": pancakes.pk}
    )
    page = client.get(detail + "?servings=8").content.decode()
    assert f"recipe={pancakes.pk}&amp;servings=8" in page
    add = client.get(
        plan_url(household) + f"add/?kind=cook&recipe={pancakes.pk}&servings=8"
    ).content.decode()
    assert 'name="servings"' in add and 'value="8"' in add


@pytest.mark.parametrize(
    ("kind", "heading"),
    [
        ("cook", "Cook a recipe"),
        ("prep", "Meal prep session"),
        ("stock", "Eat a prepared dish from stock"),
        ("bought", "A bought meal"),
    ],
)
def test_the_add_form_names_the_kind_that_was_chosen(
    client: Client, ana: Any, household: Any, kind: str, heading: str
) -> None:
    client.force_login(ana)
    page = client.get(plan_url(household) + f"add/?kind={kind}").content.decode()
    assert f"<h1>{heading}</h1>" in page


def test_plan_cards_have_headings_and_buttons_that_name_their_item(
    client: Client, ana: Any, household: Any, pancakes: Recipe
) -> None:
    entry = planned(household, pancakes)
    client.force_login(ana)
    page = client.get(plan_url(household)).content.decode()
    assert '<h2 class="card-title">Pancakes</h2>' in page
    assert 'aria-label="Edit Pancakes"' in page and 'aria-label="Remove Pancakes"' in page
    assert url("cook", household, entry) in page


def test_the_split_rows_and_other_stock_start_closed_and_open_when_used(
    client: Client, ana: Any, household: Any, pancakes: Recipe
) -> None:
    entry = planned(household, pancakes, kind=Kind.PREP)
    client.force_login(ana)
    closed = client.get(url("cook", household, entry)).content.decode()
    assert '<details class="split-rows">' in closed
    assert '<details class="section other-stock">' in closed
    data = post_data(pancakes, stored_amount_1="2", stored_location_1="freezer")
    opened = client.post(
        url("cook", household, entry), {**data, "stored_expiry_1": "not a date"}
    ).content.decode()
    assert re.search(r'<details class="split-rows"[^>]* open', opened)


# --- A recipe that makes a food measured in grams (food-model plan, F2) ----------------------


@pytest.fixture
def rice_batch(ana: Any, household: Any, flour: Any) -> Recipe:
    from catalog.models import Food

    Food.objects.create(
        key="cooked_rice", name_en="Cooked rice", name_fr="Riz cuit", measure_type="weight",
        unit="g", default_location="fridge", default_shelf_life_days=3,
    )  # fmt: skip
    data = RecipeInput(
        "Rice batch", 4, None, None, None, (IngredientInput("Wheat flour", D(200)),), (), (),
        output_food="Cooked rice", output_amount=D(600),
    )  # fmt: skip
    return recipe_services.create_recipe(actor=ana, household=household, data=data)


def test_a_meal_prep_of_a_weight_food_prefills_the_scaled_grams(
    client: Client, ana: Any, household: Any, rice_batch: Recipe
) -> None:
    client.force_login(ana)
    entry = planned(household, rice_batch, kind=Kind.PREP, servings=8)
    page = client.get(url("cook", household, entry)).content.decode()
    assert "Amount (g)" in page and 'value="1200"' in page
    again = client.get(url("cook", household, entry) + "?servings=2").content.decode()
    assert 'value="300"' in again


def test_a_weight_output_is_stored_in_grams_from_the_cook_page(
    client: Client, ana: Any, household: Any, rice_batch: Recipe
) -> None:
    client.force_login(ana)
    entry = planned(household, rice_batch, kind=Kind.PREP, servings=4)
    line = ids(rice_batch)["Wheat flour"]
    data = {
        "servings_cooked": "4",
        "lines": signature(rice_batch),
        f"amount_{line}": "0",
        "stored_amount_0": "450",
        "stored_location_0": "fridge",
    }
    client.post(url("cook", household, entry), data)
    lot = StockItem.objects.get(household=household, food__key="cooked_rice")
    assert (lot.amount, lot.location) == (D(450), "fridge")
