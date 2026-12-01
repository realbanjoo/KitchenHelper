"""Language helpers for bilingual (English and French) catalog names."""

import unicodedata

FRENCH_PREFIX = "fr"


def normalize(text: str) -> str:
    """Lowercase, remove accents and collapse spaces: how names are compared in any language."""
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(stripped.casefold().split())


def pick_name(name_en: str, name_fr: str, language: str | None) -> str:
    """Return the name for ``language``, falling back to the other language if one is blank."""
    wants_french = (language or "en").lower().startswith(FRENCH_PREFIX)
    preferred, other = (name_fr, name_en) if wants_french else (name_en, name_fr)
    return preferred or other
