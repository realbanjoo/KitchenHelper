"""Find ingredients by name: accent-, case- and language-insensitive, done in Python.

The catalog is small (hundreds of rows), and SQLite has no ``unaccent``, so the candidates are
loaded once and filtered here (decision D7 in the plan).
"""

import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from core.i18n import pick_name

DEFAULT_LIMIT = 20

Kind = Literal["catalog", "custom"]


@dataclass(frozen=True)
class Candidate:
    """Something that can be searched: a catalog ingredient or a household's custom item."""

    kind: Kind
    ref: str  # catalog key, or the custom item's id as text
    name_en: str
    name_fr: str
    hint: str = ""
    always_available: bool = False


@dataclass(frozen=True)
class Choice:
    """A search result, ready to show."""

    kind: Kind
    ref: str
    label: str
    hint: str


def normalize(text: str) -> str:
    """Lowercase, remove accents and collapse spaces."""
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(stripped.casefold().split())


def _rank(query: str, names: Iterable[str]) -> int | None:
    """0 = a name starts with the query, 1 = a word starts with it, 2 = contains it."""
    best: int | None = None
    for name in names:
        if name.startswith(query):
            rank = 0
        elif f" {query}" in f" {name}":
            rank = 1
        elif query in name:
            rank = 2
        else:
            continue
        best = rank if best is None else min(best, rank)
    return best


def search_choices(
    *,
    query: str,
    language: str | None,
    candidates: Iterable[Candidate],
    limit: int = DEFAULT_LIMIT,
) -> list[Choice]:
    """Return up to ``limit`` matches, best first. An empty query lists custom items only."""
    wanted = normalize(query)
    scored: list[tuple[int, str, Choice]] = []
    for candidate in candidates:
        if candidate.always_available:
            continue
        label = pick_name(candidate.name_en, candidate.name_fr, language)
        if wanted:
            rank = _rank(wanted, (normalize(candidate.name_en), normalize(candidate.name_fr)))
            if rank is None:
                continue
        elif candidate.kind == "custom":
            rank = 0
        else:
            continue
        choice = Choice(candidate.kind, candidate.ref, label, candidate.hint)
        scored.append((rank, normalize(label), choice))
    scored.sort(key=lambda item: (item[0], item[1]))
    return [choice for _, _, choice in scored[:limit]]
