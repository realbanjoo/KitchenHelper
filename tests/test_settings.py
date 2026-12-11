"""Tests for environment helpers and settings (fail-fast configuration)."""

import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from kitchenhelper import env

REPO_ROOT = Path(__file__).resolve().parent.parent
BASE_ENV = {
    "KH_SECRET_KEY": "subprocess-secret-key-value-0123456789-abcdefghijklmnopqrstuvwxyz",
    "KH_ALLOWED_HOSTS": "example.org",
}


def run_settings(
    extra: dict[str, str] | None = None, drop: tuple[str, ...] = ()
) -> subprocess.CompletedProcess[str]:
    """Import the settings module in a clean process and print selected values as JSON."""
    environment = {k: v for k, v in os.environ.items() if not k.startswith("KH_")}
    environment.update(BASE_ENV)
    environment.update(extra or {})
    for name in drop:
        environment.pop(name, None)
    code = (
        "import json, kitchenhelper.settings as s;"
        "print(json.dumps({'secure_cookie': s.SESSION_COOKIE_SECURE,"
        "'csrf_cookie': s.CSRF_COOKIE_SECURE,"
        "'proxy_header': s.SECURE_PROXY_SSL_HEADER,"
        "'hosts': s.ALLOWED_HOSTS, 'email': s.EMAIL_BACKEND}))"
    )
    return subprocess.run(  # noqa: S603 - fixed argument list, no user input
        [sys.executable, "-c", code],
        cwd=REPO_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.unit
def test_required_returns_value(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KH_SAMPLE", "  hello ")
    assert env.required("KH_SAMPLE") == "hello"


@pytest.mark.unit
def test_required_raises_naming_the_variable_but_not_a_value(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("KH_SAMPLE", raising=False)
    with pytest.raises(ImproperlyConfigured) as error:
        env.required("KH_SAMPLE")
    assert "KH_SAMPLE" in str(error.value)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("raw", "expected"), [("true", True), ("1", True), ("YES", True), ("off", False), ("", False)]
)
def test_flag_parsing(monkeypatch: pytest.MonkeyPatch, raw: str, expected: bool) -> None:
    monkeypatch.setenv("KH_SAMPLE", raw)
    assert env.flag("KH_SAMPLE") is expected


@pytest.mark.unit
def test_flag_uses_default_when_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("KH_SAMPLE", raising=False)
    assert env.flag("KH_SAMPLE", default=True) is True


@pytest.mark.unit
def test_csv_list_strips_blanks(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KH_SAMPLE", " a.example , ,b.example ")
    assert env.csv_list("KH_SAMPLE") == ["a.example", "b.example"]


@pytest.mark.unit
def test_integer_rejects_text_without_echoing_value(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KH_SAMPLE", "secret-text")
    with pytest.raises(ImproperlyConfigured) as error:
        env.integer("KH_SAMPLE", 3)
    assert "secret-text" not in str(error.value)


@pytest.mark.unit
@pytest.mark.parametrize("value", ["-1", "24"])
def test_integer_enforces_its_range(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv("KH_SAMPLE", value)
    with pytest.raises(ImproperlyConfigured, match="KH_SAMPLE must be from 0 to 23"):
        env.integer("KH_SAMPLE", 3, minimum=0, maximum=23)


@pytest.mark.unit
def test_integer_with_only_a_minimum(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KH_SAMPLE", "0")
    with pytest.raises(ImproperlyConfigured, match="KH_SAMPLE must be at least 1"):
        env.integer("KH_SAMPLE", 3, minimum=1)
    monkeypatch.setenv("KH_SAMPLE", "5")
    assert env.integer("KH_SAMPLE", 3, minimum=1) == 5


@pytest.mark.unit
def test_integer_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("KH_SAMPLE", raising=False)
    assert env.integer("KH_SAMPLE", 7) == 7


@pytest.mark.integration
def test_settings_fail_without_secret_key_and_name_the_variable() -> None:
    result = run_settings(drop=("KH_SECRET_KEY",))
    assert result.returncode != 0
    assert "KH_SECRET_KEY" in result.stderr


@pytest.mark.integration
def test_settings_fail_without_allowed_hosts() -> None:
    result = run_settings(drop=("KH_ALLOWED_HOSTS",))
    assert result.returncode != 0
    assert "KH_ALLOWED_HOSTS" in result.stderr


@pytest.mark.integration
def test_secret_value_never_appears_in_configuration_errors() -> None:
    result = run_settings(drop=("KH_ALLOWED_HOSTS",))
    assert BASE_ENV["KH_SECRET_KEY"] not in result.stderr


@pytest.mark.integration
def test_https_flag_turns_on_secure_cookies() -> None:
    result = run_settings({"KH_HTTPS": "true"})
    assert result.returncode == 0, result.stderr
    values = json.loads(result.stdout)
    assert values["secure_cookie"] is True
    assert values["csrf_cookie"] is True


@pytest.mark.integration
def test_cookies_are_not_secure_by_default() -> None:
    values = json.loads(run_settings().stdout)
    assert values["secure_cookie"] is False


@pytest.mark.integration
def test_proxy_header_is_trusted_only_when_behind_proxy() -> None:
    assert json.loads(run_settings().stdout)["proxy_header"] is None
    behind = json.loads(run_settings({"KH_BEHIND_PROXY": "true"}).stdout)
    assert behind["proxy_header"] == ["HTTP_X_FORWARDED_PROTO", "https"]


@pytest.mark.integration
def test_console_email_backend_when_no_smtp_host() -> None:
    values = json.loads(run_settings().stdout)
    assert values["email"].endswith("console.EmailBackend")
    smtp = json.loads(run_settings({"KH_EMAIL_HOST": "smtp.example.org"}).stdout)
    assert smtp["email"].endswith("smtp.EmailBackend")


@pytest.mark.integration
def test_sqlite_options_enable_wal_on_a_real_file(tmp_path: Path) -> None:
    options = settings.DATABASES["default"]["OPTIONS"]
    connection = sqlite3.connect(tmp_path / "wal.sqlite3")
    try:
        connection.executescript(options["init_command"])
        mode = connection.execute("PRAGMA journal_mode").fetchone()[0]
    finally:
        connection.close()
    assert mode == "wal"
    assert options["transaction_mode"] == "IMMEDIATE"


@pytest.mark.integration
def test_a_short_secret_key_is_refused_without_echoing_it() -> None:
    result = run_settings({"KH_SECRET_KEY": "changeme"})
    assert result.returncode != 0
    assert "KH_SECRET_KEY" in result.stderr
    assert "at least 50" in result.stderr
    assert "changeme" not in result.stderr.replace("KH_SECRET_KEY", "")
