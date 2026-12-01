"""Every user-facing string has a French translation, with the same placeholders."""

import re
from pathlib import Path

import polib
import pytest

PO = Path(__file__).resolve().parents[2] / "locale" / "fr" / "LC_MESSAGES" / "django.po"
PLACEHOLDER = re.compile(r"%\([a-z_]+\)[sd]|%[sd]")

pytestmark = pytest.mark.unit


def catalog() -> polib.POFile:
    return polib.pofile(str(PO))


def test_no_string_is_left_untranslated_or_fuzzy() -> None:
    entries = catalog()
    assert [entry.msgid for entry in entries.untranslated_entries()] == []
    assert [entry.msgid for entry in entries.fuzzy_entries()] == []


def test_translations_keep_the_placeholders_of_the_english_text() -> None:
    wrong = []
    for entry in catalog():
        pairs = (
            [(entry.msgid, entry.msgstr)]
            if not entry.msgid_plural
            else [
                (entry.msgid, entry.msgstr_plural.get(0, "")),
                (entry.msgid_plural, entry.msgstr_plural.get(1, "")),
            ]
        )
        for english, french in pairs:
            if sorted(PLACEHOLDER.findall(english)) != sorted(PLACEHOLDER.findall(french)):
                wrong.append(english[:60])
    assert wrong == []
