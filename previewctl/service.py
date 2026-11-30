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
    is_idle,
    parse_created,
    plan,
)
from previewctl.remote import REMOTE_DIR, RemoteError

SERVER_NAME = "kitchenhelper-preview"
CREDENTIALS_FILE = "/opt/kh-preview/summary.txt"
CATALOG_ENV_FILE = "/opt/kh-preview/catalog.env"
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
    def sync(self, source: Path | str) -> None: ...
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


def _deploy(remote: RemoteLike, source: Path | str, catalog_env: str) -> None:
    remote.wait_until_ready()
    remote.sync(source)
    if catalog_env:
        remote.write_file(CATALOG_ENV_FILE, catalog_env)
    remote.run(f"cd {REMOTE_DIR} && sh deploy/preview/remote_up.sh")


def up(
    client: Client,
    *,
    make_remote: MakeRemote,
    source: Path | str,
    public_key: str,
    now: float,
    catalog_env: str = "",
) -> PreviewResult:
    """Make sure a preview server is running the current code and return how to reach it."""
    current = plan(client.servers())
    for stale in current.delete:
        client.delete_server(stale["id"])

    server, reused = current.keep, current.keep is not None
    if server is not None:
        _touch(client, server, now)  # so the idle sweep leaves it alone while we deploy
        remote = make_remote(_ip(server))
        try:
            _deploy(remote, source, catalog_env)
        except RemoteError:
            client.delete_server(server["id"])
            server, reused = None, False
    if server is None:
        server = _create(client, public_key)
        _touch(client, server, now)
        remote = make_remote(_ip(server))
        _deploy(remote, source, catalog_env)

    credentials = remote.run(f"cat {CREDENTIALS_FILE} 2>/dev/null || true")
    catalog = remote.run(
        f"cd {REMOTE_DIR} && docker compose logs --no-log-prefix web 2>&1"
        " | grep -iE 'catalog|seeding|already there' | tail -8 || true"
    )
    return PreviewResult(f"http://{_ip(server)}", credentials, reused, catalog.strip())


def check_idle(client: Client, *, make_remote: MakeRemote, now: float) -> str:
    """Delete the preview server if nobody used it for an hour. Returns none/active/deleted."""
    current = plan(client.servers())
    for stale in current.delete:
        client.delete_server(stale["id"])
    server = current.keep
    if server is None:
        return "deleted" if current.delete else "none"

    logs = f"cd {REMOTE_DIR} && docker compose logs --since 60m --no-log-prefix web"
    try:
        recent = count_requests(make_remote(_ip(server)).run(logs))
    except RemoteError:
        recent = 0  # a server that cannot be reached is no use to anyone
    touched = server.get("labels", {}).get(TOUCHED_LABEL)
    if is_idle(
        now=now,
        created=parse_created(server["created"]),
        touched=float(touched) if touched else None,
        recent_requests=recent,
        idle_seconds=IDLE_SECONDS,
    ):
        client.delete_server(server["id"])
        return "deleted"
    return "active"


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
