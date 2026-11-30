"""Pure decisions about the preview server: which type to buy, what to reuse, when it is idle."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

LABEL_KEY = "kitchenhelper-preview"
LABEL_VALUE = "yes"
TOUCHED_LABEL = "touched"
IDLE_SECONDS = 3600
MIN_CORES = 2
MIN_MEMORY_GB = 4.0  # the image is built on the server, which needs room
PREFERRED_LOCATIONS = ("fsn1", "nbg1", "hel1")
# Requests that do not mean a person is using the preview.
IGNORED_PATH_PREFIXES = ("/healthz", "/static/")
_REQUEST_LINE = re.compile(r'"[A-Z]+ (\S+) HTTP/[\d.]+"')


@dataclass(frozen=True)
class Candidate:
    server_type: str
    location: str
    monthly_price: float


@dataclass(frozen=True)
class Plan:
    action: str  # "create" or "reuse"
    keep: dict[str, Any] | None
    delete: tuple[dict[str, Any], ...]


def candidates(
    server_types: list[dict[str, Any]], locations: Sequence[str] = PREFERRED_LOCATIONS
) -> list[Candidate]:
    """Suitable (type, location) pairs, cheapest first."""
    found: list[Candidate] = []
    for item in server_types:
        if item.get("architecture") != "x86":
            continue
        if item.get("deprecated") or item.get("deprecation"):
            continue
        if item["cores"] < MIN_CORES or item["memory"] < MIN_MEMORY_GB:
            continue
        for price in item.get("prices", []):
            if price["location"] in locations:
                found.append(
                    Candidate(
                        item["name"], price["location"], float(price["price_monthly"]["gross"])
                    )
                )
    return sorted(found, key=lambda c: (c.monthly_price, locations.index(c.location)))


def plan(servers: list[dict[str, Any]]) -> Plan:
    """Reuse the newest running server; everything else is stale and goes."""
    running = [s for s in servers if s["status"] == "running"]
    if not running:
        return Plan("create", None, tuple(servers))
    keep = max(running, key=lambda s: parse_created(s["created"]))
    return Plan("reuse", keep, tuple(s for s in servers if s is not keep))


def parse_created(value: str) -> float:
    return datetime.fromisoformat(value).timestamp()


def is_idle(
    *,
    now: float,
    created: float,
    touched: float | None,
    recent_requests: int,
    idle_seconds: float = IDLE_SECONDS,
) -> bool:
    """True when nobody visited for an hour and the server is at least an hour old."""
    last_start = max(created, touched or 0.0)
    return recent_requests == 0 and now - last_start >= idle_seconds


def count_requests(log_text: str) -> int:
    """Count web requests in gunicorn's access log, ignoring health checks and static files."""
    total = 0
    for match in _REQUEST_LINE.finditer(log_text):
        if not match.group(1).startswith(IGNORED_PATH_PREFIXES):
            total += 1
    return total
