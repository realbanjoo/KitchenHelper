"""History shows catalog ingredient names in the reader's language, whoever logged the event."""

from decimal import Decimal
from typing import Any

import pytest
from django.conf import settings
from django.test import Client
from django.utils import translation

from catalog.measures import MeasureType
from inventory import consume, queries, removal, services
from inventory.models import StockEvent, StockItem
from tests.helpers import app_urls

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

url = app_urls("inventory")


def add(ana: Any, household: Any, ingredient: Any, amount: str = "500") -> Any:
    return services.add_stock(
        actor=ana,
        household=household,
        ingredient=ingredient,
        amount=Decimal(amount),
        level=None,
        location="pantry",
        expiry_date=None,
    )


def names(household: Any, language: str) -> list[str]:
    with translation.override(language):
        return [row.event.display_name for row in queries.history_rows(household)]


def test_an_english_event_reads_in_french_and_the_reverse(
    ana: Any, household: Any, flour: Any
) -> None:
    with translation.override("en"):
        add(ana, household, flour)
    assert names(household, "fr") == [flour.name_fr]
    assert names(household, "en") == [flour.name_en]


def test_a_line_used_up_completely_still_translates(ana: Any, household: Any, flour: Any) -> None:
    item = add(ana, household, flour, "100")
    with translation.override("en"):
        assert removal.use_stock(actor=ana, household=household, item=item, amount=None) is None
    assert StockEvent.objects.filter(item=None).exists()
    assert names(household, "fr")[0] == flour.name_fr


def test_a_discarded_line_translates(ana: Any, household: Any, flour: Any) -> None:
    item = add(ana, household, flour)
    with translation.override("en"):
        removal.discard_stock(actor=ana, household=household, item=item, reason="spoiled")
    assert names(household, "fr")[0] == flour.name_fr


def test_a_moved_and_an_edited_line_translate(ana: Any, household: Any, flour: Any) -> None:
    item = add(ana, household, flour)
    with translation.override("en"):
        removal.move_stock(
            actor=ana,
            household=household,
            item=item,
            location="cellar",
            expiry_date=None,
            portions=Decimal(100),
        )
        services.edit_stock(
            actor=ana,
            household=household,
            item=item,
            amount=Decimal(300),
            level=None,
            location="pantry",
            expiry_date=None,
            note="",
        )
    assert set(names(household, "fr")) == {flour.name_fr}


def test_cooking_consumption_translates(ana: Any, household: Any, flour: Any) -> None:
    add(ana, household, flour, "100")
    with translation.override("en"):
        consume.consume_ingredient(
            actor=ana, household=household, ingredient=flour, amount=Decimal(40)
        )
    assert names(household, "fr")[0] == flour.name_fr


def test_custom_ingredients_and_dishes_keep_the_typed_name(ana: Any, household: Any) -> None:
    custom = services.create_custom_ingredient(
        actor=ana, household=household, name="Tomato sauce", measure_type=MeasureType.WEIGHT
    )
    add(ana, household, custom)
    services.add_dish(
        actor=ana,
        household=household,
        name="Lasagne",
        portions=Decimal(2),
        location="fridge",
        expiry_date=None,
    )
    assert set(names(household, "fr")) == {"Tomato sauce", "Lasagne"}
    assert set(names(household, "en")) == {"Tomato sauce", "Lasagne"}


def test_a_renamed_catalog_entry_shows_its_new_name(ana: Any, household: Any, flour: Any) -> None:
    add(ana, household, flour)
    flour.name_fr = "Farine T55"
    flour.save()
    assert names(household, "fr") == ["Farine T55"]


def test_a_deleted_catalog_entry_falls_back_to_the_saved_name(
    ana: Any, household: Any, flour: Any
) -> None:
    add(ana, household, flour)
    StockEvent.objects.update(item=None)
    StockItem.objects.filter(household=household).delete()
    flour.delete()
    assert names(household, "fr") == [StockEvent.objects.get().item_name]


def test_the_page_shows_french_names_with_a_fixed_number_of_queries(
    client: Client,
    ana: Any,
    household: Any,
    flour: Any,
    milk: Any,
    django_assert_max_num_queries: Any,
) -> None:
    for ingredient in (flour, milk, flour, milk, flour):
        add(ana, household, ingredient, "10")
    client.force_login(ana)
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = "fr"
    with django_assert_max_num_queries(12):
        page = client.get(url("history", household)).content.decode()
    assert flour.name_fr in page and milk.name_fr in page


# --- The backfill of events written before the link existed ---


def old_event(household: Any, name: str, unit: str = "g", **extra: Any) -> Any:
    return StockEvent.objects.create(
        household=household, kind="used", item_name=name, unit=unit, **extra
    )


def run_backfill() -> None:
    import importlib

    from django.apps import apps

    module = importlib.import_module("inventory.migrations.0006_backfill_event_ingredient")
    module.link_events(apps, None)


def test_the_backfill_links_unambiguous_names_in_either_language(
    household: Any, flour: Any, milk: Any
) -> None:
    english = old_event(household, "Wheat flour")
    french = old_event(household, "LAIT", unit="ml")
    run_backfill()
    english.refresh_from_db()
    french.refresh_from_db()
    assert (english.ingredient, french.ingredient) == (flour, milk)


def test_the_backfill_prefers_the_stock_line_when_it_exists(
    ana: Any, household: Any, flour: Any
) -> None:
    item = add(ana, household, flour)
    event = old_event(household, "something else", item=item)
    run_backfill()
    event.refresh_from_db()
    assert event.ingredient == flour


def test_the_backfill_leaves_doubtful_events_alone(
    ana: Any, household: Any, other_household: Any, flour: Any, make_user: Any
) -> None:
    from catalog.models import Ingredient

    Ingredient.objects.create(
        key="flour_two",
        name_en="Wheat flour",
        name_fr="Farine bis",
        measure_type="weight",
        unit="g",
        default_location="pantry",
    )
    services.create_custom_ingredient(
        actor=ana, household=household, name="Lait", measure_type=MeasureType.VOLUME
    )
    Ingredient.objects.create(
        key="milk_x",
        name_en="Milk",
        name_fr="Lait",
        measure_type="volume",
        unit="ml",
        default_location="fridge",
    )
    ambiguous = old_event(household, "Wheat flour")
    clashes_with_custom = old_event(household, "Lait", unit="ml")
    dish = old_event(household, "Milk", unit="portion")
    run_backfill()
    for event in (ambiguous, clashes_with_custom, dish):
        event.refresh_from_db()
        assert event.ingredient is None


def test_the_backfill_can_run_twice(household: Any, flour: Any) -> None:
    event = old_event(household, "Wheat flour")
    run_backfill()
    run_backfill()
    event.refresh_from_db()
    assert event.ingredient == flour
