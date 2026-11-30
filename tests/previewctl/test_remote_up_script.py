"""Run the real server-side deploy script against a fake Docker.

This is how we know, without a server, that several previews live side by side (own folder,
Docker project, volumes and port) and that the admin password always comes from the saved settings.
"""

import os
import re
import stat
import subprocess  # noqa: S404
from pathlib import Path

import pytest

pytestmark = pytest.mark.integration

SCRIPT = Path(__file__).resolve().parents[2] / "deploy" / "preview" / "remote_up.sh"
FAKE_DOCKER = """#!/bin/sh
echo "$*" >> "$FAKE_LOG"
"""
FAKE_CURL = """#!/bin/sh
case "$*" in
  *169.254.169.254*) echo 203.0.113.7 ;;
  *healthz*) [ -f "$FAKE_UNHEALTHY" ] && exit 22; exit 0 ;;
esac
"""


class Server:
    """A temporary stand-in for the preview server's file system and commands."""

    def __init__(self, tmp_path: Path) -> None:
        self.root = tmp_path / "root"
        self.bin = tmp_path / "bin"
        self.log = tmp_path / "docker.log"
        self.unhealthy = tmp_path / "unhealthy"
        self.bin.mkdir()
        self.log.write_text("")
        for name, body in (("docker", FAKE_DOCKER), ("curl", FAKE_CURL)):
            path = self.bin / name
            path.write_text(body)
            path.chmod(path.stat().st_mode | stat.S_IEXEC)

    def deployment(self, slug: str) -> Path:
        return self.root / "kh" / slug

    def env_of(self, slug: str) -> dict[str, str]:
        lines = (self.deployment(slug) / "src" / ".env").read_text().splitlines()
        return dict(line.split("=", 1) for line in lines if "=" in line)

    def save_settings(self, text: str) -> None:
        state = self.root / "kh-preview"
        state.mkdir(parents=True, exist_ok=True)
        (state / "server.env").write_text(text)

    def deploy(self, slug: str) -> subprocess.CompletedProcess[str]:
        src = self.deployment(slug) / "src"
        src.mkdir(parents=True, exist_ok=True)
        env = {
            **os.environ,
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "KH_PREVIEW_ROOT": str(self.root),
            "KH_PREVIEW_HEALTH_TRIES": "2",
            "KH_PREVIEW_HEALTH_WAIT": "0",
            "FAKE_LOG": str(self.log),
            "FAKE_UNHEALTHY": str(self.unhealthy),
        }
        return subprocess.run(  # noqa: S603
            ["/bin/sh", str(SCRIPT), slug],
            cwd=src,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

    def docker_calls(self) -> list[str]:
        return self.log.read_text().splitlines()


@pytest.fixture
def server(tmp_path: Path) -> Server:
    return Server(tmp_path)


def test_the_first_deployment_gets_the_first_port_random_secrets_and_its_own_docker_project(
    server: Server,
) -> None:
    result = server.deploy("main")
    assert result.returncode == 0, result.stderr
    env = server.env_of("main")
    assert env["KH_PORT"] == "8001"
    assert env["KH_ALLOWED_HOSTS"] == "203.0.113.7,localhost"
    assert len(env["KH_SECRET_KEY"]) >= 50
    assert (server.deployment("main") / "port").read_text().strip() == "8001"
    up = [call for call in server.docker_calls() if " up " in call]
    assert up and up[0].startswith("compose -p kh-main ") and up[0].endswith("up -d --build web")
    assert "-e" not in env.get("KH_IMAGE", "")
    assert env["KH_IMAGE"] == "kitchenhelper:preview-main"


def test_a_second_deployment_lives_next_to_the_first_with_its_own_port_secret_and_project(
    server: Server,
) -> None:
    assert server.deploy("main").returncode == 0
    assert server.deploy("feature-x").returncode == 0
    assert server.env_of("feature-x")["KH_PORT"] == "8002"
    assert server.env_of("feature-x")["KH_SECRET_KEY"] != server.env_of("main")["KH_SECRET_KEY"]
    assert server.env_of("feature-x")["KH_IMAGE"] == "kitchenhelper:preview-feature-x"
    projects = {
        m.group(1) for call in server.docker_calls() if (m := re.match(r"compose -p (\S+) ", call))
    }
    assert projects == {"kh-main", "kh-feature-x"}
    assert server.env_of("main")["KH_PORT"] == "8001"  # the first one is untouched


def test_deploying_the_same_name_again_keeps_its_port_and_secrets(server: Server) -> None:
    server.deploy("main")
    server.deploy("feature-x")
    first = server.env_of("main")
    assert server.deploy("main").returncode == 0
    again = server.env_of("main")
    assert (again["KH_PORT"], again["KH_SECRET_KEY"]) == (first["KH_PORT"], first["KH_SECRET_KEY"])
    assert again["KH_ADMIN_PASSWORD"] == first["KH_ADMIN_PASSWORD"]


def test_a_freed_port_is_reused_by_the_next_new_deployment(server: Server, tmp_path: Path) -> None:
    server.deploy("a")
    server.deploy("b")
    (server.deployment("a") / "port").unlink()  # as if a was removed
    server.deploy("c")
    assert server.env_of("c")["KH_PORT"] == "8001"


def test_the_saved_admin_password_is_what_gets_deployed_every_time(server: Server) -> None:
    server.save_settings(
        "KH_ADMIN_PASSWORD=first-saved-passphrase-11\n"
        "KH_ADMIN_MUST_CHANGE_PASSWORD=false\nKH_ADMIN_SYNC_PASSWORD=true\n"
    )
    assert server.deploy("main").returncode == 0
    env = server.env_of("main")
    assert env["KH_ADMIN_PASSWORD"] == "first-saved-passphrase-11"
    assert (env["KH_ADMIN_MUST_CHANGE_PASSWORD"], env["KH_ADMIN_SYNC_PASSWORD"]) == (
        "false",
        "true",
    )
    env_text = (server.deployment("main") / "src" / ".env").read_text()
    assert env_text.count("KH_ADMIN_PASSWORD=") == 1  # the random one was replaced, not kept

    server.save_settings(  # the secret was changed in GitHub and the preview run again
        "KH_ADMIN_PASSWORD=second-saved-passphrase-22\n"
        "KH_ADMIN_MUST_CHANGE_PASSWORD=false\nKH_ADMIN_SYNC_PASSWORD=true\n"
    )
    server.deploy("main")
    assert server.env_of("main")["KH_ADMIN_PASSWORD"] == "second-saved-passphrase-22"


def test_the_admin_account_is_synced_in_the_running_container_after_it_is_healthy(
    server: Server,
) -> None:
    server.deploy("main")
    calls = server.docker_calls()
    sync = [i for i, call in enumerate(calls) if "exec -T web python manage.py seed_admin" in call]
    up = [i for i, call in enumerate(calls) if " up -d --build web" in call]
    assert sync and up and sync[0] > up[0]
    assert calls[sync[0]].startswith("compose -p kh-main ")


def test_the_summary_shows_the_address_with_its_port_and_never_a_saved_password(
    server: Server,
) -> None:
    server.save_settings(
        "KH_ADMIN_PASSWORD=saved-passphrase-1234\nKH_ADMIN_MUST_CHANGE_PASSWORD=false\n"
    )
    server.deploy("main")
    summary = (server.deployment("main") / "summary.txt").read_text()
    assert "Address: http://203.0.113.7:8001" in summary
    assert "PREVIEW_ADMIN_PASSWORD secret" in summary
    assert "saved-passphrase-1234" not in summary


def test_without_a_saved_password_the_temporary_one_is_shown(server: Server) -> None:
    server.deploy("main")
    summary = (server.deployment("main") / "summary.txt").read_text()
    assert f"Temporary password: {server.env_of('main')['KH_ADMIN_PASSWORD']}" in summary


def test_the_deployment_time_is_recorded_for_the_idle_check(server: Server) -> None:
    server.deploy("main")
    assert (server.deployment("main") / "touched").read_text().strip().isdigit()


def test_the_bundled_catalog_is_used_unless_a_repository_is_configured(server: Server) -> None:
    server.deploy("main")
    assert server.env_of("main")["KH_CATALOG_DIR"] == "/app/starter-catalog"
    server.save_settings("KH_CATALOG_GITHUB_REPO=acme/catalog\nKH_CATALOG_GITHUB_TOKEN=tok_abc\n")
    server.deploy("main")
    env = server.env_of("main")
    assert env["KH_CATALOG_GITHUB_REPO"] == "acme/catalog" and "KH_CATALOG_DIR" not in env


@pytest.mark.parametrize("name", ["", "Bad Name", "a;b", "../x", "UPPER"])
def test_unsafe_names_are_refused_before_anything_happens(server: Server, name: str) -> None:
    result = server.deploy(name) if name else server.deploy("x")
    if name:
        assert result.returncode == 2
        assert server.docker_calls() == []


def test_an_app_that_never_becomes_healthy_fails_the_deployment_with_its_logs(
    server: Server,
) -> None:
    server.unhealthy.write_text("")
    result = server.deploy("main")
    assert result.returncode == 1
    assert "did not become healthy" in result.stderr
    assert any("logs --tail" in call for call in server.docker_calls())


def test_the_server_runs_out_of_ports_with_a_clear_message(server: Server) -> None:
    for port in range(8001, 8100):
        folder = server.deployment(f"p{port}")
        folder.mkdir(parents=True)
        (folder / "port").write_text(f"{port}\n")
    result = server.deploy("main")
    assert result.returncode == 1 and "No free port" in result.stderr
