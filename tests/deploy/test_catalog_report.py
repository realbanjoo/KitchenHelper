"""Tests for turning the server's catalog log lines into a clear verdict."""

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "deploy" / "preview" / "catalog_report.py"
_spec = importlib.util.spec_from_file_location("catalog_report", SCRIPT)
assert _spec and _spec.loader
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)
summarize = _module.summarize

pytestmark = pytest.mark.unit

GITHUB_OK = """\
Catalog source: GitHub realbanjoo/kitchen-catalog
foods: 116 added, 0 already there, 0 invalid rows
tools: 23 added, 0 already there, 0 invalid rows
"""


def test_a_good_github_load_is_reported_with_its_counts() -> None:
    verdict = summarize(GITHUB_OK, expect_github=True)
    assert verdict.ok is True
    assert verdict.text == (
        "Catalog loaded from GitHub realbanjoo/kitchen-catalog: foods 116, tools 23"
    )


def test_existing_entries_count_as_loaded_after_a_redeploy() -> None:
    log = GITHUB_OK.replace("116 added, 0 already", "0 added, 116 already")
    assert summarize(log, expect_github=True).text.endswith("foods 116, tools 23")


def test_the_latest_run_wins_when_the_log_holds_several() -> None:
    log = "Catalog seeding failed: boom\n" + GITHUB_OK
    assert summarize(log, expect_github=True).ok is True


def test_a_failure_is_reported_with_its_reason() -> None:
    verdict = summarize(
        "Catalog source: GitHub realbanjoo/kitchen-catalog\n"
        "Catalog seeding failed: GitHub refused the token (check KH_CATALOG_GITHUB_TOKEN).\n",
        expect_github=True,
    )
    assert verdict.ok is False
    assert "refused the token" in verdict.text


def test_using_the_bundled_copy_when_github_was_expected_is_not_ok() -> None:
    log = GITHUB_OK.replace("GitHub realbanjoo/kitchen-catalog", "folder /app/starter-catalog")
    verdict = summarize(log, expect_github=True)
    assert verdict.ok is False
    assert "not from GitHub" in verdict.text


def test_the_bundled_copy_is_fine_when_github_was_not_requested() -> None:
    log = GITHUB_OK.replace("GitHub realbanjoo/kitchen-catalog", "folder /app/starter-catalog")
    assert summarize(log, expect_github=False).ok is True


def test_invalid_rows_make_the_load_not_ok() -> None:
    log = GITHUB_OK.replace(
        "tools: 23 added, 0 already there, 0 invalid", "tools: 20 added, 0 already there, 3 invalid"
    )
    assert summarize(log, expect_github=True).ok is False


def test_no_catalog_lines_at_all_is_reported() -> None:
    verdict = summarize("", expect_github=True)
    assert verdict.ok is False
    assert "no catalog messages" in verdict.text.lower()


def test_a_recipes_line_does_not_change_the_verdict() -> None:
    log = GITHUB_OK + "recipes: 12 added, 0 already there, 0 invalid rows\n"
    verdict = summarize(log, expect_github=True)
    assert verdict.ok is True
    assert verdict.text.endswith("foods 116, tools 23")


@pytest.mark.parametrize(
    ("flag", "log", "status"), [("--expect-github", GITHUB_OK, 0), ("--expect-github", "", 1)]
)
def test_the_script_prints_the_verdict_and_its_exit_status_is_the_verdict(
    flag: str, log: str, status: int
) -> None:
    run = subprocess.run(  # noqa: S603 - fixed argument list, no user input
        [sys.executable, str(SCRIPT), flag], input=log, capture_output=True, text=True, check=False
    )
    assert run.returncode == status
    assert run.stdout.strip()
