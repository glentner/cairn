# REVIEW — Let the list scroll sideways, with the task column pinned and columns sized to their content

> Adversarial QA by `code-review`, run in an isolated context (a fresh subagent). The correctness
> pass grades the branch diff against [`GOAL.md`](GOAL.md) + the repo's `AGENTS.md` § Invariants
> **only**; it does not see `PLAN.md`/`TECH.md`. Every finding cites an **executed** command.

- **Reviewed commit:** 7a596c2b4dabcd904d1022ccb9b5023558e17c8f  ·  **Base:** main (merge base
  9f100dc)  ·  **Date:** 2026-12-02
- **Verdict:** changes-requested
- **Cycle:** 1 of ≤3 (mirrors `review.cycle` in `TECH.md`)

## Rulings in force (foreman, before review)

The builder's open questions were ruled before the review, and the reviewer was told so; none is
graded as drift:

1. Over-long pills end in "…" on the phone too (`.fcell .pill` is inline-block): accepted. R2
   takes precedence over R5 here; an ellipsis beats clipping mid-letter.
2. A multi-select column is sized for its longest single label plus a "+N" pill: an accepted
   reading of R2.
3. Lists without fields are uncapped too; section and lane heads and add rows pin; My Tasks keeps
   its own grid with no title floor: upheld.
4. The human checklist (pinned edge shadow, widths on a real project, drag image) is read from
   step 18's screenshots below; a missing shadow is a note, not a finding.

## Verification run

- `uv run ruff check . && uv run ruff format --check .` → exit 0 (all checks passed; 259 files
  formatted).
- `uv run pytest -q` → exit 0, every test passed.
- `uv run python -m tests.browser.columns --port 8971 --shots .local/review1/shots` → exit 0, step
  18 passed: overflows (1913 px of columns in a 1032 px view), labels-fit, pinned (at 150 and 881
  px), heads-in-view (with the pane too), drag-scrolled, lanes-in-view, medium (768 px), fills
  (1128 px without fields at 1440), phone.
- Reviewer, port 8972: step 18 again → passed (`.local/review1/reviewer/columns-8972.log`).
- Reviewer: `uv run pytest tests/test_list_widths.py tests/test_row_html.py
  tests/test_subtask_rows.py -q` → exit 0.
- Reviewer: `git grep -nIP '\b[RPQ][0-9]+\b' -- src tests` → no match (§ Conventions holds).
- Reviewer probes against the branch and against the merge base served side by side, on
  127.0.0.1:8972–8979, throwaway data only: `probe_compare.py` (R3 widths, R5 phone geometry and
  console errors at 375–1440 px), `probe_labels.py` (32 realistic labels: all-capitals imports,
  wide letters, digits, Cyrillic, CJK, emoji, long first names, none cut), `probe_misc.py` (R1
  sticky head over the pinned column while scrolled both ways; My Tasks geometry identical to
  main at 1280 and 768 px), `probe_focus.py` (F1), `probe_pane_pill.py` (F2). All under
  `.local/review1/reviewer/`.
- Full smoke (`tests.browser.smoke`) not run here; CI runs it at publish. Status: **not
  observed** in this review.

## Screenshots (step 18, `.local/review1/shots/`)

- `columns-desk-light.png`, `columns-desk-dark.png` (1280 px, scrolled to the right end): the task
  column (chevron, checkbox, title, subtask count) stands at the left with subtasks indented; the
  status pills pass under its right edge, cut there ("…ng on the county to confirm th…",
  "…OGRESS"); the column names stay at the top with "TASK NAME" pinned; section names, "Add
  task…", "Add subtask…" and "Add section" stay in view. Labels show whole in their columns
  ("Family friendly", "Facilities and grounds", "Maximiliana"). The dark shot shows "Rent the
  tents" moved into Stage, the drag having landed. **No edge shadow** on the pinned column in
  either theme (the CSS sets none on `.list__task`): a note, per ruling 4. The project header
  (title, sharing, "Show completed") scrolls off with the list; that was already so on `main` for
  a list with fields, and no R-ID covers it.
- `columns-phone-light.png` (375 px): today's phone layout: no column names, values as pills under
  each title, the over-long status ending in "…", nothing wider than the screen.
- Widths on a real project and the drag image are not visible in a still; the drag is covered by
  the `drag-scrolled` check.

## Requirement → evidence matrix

| R-ID | Implemented by | Verified how | Status |
|------|----------------|--------------|--------|
| R1 | `cairn.css` `.list__task` sticky; `task_row.html`, `list.html` wrap the task column | step 18 `overflows`, `pinned`, `medium`; `probe_misc.py` (head over pinned column, scrolled both ways) | ✅ (F1 open) |
| R2 | `fields.widths`; `field_value.html` aria-label; `.fcell .pill` | step 18 `labels-fit`; `tests/test_list_widths.py`; `probe_labels.py`; `test_a_picked_cell_is_named_by_its_value` | ✅ |
| R3 | `fields.WIDTHS` for text, number, date, datetime | `probe_compare.json`: 152/92/104/140 px on branch and main; `test_dates_numbers_and_text_keep_their_widths` | ✅ |
| R4 | `.list` cap removed; floor at `cairn.css:673` | step 18 `fills`; `probe_compare.py` (Bake Sale 1128 px vs 1080 on main) | ✅ |
| R5 | phone rules unchanged | step 18 `phone`; `probe_compare.py` at 375 px: row boxes identical to main, no overflow | ✅ |
| R6 | sticky heads and add rows (`cairn.css:674` on) | step 18 `heads-in-view`, `drag-scrolled`, `lanes-in-view`, subtask indent in `pinned` | ✅ |
| R7 | `tests/browser/columns.py`, wired as smoke step 18 (`tests/browser/smoke.py:827`) | ran on 8971 and 8972, passed; console gate is uncaught errors only (S1) | ✅ |

No artifact-deliverable R-ID; every row was graded by the blind reviewer.

Unmapped changes: `.fcell .pill { display: inline-block }` (`cairn.css:1298`) also reaches the
pane's pills (helpful; it is what F2 misdescribes); `tests/browser/sorting.py` fixtures adapted to
the new widths; the `--row-bg` refactor and the view's container query moving to 720 px serve R1
and R6; My Tasks and the team page lose the 1080 px cap, which the non-goals allow.

## Findings

### F1 [MEDIUM/CONFIRMED] Keyboard focus can land on a cell hidden under the pinned task column
- **Where:** `src/cairn/web/static/css/cairn.css:660` (`.list__task`, sticky); seeded in this diff
  as `issues/list-wide-columns-focus-under-pin.md` with `ROADMAP.md:202`.
- **Reach:** edge, but real: a keyboard user shift-tabbing back through a scrolled list.
- **Failure scenario:** at 1280 px, the County Fair list scrolled 400–760 px; Shift+Tab back onto
  the first row's Notes input focuses it, but it stays under the pin, focus ring unseen.
- **Evidence:** `uv run python .local/review1/reviewer/probe_focus.py` → 19 offsets where the
  focused cell stayed covered (`probe_focus.log`).
- **Touches:** R1 (introduced by the pin); no R-ID names focus; § Invariants 8 holds (the value
  stays reachable through the pane).
- **Route (property):** focus moved by keyboard to any cell of a list scrolled sideways lies wholly
  right of the pinned task column. The seed in this diff describes the defect accurately and
  argues the fix waits for `list-column-widths`; whether that deferral stands is the foreman's
  ruling, since a CONFIRMED finding has no deferral route of its own.

### F2 [LOW/CONFIRMED] The note appended to `issues/team-pill-ellipsis.md` gets the pane wrong
- **Where:** `issues/team-pill-ellipsis.md:63-65`.
- **Failure scenario:** the note says the pane's team pill "still clip[s]", but the pane renders
  through `components/field_cell.html` (`task_fields.html:7`), so `.fcell .pill` (`cairn.css:1298`)
  applies and the pane's pill now ends in an ellipsis. The next cycle would chase a defect that
  no longer exists; only the row's owning-team pill in a wide view still clips.
- **Evidence:** `probe_pane_pill.py` → pane team pill `{'display': 'block', 'inFcell': True,
  'textOverflow': 'ellipsis'}` (`probe_pane_pill.log`).
- **Fix with it (build step, not a finding):** the seed's Problem still cites a 120 px team column
  at `src/cairn/db/fields.py:63` (lines 18–19); team columns are now sized by label, 104–240 px.

### F3 [LOW/CONFIRMED] Two docs still describe the smoke without step 18
- **Where:** `docs/architecture.md:163-167` ("Working on it" lists every browser module but not
  `tests.browser.columns`, and says "steps 1-16"); `README.md:73-76` (steps to 16, ports
  8791–8796). `AGENTS.md` was updated correctly.
- **Evidence:** `git grep -n '8796\|steps 1' -- . ':(exclude)spec/'`.
- **Fix with it:** `tests/browser/columns.py:341` says the narrow grids apply at 768 px; they
  start at 640 (the view's content is 704 px).

No `DESIGN` finding: the reviewer weighed the `held` chain in `field_value.html`, the mixed-key
`labels` map in `fields.widths` and the two sticky offsets, and found no simpler design that
meets the same R-IDs. No second-of-class marking applies in cycle 1.

## Seeded observations

Filed as `issues/` seeds with `ROADMAP.md` entries by the build round that remediates:

- S1: the browser smoke's console gate listens only for uncaught page errors, not `console.error`
  (`tests/browser/columns.py:256` and every other step), narrower than R7's "console free of
  errors". The reviewer's own listener saw no console errors at 375–1440 px.
- S2: the project header (title, sharing, "Show completed") scrolls off sideways with a wide list,
  as it already did on `main` for a list with fields (screenshots above).
- A note under `issues/list-region-refresh.md` → Notes: column widths are fixed at page render, so
  a new option, team or person widens its column only on reload.

## Human-gate triggers

None. No CONFIRMED finding cites a path on § Invariants' high-blast-radius list or violates a
`[human gate]` section.

## Next

Changes requested: `code cairn build` for F1–F3, unless the foreman rules F1's deferral to its
seed, which leaves F2 and F3 (both LOW, doc and seed lines) for a spot fix.

## Cycle 2 — foreman ruling and spot fix

- **Reviewed commit:** 3ac0d7683dfa47b7fc40d29bfe33c96a81355e1f  ·  **Date:** 2026-12-02
- **Verdict:** approved, by the foreman's ruling on the spot-fix path (no second blind pass).
  The cycle counter moved to 2 with it; there is no separate flag for a ruled approval.

Rulings (also in `GOAL.md` § Clarifications and `TECH.md` § Remediation R1):

1. **F1** is deferred to `list-column-widths` as a must-fix there: a `scroll-padding-inline-start`
   fixes it by construction once that cycle gives the task column a CSS width. The seed
   `issues/list-wide-columns-focus-under-pin.md` and its `ROADMAP.md` entry stay; the widths
   seed's Notes name it.
2. **F2, F3** are fixed: the team-pill note is corrected and re-anchored; `README.md` and
   `docs/architecture.md` name step 18 and port 8798; step 18's medium-width comment is right.
3. **The pinned edge** now has a static hairline (`var(--hairline)`) on its right edge. Seen on
   step 18's `columns-desk-light.png` and `columns-desk-dark.png` at 1280 px, scrolled to the
   right end: a faint line in both themes where the status pills go under the task column, in
   the head as on every row.
4. **Seeds:** S2 as `issues/list-header-scrolls-off.md`, S1 as `issues/smoke-console-error.md`,
   each with a `ROADMAP.md` entry.

Verification on 3ac0d76: ruff and format clean; `uv run pytest` 4935 tests, no failure or error;
step 18 alone on port 8971 with `--shots` passed (9 checks); the full smoke under the shared
lock passed all 17 steps.
