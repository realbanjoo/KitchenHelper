"""Tests for starting, reusing and removing the preview server and its deployments."""

import re
from typing import Any

import pytest

from previewctl.hetzner import HetznerError
from previewctl.planning import LAYOUT_VERSION, Candidate
from previewctl.remote import RemoteError
from previewctl.service import check_idle, destroy_all, up, watch

pytestmark = pytest.mark.unit

NOW = 1_800_000_000.0
LONG_AGO = "2026-01-01T00:00:00+00:00"  # far more than an hour before NOW
HOUR = 3600


def make_server(
    server_id: int = 1,
    status: str = "running",
    created: str = LONG_AGO,
    layout: str | None = LAYOUT_VERSION,
    touched: float | None = None,
) -> dict[str, Any]:
    labels = {"kitchenhelper-preview": "yes"}
    if layout:
        labels["layout"] = layout
    if touched is not None:
        labels["touched"] = str(int(touched))
    return {
        "id": server_id,
        "status": status,
        "created": created,
        "labels": labels,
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
    """Stands in for the server. ``deployments`` is the listing text the server would print."""

    def __init__(
        self,
        *,
        fail_deploy: bool = False,
        unreachable: bool = False,
        deployments: str = "",
        requests: dict[str, int] | None = None,
        port: str = "8001",
    ) -> None:
        self.fail_deploy = fail_deploy
        self.unreachable = unreachable
        self.deployments = deployments
        self.requests = requests or {}
        self.port = port
        self.commands: list[str] = []
        self.synced: list[str] = []
        self.files: dict[str, str] = {}

    def wait_until_ready(self) -> None:
        if self.unreachable:
            raise RemoteError("no answer")

    def sync(self, source: Any, destination: str) -> None:
        self.synced.append(destination)

    def write_file(self, path: str, content: str) -> None:
        self.files[path] = content
        self.commands.append(f"write {path}")

    def run(self, command: str) -> str:
        self.commands.append(command)
        if self.unreachable:
            raise RemoteError("no answer")
        if "for d in" in command:
            return self.deployments
        if "remote_up" in command:
            if self.fail_deploy:
                raise RemoteError("deploy failed")
            return ""
        match = re.search(r"-p kh-(\S+) logs --since", command)
        if match:
            line = '1.2.3.4 - - [x] "GET /accounts/login/ HTTP/1.1" 200 5 "-" "x"\n'
            return line * self.requests.get(match.group(1), 0)
        if "grep" in command:
            return "catalog: ingredients: 116 added, 0 already there, 0 invalid rows\n"
        if command.endswith("/port"):
            return f"{self.port}\n"
        if "summary.txt" in command:
            return "Address: http://203.0.113.51:8001\nTemporary password: abc\n"
        return ""


def run_up(
    client: FakeClient,
    remotes: list[FakeRemote],
    name: str = "main",
    server_env: str = "",
) -> Any:
    queue = list(remotes)
    return up(
        client,
        make_remote=lambda ip: queue.pop(0),
        source=".",
        public_key="ssh-ed25519 AAA",
        now=NOW,
        name=name,
        server_env=server_env,
    )


# --- Starting and reusing --------------------------------------------------------------------


def test_with_no_server_a_new_cheapest_one_is_created_and_the_name_deployed() -> None:
    client, remote = FakeClient(), FakeRemote(port="8001")
    result = run_up(client, [remote], name="main")
    assert [c.server_type for c in client.created] == ["cheap"]
    assert result.reused is False
    assert result.url == "http://203.0.113.51:8001"
    assert "Temporary password: abc" in result.credentials
    assert remote.synced == ["/opt/kh/main/src"]
    assert any(c.endswith("sh deploy/preview/remote_up.sh main") for c in remote.commands)
    assert client.labels[51]["touched"] == str(int(NOW))


def test_a_running_server_is_reused_for_a_second_name_without_touching_the_first() -> None:
    client = FakeClient([make_server(3)])
    remote = FakeRemote(port="8002")
    result = run_up(client, [remote], name="feature-x")
    assert client.created == [] and client.deleted == []
    assert result.reused is True and result.url == "http://203.0.113.3:8002"
    assert remote.synced == ["/opt/kh/feature-x/src"]
    assert not any("rm " in c or "down" in c for c in remote.commands)
    assert client.labels[3]["touched"] == str(int(NOW))


def test_the_name_is_made_safe_before_it_reaches_a_shell_command() -> None:
    remote = FakeRemote()
    run_up(FakeClient(), [remote], name="Feature/X; rm -rf /")
    assert remote.synced == ["/opt/kh/feature-x-rm-rf/src"]
    assert not any(";" in c for c in remote.commands)


def test_settings_are_written_after_the_copy_and_before_the_start_script() -> None:
    remote = FakeRemote()
    run_up(FakeClient(), [remote], server_env="KH_ADMIN_PASSWORD=s3cret\n")
    assert remote.files == {"/opt/kh-preview/server.env": "KH_ADMIN_PASSWORD=s3cret\n"}
    write_at = remote.commands.index("write /opt/kh-preview/server.env")
    start_at = next(i for i, c in enumerate(remote.commands) if "remote_up" in c)
    assert write_at < start_at


def test_the_catalog_outcome_is_read_from_this_deployments_own_project() -> None:
    remote = FakeRemote()
    result = run_up(FakeClient(), [remote], name="feature-x")
    assert "116 added" in result.catalog
    assert any("-p kh-feature-x logs" in c and "grep" in c for c in remote.commands)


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


def test_an_unreachable_reused_server_is_replaced_and_the_name_deployed_on_the_new_one() -> None:
    client = FakeClient([make_server(3)])
    result = run_up(client, [FakeRemote(unreachable=True), FakeRemote(port="8001")])
    assert client.deleted == [3] and len(client.created) == 1
    assert result.reused is False


def test_a_failing_deployment_never_deletes_a_server_that_other_previews_live_on() -> None:
    client = FakeClient([make_server(3)])
    with pytest.raises(RemoteError, match="deploy failed"):
        run_up(client, [FakeRemote(fail_deploy=True)], name="broken-branch")
    assert client.deleted == [] and client.created == []


def test_a_failing_new_server_is_not_hidden() -> None:
    with pytest.raises(RemoteError):
        run_up(FakeClient(), [FakeRemote(fail_deploy=True)])


def test_stale_servers_and_servers_with_an_older_layout_are_removed_first() -> None:
    client = FakeClient([make_server(2, status="off"), make_server(4, layout=None)])
    run_up(client, [FakeRemote()])
    assert sorted(client.deleted) == [2, 4]
    assert len(client.created) == 1


# --- The idle rule: the server goes only when every deployment is idle ------------------------


OLD = int(NOW - 2 * HOUR)
RECENT = int(NOW - 600)


def idle_check(client: FakeClient, remote: FakeRemote) -> str:
    return check_idle(client, make_remote=lambda ip: remote, now=NOW)


def test_checking_with_no_server_reports_none() -> None:
    assert idle_check(FakeClient(), FakeRemote()) == "none"


def test_a_server_where_every_deployment_is_idle_is_deleted() -> None:
    client = FakeClient([make_server(4)])
    remote = FakeRemote(deployments=f"main 8001 {OLD}\nfeature-x 8002 {OLD}\n")
    assert idle_check(client, remote) == "deleted"
    assert client.deleted == [4]


def test_one_busy_deployment_keeps_the_whole_server_alive() -> None:
    client = FakeClient([make_server(4)])
    remote = FakeRemote(
        deployments=f"main 8001 {OLD}\nfeature-x 8002 {OLD}\n", requests={"feature-x": 2}
    )
    assert idle_check(client, remote) == "active"
    assert client.deleted == []


def test_a_recently_deployed_preview_keeps_the_server_even_with_no_visits_yet() -> None:
    client = FakeClient([make_server(4)])
    remote = FakeRemote(deployments=f"main 8001 {OLD}\nnew-one 8002 {RECENT}\n")
    assert idle_check(client, remote) == "active"


def test_each_deployments_visits_are_read_from_its_own_docker_project() -> None:
    remote = FakeRemote(deployments=f"main 8001 {OLD}\nfeature-x 8002 {OLD}\n")
    idle_check(FakeClient([make_server(4)]), remote)
    projects = {m.group(1) for c in remote.commands if (m := re.search(r"-p kh-(\S+) logs", c))}
    assert projects == {"main", "feature-x"}


def test_an_unreadable_deployment_log_counts_as_no_visits_not_a_crash() -> None:
    class Flaky(FakeRemote):
        def run(self, command: str) -> str:
            if "-p kh-bad logs" in command:
                raise RemoteError("docker failed")
            return super().run(command)

    client = FakeClient([make_server(4)])
    assert idle_check(client, Flaky(deployments=f"bad 8001 {OLD}\n")) == "deleted"


def test_a_server_with_no_deployments_follows_its_own_age() -> None:
    assert idle_check(FakeClient([make_server(4)]), FakeRemote(deployments="")) == "deleted"
    fresh = make_server(4, created="2027-01-15T07:30:00+00:00")
    assert idle_check(FakeClient([fresh]), FakeRemote(deployments="")) == "active"


def test_a_recently_touched_server_is_kept_even_if_every_listed_deployment_looks_idle() -> None:
    client = FakeClient([make_server(4, touched=NOW - 600)])
    assert idle_check(client, FakeRemote(deployments=f"main 8001 {OLD}\n")) == "active"


def test_an_unreachable_old_server_counts_as_idle_and_is_deleted() -> None:
    client = FakeClient([make_server(4)])
    assert idle_check(client, FakeRemote(unreachable=True)) == "deleted"


def test_a_server_that_is_not_running_is_cleaned_up() -> None:
    client = FakeClient([make_server(4, status="off")])
    assert idle_check(client, FakeRemote()) == "deleted"


# --- Removing everything ---------------------------------------------------------------------


def test_destroying_removes_every_preview_server_and_so_every_deployment() -> None:
    client = FakeClient([make_server(4), make_server(5, status="off"), make_server(6, layout=None)])
    assert destroy_all(client) == 3
    assert sorted(client.deleted) == [4, 5, 6]


def test_destroying_when_there_is_nothing_removes_nothing() -> None:
    assert destroy_all(FakeClient()) == 0


# --- Watching --------------------------------------------------------------------------------


def test_watching_stops_once_the_server_is_deleted() -> None:
    client = FakeClient([make_server(4)])
    sleeps: list[float] = []
    clock = [NOW]

    def sleep(seconds: float) -> None:
        sleeps.append(seconds)
        clock[0] += seconds

    outcome = watch(
        client,
        make_remote=lambda ip: FakeRemote(deployments=f"main 8001 {OLD}\n"),
        clock=lambda: clock[0],
        sleep=sleep,
        interval=300,
        max_seconds=HOUR * 5,
    )
    assert outcome == "deleted" and sleeps == []


def test_watching_gives_up_politely_at_the_time_limit() -> None:
    client = FakeClient([make_server(4)])
    clock = [NOW]

    def sleep(seconds: float) -> None:
        clock[0] += seconds

    outcome = watch(
        client,
        make_remote=lambda ip: FakeRemote(deployments=f"main 8001 {OLD}\n", requests={"main": 1}),
        clock=lambda: clock[0],
        sleep=sleep,
        interval=300,
        max_seconds=900,
    )
    assert outcome == "timeout" and client.deleted == []
