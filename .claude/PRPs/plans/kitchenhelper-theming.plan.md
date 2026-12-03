# Plan: Theming (System / Light / Dark)

## Summary
Dark mode exists today, but only follows the phone's setting. Add a "Theme" choice to the account menu (System, Light, Dark) that overrides it, is remembered per device in a cookie, is applied before first paint (no flash), and also works offline and for cached pages. No new palette: the existing light and dark token sets are reused.

## User Story
As someone cooking on my phone, I want to pick light or dark inside the app, so that the screen suits the kitchen (bright counter, dim evening) whatever my phone is set to.

## Problem → Solution
Colours switch only through `@media (prefers-color-scheme: dark)`; there is no way to override → a three-way choice (System default, Light, Dark) in the menu, stored in a cookie, applied by a `data-theme` attribute on `<html>`.

## Metadata
- **Complexity**: Medium
- **Source PRD**: N/A (decisions from the user: scope = Light / Dark / System only; storage = cookie only, per device)
- **PRD Phase**: N/A
- **Estimated Files**: 14 (3 new)

---

## UX Design

### Before
```
Menu ▾
┌──────────────────┐
│ Households       │
│ Change password  │
│ Language         │
│ English ✓ Français│
│ Sign out         │
└──────────────────┘
Theme = whatever the phone says. No choice.
```

### After
```
Menu ▾
┌──────────────────┐
│ Households       │
│ Change password  │
│ Language         │
│ English ✓        │
│ Français         │
│ Theme            │
│ System ✓         │
│ Light            │
│ Dark             │
│ Sign out         │
└──────────────────┘
Tap Dark: page turns dark at once, menu stays open, choice kept on this phone.
```

### Interaction Changes
| Touchpoint | Before | After | Notes |
|---|---|---|---|
| Menu | Language only | "Theme" label + three items below Language | Same `menu-item` + `aria-current="true"` pattern as language |
| Page load | OS decides | Cookie decides, else OS | Head script sets `data-theme` before CSS paints |
| Browser bar colour | Follows OS | Follows the chosen theme | `theme-color` metas are updated by the script |
| Signed-out pages (login) | OS decides | Same menu, same choice | Menu is in `base.html`, shown to everyone |
| Offline | Works (cached HTML) | Works: the choice is read from the cookie on the phone, not from the cached HTML | Server-rendered attribute can be stale in cached pages; the script corrects it |
| No JavaScript | OS decides | Menu buttons are a real form: POST then redirect back | Server fallback, mirrors `set_language` |

---

## Mandatory Reading

| Priority | File | Lines | Why |
|---|---|---|---|
| P0 | `core/static/core/app.css` | 1-80 | Light tokens in `:root`, dark tokens in the media block, to be restated for the manual override |
| P0 | `core/templates/base.html` | 1-60 | `<html>`, theme-color metas, menu with the language form to mirror |
| P0 | `core/views.py` | 55-67 | `set_language`: pattern for a POST view that sets a cookie and redirects |
| P0 | `tests/core/test_frontend.py` | 105-175 | Contrast tests parse the dark block by splitting on `prefers-color-scheme: dark`; must keep working |
| P1 | `core/static/core/ui.js` | 60-80 | Menu behaviour (outside tap, Escape) |
| P1 | `tests/e2e/test_layout.py` | 1-30, 125-175 | Existing light/dark browser matrix (uses `color_scheme=`) |
| P1 | `core/static/core/sw.js` | 160-170 | Static files are cache-first, so `theme.js` works offline once seen |
| P1 | `tests/core/test_i18n.py` | 25-40 | Cookie-view test style |
| P2 | `core/templates/core/offline.html`, `core/templates/500.html` | all | Stand-alone pages with their own inline dark CSS |
| P2 | `docs/design-direction.md` | 1-30, sections on colour | Where to record the decision |
| P2 | `locale/fr/LC_MESSAGES/django.po` | tail | French strings are appended by hand (never `makemessages`) |

## External Documentation
No external research needed — feature uses established internal patterns and standard web APIs (`color-scheme`, `document.cookie`, `<meta name="theme-color">`).

| Topic | Key takeaway |
|---|---|
| `light-dark()` CSS function | Would let one token carry both values, but needs Safari 17.5+ / Chrome 123+; older phones would lose all colours. Rejected; keep the two explicit blocks. |
| `theme-color` meta | A `media` attribute makes the browser pick one; to force a colour, set both metas to the same value. |

---

## Patterns to Mirror

### SET_COOKIE_VIEW
```python
# SOURCE: core/views.py:60-67
@require_POST
def set_language(request: HttpRequest) -> HttpResponse:
    """Switch the interface language, and remember it on the account of a signed-in user."""
    response = django_set_language(request)
    code = request.POST.get("language", "")
    ...
    return response
```

### MENU_CHOICE_FORM
```html
<!-- SOURCE: core/templates/base.html:29-38 -->
<p class="menu-label">{% trans "Language" %}</p>
<form action="{% url 'core:set_language' %}" method="post" class="inline-form lang-form">
  {% csrf_token %}
  <input type="hidden" name="next" value="{{ request.get_full_path }}">
  ... <button type="submit" name="language" value="{{ code }}" class="menu-item"{% if code == LANGUAGE_CODE %} aria-current="true"{% endif %}>
```

### TOKEN_BLOCKS
```css
/* SOURCE: core/static/core/app.css:5-76 */
:root { --paper: #fbf6ec; ... color-scheme: light; }
@media (prefers-color-scheme: dark) { :root { --paper: #16120e; ... color-scheme: dark; } }
```

### CONTRAST_TESTS
```python
# SOURCE: tests/core/test_frontend.py:113-120
def _themes() -> dict[str, dict[str, str]]:
    css = CSS.read_text(encoding="utf-8")
    dark_start = css.index("prefers-color-scheme: dark")
    light = _tokens(css[:dark_start])
    dark = {**light, **_tokens(css[dark_start:])}
```

### BROWSER_SCHEME
```python
# SOURCE: tests/e2e/test_layout.py:140-147
context = browser.new_context(viewport={...}, color_scheme=scheme)
context.add_cookies([{"name": settings.LANGUAGE_COOKIE_NAME, "value": language, "url": base}])
```

---

## Files to Change

| File | Action | Justification |
|---|---|---|
| `core/static/core/theme.js` | CREATE | Blocking head script: read cookie, set `data-theme`, sync theme-color metas, handle menu clicks, sync `aria-current` |
| `core/static/core/app.css` | UPDATE | Dark tokens also under `:root[data-theme="dark"]`; media block excludes `data-theme="light"` |
| `core/templates/base.html` | UPDATE | `data-theme` on `<html>` from cookie, `<script src=theme.js>` in head, Theme section in menu |
| `core/views.py` | UPDATE | `set_theme` POST view (no-JS fallback), cookie constants |
| `core/urls.py` | UPDATE | `theme/` route |
| `core/templates/core/offline.html`, `core/templates/500.html` | UPDATE | Tiny inline script + selector so these pages obey the choice too |
| `locale/fr/LC_MESSAGES/django.po` | UPDATE | Theme, System, Light, Dark |
| `tests/core/test_theme.py` | CREATE | View, template and cookie tests |
| `tests/core/test_frontend.py` | UPDATE | Parse new blocks; assert both dark blocks are identical |
| `tests/e2e/test_theme.py` | CREATE | Browser: override both ways, persistence, offline, no flash |
| `docs/design-direction.md` | UPDATE | Record the theming decision |
| `docs/development.md` | UPDATE | One line: where tokens live, rule "edit both dark blocks" |
| `.claude/PRPs/plans/kitchenhelper-theming.plan.md` | CREATE | This plan |

## NOT Building
- No extra palettes, accent colours or high-contrast theme (the user chose Light / Dark / System only).
- No account-level storage and no migration (cookie only, per device).
- No change to `core/static/core/admin.css` (Django admin keeps its own scheme handling) and no change to `manifest` colours.
- No per-household theme.
- No transition animation between themes.

---

## Step-by-Step Tasks

### Task 0: Branch
- **ACTION**: `git fetch origin && git checkout -b claude/theming origin/main` (in the worktree or a fresh one; the ux-3 branch is merged).
- **VALIDATE**: `git log -1` shows the squash of #53; `./scripts/checks.sh` green before starting.

### Task 1: Tests first (RED) — view and template
- **ACTION**: Create `tests/core/test_theme.py`.
- **IMPLEMENT**:
  - POST `core:set_theme` with `theme=dark` and `next=/healthz` → 302 to `/healthz`, cookie `kh_theme` = `dark`, max-age one year, `samesite=Lax`, **not** httponly (script must read it).
  - `theme=light` sets `light`; `theme=system` deletes the cookie (max-age 0).
  - `theme=purple` → no cookie set, still redirects.
  - `next=https://evil.example/` → redirects to `/` (use `url_has_allowed_host_and_scheme`).
  - GET → 405.
  - Page with cookie `dark`: `<html ... data-theme="dark"`; menu item "Dark" has `aria-current="true"`, others not. Cookie `bogus` or none: no `data-theme`, "System" is current.
  - Login page (signed out) shows the Theme section.
  - `theme.js` is referenced in `<head>` before the stylesheet and has no `defer`/`async`.
- **MIRROR**: SET_COOKIE_VIEW, tests/core/test_i18n.py cookie test.
- **VALIDATE**: `uv run pytest tests/core/test_theme.py -q` fails (RED) for the right reason.

### Task 2: Tests first — CSS tokens
- **ACTION**: Update `tests/core/test_frontend.py`.
- **IMPLEMENT**:
  - `_themes()` reads the dark tokens from the `:root[data-theme="dark"]` block.
  - New test: the dark tokens in the `@media (prefers-color-scheme: dark)` block equal those in the `[data-theme="dark"]` block (same names and values). This is what stops the two copies drifting.
  - New test: the media block selector is `:root:not([data-theme="light"])`, so an explicit Light beats a dark phone.
  - Existing contrast tests keep running for both themes.
- **GOTCHA**: `_tokens` regex only reads `#rrggbb`; `--shadow: none` is ignored, fine, but compare `shadow` separately as raw text.
- **VALIDATE**: new tests fail, existing contrast tests still pass.

### Task 3: CSS
- **ACTION**: Edit `core/static/core/app.css` lines 50-77.
- **IMPLEMENT**:
```css
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) { /* dark tokens */ }
}
:root[data-theme="dark"] { /* the same dark tokens, kept identical (a test checks) */ }
```
  Keep `:root { color-scheme: light }`; add `:root[data-theme="light"] { color-scheme: light; }` only if needed (it is already the default).
- **MIRROR**: TOKEN_BLOCKS.
- **GOTCHA**: `color-scheme: dark` must sit in both dark blocks so scrollbars, form controls and the browser's default canvas go dark.
- **VALIDATE**: Task 2 tests pass; `test_every_colour_variable_the_stylesheet_uses_is_defined` passes.

### Task 4: `theme.js`
- **ACTION**: Create `core/static/core/theme.js` (plain ES5 like `ui.js`, wrapped in an IIFE, under 80 lines).
- **IMPLEMENT**:
  1. Read `kh_theme` from `document.cookie`; accept only `light` or `dark`.
  2. `apply(choice)`: set or remove `data-theme` on `document.documentElement`; update the two `meta[name=theme-color]`: with a choice, set both to the computed `--header` colour and `media="all"`; with "system", restore saved original `content`/`media` (saved in `dataset` on first run).
  3. Run `apply` immediately (script is in `<head>`, blocking).
  4. On `DOMContentLoaded`: sync `aria-current` on `[data-theme-choice]` buttons from the cookie (fixes cached pages).
  5. Delegated `click` on `[data-theme-choice]`: `preventDefault`, write the cookie (`path=/; max-age=31536000; SameSite=Lax`, plus `Secure` when `location.protocol === "https:"`; for system: `max-age=0`), call `apply`, move `aria-current`. The menu stays open; focus stays on the button.
- **GOTCHA**: Computed `--header` must be read after `data-theme` is set and CSS is parsed; call the meta update on `DOMContentLoaded` as well. Wrap `document.cookie` in try/catch (blocked cookies must not break the page).
- **VALIDATE**: Task 8 browser tests.

### Task 5: View, URL, template
- **ACTION**: Add `set_theme` to `core/views.py` and the route `theme/` named `set_theme` to `core/urls.py`; edit `base.html`.
- **IMPLEMENT**:
  - View: `@require_POST`; `theme` in `{"light","dark","system"}`; redirect target from `next` checked by `url_has_allowed_host_and_scheme(..., allowed_hosts={request.get_host()}, require_https=request.is_secure())`, else `/`; `dark`/`light` → `response.set_cookie(THEME_COOKIE, value, max_age=60*60*24*365, samesite="Lax", secure=request.is_secure(), httponly=False)`; `system` → `delete_cookie`. Annotate signatures; docstring says why the cookie is not httponly. Constants `THEME_COOKIE = "kh_theme"` and `THEMES = ("light", "dark")` live in `core/views.py` (single caller, YAGNI).
  - Template: `<html lang=... {% if request.COOKIES.kh_theme == "dark" or request.COOKIES.kh_theme == "light" %}data-theme="{{ request.COOKIES.kh_theme }}"{% endif %}>`; `<script src="{% static 'core/theme.js' %}"></script>` right after the theme-color metas, before the stylesheet link.
  - Menu: after the language form, `<p class="menu-label">{% trans "Theme" %}</p>` and a form `core:set_theme` (csrf, `next`) with three `button.menu-item[data-theme-choice]` items (`name="theme" value="system|light|dark"`), `aria-current="true"` on the active one (System when no valid cookie).
- **MIRROR**: SET_COOKIE_VIEW, MENU_CHOICE_FORM.
- **GOTCHA**: `request.COOKIES` in a template never raises; the value is compared against two literals, so nothing user-controlled is echoed unescaped. Cached pages carry the old server value; Task 4 step 3-4 corrects it. `lang-form` CSS applies to the language form only, so give the theme form the same `inline-form` classes and extend the `.lang-form` selector in app.css (line 218) to `.lang-form, .theme-form`.
- **VALIDATE**: Task 1 tests pass (GREEN).

### Task 6: Stand-alone pages
- **ACTION**: In `offline.html` and `500.html`, add a three-line inline script that sets `data-theme` from the cookie and change the inline CSS so the dark rules apply to `@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) ... }` and `:root[data-theme="dark"] ...`.
- **GOTCHA**: These pages cannot rely on the static file being cached; inline is correct here. Keep colours as they are (`#16120e` etc.); a test greps that they match the dark tokens.
- **VALIDATE**: test in `tests/core/test_theme.py` renders both and asserts the inline script and selectors exist; e2e offline test (Task 8).

### Task 7: French strings
- **ACTION**: Append to `locale/fr/LC_MESSAGES/django.po`: Theme → Thème, System → Système, Light → Clair, Dark → Sombre. First `grep` for existing msgids to avoid duplicates.
- **GOTCHA**: do not run `makemessages`; the translation test fails on empty or fuzzy entries.
- **VALIDATE**: `uv run pytest tests/core/test_translations.py -q`.

### Task 8: Browser tests
- **ACTION**: Create `tests/e2e/test_theme.py` (marker `e2e`, mirror `test_ux_quick_wins.py` fixtures).
- **IMPLEMENT** (390 px; check computed `background-color` of `body` against the token values):
  - OS dark + no cookie → dark; choose Light in the menu → light at once, menu still open, cookie set; reload → still light, and `data-theme` is already present at `DOMContentLoaded` (use `add_init_script` to record `document.documentElement.dataset.theme` at the first script tick).
  - OS light + choose Dark → dark; choose System → attribute removed, follows OS; `theme-color` meta content changes.
  - Cookie `dark` set before load on a cached page whose HTML says otherwise (load with cookie, then change cookie to `light`, reload via SW offline copy) → light.
  - Offline: after loading, `context.set_offline(True)`, switch theme in the menu → still works; open `/offline/` page → obeys the cookie.
  - Keyboard: Tab to a theme item, Enter activates, `aria-current` moves, Escape closes the menu.
  - Tab bar, cards, chips, error summary, soon/expired badges all legible in the override (spot-check screenshots, see Manual Validation).
- **VALIDATE**: `uv run pytest -m e2e tests/e2e/test_theme.py -q`.

### Task 9: Docs
- **ACTION**: `docs/design-direction.md`: add "Theming" (three choices, cookie `kh_theme`, `data-theme` on `<html>`, two dark blocks kept identical by a test, `theme.js` is the only place that writes the cookie besides the no-JS view); update the "Constraints: light and dark" line. `docs/development.md`: one line pointing at it.
- **VALIDATE**: read once for accuracy against the code.

### Task 10: Review and audits
- **ACTION**: run `code-reviewer` + `security-reviewer` (open-redirect check, cookie flags), `a11y-architect` / `accessibility` on the menu change, then `click-path-audit` on the theme buttons (JS click vs form POST, menu open/close, focus).
- **VALIDATE**: no CRITICAL or HIGH findings left.

---

## Testing Strategy

### Unit / integration tests
| Test | Input | Expected | Edge? |
|---|---|---|---|
| set dark | POST theme=dark | cookie `kh_theme=dark`, 1 year, Lax, not httponly | |
| set system | POST theme=system | cookie removed | |
| invalid value | POST theme=purple | no cookie, redirect | yes |
| open redirect | next=https://evil.example | redirect to `/` | yes |
| GET | GET | 405 | |
| render with cookie | cookie dark | `data-theme="dark"`, Dark current | |
| render bad cookie | cookie `"><script>` | no attribute, System current, nothing echoed | yes |
| signed out | login page | Theme section present | |
| script order | head | `theme.js` before CSS, not deferred | |
| token parity | CSS | media dark block == `[data-theme=dark]` block | yes |
| contrast | both themes | all pairs ≥ 4.5:1, focus ≥ 3:1 (existing tests) | |
| French | fr | Thème, Système, Clair, Sombre translated | |

### Edge Cases Checklist
- [ ] OS dark + Light choice, and OS light + Dark choice
- [ ] Cookies blocked: page still renders, script does not throw
- [ ] Cached HTML with a stale `data-theme` is corrected on load
- [ ] Offline switch works
- [ ] Open redirect rejected
- [ ] `Secure` flag only over HTTPS (local http dev still works)
- [ ] Printing / forced-colors mode unaffected (no hard-coded colours added)

---

## Validation Commands

### Static Analysis and Unit Tests
```bash
./scripts/checks.sh
```
EXPECT: ruff, mypy, bandit, Django checks clean; all tests pass; coverage ≥ 80% (currently ~97%).

### Browser tests
```bash
uv run pytest -m e2e -q
```
EXPECT: all pass, including the new theme tests.

### Manual Validation (browser, per CLAUDE.md)
- [ ] Screenshots at 390, 320, 768 and 1280 px for every page in `tests/e2e/test_layout.py`, with OS light + Dark chosen, and OS dark + Light chosen (the matrix today only covers OS-driven themes).
- [ ] No flash of the wrong theme on reload (slow CPU throttle in the browser).
- [ ] Menu fits at 320 px with three extra items and does not overflow the viewport (menu panel is `position: absolute; right: 0`; check height on a landscape phone, 30 rem max-height with scroll if needed).

## Acceptance Criteria
- [ ] Menu offers System, Light, Dark; the choice is kept per device and wins over the phone setting
- [ ] No flash on load; works offline and on cached pages; works without JavaScript (page reload)
- [ ] Contrast tests pass in both themes; the two dark blocks are provably identical
- [ ] EN and FR strings present
- [ ] `./scripts/checks.sh` and e2e green; code, security, accessibility reviews done; click-path audit done

## Completion Checklist
- [ ] Follows discovered patterns (language form, cookie view)
- [ ] Every function annotated; files under 800 lines (`app.css` is 517)
- [ ] No hard-coded colours added outside tokens (except the offline/500 inline CSS, already there)
- [ ] Docs updated

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Two copies of the dark tokens drift | Medium | A theme looks wrong for one path only | Parity unit test (Task 2) |
| Flash of wrong theme | Low | Ugly first paint | Blocking head script and server-rendered attribute; e2e check |
| Stale server-rendered attribute in cached pages | Medium | Wrong theme offline | Script re-applies from the cookie on every load |
| Menu grows too tall at 320 px / landscape | Medium | Items cut off | Visual check; cap height and scroll if needed |
| Cookie not readable by JS (flags) | Low | Choice ignored | Not httponly by design; test asserts it |
| Cookie sent with every request | Low | A few bytes | Accepted; tiny and per-device |

## Notes
- Decisions made with the user: scope = Light / Dark / System; storage = cookie only.
- Rejected: `light-dark()` (older iPhones would lose all colours), account-stored theme (migration, not asked for), `localStorage` (server could not render the attribute for the no-JS fallback).
- Branch for implementation: `claude/theming`, one PR to `main`, no stacking needed.
