"""Which catalog foods a household's own food may be ("Did you mean ...?").

Nothing here changes data except ``dismiss``: a member always answers, and ``merge_own_food``
(``catalog.curation``) does the merge.
"""

from dataclasses import dataclass
from typing import Any

from catalog.measures import MeasureType
from catalog.models import Food
from core.i18n import normalize

MAX_CANDIDATES = 3
_EXACT, _PREFIX, _CONTAINS, _WORDS = 0, 1, 2, 3


@dataclass(frozen=True)
class Candidate:
    food: Food
    rank: int
    same_unit: bool


@dataclass(frozen=True)
class Suggestion:
    food: Food
    candidates: list[Candidate]

    @property
    def all_exact(self) -> bool:
        """The first candidate has the same name and the same unit: one tap is enough."""
        first = self.candidates[0]
        return first.rank == _EXACT and first.same_unit


def _rank(wanted: str, words: set[str], catalog_food: Food) -> int | None:
    best: int | None = None
    for name in (normalize(catalog_food.name_en), normalize(catalog_food.name_fr)):
        if not name:
            continue
        if name == wanted:
            return _EXACT
        if name.startswith(wanted) or wanted.startswith(name):
            rank = _PREFIX
        elif wanted in name or name in wanted:
            rank = _CONTAINS
        elif words & set(name.split()):
            rank = _WORDS
        else:
            continue
        best = rank if best is None else min(best, rank)
    return best


def _compatible(own: Food, catalog_food: Food) -> bool:
    """A level food and an amount food cannot be matched with each other."""
    return (own.measure_type == MeasureType.LEVEL) == (
        catalog_food.measure_type == MeasureType.LEVEL
    )


def _candidates(own: Food, catalog_foods: list[Food]) -> list[Candidate]:
    wanted = normalize(own.name_en)
    words = {word for word in wanted.split() if len(word) > 2}
    found = []
    for food in catalog_foods:
        if food.always_available or not _compatible(own, food):
            continue
        rank = _rank(wanted, words, food)
        if rank is not None:
            found.append(Candidate(food, rank, food.measure_type == own.measure_type))
    found.sort(key=lambda c: (c.rank, not c.same_unit, c.food.name_en.lower()))
    return found[:MAX_CANDIDATES]


def suggestions(household: Any, *, include_dismissed: bool = False) -> list[Suggestion]:
    """The household's own foods that may be catalog foods, each with up to three candidates."""
    own_foods = Food.objects.filter(household=household).order_by("name_en")
    if not include_dismissed:
        own_foods = own_foods.filter(match_dismissed=False)
    catalog_foods = list(Food.objects.filter(household__isnull=True))
    result = []
    for own in own_foods:
        candidates = _candidates(own, catalog_foods)
        if candidates:
            result.append(Suggestion(own, candidates))
    return result


def dismiss(*, household: Any, food: Food) -> None:
    """ "No, keep mine": the question is not asked again for this food."""
    Food.objects.filter(pk=food.pk, household=household).update(match_dismissed=True)
