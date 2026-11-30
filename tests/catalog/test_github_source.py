"""Tests for fetching catalog files from GitHub or a local folder."""

from pathlib import Path

import pytest
import requests
import responses

from catalog.csv_io import MAX_CSV_BYTES
from catalog.github_source import (
    CatalogFetchError,
    DirectorySource,
    GitHubSource,
    source_from_settings,
)

pytestmark = pytest.mark.unit

TOKEN = "github_pat_example_token_value_123"
URL = "https://api.github.com/repos/acme/catalog/contents/data/ingredients.csv"


def github(**overrides: str) -> GitHubSource:
    fields = {"repo": "acme/catalog", "path": "data", "ref": "", "token": TOKEN}
    fields.update(overrides)
    return GitHubSource(**fields)


@responses.activate
def test_a_file_is_fetched_as_raw_text_with_a_read_only_request() -> None:
    responses.add(responses.GET, URL, body="key,name\n", status=200)
    assert github().fetch("ingredients.csv") == "key,name\n"
    request = responses.calls[0].request
    assert request.headers["Authorization"] == f"Bearer {TOKEN}"
    assert request.headers["Accept"] == "application/vnd.github.raw+json"
    assert "KitchenHelper" in request.headers["User-Agent"]
    assert "ref=" not in request.url  # no ref means the default branch, the latest version


@responses.activate
def test_a_branch_or_tag_is_sent_when_one_is_configured() -> None:
    responses.add(responses.GET, URL, body="x", status=200)
    github(ref="v2").fetch("ingredients.csv")
    assert "ref=v2" in responses.calls[0].request.url


@responses.activate
def test_a_public_repository_needs_no_token() -> None:
    responses.add(responses.GET, URL, body="x", status=200)
    github(token="").fetch("ingredients.csv")
    assert "Authorization" not in responses.calls[0].request.headers


@responses.activate
def test_files_at_the_top_of_the_repository_use_an_empty_path() -> None:
    top = "https://api.github.com/repos/acme/catalog/contents/ingredients.csv"
    responses.add(responses.GET, top, body="x", status=200)
    assert github(path="").fetch("ingredients.csv") == "x"


@responses.activate
@pytest.mark.parametrize("status", [401, 403])
def test_a_refused_token_gives_a_clear_message_without_the_token(status: int) -> None:
    responses.add(responses.GET, URL, status=status)
    with pytest.raises(CatalogFetchError) as error:
        github().fetch("ingredients.csv")
    assert "token" in str(error.value)
    assert TOKEN not in str(error.value)


@responses.activate
def test_a_missing_file_may_also_mean_the_token_cannot_see_the_repository() -> None:
    responses.add(responses.GET, URL, status=404)
    with pytest.raises(CatalogFetchError) as error:
        github().fetch("ingredients.csv")
    assert "not found" in str(error.value)
    assert "token" in str(error.value)


@responses.activate
def test_other_errors_report_the_status() -> None:
    responses.add(responses.GET, URL, status=500)
    with pytest.raises(CatalogFetchError, match="500"):
        github().fetch("ingredients.csv")


@responses.activate
@pytest.mark.parametrize("failure", [requests.ConnectionError("down"), requests.Timeout("slow")])
def test_network_failures_are_reported(failure: Exception) -> None:
    responses.add(responses.GET, URL, body=failure)
    with pytest.raises(CatalogFetchError, match="reach GitHub") as error:
        github().fetch("ingredients.csv")
    assert TOKEN not in str(error.value)


@responses.activate
def test_a_file_over_the_size_limit_is_refused() -> None:
    responses.add(responses.GET, URL, body=b"a" * (MAX_CSV_BYTES + 1), status=200)
    with pytest.raises(CatalogFetchError, match="too large"):
        github().fetch("ingredients.csv")


@responses.activate
def test_a_file_that_is_not_utf8_text_is_refused() -> None:
    responses.add(responses.GET, URL, body=b"\xff\xfe\x00bad", status=200)
    with pytest.raises(CatalogFetchError, match="UTF-8"):
        github().fetch("ingredients.csv")


def test_a_folder_source_reads_files(tmp_path: Path) -> None:
    (tmp_path / "tools.csv").write_text("key\n", encoding="utf-8")
    assert DirectorySource(tmp_path).fetch("tools.csv") == "key\n"


def test_a_folder_source_reports_missing_files(tmp_path: Path) -> None:
    with pytest.raises(CatalogFetchError, match="not found"):
        DirectorySource(tmp_path).fetch("tools.csv")


@pytest.mark.parametrize("name", ["../secrets.txt", "sub/tools.csv", "/etc/passwd"])
def test_a_folder_source_refuses_names_that_leave_the_folder(tmp_path: Path, name: str) -> None:
    with pytest.raises(CatalogFetchError):
        DirectorySource(tmp_path).fetch(name)


def test_no_source_is_configured_by_default(settings: pytest.FixtureRequest) -> None:
    settings.CATALOG_DIR = ""  # type: ignore[attr-defined]
    settings.CATALOG_GITHUB_REPO = ""  # type: ignore[attr-defined]
    assert source_from_settings() is None


def test_a_local_folder_wins_over_github(settings: pytest.FixtureRequest, tmp_path: Path) -> None:
    settings.CATALOG_DIR = str(tmp_path)  # type: ignore[attr-defined]
    settings.CATALOG_GITHUB_REPO = "acme/catalog"  # type: ignore[attr-defined]
    assert source_from_settings() == DirectorySource(tmp_path)


def test_github_settings_build_a_github_source(settings: pytest.FixtureRequest) -> None:
    settings.CATALOG_DIR = ""  # type: ignore[attr-defined]
    settings.CATALOG_GITHUB_REPO = "acme/catalog"  # type: ignore[attr-defined]
    settings.CATALOG_GITHUB_PATH = "/data/"  # type: ignore[attr-defined]
    settings.CATALOG_GITHUB_REF = ""  # type: ignore[attr-defined]
    settings.CATALOG_GITHUB_TOKEN = f" {TOKEN} "  # type: ignore[attr-defined]
    assert source_from_settings() == github()


def test_a_repository_name_must_look_like_owner_slash_name(
    settings: pytest.FixtureRequest,
) -> None:
    settings.CATALOG_DIR = ""  # type: ignore[attr-defined]
    settings.CATALOG_GITHUB_REPO = "not a repo"  # type: ignore[attr-defined]
    with pytest.raises(CatalogFetchError, match="owner/name"):
        source_from_settings()


@pytest.mark.parametrize("repo", ["../..", "owner/..", "./name", "a/b/c", "owner/"])
def test_repository_names_that_could_point_elsewhere_are_refused(
    settings: pytest.FixtureRequest, repo: str
) -> None:
    settings.CATALOG_DIR = ""  # type: ignore[attr-defined]
    settings.CATALOG_GITHUB_REPO = repo  # type: ignore[attr-defined]
    with pytest.raises(CatalogFetchError):
        source_from_settings()
