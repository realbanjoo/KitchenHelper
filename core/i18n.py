"""Language helpers for bilingual (English and French) catalog names."""

FRENCH_PREFIX = "fr"


def pick_name(name_en: str, name_fr: str, language: str | None) -> str:
    """Return the name for ``language``, falling back to the other language if one is blank."""
    wants_french = (language or "en").lower().startswith(FRENCH_PREFIX)
    preferred, other = (name_fr, name_en) if wants_french else (name_en, name_fr)
    return preferred or other
