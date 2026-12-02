# REVIEW — A search palette, and a page for each person

> Adversarial QA by `code-review`, run in an isolated context (a fresh subagent). The correctness
> pass grades the branch diff against [`GOAL.md`](GOAL.md) + the repo's `AGENTS.md` § Invariants
> **only**; it does not see `PLAN.md`/`TECH.md`. Every finding cites an **executed** command, not
> an assertion.

- **Reviewed commit:** 8f79f47  ·  **Base:** main (9f100dc)  ·  **Date:** 2026-12-02
- **Verdict:** approved
- **Cycle:** 1 of ≤3 — mirrors `review.cycle` in `TECH.md`
- **Mode:** a full blind pass over the spec-excluded diff (17 files under `src/`, +662 / −17),
  held to proportion: findings graded by reach, one pass, spot checks where the risk warrants.

## Verification run

- Pre-flight: clean tree on `feature/search-palette`; `next_phase.py` reports all six phases done,
  `status: in_review`. GOAL commits (shape, plan-question ruling) both precede the first build
  commit: no contract drift.
- Spec-held gate, before the reviewer launched: `python -m tests.browser.palette --port 8901`
  (the frozen gate's module, run on a free port) → exit 0; its log read against the gate's own
  `missing("P6", …)` → **68 of 68** owed check labels printed `ok`; the gate's `runs_palette`
  confirms `tests/browser/smoke.py` imports and calls `palette.palette` (log:
  `.local/review1/gate-palette-P6.log`).
- `uv run ruff check . && uv run ruff format --check .` → "All checks passed!", "267 files already
  formatted", exit 0.
- `uv run pytest` → exit 0, about 865 tests, no failures or errors.
- Probe `.local/review1/probe_marks.py` drives `routes.palette.mark` with the search's own word
  reading: `cafe` marks `Café` and `CAFÉ`, not `decaf`; `bud rev` marks `Budget review`, not
  `rebudget`; a ninth word and a word past 1,024 characters are not marked; `<b>bold</b>
  **star**` comes out escaped with only the searched words marked; a dotted phrase marks as the
  index matches it; Greek follows the index's reading (R4).
- `git grep -n -E '\b[RPQ][0-9]+\b' -- src tests` (goldens aside) → no matches (§ Conventions).
- Full browser smoke (`python -m tests.browser.smoke`): **not observed** in this review. Its
  palette step is the module above, observed green; the other steps were not run here, and CI's
  *Browser smoke* job gates publish.

## Requirement → evidence matrix

All rows verified by the blind reviewer; no R-ID is an artifact deliverable under `spec/`
(R15's `docs/api.md` is in the graded diff).

| R-ID | Implemented by | Verified how | Status |
|------|----------------|--------------|--------|
| R1 | `static/js/palette.js` (chord capture, open, close) | browser: chord opens / closes / prevents default / in a field, focus returns, no data or url change, list keys stand down, other dialog and confirm block the chord | ✅ |
| R2 | Search controls in sidebar, top bar and task sheet; phone CSS | browser: control @wide/@phone, after sidebar scroll, full screen @phone, first result high, targets 44px, results scroll inside, no sideways | ✅ |
| R3 | `routes/palette.py`, `templates/palette/results.html` | pytest `test_palette.py` (answers as the search, details per kind, excerpt only when different, nothing found); browser: results match search, result details, nothing found | ✅ |
| R4 | `routes/palette.py` `mark` | pytest mark tests (index reading, stops where the search stops, never markup); browser: marks, literal text; probe above | ✅ |
| R5 | `palette.js` (answer guards, held Enter, cut) | browser: late answer dropped, stale results inert, enter waits for current text, long text | ✅ |
| R6 | `palette.js` (more, one kind), `/palette?kind=` | pytest: more item, one kind pages with its cursor, stale token a bare 400; browser: more item, one kind in order, pages by highlight / by scroll, paging ends, all kinds again, retype in one kind, no page-token error, paging failure shown | ✅ |
| R7 | `palette.js` | browser: highlight moves and stops, results are links, open by click / tap | ✅ |
| R8 | `templates/palette/results.html`, `layouts/app.html` | browser: aria combobox | ✅ |
| R9 | `palette.js` (push navigation) | browser: open task / project / person / team / comment, back returns @wide/@phone | ✅ |
| R10 | `static/js/cairn.js` (comment mark) | browser: comment in view (palette and load, wide and phone), one comment marked, mark kept on redraw, mark ends with task, deleted comment | ✅ |
| R11 | `routes/people.py`, `templates/people/person.html`, `db/tasks.py` | pytest `test_people.py` (who and teams, open visible tasks soonest first, only the viewer's edits, email to admin only, alone and as a swap, assignee index); person goldens; `test_row_rights` person page; browser: person page @phone | ✅ |
| R12 | `routes/people.py` | pytest: a missing or disabled person is 404 to anyone | ✅ |
| R13 | `palette.js` hint | browser: hint @wide/@phone, opens empty | ✅ |
| R14 | `palette.js` failure line | browser: unavailable offline / signed out / server error, retry on change; pytest: signed out is 401, not a redirect | ✅ |
| R15 | `web/api/search.py`, `web/api/schemas.py`, `web/mcp.py` (docstring), `docs/api.md` | pytest: a person links to their page (api and mcp, grouped and one kind); each result carries its fields | ✅ |

Unmapped changes (possible scope creep): none. `db/tasks.py`'s shared open-tasks builder serves
R11; the smoke step and browser module are verification; the seed and `ROADMAP.md` status edits
are bookkeeping. Operating-manual drift: none (new modules in `docs/architecture.md`, the
`/palette` door in `AGENTS.md` § 8, the browser command and port range in `AGENTS.md`, README and
the smoke; the palette script in `assets.SHELL`).

## Findings

No CONFIRMED or PLAUSIBLE findings.

### [DESIGN] D1 — the palette's marks hold a second copy of the search's in-memory tokenizer table
- **Where:** `src/cairn/web/routes/palette.py:39-44` (`_marker`), beside
  `src/cairn/db/search.py:70-76` (`_tokenizer`).
- **What:** `_marker()` opens a private `:memory:` FTS5 database with the index's tokenizer and a
  lock to share it, which `_tokenizer()` already does (the two docstrings are identical). The
  highlight SQL sits in the route, away from `TOKENIZER` and `some()`, which it depends on and
  which `AGENTS.md` § 3 says move together.
- **Simpler design, shown:** declare the `marked` table in `db.search._tokenizer()` beside
  `probe`; move the insert / `highlight(marked, 0, char(1), char(2))` / `MATCH some(found)` /
  delete body into `db.search` as `highlight(texts, found) -> dict[int, str]`, under the same
  lock; the route keeps only its escape-then-replace-sentinels step. The SQL and MATCH string
  are unchanged, so R4 holds exactly as the probe above shows.
- **Deletes:** `_marker` (7 lines), the route's `sqlite3`, `threading`, `cache` and `connect`
  imports, and one concept (a second shared in-memory database and its lock).
- **Never changes the verdict:** for the foreman's ruling with the maintainer, fix in this cycle
  or seed a refactor. Ruled fix now: **fixed in R1** (`db.search.highlight`); no seed is filed.

## Observations (out of Scope)

- **O1 — a modified click on busy results opens one.** `src/cairn/web/static/js/palette.js:245-250`:
  a Cmd/Ctrl/Shift/middle click on an option returns before the busy check, so the browser opens
  the earlier text's result in a new tab. R5 names Enter, which holds; plain click and tap hold
  too. Out of Scope by reach: it needs a modified click inside the debounce-plus-round-trip window
  after one's own keystroke, and loses nothing. From reading; not driven. **Fixed in R1:** busy
  results are inert to every click, modified and middle included; no seed is filed.
- **O2 — no palette on a signed-in person's 403/404 page.** `errors/not_found.html` and
  `errors/forbidden.html` extend `layouts/bare.html`, and `palette.js:17` stands down on bare
  pages by design. Reached only by a full load of a stale link; in-app htmx 404s keep the shell.
  Not graded against R1/R2: the bare error pages are not the app's signed-in pages as the code
  and GOAL use the term. Seed: [`issues/palette-on-error-pages.md`](../../issues/palette-on-error-pages.md),
  filed in R1 with its `ROADMAP.md` entry.
- **O3 — coverage note.** The browser check "results match search" compares against
  `search_for` directly, not `/api/v1/search`; sound because one function serves every door,
  and the API side is pinned by `test_palette.py` and `test_search.py`. No seed.

## Human-gate triggers

None. No CONFIRMED finding; the only high-blast-radius path the diff touches
(`src/cairn/web/mcp.py`) changes one docstring line.

## Optional completeness sub-pass

Not run (not requested).
