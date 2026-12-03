---
slug: board-view
title: A board view of a project, beside the list
kind: feature
appetite: big
status: in_review
branch: feature/board-view
base: main
current_phase: done
last_updated: '2026-12-03'
phases:
- id: P1
  name: The List / Board switch and a sectioned board of read-only cards
  status: done
  satisfies:
  - R1
  - R2
  - R3
  - R4
  - R8
  - R9
  - R10
  - R11
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  attempts: 1
  verify: '! git grep -nIP ''\b[RPQ][0-9]+\b'' -- src tests && grep -q ''BOARD_PORT = 8804'' tests/browser/smoke.py && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_board_view.py tests/test_list_view.py tests/test_group_view.py tests/test_editing.py tests/test_row_html.py tests/test_row_rights.py tests/test_redraw.py && uv run pytest && uv run python -m tests.browser.smoke'
- id: P2
  name: Drag between and within section columns
  status: done
  satisfies:
  - R5
  - R6
  - R7
  - R11
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: uphill
  attempts: 2
  verify: '! git grep -nIP ''\b[RPQ][0-9]+\b'' -- src tests && ! grep -nF ''taskId}/move'' src/cairn/web/static/js/cairn.js && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_board_view.py tests/test_redraw.py tests/test_editing.py tests/test_row_html.py tests/test_group_view.py && uv run pytest && uv run python -m tests.browser.smoke'
- id: P3
  name: Columns by the view's grouping, and drops that set a value
  status: done
  satisfies:
  - R2
  - R5
  - R6
  - R7
  - R8
  - R11
  depends_on:
  - P2
  parallel: false
  hammerable: true
  hill: uphill
  verify: '! git grep -nIP ''\b[RPQ][0-9]+\b'' -- src tests && test -f issues/board-add.md && test -f issues/board-assign-drag.md && grep -q ''issues/board-add.md'' ROADMAP.md && grep -q ''issues/board-assign-drag.md'' ROADMAP.md && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_board_view.py tests/test_redraw.py tests/test_group_view.py tests/test_row_rights.py tests/test_row_html.py tests/test_editing.py && uv run pytest && uv run python -m tests.browser.smoke'
- id: R1
  name: 'Review 1 remediation: the script''s drops pinned, a refused drop lands its held redraw, no hourglass when done'
  status: done
  satisfies:
  - R5
  - R6
  - R7
  depends_on:
  - P3
  parallel: false
  hammerable: false
  hill: uphill
  verify: '! git grep -nIP ''\b[RPQ][0-9]+\b'' -- src tests && ! grep -nF ''dropHeld'' src/cairn/web/static/js/cairn.js && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_board_view.py tests/test_dependency_marks.py tests/test_redraw.py tests/test_group_folds.py && uv run pytest && uv run python -m tests.browser.smoke > .local/board-view/smoke-r1.log 2>&1 && sh spec/board-view/remediation/C1-F1-step24-labels.sh .local/board-view/smoke-r1.log'
review:
  last_reviewed_commit: ee2cdfe
  verdict: changes-requested
  blocked_reason: ''
  cycle: 1
---

# TECH.md — A board view of a project, beside the list

The **context engine and finite-state machine** for building this feature. The YAML
frontmatter above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/board-view/TECH.md`); the per-phase
checklists below are the work. `code-build` executes the next actionable phase, runs its
`verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one atomic code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Backing research:** [`research/00-digest.md`](research/00-digest.md) + briefs.

## Frontmatter field reference

- `status` (top): `planned | in_progress | blocked | in_review | done` (`done` is stamped by
  `code-publish` after confirmation, just before landing — the terminal state of the retained record)
- `appetite`: `small | big` — caps phase count and build-iteration budget (circuit breaker).
- `branch`, `base`: the cycle's branch (prefix per GOAL `kind`, from the profile's `branches`) and the
  profile's `base`.
- phase `status`: `pending | in_progress | done | blocked`
- `satisfies`: GOAL R-IDs this phase delivers (traceability anchor for `code-review`).
- `depends_on`: phase ids that must be `done` first (a phase is actionable only when met).
- `parallel`: `true` only for genuinely independent, non-coupled work (docs, tests, isolated leaf
  modules). Any phase touching the profile's `coupled core` is always `false`.
- `hammerable`: `false` marks a correctness/security phase that scope-hammering must **never** cut.
- `hill`: `uphill` (still figuring it out) → `crest` (unknowns resolved) → `downhill` (just
  executing). A phase stuck `uphill` across builds is a raised hand → escalate to the human.
- `attempts`: durable failed-verify counter (absent = 0), bumped by `set_phase.py --phase P<n>
  --record-attempt` on every red verify gate; `next_phase.py` warns at ≥3.
- `verify`: the exact command that proves the phase. The smoke runs alone under the shared smoke
  lock, as the foreman's build brief says; the steps before it run without the lock.
- `review.cycle`: completed review passes, auto-incremented by every `set_phase.py --verdict …`.

## Conventions (apply to every phase)

- Commit conventions, code style, and load-bearing invariants come from the repo's `AGENTS.md` — it
  is the constitution. Walk the sections of its § Invariants that this change touches (1, 2, 8,
  9; PLAN § 3); that is the curated footgun checklist.
- One phase per `code-build` invocation by default; one atomic commit containing **both** the code and
  the `TECH.md` state change. The branch commit subject is code-build's (`$KB/skill/code-build.md` →
  Step 6), not restated here; branch commits are squashed away at `code-publish` per the profile's
  `landing`. Trailers follow the profile's `branch commits`.
- A goldens rewrite (`CAIRN_GOLDEN=write uv run pytest tests/test_row_html.py`) is a commit of its
  own before the phase's commit (§ Invariants 9), and its diff shows only what the phase meant to
  change in the existing goldens.
- The last phase carries the standing last-phase items: the deferral ledger (`code-plan` Step 6.8).
- A PR body (when the profile's `landing` opens one) ends with an attribution naming the actual
  harness, model, and variant.
- A user-visible change obeys the profile's `same-commit rules` (§ Conventions in `AGENTS.md`):
  `README.md` or its `docs/` page, `docs/architecture.md`'s map, and § Invariants change **in the
  same commit** as the code they describe.
- No spec R/P/Q ids in `src/` or `tests/` (every phase's gate greps for them).

---

## Phase P1 — The List / Board switch and a sectioned board of read-only cards
**Satisfies:** R1, R2 (sectioned columns and the control's "Sections"), R3, R4, R8 (sectioned
board), R9, R10, R11 (switch, opening a card, the phone) · **Depends on:** —
**Goal:** a person switches a project to Board and back, kept per person and as the project's
default; the board draws the sections as columns of read-only cards in the list's order, opens a
card in the pane or the sheet, and fits a phone. No drag yet. Shippable alone.

- [x] `src/cairn/db/views.py`: `layout` in `VIEW_KEYS`; `LAYOUTS`; `layout(view) -> (value, own)`
      with the own → default → `"list"` fallback; docstring names the key.
- [x] `src/cairn/web/routes/views.py`: `_settings` returns `(sort, group, layout)`, refuses an
      unknown layout with `tasks.Invalid`, and accepts a body naming only `layout`; `set_view`
      stores it; `set_default_view` adds `"layout": (layout, "list")` to `made`. Docstring.
- [x] `src/cairn/web/routes/projects.py` `list_context`: `board`, `layout_own` from the view it
      holds; the pre-sort input in section order (loose first), exposed as `flat_rows`; subtask
      walk skipped on the board. `project_page` uses `flat_rows`. Context keys never `layout`,
      `columns` or a bare `rows`.
- [x] `components/task_marks.html`: the row's avatar, due date, blocked/milestone mark and
      subtask count as macros with whitespace control; `task_row.html` calls them and its rows
      stay golden-equal (run `tests/test_row_html.py` before touching the header: no golden
      changes), and one raw row diffed by hand keeps its spaces (the goldens normalise them).
- [x] `components/field_value.html`: a `still` flag (default false), `may_value = not still and
      can_edit(…)`.
- [x] `templates/projects/board.html`: `#board`, a "No section" column first while it holds a card
      or the project has no sections, then each section; header with its count; stable ids per
      column and card list (`board-s-{sid}`, `board-s-none`); card lists fill their column so an
      empty one takes a drop later; an empty project's one-line state pointing to List. Cards
      copy the row's opener: the whole card carries `hx-get="/t/{id}"`, `hx-target="#pane"`,
      `hx-push-url` and the row's `click[!target.closest(…)]` trigger excluding the tick, and the
      title is an `<a href="/t/{id}">`; `id="task-{id}"`, `data-task-id`, `check.html` with
      `target="closest .card"`, the marks line, each shown field holding a value through
      `field_value.html` with `still=true`. No grip yet, no quick-add button.
      `projects/list.html` includes it in place of `<div class="list">` when `board`.
- [x] `components/view_control.html`: the List / Board switch (buttons posting `/p/{id}/view`,
      not inputs), for every viewer; the default button's `hx-vals` gains `"layout"` after
      `"sort"`, and its title says it sets List or Board too; Reset also while `layout_own`; on
      the board the grouping half names the columns ("Sections" for none).
- [x] `cairn.js`: `markCurrent` reads `.task-row, .card`. `cairn.css`: the board's own section
      and phone query (PLAN § 2, Phone and the page).
- [x] Tests: `tests/test_board_view.py` (the setting: per person, across sign-ins, others
      unchanged, no activity, unknown 400, `layout` alone accepted, default + one `layout`
      activity row, editor only 403 naming the rule, Reset, hidden project 404; sectioned columns
      and Q7; cards equal the list's top-level rows on the same URL for manual, a sort, and "Show
      completed", with no subtask, against an oracle computed from the database alone (home
      section; loose, then sections by position, then dragged position under manual; one sort
      across sections otherwise), not against `list_context`; the control names "Sections");
      goldens `project-board.tom`
      and `project-board.oz` in `tests/test_row_html.py`; `PAGES["board"]` in
      `tests/test_row_rights.py` and the 20/200 redraw test in `tests/test_redraw.py`; two board
      setups in `tests/test_redraw.py`'s parity walk (sectioned manual with a pane, sectioned
      sorted with `?completed=1`), its board guard skipping row-only changes (title, cells, add
      rows) and keeping the tick and every pane change; the `hx-vals` assertions in
      `tests/test_group_view.py` and the 404 body in `tests/test_list_view.py`.
- [x] Goldens: rewrite in a commit of its own; its diff is the header switch alone.
- [x] Browser: `tests/browser/board.py` (a copy of `grouping.py`'s shape; launch through
      `engine.launch` if `tests/browser/engine.py` exists on the rebased base), step 24 in
      `tests/browser/smoke.py` with `BOARD_PORT = 8804` (the gate greps for that literal) and the
      registry line; checks: switch to Board, reload holds; a card opens `#pane .detail`; back to
      List; a view-only person sees no tick they can't use; at 375 px a tap opens the sheet,
      `step10.no_sideways`, the switch, the column headers and each card's `hx-get` element
      ≥ 44 px; `--shots` light/dark × desk/phone;
      `step10.taken()` empty. `AGENTS.md` § Commands gains the step's line and the port range.
- [x] Docs, same commit: `docs/architecture.md` (the view's parts), § Invariants 2 (a person's
      own view includes List or Board), `README.md` or the docs page that describes the list's
      view, if one does.
- [x] Human check: the screenshots read at a glance, light and dark, desk and phone (long section
      names, many cards, an empty column). Taken by `tests/browser/board.py --shots` and handed
      to the foreman for the maintainer's look.
- **Verify:** the phase's `verify:` (the spec-id grep, the port literal, lint, the narrowed tests,
  the suite, the smoke under the lock).
- **Amendments (build, 2026-12-03):**
  - The board carries the list's `hx-vals` (the project and "Show completed"), so a card opens
    its pane with the list's project, as a row does; the redraw walk's board setup found it.
  - The card's fields draw through `field_value.html` with `where="row"` (the row's compact
    forms) and `still=true`; the walk's board guard skips the row cells, which a card only shows.
  - The pre-sort input in section order changes no list or sectioned-board output (both bucket
    by section); its mutant survives P1's tests and is pinned by P3's value columns under the
    manual order, which read `flat_rows` in order.
  - Until P3, a grouped person's board still draws section columns; the control already names
    the grouping, which P3 makes true.
- **Touches:** `src/cairn/db/views.py`, `src/cairn/web/routes/views.py`,
  `src/cairn/web/routes/projects.py`, `src/cairn/web/templates/projects/{list,board}.html`,
  `src/cairn/web/templates/components/{task_row,task_marks,field_value,view_control}.html`,
  `src/cairn/web/static/js/cairn.js`, `src/cairn/web/static/css/cairn.css`, tests, goldens,
  `tests/browser/{board,smoke}.py`, `AGENTS.md`, `docs/architecture.md`.

## Phase P2 — Drag between and within section columns
**Satisfies:** R5, R6, R7 (sectioned board), R11 (drag between sections) · **Depends on:** P1
**Goal:** on a sectioned board a person who may reorder the project's tasks drags a card to
another section (any sort) or within its section (manual only), through the same `/t/{id}/move`
the list's drag posts. With P1, a complete sectioned board: the cut line falls after this phase.

- [x] Drop lists draw their target: `data-drop-path` (`/move`), `data-drop-values`
      (`{"project", "section"}`) and `data-no-reorder` where no manual order is kept (not
      `data-sorted`, which means the list is sorted), on the board's section columns **and** the
      list's sections and lanes (`section.html`), so one `onEnd` serves both.
- [x] `cairn.js` `sortables`: `onEnd` posts `/t/{card}{data-drop-path}` with `data-drop-values`
      and the neighbours only where the target isn't `data-no-reorder`; `data-no-reorder` →
      `sort: false`; the handle selector is `.task-row__grip, .card__grip`; Sortables are
      destroyed by `[data-sortable-tasks]`, so a morph never stacks a second one on a kept
      column. The list's `data-lane` / `data-lane-any` groups unchanged. The hard-coded task move URL goes (the
      gate fails while `cairn.js` holds the text `taskId}/move`; the section drag's `/s/…/move`
      stays).
- [x] The card's grip, drawn only where `can_edit(project.id, "project")`; hidden below 720 px;
      a 44 px ring on coarse pointers and `touch-action: none`.
- [x] `routes/tasks.py` `move_task`: no neighbour named → `tasks.move_to_end`.
- [x] A refused drop snaps back (sign-off amendment 2): the shared `onEnd` keeps `event.from`
      and `event.oldIndex`, and when the drop's request fails (a 403 from a stale page, or any
      error answer) puts the item back there; the same code for the list's rows and the board's
      cards. Test: in `tests/browser/board.py`, load the board as an editor, take the editing
      right away on the server (or post as a person whose right is gone), drag a card to another
      column, see the 403 and the card back in its column at its index, with no console error
      other than the expected refused request; the same for a row in the list.
- [x] Tests: `tests/test_board_view.py` (manual: within and across columns, order holds after a
      reload and matches the list; sorted: a cross-section drop lands last in the dragged order;
      a non-editor's cards carry no grip; a forced move 403s naming the rule and changes
      nothing; the move's `position` activity row; the oracle's orders after each drop);
      `tests/test_redraw.py`: the walk's move (`:583-597`) posts what the target list draws
      (`data-drop-path`, `data-drop-values`) instead of a hard-coded `/move`, plus a "drop in
      another column" change on the board setups and a within-column move on the manual one; the list's own drop tests still pass unchanged
      (`tests/test_group_view.py`, the redraw walk's list move).
- [x] Goldens: the list's drop attributes, in a commit of their own (the diff is those
      attributes alone).
- [x] Browser `board.py`: drag a card into the next section column (a copy of `grouping.drag`,
      watching for the `/t/\d+/move` post and its 200, and exactly one POST per drop), reload,
      the card is in that column; at 375 px no grip is visible; a redraw held through a drag (the
      `redraw.py` pattern).
- [x] Human check: drag feel on desk; touch drag on a tablet if one is at hand (else the
      `safari-and-touch` touch step is its first check; say so in the report).
- **Amendments (build, 2026-12-03):**
  - The card's classes are `task-card…` (its file `components/task_card.html`), not `card…`:
    `.card` is the page's panel (sign-in, admin, error pages), and P1's board rules restyled it
    (a pointer cursor, a border). The browser step now checks the sign-in panel; red on P1.
  - The list's rows draw `data-drop-values` in place of `data-section`, which only the drop
    read; `tests/test_group_folds.py` and the grouping step (`tests/browser/grouping.py`)
    read the section from the values.
  - The snap-back lives in the shared `dropped`, so a refused section drag goes back too.
  - Sortables are destroyed on every list that can hold one (`.rows, .board__cards,
    .sections`), not by `[data-sortable-tasks]`, so a list that stops dragging (sorted, or a
    right taken away) keeps no stale Sortable after a morph.
  - The card's marks line puts the due date first, as main's row now does (#42).
  - Human check: drag feel on desk is the foreman's from the shots and the step; no tablet was
    at hand, so touch drag's first check is the `safari-and-touch` touch step.
  - The browser drag asserts the card is where it shows after a reload, not that it is last:
    Sortable puts it where the pointer lets go.
- **Verify:** the phase's `verify:`.
- **Touches:** `src/cairn/web/templates/projects/board.html`,
  `src/cairn/web/templates/components/section.html`, `src/cairn/web/static/js/cairn.js`,
  `src/cairn/web/static/css/cairn.css`, `src/cairn/web/routes/tasks.py`, tests, goldens,
  `tests/browser/board.py`.

## Phase P3 — Columns by the view's grouping, and drops that set a value
**Satisfies:** R2 (grouped columns, Q6), R5, R6 (value columns), R7, R8 (value board), R11
(single-select drag) · **Depends on:** P2
**Goal:** with a grouping set, the board's columns are its values across every section, and a
drop into another column sets the value through the route the pane uses. This is the cut line:
if the build day runs out before it, it moves whole to `issues/board-value-columns.md` (see the
last item) and P1–P2 ship.

- [x] `src/cairn/db/grouping.py`: `split(rows, *, every=False)`; `every=True` seeds every live
      single-select option and the "No value" lane from the options `_option` already read;
      `Group.action` (`"project"` for none, `"task"` for a field, `None` for assignee and owning
      team). The API's call is unchanged.
- [x] `list_context`: `board_lanes = split(flat_rows, every=True)` on a grouped board.
- [x] A board by assignee or owning team (Q-R8, ruled (C)): its columns and cards draw
      read-only, with no grip and no `data-drop-path`; `project_page` settles nothing new. Do not
      touch `src/cairn/db/editing.py` (the seed `issues/board-assign-drag.md` holds that work).
- [x] `board.html`: value columns from `board_lanes` (headers `lane_value.html` with counts), each
      `data-no-reorder`; on a field board `data-drop-path` (`/fields/{fid}`) and
      `data-drop-values` (`{"value": id}`; for "No value" `{"value": ""}`, the key present with
      an empty value, never an empty body); no `data-drop-path`, so no drop, on a column whose
      lane isn't settable or on a board by assignee or owning team; stable ids
      `board-{key}-{value id|none}`; the grip from `can_edit(card.id, "task")` on a field board
      and none by assignee or owning team; the
      card leaves out the board's own field. Under manual the column draws the list's order and
      offers no within-column drag (Q5).
- [x] `cairn.js`: a board column takes a drop only if it draws `data-drop-path` (`group.put`);
      `tests/test_group_folds.py:369`'s count of `put:` is updated to the new count, and its lane
      assertion still holds.
- [x] Tests: `tests/test_board_view.py` (grouped column order with "No value" last; Q6's empty
      live options and an archived option only while it holds a card; people and teams only when
      present; a drop per field kind (single-select, person field, team field, and "No value"
      for each, read back from the database) sets the value and writes the same activity row as
      the pane's edit on a twin task, never changing section or position; the oracle's value
      columns and orders; grips per the right; a board by assignee and one by owning team draw
      no grip and no drop target, and ask no `assign` question; a forced drop 403s; a
      grouping that stops being groupable falls back as the list does); `tests/test_redraw.py`
      two grouped board setups (manual and sorted) with the drop change;
      `tests/test_group_view.py:651` parametrized by layout (board ≤ list for every grouping,
      assignee and owning team included); `PAGES["board"]` grouped by Stage;
      golden `project-board-stage.tom`.
- [x] Browser `board.py`: group by Stage, drag a card into an **empty** option's column (watching
      for the `/t/\d+/fields/\d+` post, its 200, and one POST per drop), reload, the card is there
      and its pane shows the value; group by Assignee: no card shows a grip; shots
      `board-stage-{desk,phone}-{light,dark}.png`.
- [x] Deferral ledger: walk every phase body above for "deferred", "follow-up", "known
      limitation" and "seed", and confirm each has an `issues/` file and a `ROADMAP.md` entry:
      at least `issues/board-add.md` and `issues/board-assign-drag.md`, both filed with their
      `ROADMAP.md` entries at the plan sign-off — the gate checks all four. If this phase is cut, write
      `issues/board-value-columns.md` from the ISSUE template (this phase's checklist as its
      draft criteria) and its `ROADMAP.md` entry instead, and mark P3 blocked for the foreman.
- [x] Human check: the Stage board's screenshots read at a glance (many options, an empty "Done"
      column, "No value").
- **Amendments (build, 2026-12-03):**
  - Column ids replace the key's colon: `board-field-<id>-<value id|none>`, `board-team-…`,
    `board-assignee-…`, so a CSS selector needs no escape.
  - `_option` hands its live options to `splitter` as an attribute of the function it
    returns (`live`); `_placer` returns them beside the row's placer. FIELD_LANES's
    contract is otherwise unchanged, and the API's call is the same.
  - On a field board every column draws `data-sortable-tasks` once any card's grip is drawn
    for the viewer (one `can_edit(card, "task")` read per card until one says yes, all
    settled with the rows), so a non-editor's own card can be dropped in any value's column.
  - The deferral ledger: `issues/board-add.md` and `issues/board-assign-drag.md` exist with
    their `ROADMAP.md` entries; no phase above names other deferred work.
  - Human check: the Stage shots (`board-stage-*`) go to the foreman; Done in the Spring Fair is
    named Paid there, the empty option.
- **Verify:** the phase's `verify:`.
- **Touches:** `src/cairn/db/grouping.py`, `src/cairn/web/routes/projects.py`,
  `src/cairn/web/templates/projects/board.html`, `src/cairn/web/static/js/cairn.js`, tests,
  goldens, `tests/browser/board.py`, `issues/`, `ROADMAP.md`.


## Phase R1 — Review 1 remediation
**Satisfies:** R5, R6, R7 · **Depends on:** P3 · **From:** `REVIEW.md` cycle 1 and the foreman's
ruling (F1, F2, M20).
**Goal:** the script half of the board's drops pinned in step 24; a refused drop lands the
redraw it held, in the list and on the board alike; the hourglass's absence on a completed
row and card pinned.

- [x] F1: step 24 (`tests/browser/board.py`) gains `sorted-column` (the board's view sorted
      in place, as the menu does, then a drag within a sorted column posts nothing and keeps
      the order: a stale Sortable from before the sort is caught too) and `archived-column`
      (an archived option's column holding a card draws no drop target, takes no card, posts
      nothing). Red: the reviewer's J01s, J03s and J04s each fail step 24 on these checks.
- [x] F2: `cairn.js` `dropped` takes the held redraw itself (`dropHeld` goes): nothing sent,
      it lands at once; a move answered, the answer is newer; a move refused or failed, the
      item goes back and the held redraw lands unless a newer one has (`landed`). One code
      for the list's rows, the board's cards and the sections. Pinned in step 24's
      `refused-drop`: a tick answered mid-drag, the right taken away, the drop refused; the
      page then equals a fresh load's, on the board and in the list. Red on the unfixed code
      for each, alone.
- [x] M20: `tests/test_board_view.py` pins that a task an open task blocks shows the hourglass
      on its row and card while open and on neither once completed. Red: the reviewer's M20.
- [x] `spec/board-view/remediation/C1-F1-step24-labels.sh`: the smoke passed and its step 24
      line names `sorted-column`, `refused-drop` and `archived-column`.
- **Verify:** the phase's `verify:`.
- **Touches:** `src/cairn/web/static/js/cairn.js`, `tests/browser/board.py`,
  `tests/test_board_view.py`, `spec/board-view/remediation/`.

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
