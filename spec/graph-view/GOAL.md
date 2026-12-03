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
  `grouping.splitter`'s `split(…, every=True)`, with the lane headers' names and colours as
  `lane_value.html` gives them (drawn in SVG, Q-H).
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
  view's grouping, as Q2 settles, each lane's header naming its section or value as the board's
  column header does, drawn in SVG (Q-H). Tasks with no due date SHALL sit in a tray at the left
  of the axis, each in its lane. No two nodes SHALL overlap.
- **R3** — The graph SHALL draw as nodes exactly the tasks Q10 settles, each once, in its lane at
  its due date or in the tray. A node SHALL show what Q5 settles, a milestone SHALL draw as Q3
  settles, and a completed task as Q9 settles. Each node SHALL have an accessible name that
  gives its title, its due date or "no due date", and whether it is done. WHEN a person
  activates a node (a click, or Enter on it), Cairn SHALL open its task in the pane, as
  activating a row's title does.
- **R4** — Each dependency the viewer can see between two tasks drawn on the graph SHALL be one
  arrow, from the blocker to the task that waits on it, under `task-dependencies` R4 (both tasks
  visible to the viewer, neither in the trash). A dependency with one end not drawn SHALL have
  no arrow (Q10). The graph SHALL add and remove no dependency in this cycle.
- **R5** — WHILE an open task has an open blocker the viewer can see, its node SHALL carry the
  blocked mark (`task-dependencies` R5), or, on a milestone, its count instead (`milestones` R3).
  An arrow whose blocker is open and due after the task it blocks, a milestone included, SHALL
  stand out as Q4 settles, by more than colour alone, and its accessible name SHALL say so. An
  open task past its due date SHALL show its date as the list's row shows an overdue one.
- **R6** — WHERE a person may change a task's content, they SHALL be able to drag its node
  sideways with a mouse or a pen (Q-T); on a touch screen the date changes in the pane. While it
  moves, the node SHALL snap as Q6 settles and show the date it would take.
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
- **R11** — Each lane's rows SHALL be chosen so the dependency arrows read cleanly, as the
  Clarifications "Clean wiring" and "The wiring's construction" settle: a chain of tasks SHALL
  step down its lane left to right, a task waiting on several sitting below them; rows SHALL be
  chosen from the lane's own links, so a change in one lane moves no other lane's rows except
  through its own links. An arrow SHALL leave a dated node at its glyph (at its title's end when
  the link runs straight along one row) and enter a dated node at its glyph from the left; a
  tray node SHALL be left and entered at its right end. No arrow SHALL pass through a node it does
  not join, and a late arrow SHALL keep clear of any date it passes. A node's x SHALL stay its due
  date, lanes their order, and R2's no-overlap SHALL hold. A test SHALL count crossings, straight
  links and the share of well-dated arrows that never run leftward on fixed fixtures, a realistic
  well-dated plan, random plans like it, and the R8 bench's workload; summed over a seeded set of
  such random plans, and on the realistic plan, the layout SHALL draw fewer crossings than
  first-fit rows under the same routing.

## Non-goals (no-gos)

- **Drawing a link** between two nodes to add a dependency (the seed's R2), and removing one from
  the graph. Dependencies are added and removed in the pane, one click from a node. Next seed:
  [`issues/graph-link-draw.md`](../../issues/graph-link-draw.md) (Q12 weighs pulling it in).
- **Selecting several nodes** and acting on them together (the seed's R4). Next seed:
  [`issues/graph-multi-select.md`](../../issues/graph-multi-select.md).
- **The graph on a phone,** and any touch-first layout below Q11's width (the maintainer's
  ruling). A phone gets R9's note.
- **Dragging a node by touch** (Q-T). A tablet's finger scrolls the canvas and opens a node, and
  the date changes in the pane. Next seed:
  [`issues/graph-touch-drag.md`](../../issues/graph-touch-drag.md).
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
- **Q1 — The time scale, and how it fits the width (2026-12-03, foreman's ruling at GOAL
  sign-off):** option (B). The server picks a day, week or month scale from the span it draws
  (the earliest and latest due dates, and today), with a width per day chosen so a typical span
  fits a wide screen and never below a floor of about 8 px a day; past that the canvas scrolls
  sideways, and it opens with today in view. No zoom control; the browser's zoom only. R2 states
  it. Options (A), a fixed width per day, and (C), a Day / Week / Month zoom in the view store,
  were not taken. (resolved 2026-12-03)
- **Q2 — The lanes (2026-12-03, foreman's ruling at GOAL sign-off):** option (A). The lanes are
  the view's grouping, as the board's columns are (`board-view` Q8): "None", every project's
  default, gives a lane per section, with the tasks in no section in a lane first while it holds
  any (`board-view` Q7); grouped, a lane per value with "No value" last, from
  `split(…, every=True)`. The ruling asked whether lanes by assignee or owning team must be
  read-only for the drag, as the board's columns by them are (`board-view` Q-R8). Confirmed at
  `origin/main` 37280ac: they need not. The drag moves a node sideways within its lane and never
  changes its lane, and it sends only `due_date`, one of the content keys (`routes/tasks.py:419`
  `CONTENT`), so `require_changes` asks `Action.TASK` alone; `ASSIGN` is asked only for
  `assignee_id` and `team_id` (`ASSIGNMENTS`). The date drag has the same right in every lane.
  R2 and R6 state it. Options (B), sections always, and (C), a lane setting of its own, were not
  taken. (resolved 2026-12-03)
- **Q3 — How a milestone draws (2026-12-03, foreman's ruling at GOAL sign-off):** option (B). The
  diamond (`check.html`'s milestone glyph) as the node's marker at its due date, with its
  done/total count, in its lane; and a quiet vertical rule at its date down every lane, labelled
  with its title at the axis, a guide only. An undated milestone sits in the tray with no rule.
  R3 states it. Options (A), the diamond alone, and (C), a row of milestones above the lanes,
  were not taken. (resolved 2026-12-03)
- **Q4 — What stands out (2026-12-03, foreman's ruling at GOAL sign-off):** option (A). A blocked
  open node carries the list's blocked mark (a milestone, its count). An arrow whose blocker is
  open and due after the task it blocks is late: drawn dashed in the warning colour, its
  accessible name saying the blocker is due after the work that waits on it; this one rule
  covers work past a milestone's date. An arrow with an undated end, or a done blocker, is never
  late. An open node past its due date shows its date as the list's overdue date does. R5
  states it. Options (B), only a milestone's late blockers, and (C), a late mark on the blocker
  too, were not taken. (resolved 2026-12-03)
- **Q5 — What a node shows (2026-12-03, foreman's ruling at GOAL sign-off):** option (A). The
  tick's glyph drawn still (round or diamond, open or done), the title cut to the node's width,
  and the blocked mark or milestone count; the full title, due date, assignee and state in its
  accessible name and hover title. A node is a point at its due date; its start date isn't
  drawn. R3 states it. Options (B), with the assignee's avatar, and (C), a bar from the start
  date, were not taken. (resolved 2026-12-03)
- **Q6 — What a drag snaps to (2026-12-03, foreman's ruling at GOAL sign-off):** option (A).
  Whole days at every scale, the date it would take shown while it moves, the due time kept;
  weekends are days like any other. R6 states it. Option (B), the scale's unit, was not taken.
  (resolved 2026-12-03)
- **Q7 — The tray (2026-12-03, foreman's ruling at GOAL sign-off):** option (A). Both ways: a
  node dragged out of the tray onto the axis gets that date, and one dragged into the tray loses
  its date and its due time, as clearing the date in the pane does. It is the first cut: if the
  build day runs short, the tray drops to option (C), read-only, and R6's tray sentence goes to
  a seed with it. Options (B), out only, and (C), neither, were not taken. (resolved 2026-12-03)
- **Q8 — Keyboard (2026-12-03, foreman's ruling at GOAL sign-off):** option (A). Each node is
  reachable by Tab and opens with Enter (R3); its date changes in the pane's date field. No
  keyboard move on the graph. Option (B), arrow keys, was not taken. (resolved 2026-12-03)
- **Q9 — Completed tasks (2026-12-03, foreman's ruling at GOAL sign-off):** option (A). As the
  page's "Show completed" says, on the same URL, as the list and the board do: drawn done and
  quieter, with their arrows; a task ticked done in the pane leaves the graph on the redraw while
  the toggle is off. A completed task's date can still be dragged, under the same right. R3
  states it. Options (B), never, and (C), always, were not taken. (resolved 2026-12-03)
- **Q10 — What the canvas holds (2026-12-03, foreman's ruling at GOAL sign-off):** option (A),
  not the recommended (B). The graph draws the same top-level task set the board draws (the
  list's rows on the same URL, subtasks never): one construction and one task set across the
  three views. A dependency with an end not drawn (a subtask, a task in another project, one the
  "Show completed" toggle hides) gets no arrow, and the node's blocked mark still counts that
  blocker, as it counts every blocker the viewer can see. Arrows to tasks in the tray are drawn,
  and are never late. Subtasks on the graph become a seed only if the plan finds a real need.
  R3 and R4 state it. (resolved 2026-12-03)
- **Q11 — Widths (2026-12-03, foreman's ruling at GOAL sign-off):** option (A). The graph draws
  from 720 px (`cairn.js` `listWide`); below it, the note. The switch offers Graph only from
  720 px. The note's control switches to List as the switch does, kept for the person. R1 and R9
  state it. Options (B), from 1100 px, and (C), the list for one load, were not taken. (resolved
  2026-12-03)
- **Q12 — Link drawing (2026-12-03, foreman's ruling at GOAL sign-off):** option (A). Not in this
  cycle; it stays the first seed, `issues/graph-link-draw.md`. If the build lands early, the
  foreman may pull it in by a separate ruling. (resolved 2026-12-03)
- **Q13 — Timing (2026-12-03, foreman's ruling at GOAL sign-off):** option (A). R8's statement
  bound, plus the redraw bench extended to load the graph and answer a drag on the workload this
  entry names, printing p50, p95 and bytes beside the list's, on the PR's head commit; the
  maintainer judges timing at the gate, and the GOAL holds no hard bound. The workload: the
  redraw bench's project of 300 tasks in three sections, given due dates spread over twelve
  weeks, one in six undated, and about 150 dependencies within it. Inputs built to break a bound
  are outside it. Option (B), a hard 1.5 × bound, was not taken. (resolved 2026-12-03)
- **Size and appetite (2026-12-03, foreman's ruling at GOAL sign-off):** accepted: ten
  acceptance criteria, big, one build day once the board is on `main`. Phase 1 is the read-only
  timeline, shippable alone; then the drag. The cut order is accepted: the tray's drag (Q7 to
  (C)); then lanes by a grouping's values (Q2 to sections only, with a seed); then the drag
  itself, leaving the read-only timeline. Each cut drops a whole phase or a clearly marked tail
  of one. (resolved 2026-12-03)
- **The design bar (2026-12-03, foreman's ruling at GOAL sign-off):** one construction, as for
  the board. The graph is a third rendering of the same sorted, grouped, settled task set the
  list and the board draw, through the same `list_context`. The date drag goes through the
  pane's due-date route, and the drop and put-back through the board's shared `cairn.js` code.
  The SVG geometry (scale, lane packing, arrow routing) is the one new part, kept in one pure
  module with no database access, tested on its own. (resolved 2026-12-03)
- **Q-T — Touch drag on tablets (2026-12-03, foreman's ruling at PLAN sign-off):** option (A).
  The drag answers a mouse or a pen only in this cycle; on a tablet a finger scrolls the canvas
  and opens a node, and the date changes in the pane, as on the board's value columns. Reason:
  the hold-to-drag code can't be checked by any gate before Friday, and the graph is already the
  larger cycle. R6 is amended to say so. Option (C), a touch drag after a ~300 ms hold that keeps
  one-finger scrolling, is the seed `issues/graph-touch-drag.md` with its `ROADMAP.md` entry;
  option (B), touch drag at once at the cost of one-finger scrolling, was not taken. (resolved
  2026-12-03)
- **Q-H — Lane headers in SVG (2026-12-03, foreman's ruling at PLAN sign-off):** each lane's
  header is SVG `<text>`, not the board's HTML header in a `foreignObject`: the section's name or
  the value's name, cut by the same character budget as a node's title, with the full name in a
  `<title>`; a single-select's option or a team draws its colour as a swatch by class beside the
  name. That keeps the graph's "no HTML inside the `<svg>`" test absolute and removes the WebKit
  `foreignObject` risk. R2 is amended to say the header names what the board's column header
  names, drawn in SVG. Checked at the ruling: nothing the headers show needs HTML. (resolved
  2026-12-03)
- **Clean wiring (the maintainer, 2026-12-03, after the first build's screens):** the graph's
  worth is seeing the whole project and its dependencies at once, so the arrows must lay out
  neatly, not at random: for tasks that feed left to right into the one that waits on them, the
  vertical stacking pairs with the dates so the wires don't cross, "like good cable management".
  Rows packed first-fit by date alone don't do that. R11 states it, and review 1's legibility
  findings (L1, L2, L3, L5) are fixed under it. Drawing a link by hand is not in this cycle and
  not hurried: `issues/graph-link-draw.md` stays a later, unscheduled seed. (resolved 2026-12-03)
- **The wiring's construction (2026-12-03, foreman's ruling at review 2):** the first wired
  layout (rows by dependency, ordered over all lanes; arrows from the title's end) measured worse
  than first-fit on a realistic well-dated plan and read like a circuit board: titles are wider
  than most links are long, so arrows from the title's end double back. A spike drew six
  constructions side by side; the one taken ("trackfall") anchors arrows at the glyph, the date,
  so a well-dated arrow runs left to right; rows are placed per lane so chains step down and a
  task waiting on several sits below them, with each link reserved as an L where it can be; runs
  sharing an end bundle like a harness; a first-fit layout under the same routing is kept instead
  wherever it crosses less. It draws taller (a realistic 34-task plan grows from 896 to 1456 px).
  R11 is amended to say so; its anchor, tray and bound wording change, and its test gains the
  realistic and random plans. (resolved 2026-12-03)
- **No global guard (2026-12-03, foreman's ruling at review 3):** keeping first-fit for the
  whole graph wherever it crossed less broke R11's own shape and locality: on about a quarter of
  random plans first-fit was kept, so chains stepped up, a task waiting on several sat above them,
  and one link added in one lane reshuffled another lane's rows; and its two exact counts were
  80% of the layout's cost (30 ms against 6 at 300 tasks). Trackfall is drawn alone. The crossing
  bound becomes an aggregate: fewer than first-fit summed over a seeded set of realistic random
  plans, and on the realistic plan. R11 is amended to say so; this supersedes the guard in "The
  wiring's construction". (resolved 2026-12-03)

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
