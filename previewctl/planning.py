"""Pure decisions about the preview server: which type to buy, what to reuse, when it is idle."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

LABEL_KEY = "kitchenhelper-preview"
LABEL_VALUE = "yes"
TOUCHED_LABEL = "touched"
# Bump when the layout on the server changes; servers with another value are replaced.
# Version 2: one folder, Docker project and port per deployment, several side by side.
LAYOUT_LABEL = "layout"
LAYOUT_VERSION = "2"
MAX_NAME_LENGTH = 24
DEFAULT_NAME = "preview"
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


def slugify(name: str) -> str:
    """A short name safe for folders, Docker project names and shell commands."""
    text = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return text[:MAX_NAME_LENGTH].strip("-") or DEFAULT_NAME


def _current_layout(server: dict[str, Any]) -> bool:
    return bool(server.get("labels", {}).get(LAYOUT_LABEL) == LAYOUT_VERSION)


def plan(servers: list[dict[str, Any]]) -> Plan:
    """Reuse the newest running server with the current layout; everything else is stale."""
    running = [s for s in servers if s["status"] == "running" and _current_layout(s)]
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


@dataclass(frozen=True)
class Deployment:
    """One preview living on the server: its name, its port and when it was last deployed."""

    name: str
    port: int | None
    touched: float | None


def parse_deployments(text: str) -> list[Deployment]:
    """Read the server's listing: one ``name port touched`` line per deployment."""
    found: list[Deployment] = []
    for line in text.splitlines():
        parts = line.split()
        if not parts:
            continue
        port = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else None
        touched = float(parts[2]) if len(parts) > 2 and parts[2].isdigit() else None
        found.append(Deployment(parts[0], port, touched))
    return found


def deployment_idle(
    deployment: Deployment,
    *,
    now: float,
    recent_requests: int,
    idle_seconds: float = IDLE_SECONDS,
) -> bool:
    """True when nobody visited this deployment for an hour and it was deployed over an hour ago."""
    return recent_requests == 0 and now - (deployment.touched or 0.0) >= idle_seconds
