"""Which pages the phone keeps for offline use: the table the two browser scripts are held to.

``sw.js`` (what the service worker saves) and ``offline-prefetch.js`` (what is fetched ahead)
each carry their own address patterns. ``tests/core/test_offline_routes.py`` runs both scripts
against every named address of the project and compares the answers with this table, so the
scripts cannot drift from the URL configuration. A new named route must be added here: that is
the moment to decide whether its page is worth keeping.
"""

from typing import NamedTuple


class Kept(NamedTuple):
    """What the browser does with a page."""

    saved: bool  # the service worker keeps a copy of the page when it is visited
    prefetch: bool  # the page is fetched ahead from the pages one or two taps away


BOTH = Kept(saved=True, prefetch=True)
SAVED_ONLY = Kept(saved=True, prefetch=False)
NEITHER = Kept(saved=False, prefetch=False)

# Every named address, by url name. Addresses that only accept POST are never pages to keep:
# NEITHER is their answer too, unless the service worker's pattern happens to cover them (it is
# harmless: only a 200 page is saved, and a POST-only address answers 405).
ROUTES: dict[str, Kept] = {
    "accounts:login": NEITHER,
    "accounts:logout": NEITHER,
    "accounts:password_change": NEITHER,
    "accounts:password_reset": NEITHER,
    "accounts:password_reset_done": NEITHER,
    "accounts:password_reset_confirm": NEITHER,
    "accounts:password_reset_complete": NEITHER,
    "households:list": BOTH,
    "households:create": NEITHER,
    "households:detail": NEITHER,  # the members page, under the More tab
    "households:more": BOTH,
    "households:invite": NEITHER,
    "households:leave": NEITHER,
    "households:promote": NEITHER,
    "households:demote": NEITHER,
    "households:remove": NEITHER,
    "households:join": NEITHER,
    "inventory:stock": BOTH,
    "inventory:add": BOTH,
    "inventory:foods_json": BOTH,  # saved by its own rule in sw.js (the food list)
    "inventory:add_food": NEITHER,
    "inventory:edit": BOTH,
    "inventory:used": BOTH,
    "inventory:step": Kept(
        saved=True, prefetch=False
    ),  # POST only; the queue rule in sw.js saves it
    "inventory:move": BOTH,
    "inventory:discard": BOTH,
    "inventory:food_new": BOTH,
    "inventory:food_review": NEITHER,  # the review is never kept: it must be fresh
    "inventory:history": BOTH,
    "inventory:tools": BOTH,
    "inventory:tool_add": NEITHER,
    "inventory:tool_remove": SAVED_ONLY,  # POST only
    "inventory:tool_toggle": SAVED_ONLY,  # POST only
    "recipes:list": BOTH,
    "recipes:create": BOTH,
    "recipes:edit": BOTH,
    "recipes:detail": BOTH,
    "recipes:copy": NEITHER,
    "recipes:delete": BOTH,
    "plans:plan": BOTH,
    "plans:add": BOTH,
    "plans:edit": BOTH,
    "plans:delete": BOTH,
    "plans:cook": BOTH,
    "groceries:list": BOTH,
    "groceries:shop": SAVED_ONLY,
    "groceries:manual_add": NEITHER,  # POST only
    "groceries:manual_clear": SAVED_ONLY,  # POST only
    "groceries:manual_toggle": SAVED_ONLY,  # POST only
    "groceries:manual_remove": SAVED_ONLY,  # POST only
    "core:home": NEITHER,
    "core:healthz": NEITHER,
    "core:manifest": NEITHER,
    "core:sync": BOTH,
    "core:offline": NEITHER,  # saved when the worker installs, not when visited
    "core:service_worker": NEITHER,
    "core:set_language": NEITHER,
    "core:set_theme": NEITHER,
}
