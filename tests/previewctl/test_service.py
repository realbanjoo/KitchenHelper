"""Tests for starting, reusing and removing the preview server."""

from typing import Any

import pytest

from previewctl.hetzner import HetznerError
from previewctl.planning import Candidate
from previewctl.remote import RemoteError
from previewctl.service import check_idle, up, watch

pytestmark = pytest.mark.unit

NOW = 1_800_000_000.0
LONG_AGO = "2026-01-01T00:00:00+00:00"  # far more than an hour before NOW
HOUR = 3600


def make_server(
    server_id: int = 1, status: str = "running", created: str = LONG_AGO
) -> dict[str, Any]:
    return {
        "id": server_id,
        "status": status,
        "created": created,
        "labels": {"kitchenhelper-preview": "yes"},
        "public_net": {"ipv4": {"ip": f"203.0.113.{server_id}"}},
    }


class FakeClient:
    def __init__(self, servers: list[dict[str, Any]] | None = None) -> None:
        self.existing = servers or []
        self.deleted: list[int] = []
        self.created: list[Candidate] = []
        self.labels: dict[int, dict[str, str]] = {}
        self.unavailable: set[str] = set()
        self.types = [
            {
                "name": name,
                "cores": 2,
                "memory": 4.0,
                "architecture": "x86",
                "prices": [{"location": "fsn1", "price_monthly": {"gross": price}}],
            }
            for name, price in (("cheap", "4"), ("next", "5"))
        ]

    def servers(self) -> list[dict[str, Any]]:
        return self.existing

    def server_types(self) -> list[dict[str, Any]]:
        return self.types

    def ensure_ssh_key(self, name: str, public_key: str) -> str:
        return name

    def create_server(
        self, *, name: str, candidate: Candidate, ssh_key: str, user_data: str
    ) -> dict[str, Any]:
        if candidate.server_type in self.unavailable:
            raise HetznerError("sold out", "resource_unavailable")
        self.created.append(candidate)
        server = make_server(50 + len(self.created), created="2026-11-30T00:00:00+00:00")
        self.existing = [server]
        return server

    def delete_server(self, server_id: int) -> None:
        self.deleted.append(server_id)
        self.existing = [s for s in self.existing if s["id"] != server_id]

    def set_labels(self, server_id: int, labels: dict[str, str]) -> None:
        self.labels[server_id] = labels


class FakeRemote:
    def __init__(
        self, *, fail_deploy: bool = False, requests: int = 0, unreachable: bool = False
    ) -> None:
        self.fail_deploy = fail_deploy
        self.requests = requests
        self.unreachable = unreachable
        self.commands: list[str] = []
        self.synced = 0
        self.files: dict[str, str] = {}

    def wait_until_ready(self) -> None:
        if self.unreachable:
            raise RemoteError("no answer")

    def sync(self, source: Any) -> None:
        self.synced += 1

    def write_file(self, path: str, content: str) -> None:
        self.files[path] = content
        self.commands.append(f"write {path}")

    def run(self, command: str) -> str:
        self.commands.append(command)
        if self.unreachable or (self.fail_deploy and "remote_up" in command):
            raise RemoteError("deploy failed")
        if "grep" in command:
            return "catalog: ingredients: 116 added, 0 already there, 0 invalid rows\n"
        if "logs" in command:
            line = '1.2.3.4 - - [x] "GET /accounts/login/ HTTP/1.1" 200 5 "-" "x"\n'
            return line * self.requests
        if "summary.txt" in command:
            return "Address: http://203.0.113.51\nTemporary password: abc\n"
        return ""


def run_up(client: FakeClient, remotes: list[FakeRemote], catalog_env: str = "") -> Any:
    queue = list(remotes)
    return up(
        client,
        make_remote=lambda ip: queue.pop(0),
        source=".",
        public_key="ssh-ed25519 AAA",
        now=NOW,
        catalog_env=catalog_env,
    )


def test_with_no_server_a_new_cheapest_one_is_created_and_deployed() -> None:
    client, remote = FakeClient(), FakeRemote()
    result = run_up(client, [remote])
    assert [c.server_type for c in client.created] == ["cheap"]
    assert result.reused is False
    assert result.url == "http://203.0.113.51"
    assert "Temporary password: abc" in result.credentials
    assert remote.synced == 1
    assert any("remote_up" in c for c in remote.commands)
    assert client.labels[51]["touched"] == str(int(NOW))


def test_catalog_settings_are_written_before_the_start_script_and_the_outcome_is_reported() -> None:
    remote = FakeRemote()
    result = run_up(FakeClient(), [remote], catalog_env="KH_CATALOG_GITHUB_TOKEN=s3cret\n")
    assert remote.files == {"/opt/kh-preview/catalog.env": "KH_CATALOG_GITHUB_TOKEN=s3cret\n"}
    write_at = remote.commands.index("write /opt/kh-preview/catalog.env")
    start_at = next(i for i, c in enumerate(remote.commands) if "remote_up" in c)
    assert write_at < start_at
    assert "116 added" in result.catalog


def test_without_catalog_settings_no_file_is_written() -> None:
    remote = FakeRemote()
    run_up(FakeClient(), [remote])
    assert remote.files == {}


def test_a_sold_out_type_falls_back_to_the_next_one() -> None:
    client = FakeClient()
    client.unavailable = {"cheap"}
    run_up(client, [FakeRemote()])
    assert [c.server_type for c in client.created] == ["next"]


def test_when_nothing_is_available_the_error_says_so() -> None:
    client = FakeClient()
    client.unavailable = {"cheap", "next"}
    with pytest.raises(HetznerError, match="No server type"):
        run_up(client, [FakeRemote()])


def test_other_api_errors_are_not_swallowed() -> None:
    client = FakeClient()

    def refuse(**kwargs: Any) -> dict[str, Any]:
        raise HetznerError("bad token", "unauthorized")

    client.create_server = refuse  # type: ignore[method-assign]
    with pytest.raises(HetznerError, match="bad token"):
        run_up(client, [FakeRemote()])


def test_a_running_server_is_reused_and_redeployed_without_creating_another() -> None:
    client = FakeClient([make_server(3)])
    remote = FakeRemote()
    result = run_up(client, [remote])
    assert client.created == [] and client.deleted == []
    assert result.reused is True
    assert client.labels[3]["touched"] == str(int(NOW))
    assert remote.synced == 1


def test_a_reused_server_that_cannot_be_deployed_is_replaced() -> None:
    client = FakeClient([make_server(3)])
    result = run_up(client, [FakeRemote(fail_deploy=True), FakeRemote()])
    assert client.deleted == [3]
    assert len(client.created) == 1
    assert result.reused is False


def test_a_failing_new_server_is_not_hidden() -> None:
    with pytest.raises(RemoteError):
        run_up(FakeClient(), [FakeRemote(fail_deploy=True)])


def test_stale_servers_are_removed_before_a_new_one_is_made() -> None:
    client = FakeClient([make_server(2, status="off")])
    run_up(client, [FakeRemote()])
    assert client.deleted == [2]
    assert len(client.created) == 1


def idle_check(client: FakeClient, remote: FakeRemote) -> str:
    return check_idle(client, make_remote=lambda ip: remote, now=NOW)


def test_checking_with_no_server_reports_none() -> None:
    assert idle_check(FakeClient(), FakeRemote()) == "none"


def test_a_server_with_recent_visits_is_kept() -> None:
    client = FakeClient([make_server(4)])
    assert idle_check(client, FakeRemote(requests=2)) == "active"
    assert client.deleted == []


def test_an_idle_server_is_deleted() -> None:
    client = FakeClient([make_server(4)])
    assert idle_check(client, FakeRemote()) == "deleted"
    assert client.deleted == [4]


def test_a_new_server_is_not_deleted_even_if_nobody_visited_yet() -> None:
    client = FakeClient([make_server(4, created="2027-01-15T07:30:00+00:00")])
    assert idle_check(client, FakeRemote()) == "active"


def test_a_recently_touched_server_is_kept() -> None:
    server = make_server(4)
    server["labels"]["touched"] = str(int(NOW - 600))
    assert idle_check(FakeClient([server]), FakeRemote()) == "active"


def test_an_unreachable_old_server_counts_as_idle_and_is_deleted() -> None:
    client = FakeClient([make_server(4)])
    assert idle_check(client, FakeRemote(unreachable=True)) == "deleted"


def test_a_server_that_is_not_running_is_cleaned_up() -> None:
    client = FakeClient([make_server(4, status="off")])
    assert idle_check(client, FakeRemote()) == "deleted"


def test_watching_stops_once_the_server_is_deleted() -> None:
    client = FakeClient([make_server(4)])
    sleeps: list[float] = []
    clock = [NOW]

    def sleep(seconds: float) -> None:
        sleeps.append(seconds)
        clock[0] += seconds

    outcome = watch(
        client,
        make_remote=lambda ip: FakeRemote(),
        clock=lambda: clock[0],
        sleep=sleep,
        interval=300,
        max_seconds=HOUR * 5,
    )
    assert outcome == "deleted"
    assert sleeps == []  # it was already idle on the first look


def test_watching_gives_up_politely_at_the_time_limit() -> None:
    client = FakeClient([make_server(4)])
    clock = [NOW]

    def sleep(seconds: float) -> None:
        clock[0] += seconds

    outcome = watch(
        client,
        make_remote=lambda ip: FakeRemote(requests=1),
        clock=lambda: clock[0],
        sleep=sleep,
        interval=300,
        max_seconds=900,
    )
    assert outcome == "timeout"
    assert client.deleted == []
