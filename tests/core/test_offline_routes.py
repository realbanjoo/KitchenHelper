"""The service worker and the prefetcher agree with the URL configuration (see core/offline.py)."""

import json
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Any

import pytest
from django.urls import URLPattern, URLResolver, get_resolver, reverse

from core.offline import ROUTES

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parents[2]
HOUSEHOLD = str(uuid.uuid4())
SKIPPED_NAMESPACES = {"admin", "curation"}
HARNESS = r"""
const fs = require("fs");
const vm = require("vm");
const root = process.argv[1];
const urls = JSON.parse(fs.readFileSync(0, "utf8"));
const sw = vm.createContext({ self: { addEventListener() {} }, importScripts() {}, URL,
  URLSearchParams, caches: {}, fetch() {}, crypto: {} });
vm.runInContext(fs.readFileSync(root + "/core/static/core/sw.js", "utf8"), sw);
const win = {};
const pf = vm.createContext({ window: win, document: { body: { hasAttribute: () => false } },
  navigator: {}, location: {}, URL, localStorage: {} });
vm.runInContext(fs.readFileSync(root + "/core/static/core/offline-prefetch.js", "utf8"), pf);
const out = {};
for (const [name, path] of Object.entries(urls)) {
  const url = new URL(path, "https://x.test");
  const isSaved = vm.runInContext("isSavedPage", sw);
  const saved = isSaved(url) || vm.runInContext("FOODS_LIST", sw).test(url.pathname);
  out[name] = { saved: !!saved, prefetch: win.khPrefetchWanted.test(url.pathname) };
}
console.log(JSON.stringify(out));
"""


def named_routes(patterns: list[Any], namespace: str = "") -> dict[str, URLPattern]:
    found: dict[str, URLPattern] = {}
    for item in patterns:
        if isinstance(item, URLResolver):
            if item.namespace in SKIPPED_NAMESPACES:
                continue
            prefix = f"{item.namespace}:" if item.namespace else ""
            found.update(named_routes(item.url_patterns, namespace + prefix))
        elif item.name:
            found[namespace + item.name] = item
    return found


def sample_address(name: str, pattern: URLPattern) -> str:
    kwargs: dict[str, Any] = {}
    for key, converter in pattern.pattern.converters.items():
        if key == "household_id":
            kwargs[key] = HOUSEHOLD
        else:
            kwargs[key] = 1 if type(converter).__name__ == "IntConverter" else "abc"
    return reverse(name, kwargs=kwargs)


def test_every_named_route_has_a_place_in_the_offline_table() -> None:
    names = {n for n in named_routes(get_resolver().url_patterns) if n.split(":")[0] != "admin"}
    assert names - set(ROUTES) == set(), "decide in core/offline.py whether the page is kept"
    assert set(ROUTES) - names == set(), "core/offline.py names a route that no longer exists"


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_browser_scripts_keep_exactly_the_pages_the_table_says() -> None:
    routes = named_routes(get_resolver().url_patterns)
    addresses = {name: sample_address(name, routes[name]) for name in ROUTES}
    out = subprocess.run(  # noqa: S603 - fixed argument list, no user input
        [shutil.which("node") or "node", "-e", HARNESS, str(ROOT)],
        input=json.dumps(addresses),
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    verdicts = json.loads(out)
    wrong = {
        name: {"table": ROUTES[name]._asdict(), "scripts": verdicts[name]}
        for name in ROUTES
        if verdicts[name] != ROUTES[name]._asdict()
    }
    assert wrong == {}
