"""Tests for the pure decisions about the preview server."""

from typing import Any

import pytest

from previewctl.planning import (
    Candidate,
    candidates,
    count_requests,
    is_idle,
    parse_created,
    plan,
)

pytestmark = pytest.mark.unit


def server_type(name: str, price: str, **overrides: Any) -> dict[str, Any]:
    item: dict[str, Any] = {
        "name": name,
        "cores": 2,
        "memory": 4.0,
        "architecture": "x86",
        "deprecated": False,
        "prices": [{"location": "fsn1", "price_monthly": {"gross": price}}],
    }
    item.update(overrides)
    return item


def test_candidates_are_cheapest_first_and_skip_unsuitable_types() -> None:
    types = [
        server_type("pricey", "9.99"),
        server_type("cheap", "4.15"),
        server_type("tiny", "2.00", memory=2.0),
        server_type("one-core", "2.00", cores=1),
        server_type("arm", "3.00", architecture="arm"),
        server_type("old", "1.00", deprecated=True),
        server_type("announced", "1.00", deprecation={"unavailable_after": "2030-01-01"}),
    ]
    assert [c.server_type for c in candidates(types)] == ["cheap", "pricey"]


def test_candidates_only_use_the_preferred_locations() -> None:
    item = server_type("cheap", "4.00")
    item["prices"] = [
        {"location": "ash", "price_monthly": {"gross": "1.00"}},
        {"location": "hel1", "price_monthly": {"gross": "4.00"}},
        {"location": "fsn1", "price_monthly": {"gross": "4.00"}},
    ]
    assert candidates([item]) == [Candidate("cheap", "fsn1", 4.0), Candidate("cheap", "hel1", 4.0)]


def server(server_id: int, status: str, created: str) -> dict[str, Any]:
    return {"id": server_id, "status": status, "created": created}


def test_with_no_servers_a_new_one_is_created() -> None:
    result = plan([])
    assert (result.action, result.keep, result.delete) == ("create", None, ())


def test_a_running_server_is_reused() -> None:
    running = server(1, "running", "2026-11-30T10:00:00+00:00")
    result = plan([running])
    assert (result.action, result.keep, result.delete) == ("reuse", running, ())


def test_only_the_newest_running_server_is_kept_and_the_rest_are_deleted() -> None:
    old = server(1, "running", "2026-11-30T08:00:00+00:00")
    new = server(2, "running", "2026-11-30T10:00:00+00:00")
    stuck = server(3, "off", "2026-11-30T11:00:00+00:00")
    result = plan([old, new, stuck])
    assert result.keep == new
    assert set(map(id, result.delete)) == {id(old), id(stuck)}


def test_servers_that_are_not_running_are_replaced() -> None:
    stuck = server(1, "off", "2026-11-30T10:00:00+00:00")
    result = plan([stuck])
    assert (result.action, result.delete) == ("create", (stuck,))


def test_parse_created_reads_the_hetzner_timestamp() -> None:
    assert parse_created("2026-11-30T10:00:00+00:00") == 1796032800.0


NOW = 100_000.0
HOUR = 3600.0


@pytest.mark.parametrize(
    ("created", "touched", "requests", "expected"),
    [
        (NOW - 2 * HOUR, None, 0, True),
        (NOW - 2 * HOUR, None, 3, False),
        (NOW - 0.5 * HOUR, None, 0, False),
        (NOW - 2 * HOUR, NOW - 0.5 * HOUR, 0, False),
        (NOW - 2 * HOUR, NOW - 1.5 * HOUR, 0, True),
    ],
)
def test_a_server_is_idle_after_an_hour_with_no_visits(
    created: float, touched: float | None, requests: int, expected: bool
) -> None:
    assert is_idle(now=NOW, created=created, touched=touched, recent_requests=requests) is expected


def access(method: str, path: str) -> str:
    return f'1.2.3.4 - - [30/Nov/2026:10:00:00 +0000] "{method} {path} HTTP/1.1" 200 5 "-" "x"'


def test_only_real_visits_are_counted() -> None:
    log = "\n".join(
        [
            access("GET", "/healthz"),
            access("GET", "/static/css/app.css"),
            access("GET", "/accounts/login/"),
            access("POST", "/households/new/"),
            "[2026-11-30 10:00:04] [7] [INFO] Booting worker with pid: 7",
        ]
    )
    assert count_requests(log) == 2
