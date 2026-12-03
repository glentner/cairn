---
slug: list-column-widths
title: Drag a list column to the width you want, as a project default or for yourself
kind: feature
appetite: big
status: in_review
branch: feature/list-column-widths
base: main
current_phase: done
last_updated: '2026-12-03'
phases:
- id: P1
  name: Widths kept in the view store and drawn into one grid
  status: done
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
  attempts: 1
  verify: sh spec/list-column-widths/verify/no-spec-ids.sh && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_column_widths.py tests/test_editing.py tests/test_list_widths.py tests/test_list_sort.py tests/test_group_view.py tests/test_row_html.py && uv run pytest && uv run python -m tests.browser.smoke
- id: P2
  name: A handle on each column name, held through a redraw
  status: done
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
  attempts: 1
  verify: sh spec/list-column-widths/verify/no-spec-ids.sh && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_column_widths.py tests/test_row_html.py && uv run python -m tests.browser.widths && uv run pytest && uv run python -m tests.browser.smoke
- id: P3
  name: Focus kept clear of the pinned task column
  status: done
  satisfies:
  - R9
  depends_on:
  - P2
  parallel: false
  hammerable: false
  hill: uphill
  verify: sh spec/list-column-widths/verify/no-spec-ids.sh && uv run ruff check . && uv run ruff format --check . && uv run python -m tests.browser.widths && uv run pytest && uv run python -m tests.browser.smoke
- id: P4
  name: Smoke step 22, the docs, and the ledger
  status: done
  satisfies:
  - R11
  depends_on:
  - P3
  parallel: false
  hammerable: false
  hill: uphill
  verify: sh spec/list-column-widths/verify/no-spec-ids.sh && grep -q 'WIDTHS_PORT = 8802' tests/browser/smoke.py && uv run ruff check . && uv run ruff format --check . && uv run python -m tests.browser.widths && uv run pytest && uv run python -m tests.browser.smoke
- id: R1
  name: 'Review 1 remediation: touch zones by construction, no filler track, a failed save releases its width'
  status: done
  satisfies:
  - R1
  - R10
  depends_on:
  - P4
  parallel: false
  hammerable: false
  hill: uphill
  verify: sh spec/list-column-widths/verify/no-spec-ids.sh && grep -q 'WIDTHS_PORT = 8802' tests/browser/smoke.py && uv run ruff check . && uv run ruff format --check . && uv run python -m tests.browser.widths && uv run pytest && uv run python -m tests.browser.smoke
- id: R2
  name: 'Review 2 remediation: the head''s middle zone, name first'
  status: done
  satisfies:
  - R1
  depends_on:
  - R1
  parallel: false
  hammerable: false
  hill: uphill
  verify: sh spec/list-column-widths/verify/no-spec-ids.sh && grep -q 'WIDTHS_PORT = 8802' tests/browser/smoke.py && uv run ruff check . && uv run ruff format --check . && uv run python -m tests.browser.widths && uv run pytest && uv run python -m tests.browser.smoke
review:
  last_reviewed_commit: 690a79c1d74e6aca65df96e856dffe766f7a7637
  verdict: changes-requested
  blocked_reason: ''
  cycle: 2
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

**The base.** `task-dependencies` landed on `main` (`e00d7ed`, #27) and is merged into this
branch (`08240a7`), before P1. The files both cycles change are listed in PLAN § 5; the
project-list goldens are rewritten by this cycle's phases (§ Invariants 9), never by hand. If
`main` moves again before P1, merge it first. If `milestones` has landed, its step 21 is in
`smoke.py`; either way this cycle's step is 22 on 8802.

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
- Bounds and names used throughout (PLAN § 2.1): the task column (`title`) 288–1200 px, every
  other column 80–480 px; widths are integers; column identities `title`, `assignee`, `due`,
  `field:<id>`; one variable per column, `--w-<identity with ":" as "-">`.
- The adversarial review's findings (PLAN § 7) are folded into the items below; an item that
  answers one names it (F1…F11).

---

## Phase P1 — Widths kept in the view store and drawn into one grid
**Satisfies:** R2, R3, R4 (the server's fallback), R6, R7, R8, R10 (one store read) ·
**Depends on:** —
**Goal:** a width posted to `/p/{id}/view/width` is kept per person, made the project's default
by an editor, reset with the view, follows its field and is dropped with it, and the list draws
it at 720 px and up through one grid whose slack goes to an empty trailing track once the task
column is set. No handles yet: the tests post.

- [x] `src/cairn/db/views.py`: `VIEW_KEYS` gains `"widths"`; `_EFFECTIVE` returns the person's
      rows and every default row of the project (one statement, `own` flag, default rows
      first: `ORDER BY own`, F11); `View` gains `defaults`; `values`, built in row order, stays
      own over default. The module docstring names the new key and
      its module.
- [x] `src/cairn/db/ordering.py`, `src/cairn/db/grouping.py`: `current` falls back to
      `view.defaults.get(…)`, not `views.default(conn, …)`; when `view` is None they still read
      `effective` once.
- [x] New `src/cairn/db/widths.py` (PLAN § 2.1): `KEY`, `BOUNDS`, `clamp`, `keys`, `current`,
      `parse`, `set_own`, `made_default`, `forget`. Docstring: what a width is (a column's whole
      width, the task column's from grip to `task-end`), the person → project → start order,
      and why the map is per column (R4's fallback).
- [x] `src/cairn/web/routes/views.py`: `set_width` (`POST /p/{project_id:int}/view/width`,
      `column`, `width`, `""` clears; visibility only; answers `redraw`); `set_default_view`
      stores `made_default` with one `widths` activity row and drops the editor's own;
      docstrings say widths. `ROUTES` lists it.
- [x] `src/cairn/web/routes/fields.py` `remove_column`: `widths.forget` in its write, and a
      `widths` activity row when the default held the column.
- [x] `src/cairn/web/routes/projects.py` `list_context`: `widths` from `widths.current`,
      `widths_own`, `width_bounds`.
- [x] `src/cairn/web/templates/projects/list.html`: the `style` of PLAN § 2.3 (one macro names a
      column's variable); the template's `fields_w` sum goes. Its header comment says widths.
- [x] `src/cairn/web/templates/components/view_control.html`: reset while `sort_own or
      group_own or widths_own`; the make-default title says "view"; the header comment says
      widths.
- [x] `src/cairn/web/static/css/cairn.css`: `--title` and the one project `--cols` declared on
      the lines, `.list:not(.list--mine) :is(.list__head, .task-row)`, with the line's indent
      subtracted (`- var(--indent, 0px)`, F1); the variables they read on `.list`
      (`--lead-track`, `--task-chrome`, `--title-floor`, `--assignee-w`, `--due-w`), `--task-w`
      and the `min-width` from them; the 640 px container rule sets only `--assignee-w`,
      `--due-w`, `--title-floor` (F4); delete the chevrons' and both 640 px project `--cols`;
      My Tasks' grids untouched; comments say why (the slack, the indent, the floor, the
      phone).
- [x] `tests/test_column_widths.py` (PLAN § 6's pytest list, every R-ID of this phase): own
      widths kept, clamped, refused (400 unknown column or junk; 404 a project you can't see),
      no activity; R4's order own → default → starting; reset drops widths, keeps folds; the
      default from merged widths, one activity row, 403 for a viewer, the editor's own dropped;
      Move left/right keeps a width; removal strips personal and default rows (+ the default's
      activity row) and a re-added field starts fresh; junk stored values ignored; the drawn
      `style` and `--field-cols` order; `views.effective` gives the person's value over the
      project's for a key both hold (F11); exactly one statement on
      `view_personal`/`view_default` per list draw and per tick's redraw, with own widths,
      default widths and an own sort on a removed field all present.
- [x] `tests/test_editing.py`: `("POST", "/p/{project_id:int}/view/width")` in `ALLOWED`, with
      its reason. `tests/test_list_widths.py`: the `[task-end]` test reads three grids.
- [x] Goldens: `CAIRN_GOLDEN=write uv run pytest tests/test_row_html.py`, in a commit of its own.
- [x] Same commit: `AGENTS.md` § Invariants 2 (a person's own view includes widths; five
      routes in the allow-list); `docs/architecture.md` (the `widths.py` line beside
      `views.py`; § Editing's own-view list).
- **Amendments (build):** `tests/test_list_widths.py`'s grid-from-widths test reads the new
      style too (variables, then `--field-cols` and `--fields-w` composed from them); smoke
      step 14's head probe (`tests/browser/sorting.py`) drops a project list's last track, the
      empty filler, which holds no head cell (the first smoke run went red on it; attempt
      recorded, whole gate re-run).
- **What no gate sees:** that nothing at desktop, tablet or phone moved for a project with no
  widths set (step 18 stays the net; look at its screenshots once, `--shots`). Subtask
  alignment under a set width is P2's browser check (the grid needs a browser).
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

- [x] `list.html`: a `.list__handle` (PLAN § 2.4: `role="separator"`, `aria-orientation`,
      `tabindex="0"`, `aria-label="Resize the … column"`, `aria-valuemin`/`-max` from
      `width_bounds`, `data-col`, `data-var` from the P1 macro) at the end of the task column's
      head cell, Assignee's, Due date's and each field's; not the "+". Not a range input (PLAN
      § 2.4, F8).
- [x] `cairn.css`: the handle at the cell's right edge, centred in the gap, its hover and focus
      line, `col-resize`, `touch-action: none`; the cells it sits in positioned. On
      `pointer: coarse` a 44 px ring reaching 18 px into each cell, stacked under a field's
      menu-chevron ring and over the sort ring (F5); amend the coarse block's comment, which
      says no ring reaches the next column. Nothing below 720 px.
- [x] `cairn.js`, beside the pane's handle: drag (key, variable, start width and bounds cached
      at `pointerdown`, F8), keys (Left/Right ±16, Shift ±64; saved on `keyup`, and on `blur`
      while a width is held unsaved), double-click (`width=""`), save through `htmx.ajax` with
      the list as source; widths rounded to integers and clamped by the handle's own bounds;
      the description after settle, resize and move. A click without movement saves nothing;
      `pointercancel` restores and drops the entry.
- [x] `cairn.js` held widths, a sibling of the held-field rule (PLAN § 2.4): per list, the
      widths the page set; `beforeNodeMorphed` writes them onto a drawn `.list` that disagrees
      and retires those it agrees with; a save's settlement retires its entry if it still holds
      that save's value. The morph's comment names the rule beside the held-field one. `put`'s
      Sortable hold is unchanged.
- [x] New `tests/browser/widths.py` on `tests/browser/columns.py`'s model (`seed`, a step
      function, `main`, `--shots`, `--port`, default 8802): a project with a parent opened two
      levels deep (the chevrons' column, a depth-2 subtask), more field columns than a 1280 px
      view holds, two people (Ada an editor, Oz a viewer). Checks, each printing its
      measurements and its precondition, in this order:
      - drag a field's handle and the task column's; widths read from the head cell's and a
        row cell's boxes, not the `style`; past each bound stops at it;
      - with a set task width, a depth-2 subtask's Assignee and first field cells start where
        the head's do (F1), and the rows still reach the view's right edge;
      - one POST to `/view/width` per drag, none per click, one per arrow key;
      - Oz's resolved tracks, measured before Ada's first width and again after it, are equal
        (F11: before the make-default below);
      - the width after a reload, and in a second browser context signed in afresh as Ada
        (F11);
      - ArrowRight ×3 and Shift+ArrowLeft move by +48 and −64;
      - held widths (F3): with a tick's answer delayed (`page.route`) past a drag's start and
        past its drop, and separately with the width save's own answer delayed behind a later
        tick's, the column's width recorded *at the morph* (an `htmx:afterSwap` listener the
        step installs, before any later `pointermove`) equals the dragged width, and the
        delayed answers landed (the ticked row changed);
      - the narrowed view (F4): a test-only style caps `.view` at 680 px at a 1280 px viewport;
        an unset Due measures 84 px (the rule is live), a set Assignee of 200 px measures 200,
        Due stays 84;
      - Ada makes her widths the project's view; double-click (F7): before each, an own width
        is set that differs from both fallbacks; one double-click goes back to the project's
        default, and on a column without a default to its starting width; each asserts before ≠
        after and after = the expected fallback, and one POST with `width=""`;
      - at 375 px no handle shows, and Ada (with widths) draws the same cell boxes as Oz;
      - the console is clean.
- [x] `README.md`: the lists' sentence names widths (dragged per person, a project default by
      its editors). `docs/architecture.md`: the morph keeps widths the page set.
- [x] Goldens rewritten in their own commit (the head's handles).
- **Amendments (build, foreman's rulings of 2026-12-03):**
  - Touch zones, one layout rule (`cairn.css`, the coarse block's comment): on a coarse pointer
    a column name's cell is three zones, a handle's reach (18 px) at each edge and the sort
    button between them, inset 18 px from each edge (at least 44 px at the 80 px minimum). A
    viewer's number keeps its button at the column's end, its padding taking the right reach;
    an editor's chevron stays stacked over the handle (F5) and the sort button gives way to it
    (25 px clear at 80 px: the chevron's 44 px ring leaves no more). Step 14's tap contract
    is unchanged; the first smoke went red there before this rule (attempt recorded).
  - The task column is drawn no wider than its view less 80 px (`--task-set`,
    `min(var(--w-title), 100cqi - 80px)`), so its handle stays on screen; the stored width
    doesn't change. The step's bounds check reads the drawn high against the view and the
    saved one against the bound; a new check at 1024 px with a stored 1200 finds the task
    handle inside the window (red without the cap).
  - A save retires its held width on its own `htmx:afterRequest`, not on `htmx.ajax`'s
    promise, which resolves at once when the turns queue takes the request (the step's held
    checks caught it). Column drags mark `<html>` with `is-sizing`, not the pane's
    `is-resizing`. The "rows still fill the view" check runs on a list without fields.
  - The head probes in `tests/browser/sorting.py` skip the handles (no track of their own);
    `widths.made_default` folds into `widths.current` without starting widths.
- **Fail-once (code-build Step 4):** deleting the held-width write in `beforeNodeMorphed` turns
  the held-width checks red.
- **Verify:** the frontmatter's `verify:` (step file alone, then the suite and the smoke).
- **Touches:** `list.html`, `cairn.css`, `cairn.js`, `tests/browser/widths.py`,
  `tests/golden/rows/`, `README.md`, `docs/architecture.md`.

## Phase P3 — Focus kept clear of the pinned task column
**Satisfies:** R9 · **Depends on:** P2
**Goal:** keyboard focus on a field cell or a handle of a list scrolled sideways lies wholly
right of the pinned column: at its default width and at a set one, with the pane open, in a
subtask row, and in the head.

- [x] `cairn.js`: one `focusin` listener on `#view`, at 720 px and up (PLAN § 2.5, F2): for a
      focused element in a `.list__head` or `.task-row` and outside its `.list__task`, compare
      its left with the same line's pinned `.list__task` right edge plus the gap, and scroll
      the view left by the shortfall. A comment says why it measures (the pin is layout: with
      the pane open it is wider than the list's floor) and why not `scroll-margin` (Chromium
      ignores it inside the scrollport). `docs/architecture.md` names it.
- [x] `tests/browser/widths.py`, the R9 checks: scroll to the right end, Shift+Tab back onto the
      target; its left ≥ its line's pinned cell's right and `elementFromPoint` at its centre
      lands in it. Targets: the first field cell (default task width and a set one, the
      chevrons' column showing); the same with the pane open; a depth-2 subtask row's first
      field cell; the Assignee handle and the first field's handle in the head. Each prints its
      precondition (its left minus the pin's right before the Shift+Tab, negative).
- [x] `issues/list-wide-columns-focus-under-pin.md`: unchanged (`adopted:list-column-widths`);
      its fix lands here, by a listener rather than its Notes' `scroll-padding` (PLAN § 2.5).
- **Amendments (build):**
  - The head's pinned cell is raised over the head's handles and chevrons (`z-index: 4`): a
    column's handle scrolled under the pin painted over it and took the task handle's drag
    (found by these checks, scrolled; `cairn.css`, one line).
  - The checks place each target under the pin inside the scrollport (the issue's case: the
    browser counts it in view and doesn't scroll), after focusing the control beyond it; a
    target scrolled out past the view's left edge is scrolled in by the browser itself, so it
    proves nothing at the default width. With the pane open they wait out the pane's way in
    and the swap's view transition, which hit-tests every point to `<html>`.
  - The step's `press` scrolls a handle just inside the view's right end, never to the middle
    under the pin. `docs/architecture.md` names the listener beside the pinned column.
- **Fail-once:** deleting the listener turns the R9 checks red (they are red on `main`).
- **Verify:** the frontmatter's `verify:` (the step file, whose R9 checks are this phase's own;
  the suite; the smoke).
- **Touches:** `cairn.js`, `tests/browser/widths.py`, `docs/architecture.md`.

## Phase P4 — Smoke step 22, the docs, and the ledger
**Satisfies:** R11 · **Depends on:** P3
**Goal:** step 22 runs the widths step inside the full smoke; the docs name it; every deferral
is recorded.

- [x] `tests/browser/smoke.py`: `WIDTHS_PORT = 8802`; step 22 calls `widths.seed` and
      `widths.widths` on their own data, as step 18 does; the module docstring lists step 22 and
      its port. `AGENTS.md` § Commands gains `uv run python -m tests.browser.widths`, and its
      port sentence names 8802. `README.md`'s smoke list names step 22.
- [x] With `--shots`, the step photographs a dragged list light and dark at 1280 px for the PR.
- [x] Deferral ledger: walk every earlier phase's body and the commit bodies since the plan's
      last commit for "do not fix here", "known limitation", "follow-up", "deferred"; each has an
      `issues/{slug}.md` (from the ISSUE template, `status: unshaped`, `lane: public`) and a
      `ROADMAP.md` entry. Headings and the factory's own amendment lines are not entries.
- [x] For a human (no gate sees it): the handle's look, hover line and cursor at desktop light
      and dark; its hit area with a pointer and on a tablet's touch; the drag's feel on a
      300-row list; Safari's focus scroll and grid fallback.
- **Amendments (build):**
  - Merged with `main` after P2 (milestones: step 21 on 8801), so step 22 follows step 21 and
    the smoke binds 8791–8802; the milestone goldens main added were regenerated after the
    merge, in a commit of their own.
  - Deferral ledger: nothing new. The one deferral, F6, was seeded with the plan
    (`issues/project-default-width-clear.md` and its ROADMAP entry).
  - For a human, besides the list above: on a tablet, an editor's field column at its 80 px
    minimum leaves its sort button 25 px clear of the handles' rings (a viewer's keeps 44).
- **Verify:** the frontmatter's `verify:` (step 22's port present, the step file, the suite, the
  whole smoke).
- **Touches:** `tests/browser/smoke.py`, `tests/browser/widths.py`, `AGENTS.md`, `README.md`,
  `issues/`, `ROADMAP.md`.


## Phase R1 — Review 1 remediation: touch zones by construction, no filler track, a failed save releases its width
**Satisfies:** R1, R10 · **Depends on:** P4 · **From:** `REVIEW.md` cycle 1, F1, F2, O1, and the
foreman's ruling of 2026-12-03.
**Goal:** on touch, each edge of a column name's cell is its handle's alone; the grid has no
filler track; a save that fails lets its held width go.

- [x] F1, `cairn.css`'s coarse-pointer block, one layout rule written once there: a column
      name's cell is three zones. Each edge's 18 px belongs to the handle alone (its 44 px ring,
      centred in the gap, reaches exactly that far), and no other control's box or ring enters
      it. The sort button and an editor's menu chevron share the middle zone side by side, each
      ring as wide as its button and 44 px tall; the sort button fills what the chevron (24 px)
      leaves and draws no side padding. This supersedes P2's rule (the chevron stacked over the
      handle, `z-index: 3`), which is gone. Sort targets at the 80 px minimum: 44 px for a viewer
      and for Assignee and Due date, 18 px for an editor's field beside its chevron (the human
      check in P4 now reads 18, not 25).
- [x] F1, step 22's "touch" check at 1024 px with touch, Ada (editor) and Oz (viewer), for every
      kind of column at 80 px (Assignee, Due date, a text field, a number field; the Long Table
      gains a number column, `Count`): a scan across the cell at three heights finds only the
      handle in each 18 px edge and no button's box there, and only the column's own sort button
      or chevron in the middle; a touch drag (CDP touch events) from the handle's line widens the
      column by 48 px and opens no menu; a tap on an editor's chevron opens its menu.
- [x] F1, step 14 (`tests/browser/sorting.py`): with touch, a number column's last button ends
      where the handle's 18 px zone begins, not at the track's end.
- [x] F2: the trailing `auto` track, the `tracks.pop()` in step 14's head probe and the fourth gap
      in the list's `min-width` are gone. GOAL Q4 carries the foreman's implementation note.
      Step 22's "fills" check measures Q4(d): with a set task width, each row, hovered 6 px inside
      the view's right edge, takes the pointer and its tint, and its hairline ends at that edge.
- [x] O1: step 22's "released" check: a width save answered 400, then one aborted by the
      network (`page.route`), each followed by a tick's redraw: the column shows the dragged
      width, then the stored one; nothing stays held.
- **Amendments (build):**
  - A change the turns queue sends that loses its answer (a network drop) left htmx's promise
    rejected and unhandled, a page error; the queue now catches it (the toast already says
    why). `step10.expect_refusal(offline=True)` also excuses the `htmx:afterRequest` line htmx
    logs beside `sendError`.
  - Merged `origin/main` (#29, #30, #31) before this phase's commit.
- **Fail-once:** chevron margin deleted (its box enters the right edge) turns "touch" red; the
  retire line on `afterRequest` deleted (`no-retire-on-answer`) turns "released" red; rows drawn
  `width: max-content` turn "fills" red (`.local/` logs).
- **Verify:** the frontmatter's `verify:` (as P4's).
- **Touches:** `cairn.css`, `cairn.js`, `tests/browser/widths.py`, `tests/browser/sorting.py`,
  `tests/browser/step10.py`, `spec/list-column-widths/GOAL.md`.

---

## Phase R2 — Review 2 remediation: the head's middle zone, name first
**Satisfies:** R1 · **Depends on:** R1 · **From:** `REVIEW.md` cycle 2, N1, O-a, and the
foreman's ruling of 2026-12-03.
**Goal:** on touch, an editor's column name gets the middle zone's room first; the chevron gives
way before it does.

- [x] N1, `cairn.css`'s coarse-pointer block, one flex rule written once there: the sort button
      and the chevron each start at 44 px; the sort button (`flex: 1 1 44px`) takes any room left
      over, and where there's too little the chevron (`flex: 0 1000 44px`, `min-width: 24px`)
      shrinks first, down to its 24 px button, and only then the name. Each ring stays as wide as
      its button. Viewers are unchanged (no chevron: the name fills the middle zone).
- [x] N1, step 22: a new "split" check (Ada, touch, 1024 px) measures, by hit-testing along the
      cell's centre line, how many px of the middle a tap gives the name and the chevron, at the
      number column's 92 px starting width and at 152 px; the "touch" check measures the same at
      80 px for every chevron column, and now also taps the name there (it sorts: a POST /view
      whose `sort` names the column), clears the sort, and goes on to the chevron tap. Rule (±1 px):
      middle = width − 38; chevron = min(44, max(24, middle − 44)); name = the rest.

      | Column | Name | Chevron |
      |---|---|---|
      | 80 px (minimum) | 18 | 24 |
      | 92 px (a number's starting width) | 30 | 24 |
      | 152 px | 70 | 44 |

- [x] O-a: the turns queue's `.catch` comment in `cairn.js` now says what it does (a dropped
      request's re-issued promise doesn't reject unhandled), with no claim about toasts.
- [x] Seed `issues/touch-head-one-target.md` (one target per column name by touch, opening a
      small menu) and its ROADMAP entry beside the other open touch item.
- **Amendments (build):**
  - Merged `origin/main` (#32, #33) before this phase's commit; `views.py` and `fields.py` keep
    both new imports.
  - After the name tap the redraws scroll the view back to its left end and may run a view
    transition, so the check waits for the transitions to finish and scrolls the cell back into
    view before the chevron tap.
- **Fail-once** (each alone, step 22 red at "split", `.local/` log):
  - `rings-max-44` (every ring at least 44 px wide): the 92 px column measures name 21, chevron
    34, the chevron's ring overlapping the name;
  - `chevron-pad-3` (a 16 px chevron, `flex: none`): name 38, chevron 16;
  - `chevron-first` (the chevron's shrink weight equal to the name's): name 27, chevron 27.
- **Verify:** the frontmatter's `verify:` (as R1's).
- **Touches:** `cairn.css`, `cairn.js`, `tests/browser/widths.py`, `ROADMAP.md`,
  `issues/touch-head-one-target.md`, `src/cairn/web/routes/views.py`,
  `src/cairn/web/routes/fields.py` (merge).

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
