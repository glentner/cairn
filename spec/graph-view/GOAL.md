# GOAL — A graph view of a project: its tasks on a timeline, with their dependencies

> **Origin spec.** The *what* and *why*, the locked contract review grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md), written at the plan step.

- **slug:** graph-view
- **kind:** feature
- **appetite:** big · *one build day, after the board lands, for Friday 2026-12-04 if the board
  leaves room. The graph is the third way to draw a project's page, beside the list and the
  board: no migration, no new rights, no API change. Its new parts are the timeline drawn as SVG
  on the server, one read of the arrows, and a drag that sets a due date through the route that
  already sets one. v1 is a read-only timeline plus drag to a date; drawing a link and
  multi-select are named seeds.*

## Problem

Dependencies (`spec/task-dependencies/`) and milestones (`spec/milestones/`) give a project a
shape in time, but nothing in Cairn draws that shape. The list shows one task per row, sorted or
grouped, with a quiet mark on the blocked ones; to see what waits on what, a person opens each
task's pane in turn. Planning dates means editing each due date in its own field, with no view
of the tasks around it, so a blocker due after the work it blocks, or work due after the
milestone it leads to, goes unseen until someone reads both dates side by side.

## Outcome / vision

A project's header offers **List · Board · Graph**. A person who picks Graph on a wide screen
sees the project laid out on a timeline: time runs left to right by due date, each section (or
each value the view is grouped by) is a lane, each task is a node at its due date, each milestone
a diamond, and each dependency an arrow from the blocker to the work that waits on it. Tasks with
no due date wait in a tray at the left. Blocked work carries the mark it carries in the list, and
an arrow that runs backwards in time (a blocker due after what it blocks, a milestone's work due
after the milestone) stands out. To move a date, the person drags the node sideways to another
day; it changes as if they had edited the date in the pane, with the same rights and the same
line in the task's history. On a phone, the page says the graph needs a wider screen and points
to the list.

The graph is the project's page drawn a third way, not a second page. It shows the tasks the list
shows, from the same view settings, and changes them through the same routes. It is drawn on the
server as SVG, with a little script for the drag, and no diagram library: a person reading it
should see the plan's order in time at a glance, and a hundred tasks should read as calmly as ten.

The plan starts from what the graph reuses, and adds no second construction beside any of them:

- **The board's view switch and its setting** (`spec/board-view/`, building now): `layout` in
  `cairn.db.views.VIEW_KEYS`, with `LAYOUTS` gaining `"graph"`, the switch in
  `components/view_control.html`, the project default and "Reset to the project's view", and the
  one branch in `templates/projects/list.html`.
- **The board's columns as the graph's lanes**: the view's grouping (`board-view` Q8),
  `grouping.splitter`'s `split(…, every=True)` and `lane_value.html` for the headers.
- **The board's drop**: the shared `cairn.js` code that posts a drop to the route the server drew
  on it and puts the item back when the answer is a refusal (`board-view` PLAN § Drag, sign-off
  amendment 2).
- **The due-date edit and its activity row**: `POST /t/{id}` with `due_date`, under
  `Action.TASK` (`routes/tasks.py` `update_task`, `CONTENT`, `require_changes`), logged by
  `activity.task_edits`; clearing the date clears the due time (`db/tasks.py:449-450`).
- **Dependencies**: the stored relation and its visibility rule (`cairn.db.dependencies`, `_SHOWN`),
  `blockers(…)` and its blocked mark, settled by `http.settle(blockers=…)`.
- **Milestones**: the diamond (`components/check.html`, `tick--milestone`) and the done/total
  count (`milestones` R3).
- **Rights settled before render** (`http.settle`): the graph asks only what the list already
  settles.
- **The redraw and morph** (`routes/tasks.py` `redraw`, `list-region-refresh`): a change answers
  with the page, which draws the graph whenever the person's view says Graph.

Each PR's question carries screenshots of a sectioned graph with arrows, a milestone and a late
arrow, and of a graph by a single-select, at desktop width, light and dark, and of the phone's
note at 375 px.

## Acceptance criteria (the contract)

"The list", "the board" and "the graph" are a project's page at `/p/{id}` in each view. "The
view's grouping" is `section-groups`' (the person's own, else the project's default). "May change
a task's content" is `Action.TASK` on it (B19), the right the pane's due date asks.

- **R1** — The project header's switch SHALL offer List, Board and Graph, naming the view shown,
  to every viewer, view-only included, at the widths Q11 settles. Picking Graph SHALL be kept and
  undone exactly as picking Board is (`board-view` R1): for that person and project, on the
  server, on any device, with no editing right and no activity row; an editor may make it the
  project's default view with the view control's existing action, which writes its activity row;
  "Reset to the project's view" drops the person's own choice. Every project SHALL show List
  until a person picks another view, or an editor makes another the project's default.
- **R2** — The graph SHALL draw time from left to right by due date, on an axis labelled at the
  scale Q1 settles, with today marked. It SHALL draw one lane per section, or per value of the
  view's grouping, as Q2 settles, each lane's header drawn as the board's column header is. Tasks
  with no due date SHALL sit in a tray at the left of the axis, each in its lane. No two nodes
  SHALL overlap.
- **R3** — The graph SHALL draw as nodes exactly the tasks Q10 settles, each once, in its lane at
  its due date or in the tray. A node SHALL show what Q5 settles, a milestone SHALL draw as Q3
  settles, and a completed task as Q9 settles. Each node SHALL have an accessible name that gives its title,
  its due date or "no due date", and whether it is done. WHEN a person activates a node (a click,
  or Enter on it), Cairn SHALL open its task in the pane, as activating a row's title does.
- **R4** — Each dependency the viewer can see between two tasks drawn on the graph SHALL be one
  arrow, from the blocker to the task that waits on it, under `task-dependencies` R4 (both tasks
  visible to the viewer, neither in the trash). A dependency with one end not drawn SHALL be
  shown as Q10 settles. The graph SHALL add and remove no dependency in this cycle.
- **R5** — WHILE an open task has an open blocker the viewer can see, its node SHALL carry the
  blocked mark (`task-dependencies` R5), or, on a milestone, its count instead (`milestones` R3).
  An arrow whose blocker is open and due after the task it blocks, a milestone included, SHALL
  stand out as Q4 settles, by more than colour alone, and its accessible name SHALL say so. An
  open task past its due date SHALL show its date as the list's row shows an overdue one.
- **R6** — WHERE a person may change a task's content, they SHALL be able to drag its node
  sideways; while it moves, the node SHALL snap as Q6 settles and show the date it would take.
  WHEN they drop it on another day, Cairn SHALL set the task's due date by the edit the pane's
  date field makes, keep its due time, write the same activity row, and the redraw SHALL show the
  node at its new date; a drop on its own day SHALL send nothing. Dragging into and out of the
  tray SHALL do as Q7 settles. A node SHALL offer no drag to a person who may not change its
  content, view-only viewers included. IF such a change is sent anyway, THEN Cairn SHALL refuse
  it with 403 naming the rule, as the pane's edit does, change nothing, and put the node back.
- **R7** — WHEN a person changes a task from the graph, or from the pane beside it, the graph
  SHALL then show what a reload of the page's URL draws (`list-region-refresh` R1 and R3, with the
  graph as one more page that draws tasks), keeping its scroll sideways and down and the open
  pane, and holding a redraw that arrives during a drag until the drop (its R2). A test SHALL
  compare each change's answer with a fresh load, on a sectioned graph and a grouped one.
- **R8** — Rendering the graph SHALL ask the editing rule, and spend SQLite statements, no more
  than rendering the list for the same project, view and person, counting the arrows' read, by
  the measure `rights-before-render` sets: the same number of statements for a graph of 20 tasks
  and of 200. Timing is held to Q13, over the workload it names.
- **R9** — Below the width Q11 settles, the page SHALL show, in place of the graph, a one-line
  note that the graph needs a wider screen, with a control to the list as Q11 settles, and SHALL
  NOT scroll sideways. At every width where the graph draws, the page SHALL NOT scroll sideways
  outside the graph's own canvas, and on a coarse pointer the switch and each node SHALL be a
  target at least 44 px tall (B18).
- **R10** — The browser smoke SHALL switch a project to Graph and back, see an arrow for a
  dependency, drag a node to another day and see the date hold after a reload with a line in the
  task's history, open a node in the pane, and see the note at 375 px, with no console error.

## Non-goals (no-gos)

- **Drawing a link** between two nodes to add a dependency (the seed's R2), and removing one from
  the graph. Dependencies are added and removed in the pane, one click from a node. Next seed:
  [`issues/graph-link-draw.md`](../../issues/graph-link-draw.md) (Q12 weighs pulling it in).
- **Selecting several nodes** and acting on them together (the seed's R4). Next seed:
  [`issues/graph-multi-select.md`](../../issues/graph-multi-select.md).
- **The graph on a phone,** and any touch-first layout below Q11's width (the maintainer's
  ruling). A phone gets R9's note.
- **A diagram or charting library,** client-side layout, or a canvas element: the server draws
  the SVG (the maintainer's ruling).
- **Scheduling:** no moving a task's dependents when its date moves, no critical path, no
  placement by dependency. A node's place in time is its due date, and nothing else moves it.
- **Start dates:** not drawn and never moved; a drag moves the due date only (Q5). Due times:
  kept by a drag, and not drawn on the axis.
- **A zoom or scale control** beyond Q1's ruling, and **keyboard moves on the graph** (Q8): a
  date changes from the keyboard in the pane, as today.
- **Editing on a node** beyond the drag: no tick, no title edit; the pane does both.
- **Adding tasks on the graph.** Tasks are added in the list.
- **`/api/v1` and the MCP.** The view setting isn't read or written there (`list-sort`'s
  non-goal), and no new read is added for the graph.
- **A graph for My Tasks, a team's page or a person's page.** Only a project's page has the
  switch.
- **Printing or exporting** the graph as an image.

## Clarifications

- **Layout (the maintainer, 2026-12-03):** a timeline with lanes. Time runs left to right by due
  date; there is a lane per section (or per assignee: which is the default, and whether it
  follows the view's grouping, is Q2); dependencies are arrows; dragging a node sideways moves
  its due date; undated tasks sit in a tray at the left. R2–R4 and R6 state it. (resolved
  2026-12-03)
- **Scope (the maintainer, 2026-12-03):** wide screens only, with Cairn's own SVG drawn on the
  server and a little script for the drag (and, later, links); no diagram library. It should be
  fine up to a few hundred nodes. A phone shows a note pointing to the list. R8, R9 and the
  Non-goals state it. (resolved 2026-12-03)
- **A smaller v1 (the maintainer, 2026-12-03):** a read-only timeline plus drag to a date is
  acceptable as v1; drawing a link (seed R2) and multi-select (seed R4) come next, as named
  seeds, unless link drawing proves nearly free on top of the drag (Q12 gives the evidence).
  (resolved 2026-12-03)
- **Built on the board (the foreman's brief, 2026-12-03):** the board is being built now; the
  graph is the third value of its `layout` switch (List · Board · Graph) and reuses its pieces
  rather than a parallel path. The plan is written against the board's signed-off PLAN and
  TECH; the build starts only once `board-view` is on `main`, and rebases onto it first.
  Related materials names each dependency. (resolved 2026-12-03)
- **Earlier contracts (shaping, 2026-12-03):**
  - `task-dependencies` and `milestones` both named "no warning when a blocker is due after the
    task it blocks / its milestone" as a non-goal of their cycles. R5 adds that warning on the
    graph only, by the seed's "work past a milestone's date stands out"; the list, the pane and
    the API are unchanged.
  - § Invariants 8 and B18 say every view is built for every width. The graph is wide-only by the
    maintainer's ruling; R9 says what narrower screens get, and the list and board still serve
    every width.
  - `board-view` R1 names a "List / Board switch"; R1 here makes it three, under the same rules.
    `list-sort` R9 (a view choice writes no activity) holds for the new value.
  - `board-view`'s non-goal on keyboard moves between columns has its counterpart here (Q8).
- **Measured (shaping, 2026-12-03):**
  - The largest fixture project (`cairn fixtures`, "Harbor Lights Symposium") has 9 top-level
    tasks and 1 subtask: 7 dated (from two days ago to thirty days on), 2 undated, 4 dependencies
    all within the project, 1 milestone, and no arrow that runs backwards in time. It can't show
    scale or R5's late arrow; the plan says what the smoke and the fixtures add.
  - The scale workload is the redraw bench's project (`tests/bench/redraw.py`): 300 tasks in
    three sections. At `origin/main` 37280ac, in process, its list loads in p50 37.1 ms, p95
    83.0 ms, 739,258 bytes raw and 29,073 gzipped; a tick answers in p50 37.1 ms.
- **Q1 — The time scale, and how it fits the width.** `[NEEDS CLARIFICATION: which scale, and
  what zoom does]`
  - (A) A fixed width per day (about 28 px), the canvas scrolling sideways, opening with today
    near the left. Simple and precise to drag; a plan a year long is about 10,000 px wide.
  - (B) **Recommended.** A scale the server picks from the span it draws (the earliest and latest
    due dates, and today): labels by day for a span of a few weeks, by week for a few months, by
    month beyond, with a width per day chosen so a typical span fits a wide screen, and never
    below a floor (about 8 px) that keeps a day a drag can land on; past that the canvas scrolls
    sideways, opening with today in view. No zoom control in v1; the browser's zoom only. The
    server doesn't know the window's width, so "fits" means fits a wide screen, not this window.
  - (C) (B) plus a Day / Week / Month zoom kept in the view store, as the sort is.
- **Q2 — The default lane, and whether lanes follow the view's grouping.** `[NEEDS
  CLARIFICATION: which lanes]`
  - (A) **Recommended.** Lanes are the view's grouping, as the board's columns are (`board-view`
    Q8): "None", every project's default, gives a lane per section (the tasks in no section in a
    lane first while it holds any, as the board's Q7); grouped by assignee, team or a
    single-select, a lane per value with "No value" last, as `split(…, every=True)` gives the
    board's columns. Section lanes are the default; a person who wants lanes by assignee groups
    by assignee. One control, one setting, the board's code.
  - (B) Always a lane per section, whatever the grouping.
  - (C) A lane setting of the graph's own (sections or assignee), beside the grouping.
- **Q3 — How a milestone draws.** `[NEEDS CLARIFICATION: the milestone's shape]`
  - (A) The diamond (`check.html`'s milestone glyph) as the node's marker at its due date, with
    its done/total count, in its lane, and nothing more.
  - (B) **Recommended.** (A), plus a quiet vertical rule at its date down every lane, labelled
    with its title at the axis, so a reader sees what falls after the gate in any lane. The rule
    is a guide only; which work leads to it is its arrows (R4) and their lateness (R5).
  - (C) Milestones in a row of their own above the lanes, at their dates.
- **Q4 — How blocked work, and work past a milestone's date, stand out.** `[NEEDS
  CLARIFICATION: what stands out, and how]`
  - (A) **Recommended.** A blocked open node carries the list's blocked mark (a milestone, its
    count). An arrow whose blocker is open and due after the task it blocks is "late": drawn
    dashed in the warning colour, its accessible name saying the blocker is due after the work
    that waits on it. That one rule covers work past a milestone's date, since a milestone's work
    is its blockers. An arrow with an undated end, or a done blocker, is never late. An overdue
    open node shows its date as the list's overdue date does (`is-overdue`).
  - (B) (A) without late arrows: only the blockers of a milestone that are due after it are
    flagged, on their nodes.
  - (C) (A), plus a "late" mark on the blocker's node itself.
- **Q5 — What a node shows.** `[NEEDS CLARIFICATION: the node's content]`
  - (A) **Recommended.** Compact: the tick's glyph drawn still (round or diamond, open or done),
    the title cut to the node's width, and the blocked mark or milestone count. The full title,
    due date, assignee and state are in its accessible name and its hover title. A node is a
    point in time, at its due date; its start date isn't drawn.
  - (B) (A), plus the assignee's avatar.
  - (C) (A), drawn as a bar from its start date to its due date where it has a start date.
- **Q6 — What a drag snaps to.** `[NEEDS CLARIFICATION: the snap]`
  - (A) **Recommended.** Whole days, at every scale; the date it would take shows while it moves;
    the due time is kept. Weekends are days like any other.
  - (B) The scale's unit: days at a day scale, weeks at a week scale (a week keeps the weekday).
- **Q7 — Dragging into and out of the tray.** `[NEEDS CLARIFICATION: the tray's drag]`
  - (A) **Recommended.** Both. A node dragged out of the tray onto the axis gets that date; one
    dragged into the tray loses its date (and its due time, as clearing the date in the pane
    does, `db/tasks.py:449-450`). One route, one right, one activity row, either way. The first
    thing cut if the build day runs short, to (C).
  - (B) Out of the tray only: the graph gives dates, the pane takes them away.
  - (C) Neither: the tray is read-only, and its tasks get a date in the pane.
- **Q8 — Keyboard access for moving a date.** `[NEEDS CLARIFICATION: the keyboard path]`
  - (A) **Recommended.** Each node is reachable by Tab and opens with Enter (R3); the date then
    changes in the pane's date field, as it does from the list. No keyboard move on the graph in
    v1, as the board has no keyboard move between columns; a seed if asked for.
  - (B) Arrow keys move a focused node a day (Shift, a week), and Enter sends the new date.
- **Q9 — Completed tasks.** `[NEEDS CLARIFICATION: completed nodes]`
  - (A) **Recommended.** As the page's "Show completed" says, on the same URL, as the list and the
    board do (`board-view` Q3): drawn done and quieter, with their arrows; a task ticked done in
    the pane leaves the graph on the redraw while the toggle is off. A completed task's date can
    still be dragged, under the same right.
  - (B) Never on the graph.
  - (C) Always, drawn quieter.
- **Q10 — What the canvas holds: subtasks, and dependencies with an end not drawn.** `[NEEDS
  CLARIFICATION: subtasks, and arrows with an end off the graph]`
  - Subtasks. (A) Top-level tasks only, as the board draws (a subtask's arrows aren't drawn).
    (B) **Recommended.** Every task the list could show on the same URL, subtasks included,
    each in its section's lane (a subtask carries its parent's homes, `db/tasks.py:7`), with no
    tree drawn. A dated subtask is planned work, and dependencies may join subtasks
    (`task-dependencies`' shaping calls).
  - An end not on the graph (a blocker in another project, or one the "Show completed" toggle
    hides). (A) **Recommended.** No arrow; the node's blocked mark still counts that blocker, and
    the pane lists it. (B) A stub arrow from the lane's edge, naming the other task. (C) A ghost
    node in an "Other projects" lane at its date.
  - Ends in the tray are on the graph: their arrows are drawn, and are never late (Q4).
- **Q11 — Which widths draw the graph, and what the phone's note does.** `[NEEDS CLARIFICATION:
  the breakpoint and the note]`
  - (A) **Recommended.** The graph from 720 px (`cairn.js` `listWide`, where the list's drag
    starts); below it, the note. The switch offers Graph only from 720 px. The note's control
    switches to List as the switch does, kept for the person, so their next wide load shows List
    too.
  - (B) As (A), from 1100 px (`wideScreen`, where the pane sits beside the page).
  - (C) As (A), but the note's control shows the list for this load only and keeps the stored
    choice, which means a way to ask for the list on the URL.
- **Q12 — Is drawing a link in this cycle?** `[NEEDS CLARIFICATION: link drawing]`
  Evidence: on the server it is nearly free. `POST /t/{id}/blockers` with `blocker` exists
  (`routes/tasks.py:758`), asks `Action.TASK` on the waiting task (`api/write.py:424`), the same
  answer the date drag settles for every node, refuses a loop with a message naming only the two
  tasks (`db/dependencies.py:114-129`) that the page's toast already shows, writes the
  `blocked_by` activity row, and answers with the redraw. On the client it is a second gesture:
  a handle on each node distinct from the drag's, a line drawn while the pointer moves, finding
  the node under the pointer at release, and the direction a drawn line means. About 50 lines of
  script and a smoke step, sharing the drag's pointer handling, held redraws and put-back; no
  keyboard path but the pane's.
  - (A) **Recommended.** Not in this cycle: v1 is the contract, and the link is the first seed,
    `issues/graph-link-draw.md`. The board lands first and the day is short; a foreman's ruling
    can pull it in if the build finishes early.
  - (B) As the plan's last phase, behind a cut line, with the seed as its fallback (as the
    board's value columns were).
- **Q13 — How "fine up to a few hundred nodes" is held.** `[NEEDS CLARIFICATION: the timing
  bound]` The workload: the redraw bench's project of 300 tasks in three sections, given due
  dates spread over twelve weeks, one in six undated, and about 150 dependencies within it.
  Inputs built to break a bound are outside it.
  - (A) **Recommended.** R8's statement bound, plus the bench extended to load the graph and
    answer a drag on that workload, printing p50 and p95 and bytes beside the list's, on the PR's
    head commit, for the maintainer to judge at the gate.
  - (B) (A), plus a hard bound: the graph's load no slower than 1.5 × the list's on the bench.
- **Size (shaping, 2026-12-03):** ten acceptance criteria, at the size breaker's edge; one
  deliverable (the third view). Cut first, if the build day runs short: the tray's drag (Q7 to
  (C)); then lanes by a grouping's values (Q2 to (B), sections only, with a seed); then the drag
  itself, leaving a read-only timeline that ships alone.

## Related materials

- Seed: [`issues/graph-view.md`](../../issues/graph-view.md)
- The maintainer's rulings of 2026-12-03 (Clarifications), and the board-then-graph order for
  the first release on Friday 2026-12-04.
- Next: [`issues/graph-link-draw.md`](../../issues/graph-link-draw.md) (the seed's R2) and
  [`issues/graph-multi-select.md`](../../issues/graph-multi-select.md) (the seed's R4), filed in
  this branch.
- **Lands first: `board-view`** (`spec/board-view/` on `feature/board-view`, PLAN and TECH signed
  off 2026-12-03). This cycle depends on these of its pieces, by name, so the plan can rebase:
  1. `cairn.db.views`: `VIEW_KEYS` holding `layout`, `LAYOUTS` (gains `"graph"`) and
     `layout(view) -> (value, own)`.
  2. `routes/views.py`: `_settings` validating `layout` against `LAYOUTS`, `set_view`, and
     `set_default_view`'s `"layout"` entry with its activity row.
  3. `components/view_control.html`: the List / Board buttons (gains Graph), and Reset shown
     while `layout_own`.
  4. `routes/projects.py` `list_context`: its `board` and `layout_own` keys (a two-way `board`
     flag becomes a three-way choice; the context key is never `layout`), `flat_rows`, and
     `board_lanes` from `split(flat_rows, every=True)`.
  5. `grouping.splitter`'s `split(…, every=True)` and `Lane`, for the lanes (Q2).
  6. `templates/projects/list.html`'s one branch on the view, which gains the graph's template.
  7. `components/task_marks.html` (the row's avatar, due date, blocked and milestone marks as
     macros), for the node's marks and accessible name.
  8. `cairn.js`: the shared drop code that posts the path and values the server drew and puts the
     item back on a refusal, and the held redraws through a drag.
  9. `cairn.css`'s board section: the page's room for the pane at ≥ 1100 px and the canvas
     scrolling inside its own box.
- Builds on: `spec/task-dependencies/` (R4, R5), `spec/milestones/` (R2, R3),
  `spec/list-sort/` and `spec/section-groups/` (the view store, grouping),
  `spec/list-region-refresh/` (the redraw), `spec/rights-before-render/` and
  `spec/pane-rights-before-render/` (settle).
- Anchors on `origin/main` at 37280ac:
  - the due-date edit: `src/cairn/web/routes/tasks.py` (`update_task`, `CONTENT`,
    `require_changes`, `redraw`, `_refuse`), `src/cairn/db/tasks.py` (`clean`, `update`, the due
    time cleared with the date), `src/cairn/db/activity.py` (`task_edits`);
  - dependencies: `src/cairn/db/dependencies.py` (`_SHOWN`, `blockers`, `add`), the routes
    `add_blocker` and `remove_blocker`, `src/cairn/web/api/write.py` (`add_dependency`);
  - milestones: `components/check.html` (`tick--milestone`), `components/task_row.html` (the
    count, `is-overdue`);
  - rights: `src/cairn/web/http.py` (`settle`, `can_edit`);
  - script: `src/cairn/web/static/js/cairn.js` (`listWide`, `wideScreen`, `sortables`);
  - the bench: `tests/bench/redraw.py`; the fixtures: `src/cairn/cli/fixtures.py`.
- Rules: `AGENTS.md` § Invariants 1 (visibility), 2 (editing, B19, activity), 8 (the interface,
  B18); `spec/spike-0.1.0/DESIGN.md` B8, B18, B19.
