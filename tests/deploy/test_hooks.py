"""The KitchenHelper-specific preview hooks (they run on the preview server, next to .env)."""

import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.integration

HOOKS = Path(__file__).resolve().parents[2] / "deploy" / "preview"


def run(script: str, env_text: str, tmp_path: Path) -> tuple[subprocess.CompletedProcess[str], str]:
    (tmp_path / ".env").write_text(env_text)
    result = subprocess.run(  # noqa: S603 - fixed argument list, no user input
        ["/bin/sh", str(HOOKS / script)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    return result, (tmp_path / ".env").read_text()


def test_without_secrets_the_random_password_stays_and_the_bundled_catalog_is_used(
    tmp_path: Path,
) -> None:
    result, env = run("prepare.sh", "KH_ADMIN_PASSWORD=random-one\n", tmp_path)
    assert result.returncode == 0, result.stderr
    assert "KH_ADMIN_PASSWORD=random-one" in env
    assert "KH_ADMIN_SYNC_PASSWORD" not in env
    assert "KH_CATALOG_DIR=/app/starter-catalog" in env


def test_a_saved_admin_password_replaces_the_random_one_and_is_not_kept_under_its_secret_name(
    tmp_path: Path,
) -> None:
    result, env = run(
        "prepare.sh",
        "KH_ADMIN_PASSWORD=random-one\nPREVIEW_ADMIN_PASSWORD=saved-passphrase-12\n",
        tmp_path,
    )
    assert result.returncode == 0, result.stderr
    assert env.count("KH_ADMIN_PASSWORD=") == 1 and "KH_ADMIN_PASSWORD=saved-passphrase-12" in env
    assert "KH_ADMIN_MUST_CHANGE_PASSWORD=false" in env and "KH_ADMIN_SYNC_PASSWORD=true" in env
    assert "PREVIEW_ADMIN_PASSWORD" not in env


def test_a_short_saved_password_is_refused_without_printing_it(tmp_path: Path) -> None:
    result, _ = run("prepare.sh", "PREVIEW_ADMIN_PASSWORD=short\n", tmp_path)
    assert result.returncode == 1
    assert "at least 12" in result.stderr and "short\n" not in result.stderr


def test_repository_and_token_together_switch_the_catalog_to_github(tmp_path: Path) -> None:
    result, env = run(
        "prepare.sh",
        "KH_CATALOG_DIR=/app/starter-catalog\nKH_CATALOG_GITHUB_REPO=acme/catalog\n"
        "KH_CATALOG_GITHUB_TOKEN=tok_abc\n",
        tmp_path,
    )
    assert result.returncode == 0, result.stderr
    assert "KH_CATALOG_DIR" not in env and "KH_CATALOG_GITHUB_REPO=acme/catalog" in env


def test_a_repository_without_a_token_falls_back_to_the_bundled_catalog(tmp_path: Path) -> None:
    result, env = run("prepare.sh", "KH_CATALOG_GITHUB_REPO=acme/catalog\n", tmp_path)
    assert result.returncode == 0, result.stderr
    assert "KH_CATALOG_DIR=/app/starter-catalog" in env and "KH_CATALOG_GITHUB" not in env


def test_the_summary_never_prints_a_saved_password(tmp_path: Path) -> None:
    saved, _ = run(
        "summary.sh",
        "KH_ADMIN_PASSWORD=saved-passphrase-12\nKH_ADMIN_MUST_CHANGE_PASSWORD=false\n",
        tmp_path,
    )
    assert "PREVIEW_ADMIN_PASSWORD secret" in saved.stdout
    assert "saved-passphrase-12" not in saved.stdout
    temporary, _ = run("summary.sh", "KH_ADMIN_PASSWORD=random-one\n", tmp_path)
    assert "Temporary password: random-one" in temporary.stdout


def test_preview_toml_keeps_the_hooks_as_plain_settings_not_inside_a_table() -> None:
    import tomllib

    data = tomllib.loads((HOOKS.parents[1] / "preview.toml").read_text())
    for key in ("pre_start", "post_deploy", "summary", "report"):
        assert isinstance(data[key], str), f"{key} must come before the [env] and [generate] tables"
    assert all(isinstance(size, int) for size in data["generate"].values())
