"""Start, reuse and remove the preview server."""

import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from previewctl.cloud_init import user_data
from previewctl.hetzner import HetznerError
from previewctl.keys import key_name
from previewctl.planning import (
    IDLE_SECONDS,
    TOUCHED_LABEL,
    Candidate,
    candidates,
    count_requests,
    deployment_idle,
    is_idle,
    parse_created,
    parse_deployments,
    plan,
    slugify,
)
from previewctl.remote import RemoteError, deployment_dir, source_dir

SERVER_NAME = "kitchenhelper-preview"
LIST_DEPLOYMENTS = (
    'for d in /opt/kh/*/; do [ -d "$d" ] || continue; '
    'echo "$(basename "$d") $(cat "$d/port" 2>/dev/null) $(cat "$d/touched" 2>/dev/null)"; done'
)
SERVER_ENV_FILE = "/opt/kh-preview/server.env"
UNAVAILABLE_CODES = {"resource_unavailable", "placement_error", "unsupported_error"}
WATCH_INTERVAL_SECONDS = 300
MAX_WATCH_SECONDS = 5.5 * 3600  # GitHub stops jobs after 6 hours


class Client(Protocol):
    def servers(self) -> list[dict[str, Any]]: ...
    def server_types(self) -> list[dict[str, Any]]: ...
    def ensure_ssh_key(self, name: str, public_key: str) -> str: ...
    def create_server(
        self, *, name: str, candidate: Candidate, ssh_key: str, user_data: str
    ) -> dict[str, Any]: ...
    def delete_server(self, server_id: int) -> None: ...
    def set_labels(self, server_id: int, labels: dict[str, str]) -> None: ...


class RemoteLike(Protocol):
    def wait_until_ready(self) -> None: ...
    def sync(self, source: Path | str, destination: str) -> None: ...
    def write_file(self, path: str, content: str) -> None: ...
    def run(self, command: str) -> str: ...


MakeRemote = Callable[[str], RemoteLike]


@dataclass(frozen=True)
class PreviewResult:
    url: str
    credentials: str
    reused: bool
    catalog: str = ""


def _ip(server: dict[str, Any]) -> str:
    return str(server["public_net"]["ipv4"]["ip"])


def _touch(client: Client, server: dict[str, Any], now: float) -> None:
    client.set_labels(server["id"], {**server.get("labels", {}), TOUCHED_LABEL: str(int(now))})


def _create(client: Client, public_key: str) -> dict[str, Any]:
    ssh_key = client.ensure_ssh_key(key_name(public_key), public_key)
    for candidate in candidates(client.server_types()):
        try:
            return client.create_server(
                name=SERVER_NAME, candidate=candidate, ssh_key=ssh_key, user_data=user_data()
            )
        except HetznerError as exc:
            if exc.code not in UNAVAILABLE_CODES:
                raise
    raise HetznerError("No server type is available right now. Try again in a few minutes.")


def _server_with_remote(
    client: Client,
    make_remote: MakeRemote,
    public_key: str,
    now: float,
    keep: dict[str, Any] | None,
) -> tuple[dict[str, Any], RemoteLike, bool]:
    """The server to deploy on, a connection to it, and whether it was reused.

    Only an unreachable server is replaced. A deploy that fails must never delete a server that
    other previews are running on, so that error is raised by the caller instead.
    """
    if keep is not None:
        _touch(client, keep, now)  # so the idle sweep leaves it alone while we deploy
        remote = make_remote(_ip(keep))
        try:
            remote.wait_until_ready()
            return keep, remote, True
        except RemoteError:
            client.delete_server(keep["id"])
    server = _create(client, public_key)
    _touch(client, server, now)
    remote = make_remote(_ip(server))
    remote.wait_until_ready()
    return server, remote, False


def _logs_command(name: str, extra: str = "") -> str:
    return f"cd {source_dir(name)} && docker compose -p kh-{name} logs {extra}--no-log-prefix web"


def _deploy(remote: RemoteLike, source: Path | str, name: str, server_env: str) -> None:
    """Copy the project to its own folder and (re)start this preview; others are untouched."""
    remote.sync(source, source_dir(name))
    if server_env:
        remote.write_file(SERVER_ENV_FILE, server_env)
    remote.run(f"cd {source_dir(name)} && sh deploy/preview/remote_up.sh {name}")


def up(
    client: Client,
    *,
    make_remote: MakeRemote,
    source: Path | str,
    public_key: str,
    now: float,
    name: str,
    server_env: str = "",
) -> PreviewResult:
    """Deploy ``name`` on the preview server (reusing it, or making one) and say how to reach it."""
    slug = slugify(name)
    current = plan(client.servers())
    for stale in current.delete:
        client.delete_server(stale["id"])
    server, remote, reused = _server_with_remote(client, make_remote, public_key, now, current.keep)

    _deploy(remote, source, slug, server_env)
    port = remote.run(f"cat {deployment_dir(slug)}/port").strip()
    credentials = remote.run(f"cat {deployment_dir(slug)}/summary.txt 2>/dev/null || true")
    catalog = remote.run(
        _logs_command(slug) + " 2>&1 | grep -iE 'catalog|seeding|already there' | tail -8 || true"
    )
    return PreviewResult(f"http://{_ip(server)}:{port}", credentials, reused, catalog.strip())


def _visits(remote: RemoteLike, name: str) -> int:
    try:
        return count_requests(remote.run(_logs_command(name, "--since 60m ")))
    except RemoteError:
        return 0  # a log that cannot be read is treated as no visits, never a crash


def check_idle(client: Client, *, make_remote: MakeRemote, now: float) -> str:
    """Delete the preview server once EVERY deployment on it was idle for an hour.

    Returns "none" (no server), "active" (someone is still using one) or "deleted".
    """
    current = plan(client.servers())
    for stale in current.delete:
        client.delete_server(stale["id"])
    server = current.keep
    if server is None:
        return "deleted" if current.delete else "none"

    try:
        remote = make_remote(_ip(server))
        deployments = parse_deployments(remote.run(LIST_DEPLOYMENTS))
    except RemoteError:
        remote, deployments = None, []  # an unreachable server is no use to anyone
    busy = remote is not None and any(
        not deployment_idle(d, now=now, recent_requests=_visits(remote, d.name))
        for d in deployments
    )
    touched = server.get("labels", {}).get(TOUCHED_LABEL)
    server_idle = is_idle(
        now=now,
        created=parse_created(server["created"]),
        touched=float(touched) if touched else None,
        recent_requests=0,
        idle_seconds=IDLE_SECONDS,
    )
    if busy or not server_idle:
        return "active"
    client.delete_server(server["id"])
    return "deleted"


def destroy_all(client: Client) -> int:
    """Remove every preview server, and with them every deployment. Returns how many."""
    servers = client.servers()
    for server in servers:
        client.delete_server(server["id"])
    return len(servers)


def watch(
    client: Client,
    *,
    make_remote: MakeRemote,
    clock: Callable[[], float] = time.time,
    sleep: Callable[[float], Any] = time.sleep,
    interval: float = WATCH_INTERVAL_SECONDS,
    max_seconds: float = MAX_WATCH_SECONDS,
) -> str:
    """Check every few minutes until the server is removed, or the time limit is reached."""
    started = clock()
    while True:
        outcome = check_idle(client, make_remote=make_remote, now=clock())
        if outcome != "active":
            return outcome
        if clock() - started + interval > max_seconds:
            return "timeout"
        sleep(interval)
