---
slug: graph-view
title: 'A graph view of a project: its tasks on a timeline, with their dependencies'
kind: feature
appetite: big
status: in_progress
branch: feature/graph-view
base: main
current_phase: P4
last_updated: '2026-12-03'
phases:
- id: P1
  name: The Graph switch and a read-only timeline of section lanes
  status: done
  satisfies:
  - R1
  - R2
  - R3
  - R4
  - R5
  - R7
  - R8
  - R9
  - R10
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  verify: '! git grep -nIP ''\b[RPQ][0-9]+\b'' -- src tests && grep -q ''GRAPH_PORT = 8805'' tests/browser/smoke.py && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_timeline.py tests/test_graph_view.py tests/test_dependencies.py tests/test_milestone_counts.py tests/test_row_html.py tests/test_row_rights.py tests/test_redraw.py tests/test_group_view.py tests/test_rights_spent.py && uv run pytest && uv run python -m tests.browser.smoke'
- id: P2
  name: Drag a node to another day
  status: done
  satisfies:
  - R6
  - R7
  - R10
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: uphill
  verify: '! git grep -nIP ''\b[RPQ][0-9]+\b'' -- src tests && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_graph_view.py tests/test_redraw.py tests/test_row_html.py tests/test_board_view.py && uv run pytest && uv run python -m tests.browser.smoke'
- id: P3
  name: Lanes by the view's grouping
  status: done
  satisfies:
  - R2
  - R7
  - R8
  depends_on:
  - P2
  parallel: false
  hammerable: true
  hill: uphill
  verify: '! git grep -nIP ''\b[RPQ][0-9]+\b'' -- src tests && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_timeline.py tests/test_graph_view.py tests/test_redraw.py tests/test_group_view.py tests/test_row_rights.py tests/test_row_html.py && uv run pytest && uv run python -m tests.browser.smoke'
- id: P4
  name: Drag into and out of the tray
  status: done
  satisfies:
  - R6
  - R10
  depends_on:
  - P3
  parallel: false
  hammerable: true
  hill: uphill
  verify: '! git grep -nIP ''\b[RPQ][0-9]+\b'' -- src tests && test -f issues/graph-link-draw.md && test -f issues/graph-multi-select.md && test -f issues/graph-touch-drag.md && grep -q ''issues/graph-link-draw.md'' ROADMAP.md && grep -q ''issues/graph-multi-select.md'' ROADMAP.md && grep -q ''issues/graph-touch-drag.md'' ROADMAP.md && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_graph_view.py tests/test_redraw.py && uv run pytest && uv run python -m tests.browser.smoke'
review:
  last_reviewed_commit: 3db6b6f
  verdict: changes-requested
  blocked_reason: ''
  cycle: 2
---

# TECH.md — A graph view of a project: its tasks on a timeline, with their dependencies

The **context engine and finite-state machine** for building this feature. The YAML
frontmatter above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/graph-view/TECH.md`); the per-phase
checklists below are the work. `code-build` executes the next actionable phase, runs its
`verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one atomic code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Backing research:** [`research/00-digest.md`](research/00-digest.md) + briefs, and
  [`research/prototype.patch`](research/prototype.patch) (the geometry module and the folded
  blockers read, with property tests).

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
  is the constitution. Walk the sections of its § Invariants that this change touches (1, 2, 3,
  4, 7, 8, 9; PLAN § 3); that is the curated footgun checklist.
- One phase per `code-build` invocation by default; one atomic commit containing **both** the code and
  the `TECH.md` state change. The branch commit subject is code-build's (`$KB/skill/code-build.md` →
  Step 6), not restated here; branch commits are squashed away at `code-publish` per the profile's
  `landing`. Trailers follow the profile's `branch commits`.
- **Before P1: rebase onto `main` with `board-view` landed** (GOAL, "Built on the board"). If it
  hasn't landed, stop and say so. Read the board's landed `views.py`, `list_context`,
  `view_control.html`, `list.html` and `cairn.js` drop code first; where the board landed a piece
  under another name or shape than its PLAN, this cycle uses the board's and amends this file.
- A goldens rewrite (`CAIRN_GOLDEN=write uv run pytest tests/test_row_html.py`) is a commit of its
  own before the phase's commit (§ Invariants 9), and its diff shows only what the phase meant to
  change in the existing goldens.
- The last phase built carries the standing last-phase items: the deferral ledger (`code-plan`
  Step 6.8).
- A PR body (when the profile's `landing` opens one) ends with an attribution naming the actual
  harness, model, and variant.
- A user-visible change obeys the profile's `same-commit rules` (§ Conventions in `AGENTS.md`):
  `README.md` or its `docs/` page, `docs/architecture.md`'s map, and § Invariants change **in the
  same commit** as the code they describe.
- No spec R/P/Q ids in `src/` or `tests/` (every phase's gate greps for them).

---

## Phase P1 — The Graph switch and a read-only timeline of section lanes
**Satisfies:** R1, R2 (section lanes, the axis, the tray), R3, R4, R5, R7 (changes from the
pane), R8, R9, R10 (switch, arrow, opening a node, the phone) · **Depends on:** — (the board on
`main`)
**Goal:** a person switches a project to Graph and back, kept as the board's choice is; the graph
draws the sections as lanes on a timeline, each top-level task at its due date or in the tray,
each visible dependency between two of them as an arrow, late ones dashed, milestones as diamonds
with their rules; a node opens in the pane; a phone gets the note. No drag yet. Shippable alone.

- [x] Rename the board's context key `board` to `drawn_as` (the value of `views.layout(view)`)
      and `board_lanes` to `value_lanes`, in `list_context`, `view_control.html`, `list.html`,
      `board.html` and the board's tests; a commit of its own, behaviour unchanged (the board's
      tests pass as they are but for the names).
- [x] `src/cairn/db/views.py`: `LAYOUTS` gains `"graph"`. `routes/views.py` needs nothing more
      if `_settings` validates against `LAYOUTS` (check).
- [x] `src/cairn/db/dependencies.py`: `_BLOCKERS` ungrouped, `(task_id, blocker_id, done)`;
      `blockers()` counts in Python; `Blockers.ids: frozenset[int] = frozenset()`; the module's
      docstring says the one read answers counts and ends. As the prototype
      (`research/prototype.patch`).
- [x] `src/cairn/web/timeline.py` (new, pure): as PLAN § 2 "The geometry" and the prototype,
      with the review's changes the prototype lacks: `Item.time` and same-day lateness; ordinal
      arithmetic clamped at `date.min`/`date.max`; `:.1f` coordinates; tray arrows entering at
      a tray node's right end and control points clamped inside the canvas; boxes in lane, then
      date order; milestone labels cut and capped at three rows. Imports only `dataclasses`,
      `datetime`, `math` and `collections.abc`; a test asserts it imports nothing from
      `cairn`.
- [x] `routes/projects.py`: the subtask walk skipped unless `drawn_as == "list"`; `project_page`,
      after `settle`, when `drawn_as == "graph"`, builds `Lane`s (`loose` while it holds a row,
      then `sections`; keys `s-none`, `s-{sid}`), `Item`s from `flat_rows` in order, and edges
      from `http.blockers({"request": request}, id).ids` (the existing global, with a one-line
      comment; `http.py` is not edited), and adds `timeline=timeline.layout(…,
      filters.today())`, `filters.today()` called through its module.
      In this phase a grouped view draws section lanes on the graph; P3 brings value lanes.
- [x] `templates/projects/graph.html` (new): as PLAN § 2 "The template": `#graph` with
      `data-today-x`, one `<svg>` with `data-x0`, `data-ppd`, `data-day0`, `data-drop-path=""`;
      `<defs>`; axis, grid lines, today, milestone rules; bands with SVG `<text>` headers (the
      name cut by the titles' budget, the full name in `<title>`, an option's or team's colour
      swatch by class);
      arrows with ids `dep-{b}-{t}`, `is-late` and a `<title>`; nodes lane by lane in labelled
      groups, `id="task-{id}"`, `data-cx`, the SVG `<a hx-get>` opener with its accessible name
      (assignee and "overdue" included), and **SVG-only parts**: a `fill: transparent` hit rect,
      a `<circle>` or rotated `<rect>` glyph, the cut `<text>` title, the blocked mark as a
      `<path>` or the count as `<text>`, an open overdue node's relative date as `<text>`; no
      HTML element anywhere inside the `<svg>`; no `data-drag` yet;
      the empty state; the note ("This project's view is Graph…") with its List button.
      `list.html`'s `elif`.
- [x] `components/view_control.html`: the switch loops over `LAYOUTS`; Graph carries
      `view-switch__graph`; the default button sends `drawn_as`.
- [x] `cairn.js`: `markCurrent` reads `.graph__node` too; on the first sight of `#graph`, scroll
      `data-today-x` into view; around a swap of a page holding `#graph`, keep the date at the
      canvas's left edge and restore its x on the new scale (PLAN § 2, finding 6). `cairn.css`:
      the graph's section (PLAN § 2, Phone and the page: the wrapper capped at the viewport's
      height and scrolling both ways, `max-width: none` on the `<svg>`), the media query at
      720 px.
- [x] Tests:
      - `tests/test_timeline.py`: PLAN § 6's list: the prototype's property tests, every path
        inside the canvas, same-day lateness by time, lane-then-date box order, an empty
        project, every task undated, one dated task, a milestone with no date (tray, no rule),
        tray-to-tray and out-of-tray arrows, three-plus close milestones (labels cut, rows
        capped), today far outside the span, 0001-01-01 and 9999-12-31 without raising or an
        exponent.
      - `tests/test_graph_view.py`: the setting (kept per person, others unchanged, no activity;
        default with its activity row, editor only; Reset; unknown 400; view-only may pick it);
        the oracle from SQL alone (PLAN § 6: node ids, lanes from `task_home`, tray, arrow ids,
        late ones, and each node's date read back as `day0 + floor((cx − x0) / ppd)` from the
        drawn `data-*`) for manual and a sort, "Show completed" on and off; a blocker in a
        project the viewer can't see counts in the mark only for those who see it; a dependency
        to a subtask or to another project's task draws no arrow and counts in the mark; a task
        homed in two projects; the accessible names; no non-SVG tag inside the `<svg>` at all
        (parsed with `html.parser`); a long lane name cut with its full name in `<title>`; the
        note and the Graph button's class.
      - `tests/test_dependencies.py`: `Blockers.ids` equals the visible, live blockers.
      - Statements: `PAGES["graph"]` in `tests/test_row_rights.py` with dated rows and
        dependencies among them that grow with n; `tests/test_redraw.py`'s 20/200 test for the
        graph with a pane date change in place of a tick, its rows dated and linked, late
        dependencies included, and lanes growing with n when grouped by a person field;
        `tests/test_group_view.py:651` with `"graph"`: graph total == list total with no row
        open, ≤ with one open.
      - Parity: `tests/test_redraw.py`'s walk with `graph-sectioned` (manual, a pane open), its
        guard skipping row-only changes; changes: the pane's date, add and remove a blocker in
        the pane, tick and untick in the pane, trash and restore a blocker.
- [x] Goldens: `project-graph.tom` (fixture with dated, undated, a late arrow, a milestone);
      rewrite in a commit of its own; existing goldens change by the switch's Graph button alone.
- [x] Bench `tests/bench/redraw.py`: `build()` dates and dependencies on both trees; a graph
      section (load p50, p95, bytes) beside the list's, saying so on a tree without the graph.
      Run it on the base and on this phase's tree, and put both runs' lines in the phase's
      commit body.
- [x] Browser `tests/browser/graph.py`, step 25, `GRAPH_PORT = 8805` (the gate greps for that
      literal) with its registry line: seed dated and undated tasks, a late dependency, a
      milestone, a view-only person; switch to Graph, reload, it holds; an arrow by its name, the
      late one carrying `is-late`; Enter on a node opens `#pane .detail`; back to List; at 375 px
      the note, no Graph button, `step10.no_sideways`; `--shots` light and dark;
      `step10.taken()` empty. `AGENTS.md` § Commands: the step and the port range.
- [x] Docs, same commit: `docs/architecture.md` (`web/timeline.py`, the graph), § Invariants 2
      ("List, Board or Graph"), the docs page for the list's view if one describes it.
- [x] Human check: the shots read at a glance, light and dark, on the fixtures and on the
      bench's 300 tasks (lane headers, labels, arrow density, the tray, the height).
- **Verify:** the phase's `verify:`.
- **Amendments (build, 2026-12-03):**
  - The rename is its own commit (`[feature] Build graph-view P1: name the drawn layout`);
    the board's tests pass unchanged but for the switch's third button and the default
    button's title ("List, Board or Graph").
  - The board landed its switch as `layout-switch`, so Graph's class is `layout-switch__graph`,
    not `view-switch__graph`; the switch loops over `layouts` (`views.LAYOUTS`, in the
    context), each named by its value.
  - The template reads three things the prototype's `Graph` lacked: `Graph.sizes` (the sizes a
    node and a lane are drawn at), `Band.name` (the lane's name cut by the titles' budget) and
    `Box.lane` (to print nodes lane by lane). `graph_rows` joins a box to its row for what the
    row shows; it is the one other context key the graph adds.
  - Ruff 0.17 formats Python blocks inside Markdown, and two of the research briefs'
    sketches were unformatted, so `ruff format --check .` was red on the plan's own commit;
    those two files are formatted here, the sketches' text unchanged.
  - The 20/200 test grows the graph's lanes as sections (a section per ten rows), since its
    lanes are sections until P3; the grouped statements test checks the graph's total equals
    the list's, and its "lanes multiplied" check waits for P3's value lanes.
  - The redraw keeps the day at the canvas's left edge only while that day is still drawn: a
    day before the new first day scrolls to the canvas's start. The browser step scrolls to a
    day past today to test it, and opens a second, long plan to see the graph open on today.
  - Human check: the shots are in `.local/graph-view/shots/` for the foreman and the
    maintainer; the bench's 300 tasks draw 321 KB raw, 25 KB gzipped.
- **Touches:** `src/cairn/db/{views,dependencies}.py`, `src/cairn/web/timeline.py`,
  `src/cairn/web/routes/projects.py`,
  `src/cairn/web/templates/projects/{list,board,graph}.html`,
  `src/cairn/web/templates/components/view_control.html`, `src/cairn/web/static/js/cairn.js`,
  `src/cairn/web/static/css/cairn.css`, tests, goldens, `tests/bench/redraw.py`,
  `tests/browser/{graph,smoke}.py`, `AGENTS.md`, `docs/architecture.md`.

## Phase P2 — Drag a node to another day
**Satisfies:** R6 (on the axis), R7 (a drag, a redraw held through it), R10 (the drag) ·
**Depends on:** P1
**Goal:** a person who may change a task's content drags its node sideways by whole days, sees the
date it would take, and drops it; the task's due date changes through the pane's own edit, with
its activity row, and a refusal puts the node back. With P1, the maintainer's v1: the cut line
for the drag falls before this phase.

- [x] `cairn.js`: the board's shared drop takes an `extra` argument (or is factored into
      `drop(item, target, extra, putBack)` if the board landed it inline in `onEnd`); the board's
      `onEnd` calls it; a target takes a drop when `hasAttribute("data-drop-path")`. A redraw held
      through a drag is kept until the drop answers and landed if it was refused (finding 5),
      for the list, the board and the graph alike.
- [x] `cairn.js`: `dragging()` = `Sortable.dragged || pointerDrag`; `put()` holds while
      `dragging()`.
- [x] `cairn.js`, the graph's section: the pointer drag (PLAN § 2, The drag): a mouse or a pen
      only (`pointerType`; Q-T ruled (A); no `touch-action` rule, so a finger scrolls); a 4 px
      threshold before capture; **the glyph snaps**:
      the day is `day0 + floor((cx + dx − x0) / ppd)` in UTC, `cx` from the node's `data-cx`
      and `dx` the pointer's travel; the `graph__when` label; the same day sends nothing;
      `drop(node, svg, {due_date}, putBack)`, `dropHeld(sent)`; Escape cancels; the drag's
      click swallowed; a node's arrows lifted on hover and focus.
- [x] `graph.html`: `data-drag` and a grab cursor on a node only where `can_edit(id, "task")`.
- [x] Tests: `tests/test_graph_view.py`: a drag's post (`POST /t/{id}` `due_date`) changes the
      date and writes the same activity rows as the pane's date edit on a twin task; the due time
      is kept; a view-only person's nodes draw no `data-drag`; a forced post 403s naming the
      rule and changes nothing; a completed task drags under the same right.
      `tests/test_redraw.py`: the walk's "drag a node" posting what the node draws, and "the same
      date from the pane" giving the same page. `tests/test_board_view.py`'s drops still pass
      through the shared function.
- [x] Browser `graph.py`: drag a node three days with the mouse, exactly one `POST /t/\d+`
      answered 200, reload, the date holds and the pane's history names it; a still click still
      opens the pane; a node grabbed at the far end of its title and moved 5 px sends no POST; a stale page's drag answered 403 puts the node back with no console error
      but the refused request; a redraw held through a drag (the `redraw.py` pattern); the
      view-only person can't drag.
- [x] Human check: the drag's feel with a mouse; the date label's legibility.
- **Verify:** the phase's `verify:`.
- **Amendments (build, 2026-12-03):**
  - The board's review fix (its R1) landed the shared drop first, and this phase merges it at
    its start: `dropped(event, url, values)` takes the redraw held through its drag and lands
    it when a drop is refused, unless a newer one has landed, and `dropHeld` is gone. The graph
    adds only a fourth argument, `putBack` (a list's default puts its item back in the list), and
    calls `dropped` with an event whose indexes are the days: the same day sends nothing and
    lands the held redraw, as a row let go in place does. No `drop(item, target, extra, putBack)`
    of its own.
  - The node's draw carries the scale's `data-days`, so the drag stops at the canvas's last day;
    and in this phase it stops at its first day (`day0`), since left of it is the tray (P4).
  - Only a dated node drags (`data-drag` where it has a due date and `can_edit`): a tray node
    takes its first date in P4.
  - The browser presses a node only once the page's finite animations end (a pane's view
    transition hit-tests as the page's root); the held redraw ticks a task that waits on
    nothing, since a blocked one's tick asks first.
- **Touches:** `src/cairn/web/static/js/cairn.js`, `src/cairn/web/static/css/cairn.css`,
  `src/cairn/web/templates/projects/graph.html`, tests, goldens, `tests/browser/graph.py`.

## Phase P3 — Lanes by the view's grouping
**Satisfies:** R2 (value lanes), R7 (a grouped graph), R8 (a grouped graph) · **Depends on:** P2
**Goal:** with a grouping set, the graph's lanes are its values across every section, "No value"
last, headed as the board's columns, and the drag works in every lane (it sets the date only).
This is the second cut: if the day runs short, this phase moves whole to
`issues/graph-value-lanes.md` (last item) and P1–P2 ship with section lanes.

- [x] `project_page`: when grouped, lanes from `value_lanes` (keys `{group}-{value id|none}`, the
      board's column ids), each item in its value's lane. If the board's value columns were cut
      (`value_lanes` doesn't exist on `main`), take the cut below instead.
- [x] `graph.html`: value headers as SVG `<text>` with the name `lane_value.html` gives the
      value ("No value" included), cut, full name in `<title>`, an option's or team's colour
      swatch by class.
- [x] Tests: `tests/test_graph_view.py`: the oracle's lanes for Stage, assignee and owning team
      (lanes from SQL alone, "No value" last); a drag on a graph by assignee or owning team
      changes the date only and asks no `assign` question. `tests/test_redraw.py`:
      `graph-grouped` (Stage, sorted, `?completed=1`) with the P1 and P2 changes.
      `tests/test_group_view.py:651` grouped graph ≤ list. Golden `project-graph-stage.tom`.
- [x] Browser `graph.py`: group by Stage, the lanes' headers, a drag in a value lane holds.
- [ ] **If cut:** (not cut) write `issues/graph-value-lanes.md` from the ISSUE template (this phase's
      checklist as its draft criteria) and its `ROADMAP.md` entry, mark P3 and P4 blocked for the
      foreman, and run P4's ledger item here.
- [x] Human check: the Stage graph's shots (many options, "No value").
- **Verify:** the phase's `verify:`.
- **Amendments (build, 2026-12-03):**
  - `project_page` puts `graph_tags` in the context beside `graph_rows`: each value lane's
    `grouping.Tag`, keyed as its band, so the header draws its swatch (an option's or team's
    rounded square, a person's dot, "No value" dashed) by the colour's class. The lane's name
    is the tag's name, so `lane_value.html` isn't included in the SVG, since it draws HTML.
  - A sorted graph keeps its nodes in date order, so the walk's "a rename moves the row under
    the sort" check is a list's and a board's only.
  - The grouped statements test's "lanes multiplied" check holds for the graph again, its lanes
    now values.
- **Touches:** `src/cairn/web/routes/projects.py`, `src/cairn/web/templates/projects/graph.html`,
  tests, goldens, `tests/browser/graph.py`.

## Phase P4 — Drag into and out of the tray
**Satisfies:** R6 (the tray, Q7), R10 · **Depends on:** P3
**Goal:** a node dragged left of day 0 into the tray loses its date and its due time; one dragged
out of the tray onto the axis gets that date. This is the first cut: if the day runs short, it
moves whole to `issues/graph-tray-drag.md` (last item) and the tray stays read-only.

- [x] `graph.html`: the tray's `<rect class="graph__tray" data-drop-path="" data-drop-values='{"due_date": ""}'>`
      per lane; undated nodes draw `data-drag` under the same right.
- [x] `cairn.js`: below `x0` the drop's target is the tray (its values); from the tray, a drop on
      the axis sends `{due_date}`; a tray node dropped back in the tray sends nothing.
- [x] Tests: `tests/test_graph_view.py`: into the tray clears the date and the due time with the
      pane's activity rows; out of it sets the date. `tests/test_redraw.py`: both, under parity.
- [x] Browser `graph.py`: drag a dated node into the tray and back out, reload each time.
- [x] Deferral ledger: walk every phase body above for "deferred", "follow-up", "known
      limitation", "seed" and "cut", and confirm each has an `issues/` file and a `ROADMAP.md`
      entry: at least `issues/graph-link-draw.md` and `issues/graph-multi-select.md` (filed at
      the shape commit) and `issues/graph-touch-drag.md` (filed at the plan sign-off), with
      their `ROADMAP.md` entries (the gate checks all six), plus `graph-value-lanes` or
      `graph-tray-drag` if either phase was cut. **If this phase is cut:** write
      `issues/graph-tray-drag.md` from the ISSUE template and its `ROADMAP.md` entry, mark P4
      blocked for the foreman, and run this ledger item in the last phase built.
- [x] Human check: the tray's drop feel.
- **Verify:** the phase's `verify:`.
- **Amendments (build, 2026-12-03):**
  - The drop's target is the canvas or the node's own lane's tray (`#band-{lane}
    .graph__tray`), and the event passed to `dropped` names it as both ends, with the day as
    the index (the tray's `null`), so a tray node let go in the tray sends nothing as a row let
    go in place doesn't.
  - In the tray the dragged node follows the pointer; on the axis its glyph sits on its day's
    centre, whichever side it came from.
  - Ledger: nothing in P1–P4 was deferred, cut or left as a known limitation beyond the three
    seeds filed before the build (`graph-link-draw`, `graph-multi-select`, `graph-touch-drag`),
    each with its `ROADMAP.md` entry; neither cut was taken.
- **Touches:** `src/cairn/web/templates/projects/graph.html`, `src/cairn/web/static/js/cairn.js`,
  tests, `tests/browser/graph.py`, `issues/`, `ROADMAP.md`.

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
