"""Tests for the command line used by the GitHub workflows."""

import stat
from pathlib import Path

import pytest

from previewctl import cli

pytestmark = pytest.mark.unit


def test_a_missing_token_is_reported_without_a_traceback(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("HCLOUD_TOKEN", raising=False)
    assert cli.main(["sweep"]) == 2
    assert "HCLOUD_TOKEN" in capsys.readouterr().err


def test_the_private_key_is_written_owner_only_and_the_token_is_not_printed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("HCLOUD_TOKEN", "super-secret-token")
    monkeypatch.setenv("KH_PREVIEW_SSH_DIR", str(tmp_path))
    public = cli.prepare_key(tmp_path)
    key_file = tmp_path / "kh_preview_key"
    assert public.startswith("ssh-ed25519 ")
    assert stat.S_IMODE(key_file.stat().st_mode) == 0o600
    out = capsys.readouterr()
    assert "super-secret-token" not in out.out + out.err


@pytest.fixture
def configured(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.setenv("HCLOUD_TOKEN", "super-secret-token")
    monkeypatch.setenv("KH_PREVIEW_SSH_DIR", str(tmp_path))
    return tmp_path


def test_up_prints_the_address_and_writes_the_summary(
    configured: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    result = cli.service.PreviewResult(
        "http://203.0.113.5", "Temporary password: abc", False, "catalog: 116 added"
    )
    monkeypatch.setattr(cli.service, "up", lambda *args, **kwargs: result)
    summary = configured / "summary.md"
    assert cli.main(["up", "--summary", str(summary)]) == 0
    assert "http://203.0.113.5" in capsys.readouterr().out
    text = summary.read_text()
    assert "http://203.0.113.5" in text
    assert "Temporary password: abc" in text
    assert "catalog: 116 added" in text
    assert "deleted automatically after an hour" in text


def test_watch_and_sweep_report_their_outcome(
    configured: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli.service, "watch", lambda *args, **kwargs: "deleted")
    monkeypatch.setattr(cli.service, "check_idle", lambda *args, **kwargs: "active")
    assert cli.main(["watch"]) == 0
    assert cli.main(["sweep"]) == 0
    out = capsys.readouterr().out
    assert "Watch ended: deleted" in out
    assert "Sweep result: active" in out


def test_failures_are_one_clear_line_without_the_token(
    configured: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def refuse(*args: object, **kwargs: object) -> None:
        raise cli.HetznerError("Hetzner API GET /servers failed (HTTP 401): unauthorized")

    monkeypatch.setattr(cli.service, "check_idle", refuse)
    assert cli.main(["sweep"]) == 1
    err = capsys.readouterr().err
    assert "unauthorized" in err
    assert "super-secret-token" not in err


def test_the_remote_is_built_from_the_servers_address(
    configured: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    built: list[str] = []

    def fake_sweep(client: object, *, make_remote: object, now: float) -> str:
        built.append(make_remote("203.0.113.8").host)  # type: ignore[operator]
        return "none"

    monkeypatch.setattr(cli.service, "check_idle", fake_sweep)
    assert cli.main(["sweep"]) == 0
    assert built == ["203.0.113.8"]


def test_catalog_settings_need_a_token_and_a_plain_repository_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("KH_CATALOG_GITHUB_TOKEN", raising=False)
    monkeypatch.setenv("KH_CATALOG_GITHUB_REPO", "acme/catalog")
    assert cli.catalog_settings() == ""
    monkeypatch.setenv("KH_CATALOG_GITHUB_TOKEN", "  tok_123  ")
    assert cli.catalog_settings() == (
        "KH_CATALOG_GITHUB_REPO=acme/catalog\nKH_CATALOG_GITHUB_TOKEN=tok_123\n"
    )


@pytest.mark.parametrize("bad", ["a\nKH_SECRET_KEY=x", "tok en", "tok'quote"])
def test_catalog_values_that_could_break_the_settings_file_are_refused(
    monkeypatch: pytest.MonkeyPatch, bad: str
) -> None:
    monkeypatch.setenv("KH_CATALOG_GITHUB_REPO", "acme/catalog")
    monkeypatch.setenv("KH_CATALOG_GITHUB_TOKEN", bad)
    with pytest.raises(cli.HetznerError, match="KH_CATALOG_GITHUB_TOKEN"):
        cli.catalog_settings()


GOOD_CATALOG = """\
Catalog source: GitHub realbanjoo/kitchen-catalog
ingredients: 116 added, 0 already there, 0 invalid rows
tools: 23 added, 0 already there, 0 invalid rows
"""


def test_the_catalog_outcome_is_printed_in_the_log_and_never_hides_a_problem(
    configured: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("KH_CATALOG_GITHUB_TOKEN", "tok_123")
    monkeypatch.setenv("KH_CATALOG_GITHUB_REPO", "realbanjoo/kitchen-catalog")
    good = cli.service.PreviewResult("http://203.0.113.5", "", False, GOOD_CATALOG)
    monkeypatch.setattr(cli.service, "up", lambda *args, **kwargs: good)
    assert cli.main(["up"]) == 0
    out = capsys.readouterr().out
    assert "Catalog: Catalog loaded from GitHub realbanjoo/kitchen-catalog" in out
    assert "::warning" not in out

    bad = cli.service.PreviewResult(
        "http://203.0.113.5", "", False, "Catalog seeding failed: GitHub refused the token."
    )
    monkeypatch.setattr(cli.service, "up", lambda *args, **kwargs: bad)
    assert cli.main(["up"]) == 0  # the preview itself still works
    out = capsys.readouterr().out
    assert "::warning title=Catalog::Catalog NOT loaded: GitHub refused the token." in out
    assert "tok_123" not in out


def test_without_a_saved_admin_password_no_admin_settings_are_sent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("PREVIEW_ADMIN_PASSWORD", raising=False)
    assert cli.admin_settings() == ""


def test_a_saved_admin_password_is_sent_and_the_forced_change_is_switched_off(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PREVIEW_ADMIN_PASSWORD", "  a-long-unique-passphrase-77  ")
    assert cli.admin_settings() == (
        "KH_ADMIN_PASSWORD=a-long-unique-passphrase-77\n"
        "KH_ADMIN_MUST_CHANGE_PASSWORD=false\n"
        "KH_ADMIN_SYNC_PASSWORD=true\n"
    )


@pytest.mark.parametrize(
    "bad", ["short", "has space in it 12345", "line\nbreak-123456", "q'uote-123456"]
)
def test_admin_passwords_that_are_weak_or_could_break_the_settings_file_are_refused(
    monkeypatch: pytest.MonkeyPatch, bad: str
) -> None:
    monkeypatch.setenv("PREVIEW_ADMIN_PASSWORD", bad)
    with pytest.raises(cli.HetznerError, match="PREVIEW_ADMIN_PASSWORD") as error:
        cli.admin_settings()
    assert bad.strip() not in str(error.value)


def test_the_run_page_gets_a_notice_with_the_address_when_running_on_github(
    configured: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    result = cli.service.PreviewResult("http://203.0.113.5", "Temporary password: abc", False)
    monkeypatch.setattr(cli.service, "up", lambda *args, **kwargs: result)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    assert cli.main(["up"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("::notice title=KitchenHelper preview::")
    assert "http://203.0.113.5" in out.splitlines()[0]
    assert "Temporary password: abc" in out.splitlines()[0]
    assert "\n" not in out.splitlines()[0]


def test_the_address_is_handed_to_the_next_job_through_the_github_output_file(
    configured: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = cli.service.PreviewResult(
        "http://203.0.113.5", "Temporary password: abc", False, GOOD_CATALOG
    )
    monkeypatch.setattr(cli.service, "up", lambda *args, **kwargs: result)
    output = configured / "github_output"
    output.write_text("earlier=1\n")
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setenv("KH_CATALOG_GITHUB_TOKEN", "tok_123")
    monkeypatch.setenv("KH_CATALOG_GITHUB_REPO", "realbanjoo/kitchen-catalog")
    assert cli.main(["up"]) == 0
    assert output.read_text() == "earlier=1\nurl=http://203.0.113.5\ncatalog=OK\n"
    assert "abc" not in output.read_text()


def test_the_preview_name_comes_from_the_option_then_the_environment(
    configured: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[str] = []
    result = cli.service.PreviewResult("http://203.0.113.5:8001", "", False, "")

    def fake_up(*args: object, **kwargs: object) -> object:
        seen.append(str(kwargs["name"]))
        return result

    monkeypatch.setattr(cli.service, "up", fake_up)
    monkeypatch.setenv("PREVIEW_NAME", "claude/ecc-guide")
    assert cli.main(["up"]) == 0
    assert cli.main(["up", "--name", "feature-x"]) == 0
    monkeypatch.delenv("PREVIEW_NAME")
    assert cli.main(["up"]) == 0
    assert seen == ["claude/ecc-guide", "feature-x", "preview"]


def test_destroy_removes_everything_and_says_how_many(
    configured: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli.service, "destroy_all", lambda client: 2)
    assert cli.main(["destroy"]) == 0
    assert "Removed 2 preview server(s)" in capsys.readouterr().out
    monkeypatch.setattr(cli.service, "destroy_all", lambda client: 0)
    assert cli.main(["destroy"]) == 0
    assert "Nothing to remove" in capsys.readouterr().out
