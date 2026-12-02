---
slug: list-wide-columns
title: Let the list scroll sideways, with the task column pinned and columns sized to their content
kind: feature
appetite: small
status: in_review
branch: feature/list-wide-columns
base: main
current_phase: done
last_updated: '2026-12-02'
phases:
- id: P1
  name: Columns as wide as their labels
  status: done
  satisfies:
  - R2
  - R3
  depends_on: []
  parallel: false
  hammerable: false
  hill: downhill
  attempts: 1
  verify: '! git grep -nIP ''\b[RPQ][0-9]+\b'' -- src tests && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_list_widths.py && uv run pytest && uv run python -m tests.browser.smoke'
- id: P2
  name: The pinned task column in an uncapped list, and its smoke step
  status: done
  satisfies:
  - R1
  - R2
  - R4
  - R5
  - R6
  - R7
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: uphill
  attempts: 2
  verify: '! git grep -nIP ''\b[RPQ][0-9]+\b'' -- src tests && grep -q ''columns.columns('' tests/browser/smoke.py && uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run python -m tests.browser.smoke'
review:
  last_reviewed_commit: 6abfe3ac228fb7b3081000ba03d3e4c4966d6f90
  verdict: approved
  blocked_reason: ''
  cycle: 2
---

# TECH.md — Let the list scroll sideways, with the task column pinned and columns sized to their content

The **context engine and finite-state machine** for building this feature. The YAML
frontmatter above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/list-wide-columns/TECH.md`);
the per-phase checklists below are the work. `code-build` executes the next actionable phase,
runs its `verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one atomic
code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Backing research:** none (lean path); PLAN § 4 holds the probes.

## Conventions (apply to every phase)

- Commit conventions, code style, and load-bearing invariants come from the repo's `AGENTS.md` — it
  is the constitution. Walk the sections of its § Invariants that this change touches; that is the
  curated footgun checklist.
- One phase per `code-build` invocation by default; one atomic commit containing **both** the code and
  the `TECH.md` state change. The branch commit subject is code-build's (`$KB/skill/code-build.md` →
  Step 6), not restated here; branch commits are squashed away at `code-publish` per the profile's
  `landing`. Trailers follow the profile's `branch commits`.
- The last phase carries the standing last-phase items: the deferral ledger (`code-plan` Step 6.8).
- A PR body (when the profile's `landing` opens one) ends with an attribution naming the actual
  harness, model, and variant.
- A CLI/feature change obeys the profile's `same-commit rules` (§ Conventions in `AGENTS.md`): the
  help text, docs, or generated files it names change **in the same commit**.
- Goldens (`tests/golden/rows/`) that change on purpose are rewritten with
  `CAIRN_GOLDEN=write uv run pytest tests/test_row_html.py` in a commit of their own (AGENTS.md
  § Invariants 9), just before the phase commit; its body says what changed in them.
- The smoke runs under the shared lock with the other cycles; its ports are 8791–8798.

---

## Phase P1 — Columns as wide as their labels
**Satisfies:** R2, R3 · **Depends on:** —
**Goal:** a project's field columns start as wide as their content, computed on the server, and a
picked cell's full value is its accessible name.

- [x] `tests/test_list_widths.py` (new), red on base: on a seeded project, `fields.widths` gives
      104 / 140 / 92 / 152 for date, datetime, number and text; a single select's width grows
      with its widest label (archived options count; capitals count wider), takes the floor with
      short labels and the cap with one longer than the cap; a multi select is wider than a single select with the
      same labels; a team column follows the longest team name and a person column the longest
      first name; a column with no labels takes the floor; the list page's `--field-cols` and
      `--fields-w` carry those widths; an editable picked cell's button is named
      `"<field>: <label>"` with a value (all of a multi select's labels) and `"<field>: choose"`
      empty.
- [x] `src/cairn/db/fields.py`: `widths(conn, columns)` per PLAN § 2 (FLOOR 104, CAP 240,
      8.5 / 7.2 px a character, a chrome table by type; one statement per kind present); `WIDTHS` keeps the
      four fixed types; `Field.width` goes.
- [x] `src/cairn/web/routes/projects.py`: `list_context` adds `widths`.
- [x] `projects/list.html`: `--field-cols` and `--fields-w` from `widths`.
- [x] `components/field_value.html`: the pick button's name per the test; `tests/browser/sorting.py`'s
      picker locator matches the `"<field>: "` prefix.
- [x] Goldens: rewrite only if a golden draws a picked cell with a value (the button's name), in
      their own commit.
- [x] Amendment: smoke step 14's narrowest-select fixture (`tests/browser/sorting.py`) had a
      long choice to put its picker by the window's edge; a long choice now widens its column, so
      the picker had room and the step's precondition went red. Its choices are now short, so the
      column is narrow and the picker (200 px at least) still meets the edge.
- **Verify:** the profile's verify, with the new test first and the spec-id scan.
- **Touches:** `src/cairn/db/fields.py`, `src/cairn/web/routes/projects.py`,
  `src/cairn/web/templates/projects/list.html`, `src/cairn/web/templates/components/field_value.html`,
  `tests/test_list_widths.py`, `tests/browser/sorting.py`, maybe `tests/golden/rows/`.

## Phase P2 — The pinned task column in an uncapped list, and its smoke step
**Satisfies:** R1, R2, R4, R5, R6, R7 · **Depends on:** P1
**Goal:** the list fills its view and scrolls sideways with its task column, column names, section
and lane heads and add rows in view; phones as today; smoke step 18 proves it.

- [x] `tests/browser/columns.py` (new), red on base: smoke step 18 on 127.0.0.1:8798 (unless
      `--port`), seeded like step 16 (`step10.seed` plus a project with eight field columns of
      every type, realistic labels and one select label longer than the cap, two sections, a
      parent with subtasks opened in the editor's view; a grouped copy; a project without
      fields). Checks per PLAN § 6: `overflows`, `labels-fit`, `pinned`, `heads-in-view`,
      `drag-scrolled`, `lanes-in-view`, `medium`, `fills`, `phone`; no page errors.
      `--shots`: `columns-desk-light`, `columns-desk-dark`, `columns-phone-light`.
- [x] `tests/test_list_widths.py`: every `--cols:` declaration in `cairn.css` names `[task-end]`.
- [x] `tests/browser/smoke.py` runs it as step 18 (docstring, `COLUMNS_PORT`, the step list, its `columns.columns(` call); `AGENTS.md`
      § Commands names it, its module and port 8798, in the same commit.
- [x] `components/task_row.html` and `projects/list.html`: the grip, lead, checkbox and name (the
      head's first four cells) inside `<span class="list__task">`; `.list--fields` goes.
- [x] `static/css/cairn.css`: `[task-end]` in every `--cols`; `.list` without its cap and one
      title floor for every project list from 720 px; `--row-pad` and `--row-bg`; the `.list__task` rule from
      720 px (sticky subgrid, reach-back, 2 px inset, opaque background); sticky, view-wide
      section and lane heads and add rows; the view's container from 720 px; below 720 px the
      wrapper is `display: contents` and the phone's four child placements name the wrapper's
      children.
- [x] Goldens: rewritten for the wrapper, in their own commit before the phase commit.
- [x] `docs/architecture.md`: the layout paragraph says a project's list fills the view, scrolls
      sideways with its task column pinned, and sizes field columns on the server
      (`fields.widths`).
- [x] Deferral: `issues/list-wide-columns-focus-under-pin.md` from the `ISSUE.md` template, with its
      `ROADMAP.md` entry (PLAN § 5).
- [x] Human checklist (no gate sees these; hand on the screenshots): the pinned edge reads well
      while scrolling, light and dark (does it want a shadow?); the widths look right on a real
      imported project; the drag image. Handed on to review with step 18's `--shots`.
- [x] Deferral ledger: walk P1–P2's bodies and the commit bodies after the plan's last commit for
      "do not fix here", "known limitation", "left as a follow-up" and the like (entries, not
      headings); each has an `issues/{slug}.md` and a `ROADMAP.md` entry.
- [x] Amendment: `.fcell .pill` is `inline-block`, so a list cell's pill ends in an ellipsis
      (R2); a `display: inline-flex` pill ignores `text-overflow`. On a phone that shows as
      one change from `main`: an over-long pill under a title ends in "…" where it clipped
      mid-letter (a pixel diff of the phone list against base differs there alone). Read as
      R2 over R5's "as on `main`"; flagged for review. `issues/team-pill-ellipsis.md` notes
      what is left of it (the pane's and the owning team's pills).
- [x] Amendment: two gate attempts went red on tests that read the row's or the head's
      layout. `tests/test_subtask_rows.py`'s lead-cell pattern now names the wrapper, and
      step 14's head probes (`tests/browser/sorting.py`) count the wrapper's cells as the
      head's, skip the `[task-end]` line name, and measure with the view scrolled back to
      its left edge (at 1024 px the short-named project now scrolls, and the pinned task
      column lies over the other tracks on purpose).
- [x] Remediation R1 (review cycle 1): reopened for F1–F3 and the foreman's rulings; see
      § Remediation R1 below.
- **Verify:** the profile's verify, with the step's presence check and the spec-id scan; the smoke
  under the shared lock.
- **Touches:** `src/cairn/web/templates/components/task_row.html`,
  `src/cairn/web/templates/projects/list.html`, `src/cairn/web/static/css/cairn.css`,
  `tests/browser/columns.py`, `tests/browser/smoke.py`, `tests/test_subtask_rows.py`,
  `tests/browser/sorting.py`, `tests/golden/rows/`, `AGENTS.md`, `docs/architecture.md`, `issues/`, `ROADMAP.md`.

---

## Remediation R1 — review cycle 1 (2026-12-02)

Review cycle 1 (`REVIEW.md`, reviewed 7a596c2) asked for changes: F1 MEDIUM, F2 and F3 LOW. P2
was reopened (it added the pinned column, the seeds and the docs the findings name). The
foreman's rulings at review, recorded in `GOAL.md` § Clarifications:

1. **F1, focus under the pinned column: deferred** to `list-column-widths` as a must-fix there
   (seed `issues/list-wide-columns-focus-under-pin.md`, kept with its `ROADMAP.md` entry). A
   `scroll-padding-inline-start` fixes it by construction once that cycle gives the task column a
   CSS width; no throwaway script now. The seed says so, and `issues/list-column-widths.md`'s Notes
   carry the must-fix line.
2. **F2, F3: spot fix.** `issues/team-pill-ellipsis.md`'s note (this cycle's own, corrected in
   place) says the pane's team pill ends in an ellipsis through `.fcell .pill` and re-anchors the
   Problem's stale "120 px at `fields.py:63`" to `fields.widths`; the seed's `ROADMAP.md` entry
   gets a dated line. `docs/architecture.md` and `README.md` name step 18 and port 8798;
   `tests/browser/columns.py`'s medium-width comment says the narrow grids start at 640 px of
   view, not at 768 px of window. Class sweep: `git grep -n '8796\|steps 1\|fields.py:63\|120 px'`
   outside `spec/` leaves only the smoke's own port lists and frozen seed text.
3. **The pinned edge:** `.list__task` draws a static hairline on its right edge
   (`box-shadow: inset -1px 0 0 var(--hairline)`, the row dividers' token, so both themes follow
   it; a shadow takes no room in the subgrid). Checked by eye on step 18's `--shots`, light and
   dark.
4. **Seeds:** S2 filed as `issues/list-header-scrolls-off.md` (fix, small, public), in `ROADMAP.md`
   Part I right after the column widths (the Part's preface says where it sits among the
   maintainer's seven). S1 filed as `issues/smoke-console-error.md`, in `ROADMAP.md` at the end
   of Part I, noting `list-region-refresh`'s plan is taking it on. The widths note went to that
   plan and is not filed here.

Gate: P2's `verify:` unchanged (the spec-id scan, the step's presence check, ruff, pytest, the
smoke under the shared lock), plus step 18 alone on port 8971 with `--shots` for the edge.
Green on the final tree: the spec-id scan and presence check clean, ruff and format clean,
pytest 4935 tests with no failure or error, step 18 alone passed (9 checks), and the full smoke
under the lock passed all 17 steps.

---

## Fit to main (2026-12-02)

Rebased onto `main` after approval, before the PR. `main` had gained the search palette as smoke
step 17 on port 8797 (and a page for each person), the project dialog's label spacing and an
example systemd unit, each with its docs. Both sides kept: the smoke runs step 17 then step 18,
its docstring and ports name both (8796, 8797, 8798), and `AGENTS.md`, `README.md` and
`docs/architecture.md` say "every step" or list 17 and 18, on 127.0.0.1:8791–8798. `ROADMAP.md`
Part I's preface reads once: the maintainer's first eight (main's count), with the header fix
placed after the column widths; R1's "seven" above is the record of its day.

The person page's four row goldens, drawn on `main` before this branch's `.list__task` wrapper,
were regenerated in their own commit; the only change is that wrapper around each row's task
cell.

Gate on the fitted tree: the spec-id scan and presence check clean, ruff and format clean, pytest
4970 tests with no failure or error (one skip: the systemd unit's `systemd-analyze` check, which
CI's Linux runner runs), step 18 alone on port 8971 passed (9 checks), and the full smoke under
the lock passed all 18 steps.

---

## How `code-build` drives this

1. `next_phase.py` prints the next actionable phase (statuses are authoritative; the
   `current_phase` pointer is reconciled against them).
2. Pre-flight: the cycle worktree is clean, on `branch`, and `base` is reachable.
3. Execute every `[ ]` in the phase (consult `PLAN.md` for detail).
4. Run the phase's `verify:` command — never advance on a checkbox alone.
5. Amend this file freely if reality diverges (regenerate frontmatter with `set_phase.py`; note the
   amendment in the commit body). STOP and escalate only on a **`GOAL.md` contradiction**.
6. Mark the phase `done`, advance `current_phase`, `--touch`; one `[{category}]` commit; stop and report.
