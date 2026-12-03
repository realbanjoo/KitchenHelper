# Implementation Report: Theming (System / Light / Dark)

## Summary
A Theme section (System, Light, Dark) in the account menu. The choice is a `kh_theme` cookie on the device,
applied by `core/static/core/theme.js` in the head before first paint (also on saved offline pages and after
back/forward), with a no-JavaScript form fallback (`core:set_theme`). Dark colours exist twice in `app.css`
(phone setting, menu choice); a test keeps them identical.

## Assessment vs Reality
| Metric | Predicted | Actual |
|---|---|---|
| Complexity | Medium | Medium |
| Confidence | 9/10 | One pass plus review fixes |
| Files changed | 14 | 17 |

## Deviations from Plan
- Buttons use `aria-pressed` (not `aria-current`) and a polite status line ("Theme: Dark"), after the accessibility review.
- The check mark and the menu arrow get empty alternative text so they are not read out.
- Theme and Language groups are labelled (`role="group"`).
- The open menu scrolls on short screens (it was cut off in landscape); `100vh` fallback before `100dvh`.
- `core:set_theme` registered in `core/offline.py`; `test_layout.py` now also runs with a chosen theme that differs from the phone's.
- `offline.html` and `500.html` colours aligned to the tokens, with a test.
- Back/forward cache refresh (`pageshow`) and a stricter bar-colour guard, from the code review.

## Validation
`./scripts/checks.sh`: 1549 passed, 97% coverage. `uv run pytest -m e2e`: 32 passed (8 new in `tests/e2e/test_theme.py`).

## Not done / unverified
- No axe scan and no screen-reader test; the accessibility findings come from a code audit.
- `click-path-audit` skill not run; the click paths (JS click, keyboard, Escape, offline, no-JS form, blocked cookies) are covered by the browser tests instead.
- Screenshots viewed for the stock page only (Light on a dark phone, French dark); the other pages and sizes are only checked for overflow and layout by the test.
- Left out on purpose: "System (match device)" wording, other palettes, account storage, admin colours.
