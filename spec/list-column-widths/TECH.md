---
slug: list-column-widths
title: Drag a list column to the width you want, as a project default or for yourself
kind: feature
appetite: big
status: in_progress
branch: feature/list-column-widths
base: main
current_phase: P1
last_updated: '2026-12-03'
phases:
- id: P1
  name: Widths kept in the view store and drawn into one grid
  status: pending
  satisfies:
  - R2
  - R3
  - R4
  - R6
  - R7
  - R8
  - R10
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  verify: sh spec/list-column-widths/verify/no-spec-ids.sh && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_column_widths.py tests/test_editing.py tests/test_list_widths.py tests/test_list_sort.py tests/test_group_view.py tests/test_row_html.py && uv run pytest && uv run python -m tests.browser.smoke
- id: P2
  name: A handle on each column name, held through a redraw
  status: pending
  satisfies:
  - R1
  - R4
  - R5
  - R6
  - R10
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: uphill
  verify: sh spec/list-column-widths/verify/no-spec-ids.sh && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_column_widths.py tests/test_row_html.py && uv run python -m tests.browser.widths && uv run pytest && uv run python -m tests.browser.smoke
- id: P3
  name: Focus kept clear of the pinned task column
  status: pending
  satisfies:
  - R9
  depends_on:
  - P2
  parallel: false
  hammerable: false
  hill: uphill
  verify: sh spec/list-column-widths/verify/no-spec-ids.sh && grep -q scroll-margin-inline-start src/cairn/web/static/css/cairn.css && uv run ruff check . && uv run ruff format --check . && uv run python -m tests.browser.widths && uv run pytest && uv run python -m tests.browser.smoke
- id: P4
  name: Smoke step 22, the docs, and the ledger
  status: pending
  satisfies:
  - R11
  depends_on:
  - P3
  parallel: false
  hammerable: false
  hill: uphill
  verify: sh spec/list-column-widths/verify/no-spec-ids.sh && grep -q 'WIDTHS_PORT = 8802' tests/browser/smoke.py && uv run ruff check . && uv run ruff format --check . && uv run python -m tests.browser.widths && uv run pytest && uv run python -m tests.browser.smoke
review:
  last_reviewed_commit: ''
  verdict: none
  blocked_reason: ''
  cycle: 0
---

# TECH.md — Drag a list column to the width you want, as a project default or for yourself

The **context engine and finite-state machine** for building this feature. The YAML
frontmatter above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/list-column-widths/TECH.md`);
the per-phase checklists below are the work. `code-build` executes the next actionable phase,
runs its `verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one
atomic code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Backing research:** [`research/00-digest.md`](research/00-digest.md) + briefs.

**Before P1: the base.** `task-dependencies` lands on `main` first. Once it has, merge `main`
into `feature/list-column-widths` before P1 (the plan's commits carry only `spec/`, so the merge
is clean). Its files this cycle shares are listed in PLAN § 5; the project-list goldens are
regenerated after the merge (§ Invariants 9), never merged by hand. If `milestones` has landed
too, its step 21 is in `smoke.py`; either way this cycle's step is 22 on 8802.

## Frontmatter field reference

- `status` (top): `planned | in_progress | blocked | in_review | done` (`done` is stamped by
  `code-publish` after confirmation, just before landing — the terminal state of the retained record)
- `appetite`: `small | big` — caps phase count and build-iteration budget (circuit breaker).
- `branch`, `base`: the cycle's branch (prefix per GOAL `kind`, from the profile's `branches`) and the
  profile's `base`.
- phase `status`: `pending | in_progress | done | blocked`
- `satisfies`: GOAL R-IDs this phase delivers (traceability anchor for `code-review`).
- `depends_on`: phase ids that must be `done` first (a phase is actionable only when met).
- `parallel`: `true` only for genuinely independent, non-coupled work. Any phase touching the
  profile's `coupled core` is always `false`.
- `hammerable`: `false` marks a correctness/security phase that scope-hammering must **never** cut.
- `hill`: `uphill` → `crest` → `downhill`. A phase stuck `uphill` across builds is a raised hand.
- `attempts`: durable failed-verify counter (absent = 0), bumped by `set_phase.py --phase P<n>
  --record-attempt` on every red verify gate; `next_phase.py` warns at ≥3.
- `verify`: the exact command that proves the phase. A gate carrying `$( )` or quoting the
  calling shell would mangle is set with `set_phase.py --verify-file PATH`, not `--verify`.
- `review.cycle`: completed review passes, auto-incremented by every `set_phase.py --verdict …`.

## Conventions (apply to every phase)

- Commit conventions, code style, and load-bearing invariants come from the repo's `AGENTS.md` — it
  is the constitution. Walk the sections of its § Invariants that this change touches (PLAN § 3:
  § 2, § 3, § 8, § 9, § Conventions); that is the curated footgun checklist.
- One phase per `code-build` invocation by default; one atomic commit containing **both** the code and
  the `TECH.md` state change. The branch commit subject is code-build's (`$KB/skill/code-build.md` →
  Step 6), not restated here; branch commits are squashed away at `code-publish` per the profile's
  `landing`. Trailers follow the profile's `branch commits`.
- The last phase carries the standing last-phase items: the deferral ledger (`code-plan` Step 6.8),
  and every item the previous cycle's last phase carried for a project-level obligation.
- A PR body (when the profile's `landing` opens one) ends with an attribution naming the actual
  harness, model, and variant.
- A CLI/feature change obeys the profile's `same-commit rules` (§ Conventions in `AGENTS.md`): the
  help text, docs, or generated files it names change **in the same commit**.
- `verify/no-spec-ids.sh` reads the index: stage new files before the gate (code-build Step 6's
  staging rule). It is red on a git error, not only on a match.
- Goldens a phase changes on purpose are rewritten with `CAIRN_GOLDEN=write uv run pytest
  tests/test_row_html.py` in a commit of their own (§ Invariants 9), before the phase's commit.
- Ports: a probe server a build step starts by hand binds 127.0.0.1:8961–8969; the smoke owns
  8791–8800 (and 8801, `milestones`); this cycle's browser step binds 8802. The suite takes about
  170 s and the smoke about 4 min; the foreman runs the smoke under its shared lock.
- Bounds and names used throughout (PLAN § 2.1): the task column (`title`) 200–800 px, every
  other column 72–480 px; column identities `title`, `assignee`, `due`, `field:<id>`; one
  variable per column, `--w-<identity with ":" as "-">`.

---

## Phase P1 — Widths kept in the view store and drawn into one grid
**Satisfies:** R2, R3, R4 (the server's fallback), R6, R7, R8, R10 (one store read) ·
**Depends on:** —
**Goal:** a width posted to `/p/{id}/view/width` is kept per person, made the project's default
by an editor, reset with the view, follows its field and is dropped with it, and the list draws
it at 720 px and up through one grid whose slack goes to an empty trailing track once the task
column is set. No handles yet: the tests post.

- [ ] `src/cairn/db/views.py`: `VIEW_KEYS` gains `"widths"`; `_EFFECTIVE` returns the person's
      rows and every default row of the project (one statement, `own` flag); `View` gains
      `defaults`; `values` stays own over default. The module docstring names the new key and
      its module.
- [ ] `src/cairn/db/ordering.py`, `src/cairn/db/grouping.py`: `current` falls back to
      `view.defaults.get(…)`, not `views.default(conn, …)`; when `view` is None they still read
      `effective` once.
- [ ] New `src/cairn/db/widths.py` (PLAN § 2.1): `KEY`, `BOUNDS`, `clamp`, `keys`, `current`,
      `parse`, `set_own`, `made_default`, `forget`. Docstring: what a width is (a column's whole
      width, the task column's from grip to `task-end`), the person → project → start order,
      and why the map is per column (R4's fallback).
- [ ] `src/cairn/web/routes/views.py`: `set_width` (`POST /p/{project_id:int}/view/width`,
      `column`, `width`, `""` clears; visibility only; answers `redraw`); `set_default_view`
      stores `made_default` with one `widths` activity row and drops the editor's own;
      docstrings say widths. `ROUTES` lists it.
- [ ] `src/cairn/web/routes/fields.py` `remove_column`: `widths.forget` in its write, and a
      `widths` activity row when the default held the column.
- [ ] `src/cairn/web/routes/projects.py` `list_context`: `widths` from `widths.current`,
      `widths_own`, `width_bounds`.
- [ ] `src/cairn/web/templates/projects/list.html`: the `style` of PLAN § 2.3 (one macro names a
      column's variable); the template's `fields_w` sum goes. Its header comment says widths.
- [ ] `src/cairn/web/templates/components/view_control.html`: reset while `sort_own or
      group_own or widths_own`; the make-default title says "view"; the header comment says
      widths.
- [ ] `src/cairn/web/static/css/cairn.css`: one project `--cols` and the variables of PLAN § 2.3
      (`--lead-track`, `--task-chrome`, `--title`, `--title-floor`, `--assignee-w`, `--due-w`,
      `--task-w`), the `min-width` from them; delete the chevrons' and both 640 px project
      `--cols`; My Tasks' grids untouched; comments say why (the slack, the floor, the phone).
- [ ] `tests/test_column_widths.py` (PLAN § 6's pytest list, every R-ID of this phase): own
      widths kept, clamped, refused (400 unknown column or junk; 404 a project you can't see),
      no activity; R4's order own → default → starting; reset drops widths, keeps folds; the
      default from merged widths, one activity row, 403 for a viewer, the editor's own dropped;
      Move left/right keeps a width; removal strips personal and default rows (+ the default's
      activity row) and a re-added field starts fresh; junk stored values ignored; the drawn
      `style` and `--field-cols` order; exactly one statement on `view_personal`/`view_default`
      per list draw and per tick's redraw, with own widths, default widths and an own sort on
      a removed field all present.
- [ ] `tests/test_editing.py`: `("POST", "/p/{project_id:int}/view/width")` in `ALLOWED`, with
      its reason. `tests/test_list_widths.py`: the `[task-end]` test reads three grids.
- [ ] Goldens: `CAIRN_GOLDEN=write uv run pytest tests/test_row_html.py`, in a commit of its own.
- [ ] Same commit: `AGENTS.md` § Invariants 2 (a person's own view includes widths; five
      routes in the allow-list); `docs/architecture.md` (the `widths.py` line beside
      `views.py`; § Editing's own-view list).
- **What no gate sees:** that nothing at desktop, tablet or phone moved for a project with no
  widths set (step 18 stays the net; look at its screenshots once, `--shots`).
- **Verify:** the frontmatter's `verify:` (spec-id scan, ruff, the phase's tests, the suite, the
  whole smoke — step 18 guards the grid's restructure).
- **Touches:** `src/cairn/db/views.py`, `ordering.py`, `grouping.py`, `widths.py`,
  `src/cairn/web/routes/views.py`, `fields.py`, `projects.py`,
  `src/cairn/web/templates/projects/list.html`, `components/view_control.html`,
  `src/cairn/web/static/css/cairn.css`, `tests/test_column_widths.py`, `tests/test_editing.py`,
  `tests/test_list_widths.py`, `tests/golden/rows/`, `AGENTS.md`, `docs/architecture.md`.

## Phase P2 — A handle on each column name, held through a redraw
**Satisfies:** R1, R4 (double-click), R5, R6 (no handles on a phone), R10 (saved once; the drag
survives a merge) · **Depends on:** P1
**Goal:** every viewer drags, keys and double-clicks a handle on each named column at 720 px
and up; the width is saved once and never snaps back under a redraw.

- [ ] `list.html`: a `.list__handle` (PLAN § 2.4: `role="separator"`, `aria-orientation`,
      `tabindex="0"`, `aria-label="Resize the … column"`, `aria-valuemin`/`-max` from
      `width_bounds`, `data-col`, `data-var` from the P1 macro) at the end of the task column's
      head cell, Assignee's, Due date's and each field's; not the "+".
- [ ] `cairn.css`: the handle at the cell's right edge over the gap, its hover and focus line,
      `col-resize`, `touch-action: none`; the cells it sits in positioned; a 44 px ring on
      `pointer: coarse` above the names' rings (amend the coarse block's comment, which says
      no ring reaches the next column); nothing below 720 px.
- [ ] `cairn.js`, beside the pane's handle: drag, keys (Left/Right ±16, Shift ±64; save on
      `keyup`), double-click (`width=""`), save through `htmx.ajax` with the list as source,
      clamped by the handle's own bounds; the description after settle, resize and move. A
      click without movement saves nothing; `pointercancel` restores.
- [ ] `cairn.js` held widths: per list, the widths the page set; `beforeNodeMorphed` writes
      them onto a drawn `.list` that disagrees and retires those it agrees with; a save's
      settlement retires its entry if it still holds that save's value. The morph's comment
      ("never undoes what the person holds…") lists widths. `put`'s Sortable hold is unchanged.
- [ ] New `tests/browser/widths.py` on `tests/browser/columns.py`'s model (`seed`, a step
      function, `main`, `--shots`, `--port`, default 8802): a project with a parent opened, more
      field columns than a 1280 px view holds, two people (Ada an editor, another a viewer).
      Checks (each prints its measurements and its precondition, PLAN § 4.1): drag a field's
      handle and the task column's, read from the head cell's and a row cell's boxes; past each
      bound stops at it; one POST per drag, none per click; the width after a reload, in a
      second context as Ada, and the viewer's tracks unchanged; double-click back to the
      project default (Ada makes it) and, after reset, to the starting width; ArrowRight ×3 and
      Shift+ArrowLeft move by 48 and −64 and post once each; a tick's answer delayed past a
      drag's start and past its drop lands (the row changed) and the width holds; with a narrow
      task width the rows still reach the view's right edge; at 375 px no handle shows and a
      person with widths draws the same cell boxes as one without; the console is clean.
- [ ] `README.md`: the lists' sentence names widths (dragged per person, a project default by
      its editors). `docs/architecture.md`: the morph keeps widths the page set.
- [ ] Goldens rewritten in their own commit (the head's handles).
- **Fail-once (code-build Step 4):** deleting the held-width write in `beforeNodeMorphed` turns
  the delayed-answer check red.
- **Verify:** the frontmatter's `verify:` (step file alone, then the suite and the smoke).
- **Touches:** `list.html`, `cairn.css`, `cairn.js`, `tests/browser/widths.py`,
  `tests/golden/rows/`, `README.md`, `docs/architecture.md`.

## Phase P3 — Focus kept clear of the pinned task column
**Satisfies:** R9 · **Depends on:** P2
**Goal:** keyboard focus on a field cell or a field handle of a list scrolled sideways lies
wholly right of the pinned column, at its default width and at a set one.

- [ ] `cairn.css` (720 px and up): `scroll-margin-inline-start: calc(var(--task-w) +
      var(--s2))` on every descendant of a `.task-row`'s or `.list__head`'s children other than
      `.list__task` (PLAN § 2.5); a comment says why the margin is on the cells, not padding on
      `.view` (the view can't read the list's variable).
- [ ] `tests/browser/widths.py`: R9 at 1280 px and at 768 px (the narrowed container), at the
      default task width and at a set one, with the chevrons' column showing: scroll to the
      right end, Shift+Tab back to the first field cell; its left ≥ the pinned cell's right
      and `elementFromPoint` at its centre lands in it; the same for the first field's handle
      in the head. Each prints the precondition (the cell starts under the pin or off view).
- [ ] `issues/list-wide-columns-focus-under-pin.md`: unchanged (`adopted:list-column-widths`);
      its fix lands here.
- **Fail-once:** deleting the rule turns the R9 checks red (they are red on `main`).
- **Verify:** the frontmatter's `verify:` (the rule is present, the step file, the suite, the
  smoke).
- **Touches:** `cairn.css`, `tests/browser/widths.py`.

## Phase P4 — Smoke step 22, the docs, and the ledger
**Satisfies:** R11 · **Depends on:** P3
**Goal:** step 22 runs the widths step inside the full smoke; the docs name it; every deferral
is recorded.

- [ ] `tests/browser/smoke.py`: `WIDTHS_PORT = 8802`; step 22 calls `widths.seed` and
      `widths.widths` on their own data, as step 18 does; the module docstring lists step 22 and
      its port. `AGENTS.md` § Commands gains `uv run python -m tests.browser.widths`, and its
      port sentence names 8802. `README.md`'s smoke list names step 22.
- [ ] With `--shots`, the step photographs a dragged list light and dark at 1280 px for the PR.
- [ ] Deferral ledger: walk every earlier phase's body and the commit bodies since the plan's
      last commit for "do not fix here", "known limitation", "follow-up", "deferred"; each has an
      `issues/{slug}.md` (from the ISSUE template, `status: unshaped`, `lane: public`) and a
      `ROADMAP.md` entry. Headings and the factory's own amendment lines are not entries.
- [ ] For a human (no gate sees it): the handle's look, hover line and cursor at desktop light
      and dark; its hit area with a pointer and on a tablet's touch; the drag's feel on a
      300-row list; Safari's focus scroll and grid fallback.
- **Verify:** the frontmatter's `verify:` (step 22's port present, the step file, the suite, the
  whole smoke).
- **Touches:** `tests/browser/smoke.py`, `tests/browser/widths.py`, `AGENTS.md`, `README.md`,
  `issues/`, `ROADMAP.md`.

---

## How `code-build` drives this

1. `next_phase.py` prints the next actionable phase (statuses are authoritative; the
   `current_phase` pointer is reconciled against them).
2. Pre-flight: the cycle worktree is clean, on `branch`, and `base` is reachable.
3. Execute every `[ ]` in the phase (consult `PLAN.md` / `research/` for detail).
4. Run the phase's `verify:` command — never advance on a checkbox alone.
5. Amend this file freely if reality diverges (regenerate frontmatter with `set_phase.py`; note the
   amendment in the commit body). STOP and escalate only on a **`GOAL.md` contradiction**.
6. Mark the phase `done`, advance `current_phase`, `--touch`; one `[{category}]` commit; stop and report.
