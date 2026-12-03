"""Finding catalog foods a household's own food may be, and merging it with the member's answer."""

from decimal import Decimal
from typing import Any

import pytest

from catalog import matching
from catalog.models import CatalogChange, Food
from curation import services as curation
from curation.services import CurationError
from households.errors import PermissionDeniedError
from inventory.models import StockItem

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


def catalog(key: str, en: str, fr: str, measure: str = "weight", unit: str = "g") -> Food:
    return Food.objects.create(
        key=key,
        name_en=en,
        name_fr=fr,
        measure_type=measure,
        unit=unit,
        default_location="pantry",
    )


def own(household: Any, name: str, measure: str = "weight", unit: str = "g", **fields: Any) -> Food:
    return Food.objects.create(
        household=household,
        name_en=name,
        measure_type=measure,
        unit=unit,
        default_location="pantry",
        **fields,
    )


def test_the_same_name_in_either_language_comes_first(household: Any) -> None:
    catalog("cheese_hard", "Cheese, hard", "Fromage dur")
    exact = catalog("fromage", "Cheese", "Fromage")
    mine = own(household, "fromage")
    (suggestion,) = matching.suggestions(household)
    assert suggestion.food == mine
    assert suggestion.candidates[0].food == exact and suggestion.candidates[0].same_unit


def test_accents_and_case_are_ignored(household: Any) -> None:
    flour = catalog("flour", "Wheat flour", "Farine de blé")
    own(household, "FARINE DE BLE")
    assert matching.suggestions(household)[0].candidates[0].food == flour


def test_shared_words_and_prefixes_are_proposed_at_most_three(household: Any) -> None:
    for number in range(5):
        catalog(f"rice{number}", f"Rice type {number}", f"Riz type {number}")
    own(household, "Rice")
    (suggestion,) = matching.suggestions(household)
    assert len(suggestion.candidates) == 3


def test_a_food_with_no_candidate_is_not_listed(household: Any) -> None:
    catalog("flour", "Wheat flour", "Farine de blé")
    own(household, "Dragon fruit jam")
    assert matching.suggestions(household) == []


def test_a_level_food_is_never_offered_an_amount_food_and_the_reverse(household: Any) -> None:
    catalog("salt", "Salt", "Sel", "level", "level")
    own(household, "Salt")
    assert matching.suggestions(household) == []


def test_a_different_unit_is_marked(household: Any) -> None:
    catalog("cheese", "Cheese", "Fromage")
    own(household, "Cheese", "count", "item")
    candidate = matching.suggestions(household)[0].candidates[0]
    assert candidate.same_unit is False


def test_a_dismissed_food_is_not_asked_again_until_asked(household: Any) -> None:
    catalog("cheese", "Cheese", "Fromage")
    mine = own(household, "Cheese")
    matching.dismiss(household=household, food=mine)
    assert matching.suggestions(household) == []
    assert len(matching.suggestions(household, include_dismissed=True)) == 1


def test_other_households_foods_are_never_proposed(household: Any, other_household: Any) -> None:
    catalog("cheese", "Cheese", "Fromage")
    own(other_household, "Cheese")
    assert matching.suggestions(household) == []


def test_accepting_moves_stock_and_forgets_the_own_food(ana: Any, household: Any) -> None:
    target = catalog("cheese", "Cheese", "Fromage")
    mine = own(household, "Cheese")
    line = StockItem.objects.create(
        household=household, food=mine, amount=Decimal("250"), location="pantry"
    )
    curation.merge_own_food(actor=ana, household=household, source=mine, target=target)
    line.refresh_from_db()
    assert line.food == target and line.amount == Decimal("250")
    assert not Food.objects.filter(pk=mine.pk).exists()
    change = CatalogChange.objects.get()
    assert change.kind == "merge_own_food" and change.actor == ana


def test_a_different_unit_needs_a_factor_and_converts(ana: Any, household: Any) -> None:
    target = catalog("cheese", "Cheese", "Fromage")
    mine = own(household, "Cheese", "count", "item")
    line = StockItem.objects.create(
        household=household, food=mine, amount=Decimal("2"), location="pantry"
    )
    with pytest.raises(CurationError):
        curation.merge_own_food(actor=ana, household=household, source=mine, target=target)
    curation.merge_own_food(
        actor=ana, household=household, source=mine, target=target, factor=Decimal("150")
    )
    line.refresh_from_db()
    assert line.food == target and line.amount == Decimal("300")


def test_only_the_households_own_food_can_be_merged_into_a_catalog_food(
    ana: Any, household: Any, other_household: Any
) -> None:
    target = catalog("cheese", "Cheese", "Fromage")
    theirs = own(other_household, "Cheese")
    with pytest.raises(PermissionDeniedError):
        curation.merge_own_food(actor=ana, household=household, source=theirs, target=target)
    mine = own(household, "Cheese")
    other = own(household, "Cheese two")
    with pytest.raises(CurationError):
        curation.merge_own_food(actor=ana, household=household, source=mine, target=other)


def test_a_stranger_cannot_merge(marc: Any, household: Any) -> None:
    target = catalog("cheese", "Cheese", "Fromage")
    mine = own(household, "Cheese")
    with pytest.raises(PermissionDeniedError):
        curation.merge_own_food(actor=marc, household=household, source=mine, target=target)


def test_an_always_available_or_household_target_is_refused(ana: Any, household: Any) -> None:
    water = Food.objects.create(
        key="water",
        name_en="Water",
        name_fr="Eau",
        measure_type="volume",
        unit="ml",
        default_location="pantry",
        always_available=True,
    )
    mine = own(household, "Tap water", "volume", "ml")
    with pytest.raises(CurationError):
        curation.merge_own_food(actor=ana, household=household, source=mine, target=water)


def test_a_word_inside_another_word_is_not_a_match(household: Any) -> None:
    catalog("oil", "Oil", "Huile")
    own(household, "Boiled eggs", "count", "item")
    assert matching.suggestions(household) == []
