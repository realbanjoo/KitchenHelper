# Third-party skills

Copied unmodified from public repositories. Not part of the KitchenHelper code. To update, copy the
folder again from the source at a newer commit and review the diff.

| Skill(s) | Source | Commit | Licence |
|---|---|---|---|
| `animate`, `animation-performance`, `animation-vocabulary`, `choreograph`, `find-animation-opportunities`, `improve-animations`, `remove-animations`, `review-animations`, `gestures` | https://github.com/emilkowalski/skills (`skills/`) | f2a50de | MIT (`emilkowalski-skills.LICENSE`) |
| `impeccable` v4.13.1 | https://github.com/pbakaus/impeccable (`.claude/skills/impeccable`) | 63469aa | Apache-2.0 (`impeccable.LICENSE`, `impeccable.NOTICE.md`) |
| `ui-ux-pro-max` v2.15.0 | https://github.com/nextlevelbuilder/ui-ux-pro-max-skill (`.claude/skills/ui-ux-pro-max`) | 16ee3db | MIT (`ui-ux-pro-max.LICENSE`) |

## Review notes (static inspection, nothing was executed)

- Emil Kowalski skills: Markdown only, no scripts.
- `ui-ux-pro-max`: Python scripts using only the standard library; no network calls, no subprocess,
  no `eval`/`exec`. Needs `python3`. Writes only temporary files.
- `impeccable`:
  - `scripts/impeccable` is a shell launcher. When no engine binary is present it downloads one
    from `github.com/pbakaus/impeccable/releases` and checks its SHA-256 against
    `scripts/engine-checksums.txt` (shipped in this same folder). Allow it only knowingly, or set
    `IMPECCABLE_BIN` to a binary you trust. The cloud network policy may block that download.
  - `scripts/live-browser*.js` are injected into a page by "live mode" and talk to
    `http://localhost`. `modern-screenshot.umd.js` is a bundled third-party library.
  - Its skill text can propose project hooks and writes under `.impeccable/`; review before accepting.
- Overlap: `impeccable` and `frontend-design-direction` / `make-interfaces-feel-better` (ECC) cover
  similar ground. `CLAUDE.md` still names the ECC skills for UI work.
