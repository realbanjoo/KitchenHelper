"""Every user-facing string has a French translation, with the same placeholders."""

import re
import shutil
from pathlib import Path

import polib
import pytest
from django.core.management import call_command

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


@pytest.mark.skipif(shutil.which("xgettext") is None, reason="GNU gettext is not installed")
def test_french_catalog_matches_the_strings_in_the_code() -> None:
    """No missing, stale or fuzzy entry: extract again and compare with the committed file."""
    committed = PO.read_bytes()
    try:
        call_command(
            "makemessages",
            locale=["fr"],
            no_location=True,
            no_obsolete=True,
            ignore_patterns=[".venv", ".claude", ".factory", "staticfiles", "tests"],
            verbosity=0,
        )
        fresh = catalog()
    finally:
        PO.write_bytes(committed)
    current = polib.pofile(committed.decode())
    assert {e.msgid for e in fresh} == {e.msgid for e in current}
    assert [e.msgid for e in fresh.fuzzy_entries()] == []
