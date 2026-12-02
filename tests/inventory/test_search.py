"""Tests for finding ingredients by name, ignoring accents, case and language."""

import pytest

from core.i18n import normalize
from inventory.search import Candidate, search_choices

pytestmark = pytest.mark.unit


def catalog_item(key: str, en: str, fr: str, *, always: bool = False) -> Candidate:
    return Candidate("catalog", key, en, fr, "pantry", always)


def custom_item(item_id: int, name: str) -> Candidate:
    return Candidate("household", str(item_id), name, name, "Custom")


CATALOG = [
    catalog_item("farfalle", "Farfalle", "Farfalle"),
    catalog_item("wheat_farina", "Wheat farina", "Semoule de blé"),
    catalog_item("safari_mix", "Safari mix", "Mélange safari"),
    catalog_item("flour", "Wheat flour", "Farine de blé"),
    catalog_item("water", "Water", "Eau", always=True),
]


def labels(query: str, language: str = "en", custom: list[Candidate] | None = None) -> list[str]:
    return [
        c.label
        for c in search_choices(
            query=query, language=language, candidates=[*CATALOG, *(custom or [])]
        )
    ]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("  Blé  ", "ble"), ("ÉCOLE", "ecole"), ("Crème   fraîche", "creme fraiche"), ("", "")],
)
def test_normalizing_drops_accents_case_and_extra_spaces(raw: str, expected: str) -> None:
    assert normalize(raw) == expected


def test_names_that_start_with_the_text_come_first_then_word_starts_then_contains() -> None:
    result = labels("far")
    assert result.index("Farfalle") < result.index("Wheat farina") < result.index("Safari mix")


def test_accents_and_case_do_not_matter_in_either_language() -> None:
    assert "Farine de blé" in labels("BLE", language="fr")
    assert "Semoule de blé" in labels("ble", language="fr")


def test_a_name_in_the_other_language_still_matches_and_is_shown_in_the_active_one() -> None:
    assert labels("wheat flo", language="fr") == ["Farine de blé"]
    assert labels("farine", language="en") == ["Wheat flour"]


def test_always_available_ingredients_are_never_offered() -> None:
    assert labels("water") == []
    assert labels("eau", language="fr") == []


def test_own_foods_are_found_and_marked() -> None:
    found = search_choices(
        query="gran", language="en", candidates=[*CATALOG, custom_item(7, "Granola")]
    )
    assert [(c.kind, c.ref, c.label) for c in found] == [("household", "7", "Granola")]


def test_an_empty_query_lists_only_the_households_own_foods_alphabetically() -> None:
    result = search_choices(
        query="  ",
        language="en",
        candidates=[*CATALOG, custom_item(2, "Zaatar"), custom_item(1, "Aioli")],
    )
    assert [c.label for c in result] == ["Aioli", "Zaatar"]


def test_the_result_is_limited() -> None:
    many = [catalog_item(f"k{i}", f"Bean {i:02d}", f"Haricot {i:02d}") for i in range(40)]
    assert len(search_choices(query="bean", language="en", candidates=many, limit=20)) == 20


def test_nothing_matches_gives_an_empty_list() -> None:
    assert labels("zzz") == []
