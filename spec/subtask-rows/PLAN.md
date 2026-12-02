# PLAN — Subtasks that expand in the list

> **Status:** Draft for review · **Last updated:** 2026-12-01
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Backing detail is in
> [`research/`](research/). Every design element traces to a GOAL R-ID.

## 1. Summary

A task with subtasks gets a chevron in a project's list; opening it draws its subtasks beneath
it as ordinary rows, one indent step in, each asking the editing rule for itself. Which rows a
person has open is one more key, `expanded`, in `list-sort`'s per-person view store, so there is
no migration. The rows come from one extra statement per page however many are open, and their
rights join the page's one settled answer, so a page costs the same reads whatever it draws.
Edits made in a subtask row, or anywhere else, reach the list through the pane's existing
out-of-band answers, generalised so a subtask's row and its parent's count stay true. Three
phases: expanded rows in the list; working in them; the phone, the keyboard and the smoke.

## 2. Design

### What people see

- **The chevron.** In a project's list, a task with live subtasks shows a small chevron before
  its checkbox, and its done/total count after its title as today (R1). Every viewer gets it,
  view-only included: opening a row changes nothing but that person's view. It is a button
  with `aria-expanded` and a fixed label ("Subtasks of <title>"); it never opens the pane.
- **Opening a row** (R2). The subtasks appear directly beneath their parent, indented, as full
  rows: checkbox, title, assignee and team, due date and every field column, lined up with the
  columns above. A subtask with subtasks of its own carries its own chevron and count, and opens
  the same way, at any depth (R5). Each level indents one step, up to four at desktop width and
  two at phone width, then holds, so a deep title keeps its room. Closing a row hides its
  subtasks; reopening it brings back the levels below as they were left.
- **Who can change what** (R3). A subtask row's title, checkbox and cells are controls exactly
  where the viewer may change that subtask: anyone who may change its parent, plus its own
  assignee and owning team (today's rule, unchanged). Elsewhere they are plain text with the
  view-only marks. A subtask row never has a drag grip.
- **Adding a subtask** (R10). An open row ends with an "Add subtask…" line, for someone who may
  change the parent; it adds through the same route as the pane's. The section's own add-task row
  still adds a top-level task, and the `n` key and the phone's quick-add button still go to it.
- **Live** (R4). Completing, reopening, renaming, adding or trashing a subtask, from its row, its
  pane or its parent's pane, updates the parent's count and, where the parent is open, the
  subtask's row, without a reload.
- **Order** (R6). Under a sort, a parent's subtasks follow the sort among themselves, empty
  values last; under the manual order, the pane's order, oldest first. As list-sort rules for
  every row (its Q5), a row edited or added under a sort stays where it is until the list next
  draws.
- **"Show completed"** (R5) hides completed subtasks as it hides completed tasks; the count still
  reads done/total, and a hidden, completed task hides everything beneath it.
- **It follows the person** (R7). Open rows are kept on the server per person and per project: a
  reload, a direct link to the project or one of its tasks, and another device all show the same
  rows open. No one else's list changes.
- **Lists without subtasks look exactly as they do today.** The chevron's column is laid out only
  while the list holds a row with a chevron; with it on, every row keeps its checkbox in the same
  column (R1).
- **At phone width** (R8) the chevron's target is 44 × 44 px, the indent step is smaller (16 px,
  at most 2 steps), and nothing scrolls sideways at the deepest level.
- My Tasks, team pages, `/api/v1` and the MCP do not change (non-goals).

### The database: no migration

`list-sort` (its PLAN § "Extension: view settings") made `view_personal` take any lowercase key
with a JSON value, with no migration. This cycle adds one key there:

- **`expanded`**: a JSON array of the task ids the person has open in that project, sorted, no
  duplicates. It is list state: not in `VIEW_KEYS`, never in `view_default`, and "Reset to the
  project's view" leaves it alone (no project default exists; non-goal).
- Closing a row removes its id only, so its open descendants reopen with it. Each write prunes
  the array to ids that are still live tasks homed in the project, so it stays bounded by the
  project's own tasks. Ids the list doesn't draw are ignored, never an error.
- `src/cairn/db/views.py` gains `expanded(view) -> frozenset[int]` (reads the key from a
  `View`). The write goes through `section-groups`' shared list-state helper `views.mark`
  (inside the route's `db.write()`: read the person's row on the writer, add or drop the entry,
  prune, upsert, delete the row when empty), with `expanded`'s own prune: the ids that are live
  tasks homed in the project. section-groups' PLAN caps each key at 500 entries, oldest dropped;
  `expanded` needs no cap (the prune bounds it by the project's tasks), so `mark` takes the prune
  and the cap per key, and `expanded` passes none. If `mark` landed in another shape, the build
  adapts it the same way, and never drops a live open row to a cap. No migration `010`.

### The rows: one statement for every open level (`src/cairn/db/tasks.py`)

- **`beneath(conn, project_id, roots, expanded, *, completed) -> list[Row]`**: the subtask rows
  to draw. One recursive statement walks down from `roots` (the drawn top-level rows that are
  open) through open ids only, keeping subtasks that are live (`deleted_at IS NULL`), shown by
  the toggle, and homed in the project; it returns them in `_ROW_COLUMNS` shape (with the
  columns list-sort adds). It is written `WHERE t.id IN (SELECT id FROM kid)`: as a join, SQLite
  chose a full scan of `task` ([03 § 2](research/03-store-query-rights.md)). Skipped when there
  are no roots. A completed subtask isn't walked when the toggle is off, so its subtree hides
  with it; a hidden top-level task is never a root (R5). Never a top-level row: `LIST_QUERY` is
  unchanged.
- **`ancestors(conn, task_id) -> list[int]`**: the task's parents up to the top, one recursive
  statement; the out-of-band answers use it to know whether a row is drawn.
- `tests/test_projects.py` gains an EXPLAIN check on `beneath`'s statement beside `LIST_QUERY`'s
  (no `SCAN` of a table, the parent index used, no temp B-tree).

### The page (`src/cairn/web/routes/projects.py`, templates)

- **`list_context`** reads the person's view once (`views.effective`), takes the sort and
  `expanded` from it, walks `beneath`, reads every drawn row's field values in one `values_of`,
  orders all subtask rows in one `ordering.ordered` call (in id order first, so ties and the
  manual order are oldest first), groups them by parent, and builds each top-level row's
  **steps**. If list-sort's `ordering.current` reads the store itself, it gains a `view`
  argument; the rule is one store read per request.
- **Steps, not recursion.** `branch_steps(task, kids, opened)` flattens one branch, with an
  explicit stack, into `Step(kind, task, depth, shown)` items: `open` before a row, `close` after
  its subtree, `shown` when its subtasks are drawn (open and with live subtasks). The template
  loops over them, so no depth makes Python or Jinja recurse
  ([00 § 2](research/00-digest.md)).
- **`components/task_branch.html`** (new): for each step, `open` draws
  `<div class="task-branch" id="branch-N" data-task-id="N">`, the row (`task_row.html`, always
  with `oob=False`), and when `shown`, `<div class="task-kids"><div class="task-kids__rows"
  id="kids-N">`; `close` ends `#kids-N`, draws the "Add subtask…" form when
  `can_edit(N, "task")`, and closes both. The outermost wrapper carries `hx-swap-oob="true"`
  only when an answer sends a whole branch out of band.
- **`components/task_row.html`**: in a project's list (`not mine and project`), every row's
  second element, right after the grip slot, is its lead cell, whatever answer draws the row
  (the page, a branch, `add_task`, every out-of-band copy). For a task with live subtasks it is
  exactly this, the attributes in any order:

  ```html
  <button class="task-row__lead task-row__chev" type="button" id="chev-N"
          aria-expanded="false|true" aria-controls="kids-N" (only while open)
          aria-label="Subtasks of TITLE" hx-push-url="false"
          hx-post="/p/P/view/expanded/N" hx-vals='{"open": "1|0"}'
          hx-target="closest .task-branch" hx-swap="outerHTML"><svg …>…</svg></button>
  ```

  and otherwise exactly `<span class="task-row__lead" aria-hidden="true"></span>`. The grip test
  starts with `not task.parent_id`, so a subtask row never asks for the project's right and never
  has a grip. My Tasks and team rows are unchanged, byte for byte.
- **`projects/list.html`**: the head's second element is a new empty
  `<span class="list__lead"></span>`. While "Show completed" is on, `.list`'s `hx-vals` also
  carries `"completed": "1"`; with it off they are unchanged. **`components/section.html`**: the rows loop includes `task_branch.html` with the row's
  steps instead of `task_row.html`.
- **`routes/tasks.py::add_task`** answers with the new task's branch (no kids), so a new task
  drags and deletes like the others.
- **Rights** (R3, R9). `rights-before-render`'s `http.settle(request, tasks=…)` in
  `project_page` gets the subtask ids too: still one `can_edit_many` statement for any number of
  rows. The add row reads the parent's `task` answer, already settled because the parent row is
  drawn. No change to `src/cairn/db/editing.py`.

### Where this cycle meets `section-groups`

**In the templates, the one place is the body of the rows loop in `components/section.html`**
(today line 29), which `section-groups` turns into its lane loop: it becomes
`{% include "components/task_branch.html" %}` with the row's steps from `branches`. **In the
script, one more:** section-groups' `recount` (its PLAN: on every swap in `#view`, each lane's
count from its rows, a lane at 0 hidden) counts a lane's direct `.task-row` children; with
branches those are `.task-branch`, so this cycle changes it to count `:scope > .task-branch`
(top-level tasks only, never subtask rows; R5). Without that, the first expand would hide every
lane. Lanes group
top-level rows only (`LIST_QUERY`'s rows); subtasks come from `beneath`, keyed by parent, so they
never form or join a group, grouped or not (R5). This works whether a grouping is on or off as
long as `section-groups` keeps three things, which this plan assumes and the build checks when
it rebases: Sortable's items are a lane's direct children, and a drop reads the task from
`event.item.dataset.taskId` and the lane from `event.to`; a lane's add-task row answers through
one partial (this cycle points it at the branch); and its add-row selectors (`n`, quick-add) skip
`.add-task[data-add-subtask]`.
If section-groups lands in another form, the build follows what landed; the rule stays: the
rows loop draws branches.

### The expand route (`src/cairn/web/routes/views.py`)

- **`POST /p/{project_id}/view/expanded/{task_id}`**, `open=1` to open, anything else to close
  (R2, R7). Beside list-sort's `/view` and `/view/reset`.
- **404, as for a missing task, in this order and before any write** (R7, § Invariants 1): a
  project the person can't see (`project_or_404`); a task that is missing or unseen
  (`task_or_404`); a trashed task, or one with no home in this project. The same answer whether
  opening or closing, and the store is untouched.
- No editing right and no activity row: it is the person's own view (as list-sort's `/view`).
  `tests/test_editing.py` lists it in `ALLOWED` with list-sort's reason, and `edit_controls`'
  exemption becomes `/p/\d+/view(?:/reset|/expanded/\d+)?"`, still anchored at the closing quote,
  so `/view/default` still counts.
- One `db.write()` through `views.mark`. Then it answers with the task's branch, drawn as the
  page would: "Show completed" from the request's `completed` (sent by `.list`'s `hx-vals` while
  the toggle is on; the page's URL can't say, because an open pane has pushed `/t/N`), the
  person's sort, the project's columns, values for every row drawn, and one `settle` with every
  drawn id and the project (R9).

### Out-of-band answers (`src/cairn/web/routes/tasks.py`, `tasks/oob.html`)

Today a subtask's row is never redrawn in a project list, the parent's count moves only when the
subtask is ticked in the parent's pane, and trash removes only top-level rows
([02 § 1](research/02-oob-updates.md)). One helper, `_around(conn, request, data, task, event)`,
now decides every piece around a changed task, and one partial, `tasks/oob.html`, draws them; it
replaces the out-of-band lines in `tasks/changed.html` and at the foot of
`components/task_detail.html`, and `routes/attachments.py` uses the helper's row rule.

- **Drawn.** A row is on the page beside the answer when the request is from My Tasks, or it
  names a project (`p`, kept by `row_context` only when it is a visible home) and the task is
  top-level or every task above it is in the person's `expanded` (`tasks.ancestors`). No piece
  is sent for a row that isn't drawn.
- **The task's row** (`#task-N`, swapped in place) when it is drawn and the change didn't come
  from that row: from its pane, from its parent's pane, from history, from attachments.
- **The parent's row** whenever the parent's count changes (complete, reopen, add, trash,
  restore, a history restore of `completed`), from any origin, when the parent is drawn.
- **The parent's whole branch** instead, only when its live count crosses 0 ↔ 1 and the request
  names a project (`p` kept): the chevron, the kids and the add row appear or go, and the subtree
  is just the new subtask or nothing, so nothing open is lost. From My Tasks, where rows have no
  branch, it is the parent's row, as today.
- **A new subtask's branch** appended to `#kids-P` (`beforeend:#kids-P`) when added from the
  pane and P is drawn and open; from the list's add row it is the answer itself.
- **The pane's subtask line** (`#subtask-N`) when the parent's pane is open and the change came
  from elsewhere; a subtask added from the list is appended to `#subtasks-P` there.
- **Trash** deletes the branch (`delete:#branch-N,#task-N`, which also finds My Tasks' bare
  rows), so a trashed subtask's own subtasks go with it; `remove_home` uses the same selector.
- **Rows redrawn alone stay right.** `row_context` gains the person's `expanded` from the same
  store read as list-sort's sort, so a redrawn parent keeps `aria-expanded`; indent comes from
  where the row sits, so the server sends no depth. Only the expand route (the person's own
  chevron) and the 0 ↔ 1 crossing replace a branch.
- **Order.** `tasks/oob.html` draws the pieces in today's order (the row, then the pane's notes
  and pills, as `tasks/changed.html` does now), so every existing fragment's answer is the same.
- **Rights.** Each handler adds to its one `settle` the ids it now draws: the parent wherever its
  row or branch goes out, and a new subtask's id ([02 § 4](research/02-oob-updates.md)).
  `tests/test_row_rights.py`'s `ROW` becomes `("components/task_row.html",
  "components/task_branch.html")`, so a branch drawn at the pane's foot (the add row's ask
  included) is graded as a row, never exempted as the pane's.
- **Accepted staleness.** "Drawn" is read from the store, not the page: a second tab that closed a
  parent makes the first tab's pane-add skip `#kids-P` and redraw the parent's chevron closed over
  rows it still shows (one more tap fixes it); a completed ancestor hidden by the toggle gets a
  piece with no target (a console line, nothing visible); an expand racing a full list redraw can
  draw the row closed. Each corrects itself on the next draw.

### The list's script and style (`static/js/cairn.js`, `static/css/cairn.css`)

- **Script.** `n` and the quick-add button pick `.add-task:not([data-add-subtask])`, so they
  still reach the section's row (R10); `recount` counts `:scope > .task-branch` (above). Nothing else: `j`/`k` walk `.task-row` in document order
  and skip what isn't drawn, which is the drawn order with subtasks under their parents (R2);
  the tasks Sortable drags whole branches (its items are the rows container's direct children),
  and htmx gives focus back to `#chev-N` after the branch swap.
- **Style** ([01 § 2](research/01-rows-and-layout.md), [00 § 3-4](research/00-digest.md)).
  Under `.list:not(.list--mine):has(.task-row__chev)`, `--cols` gains a lead column (20 px;
  44 px under a coarse pointer or below 720 px) between the grip and the checkbox, the head's
  `.list__lead` shows, and the phone grid gains the column with its placements moved by one;
  otherwise `.task-row__lead` and `.list__lead` are `display: none` and every grid is today's.
  Each `.task-kids` level sets `--indent` (28 px steps capped at 112 px; below 720 px 16 px
  capped at 32 px); `.task-row` in the list reads it into `padding-left`, so only the grip,
  chevron, checkbox and title move. The chevron's 44 px ring under a coarse pointer matches the
  checkbox's. `.list--fields`' minimum width grows by the column only while it shows.
  `assets.VERSION` hashes `static/`, so nothing is bumped by hand.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1 | `task_row.html`'s lead cell, second in every project row from every answer: the chevron where `subtask_count`, an empty span otherwise; the count as today; the column laid out while any chevron is in the list; drawn for every viewer |
| R2 | the expand route answering the branch; `task_branch.html`'s `#kids-N` of full rows with the project's columns; `aria-expanded`/`aria-controls`; `j`/`k` over `.task-row` in document order |
| R3 | each subtask id settled and asked as `task`; the grip test starts with `not task.parent_id`; the routes a row posts to are the pane's (`require_changes`, `complete_task`, field values), unchanged |
| R4 | `_around` and `tasks/oob.html`: the task's row, the parent's row or (at 0 ↔ 1) branch, `beforeend:#kids-P`, `#subtask-N`, `delete:#branch-N,#task-N`, gated on drawn |
| R5 | `LIST_QUERY` unchanged; `beneath` walks only under drawn, open rows and the toggle; steps at any depth; indent capped in CSS |
| R6 | one `ordering.ordered` call over the subtask rows in id order, then grouped by parent; manual is `t.id` |
| R7 | `expanded` in `view_personal`; the route's 404 order; `list_context` and `row_context` read it from the one store read |
| R8 | the phone grid and the 44 px lead column; 16 px steps capped at 32 px; no sideways scroll (smoke) |
| R9 | one `beneath` statement and one `settle` per page and per expansion, whatever the depth or count |
| R10 | the `close` step's "Add subtask…" form under `can_edit(parent, "task")`, posting to `add_subtask`, answered with the new branch, the parent's count and the pane's line |

## 3. Invariant gate (AGENTS.md constitution check)

Checked against `AGENTS.md` § Invariants before research and again against this design.

- **§ 1 Visibility** — `beneath` keeps only subtasks homed in the project, and every subtask's
  homes are its parent's ([03 § 2](research/03-store-query-rights.md)), so the one rule covers
  every drawn row; the route asks `project_or_404` and `task_or_404` before anything, and a task
  not in this project or trashed answers the same 404. Nothing new is served about tasks the
  person can't see.
- **§ 2 Editing and the activity log (human gate)** — `editing.py` is not changed (Q4, and the
  goldens gate holds it byte-identical). Every control a subtask row draws asks
  `can_edit(id, "task")` from the handler's settled answers; anything else renders with the
  view-only marks; no disabled controls. Edits from a subtask row go through the same routes and
  `editing.require` calls as from the pane, and log the same activity rows. Opening a row is the
  person's own view: no right, no activity row, and it joins the route walk's allow-list with
  that reason, as list-sort's `/view` does.
- **§ 3 The database** — no migration; reads on the per-thread readers; the route's one write is
  inside `db.write()`, with the walk, the rendering and the rights read after it. Both new
  statements are index searches (probed, EXPLAIN-tested).
- **§ 4 Auth** — untouched. `http.settle` is called, not changed.
- **§ 6 Attachments** — `routes/attachments.py::_answer` only changes which row copy it sends
  (the shared "drawn" rule); how bytes are stored, checked and served is untouched.
- **§ 8 The interface** — every URL still loads by itself: `/p/{id}` and `/t/{id}` draw the
  person's open rows from the store, and the route answers a fragment through `fragment()`. One
  set of templates for every width; 44 px chevron target; nothing reachable only by hover or a
  key (the chevron is a button; `j`/`k` only add to it). No new script or vendored file.
- **§ 9 Tests** — per-test data directories, made-up people at `example.org`; the smoke step
  binds 127.0.0.1 on its own port.
- **§ Conventions** — no new Python module (`views.py` and `routes/views.py` come from
  list-sort); `docs/architecture.md` names the branch partial and the out-of-band helper where it
  describes rows and the pane; `README.md` says how subtasks open in the list; `AGENTS.md`
  § Commands gets the new smoke step and port, in the commits that add them. No R/P ids in
  source.
- High-blast-radius paths touched: none changed. `editing.py`, `visibility.py` and `http.py` are
  called, not edited; no migration.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| 1. Branches are drawn from flat steps by one loop, not a recursive include. | Q1: every level expands; a recursive include raised `RecursionError` between 500 and 1000 levels ([03 § 2](research/03-store-query-rights.md)). | A recursive include with a depth cap narrows Q1's "every level" for chains a script can build. |
| 2. The route answers 404 also for a task the person can see that is trashed or not homed in this project. | A row of another project, or a trashed one, is never in this list; § Invariants 1 answers ids inside a request like missing ones. Wider than R7's "can't see", never narrower. | Storing any visible id would let the array grow past the project's tasks and keep ids no list draws. |
| 3. Under a sort, a subtask row edited or added stays where it is until the list next draws (an added one at the end of its parent's rows). | list-sort's Q5 rules this for every row of a sorted list; R6 builds on list-sort's sort. | Re-placing on every edit would redraw a parent's subtree out of band and drop an edit open in a sibling row. |
| 4. The chevron's column is laid out only while the list holds a chevron (`:has()`), with a second set of grid templates. | The GOAL's outcome: nothing about the list's shape changes for someone who never expands anything; on a phone the column would take 52 px from every title. | One column on every project list costs every list without subtasks title width for a control it never shows. |
| 5. Goldens are rewritten in the phase commits that change row HTML, not in a commit of their own, and graded by `verify/goldens.py` against the merge-base, which must hold the four earlier cycles. | code-build makes one commit per phase; a gate that finds a commit by subject breaks at the squash. | A separate golden commit found by subject is squash-unsafe; `git diff HEAD` sees only uncommitted edits. |
| 6. `tests/test_row_rights.py`'s `ROW` widens to the branch partial (the only change the gate lets that file make). | The branch's add row asks `can_edit(parent)` outside `task_row.html`; at the pane's foot the test would exempt it as the pane's. | Leaving `ROW` alone leaves the add row's ask ungraded wherever a branch goes out beside the pane. |

Each row read against the R-IDs it touches: row 1 delivers R5's "every level" and changes no
output; row 2 widens R7's 404 to ids this list never draws and leaves "can't see" as worded;
row 3 applies list-sort's ruled reading of "ordered by the sort" to subtask rows, and every
draw (load, expand, sort change, toggle) orders them as R6 says; row 4 keeps R1's alignment
whenever a chevron exists; rows 5 and 6 change how the pins are graded, only ever stricter.

## 4. Rabbit holes (resolved)

- **Nesting in the DOM** → a branch wrapper per row; flat siblings break drag and collapse; the
  wrapper and add row never use class `task-row` ([01 § 3](research/01-rows-and-layout.md),
  [04 § 1](research/04-tests-and-smoke.md)).
- **Per-row indent in a shared grid** → `padding-left` from a nesting-set `--indent`, absorbed by
  the title's `1fr`; a per-row variable inside `--cols` can't work, because `--cols` is
  substituted on `.list` ([01 § 2](research/01-rows-and-layout.md)).
- **The subtask query** → one recursive walk, `IN (SELECT …)` form; the join form full-scans
  `task`; 30 levels in 0.11 ms, 400 rows in 1.3 ms on 16k tasks
  ([03 § 2](research/03-store-query-rights.md)).
- **Deep chains** → steps, not recursion ([00 § 2](research/00-digest.md)).
- **Missing out-of-band targets** → htmx 2.0.11 drops them with a console error and no user
  effect; the design sends none for undrawn rows anyway; a row swap leaves the sibling
  `.task-kids` alone; nested oob swaps are on, so branches draw rows with `oob=False`
  ([02 § 2](research/02-oob-updates.md)).
- **Focus after expanding** → htmx restores focus to an element with the same id: `#chev-N`
  ([01 § 4](research/01-rows-and-layout.md)).
- **Show completed on the route** → sent by `.list`'s `hx-vals` while the toggle is on; the
  digest's `HX-Current-URL` reading was dropped after the review (an open pane pushes `/t/N`)
  ([00 § 5](research/00-digest.md), § 4.1).
- **Pinning the goldens squash-safely** → `verify/goldens.py` against a landed merge-base;
  dry-run green on a synthetic rewrite and red on 24 planted mutants (§ 4.1).
- **Adversarial review** → § 4.1.

### 4.1 Adversarial review

One fresh reviewer, given GOAL, this design and the drafted gate (no research), attacked both
directions. It found 3 HIGH, 6 MEDIUM, 5 LOW; all are folded:

- HIGH: the gate pinned seven names of the golden harness, so `WRITE = True` or a moved `GOLDEN`
  directory passed → every base definition of `tests/test_row_html.py` and
  `tests/test_row_rights.py` is pinned (`CASES` may only add; `ROW` and `is_the_panes` may change
  only as row 6 says); every `conftest.py` and pytest setting frozen; other test files may not
  import those modules whole, patch them, or touch `CAIRN_GOLDEN`, `sys.modules` or `importlib`.
- HIGH: the merge-base today has no goldens, and the gate's own advice ("set `GATE_BASE`") let a
  builder grade against its own head → the base must be an ancestor of HEAD and origin/main and
  hold the goldens, list-sort's store and section-groups' lanes; P1 starts only after the rebase
  onto all four.
- HIGH: section-groups' `recount` counts direct `.task-row` children, so the first expand would
  hide every lane → `recount` counts `:scope > .task-branch`; the smoke checks lanes after an
  expand and a tick.
- MEDIUM: the gate's shapes were stricter than the markup the plan named (class order, `title`)
  → the exact markup is in § 2, and the gate compares class sets and allows `title`, `name`,
  `value` and `data-*` on the chevron; oob pieces keep today's order.
- MEDIUM: a lead cell could be missing or out of place and pass → it must be every project row's
  second element (and the head's), and the smoke compares checkbox positions at both widths.
- MEDIUM: the 0 ↔ 1 branch would be sent to My Tasks, which has no branches → only with `p`.
- MEDIUM: "Show completed" read from the URL is lost once a pane pushes `/t/N` → sent in
  `.list`'s `hx-vals` while on.
- MEDIUM: two contracts for the list-state write (section-groups' `views.mark` caps at 500) →
  `expanded` goes through `mark` with its own prune and no cap.
- MEDIUM: the rights test exempted the branch at the pane's foot, and the new cases missed
  several origins → `ROW` widened; cases added for pane edits with the parent open, trash, the
  crossing (project and My Tasks) and a pane add.
- LOW: the EXPLAIN check must allow the walk's `SCAN kid` and `SCAN json_each`; R7's 404 tests
  get a positive control so they are red on the base; staleness across tabs is accepted and
  written down; the chevron's 44 px is measured with `elementFromPoint`, on a chain deep enough to
  see the caps; § 6 (attachments) walked.

The gate was then dry-run in a throwaway clone: rights-before-render's goldens rewritten the way
this design draws them, on a base holding stand-ins for list-sort's and section-groups' files,
pass every check; 24 planted mutants each fail (a My Tasks golden or `editing.py` edited; a mark,
a cell or a row attribute changed; an expanded block, a missing, extra-texted or misplaced lead
cell, or a branch of another shape in an old golden; `normalise`, `WRITE`, `GOLDEN`, a base
`Case`, `ROW`, `PANE` or `is_the_panes` changed; a `conftest.py` anywhere, a pytest setting, an
aliased or whole-module patch, or `CAIRN_GOLDEN` in another test); `GATE_BASE=HEAD` and a base
before the queue are refused.

## 5. Risks & open questions

- **Suite time (a question for the maintainer, not decided here).** Base on this host: `pytest`
  39.6 s (224 tests), the smoke 54.5 s (13 steps; a first run failed at step 1 waiting for the
  door page, the retry passed). Estimated after this cycle: `pytest` +5–9 s (about 35 tests and
  seven golden cases at ~0.12–0.24 s each), the smoke +15–25 s for one more step with its own
  server. On the tree it lands on (rights-before-render, team-field, list-sort, section-groups
  first) that is roughly 62–68 s of `pytest` ([04 § 4](research/04-tests-and-smoke.md)).
- **Queue assumptions.** list-sort's store, `ordering` and `routes/views.py`, and
  rights-before-render's `settle`, are built as their PLANs say; section-groups keeps the four
  things named above, and takes smoke step 15 on port 8795. If a step number or port is taken
  differently, step 16 and port 8796 move to the next free pair.
- **The build waits for the queue.** P1 starts only once rights-before-render, team-field,
  list-sort and section-groups have landed and the branch is rebased onto them; the goldens gate
  refuses any other base.
- **Deep chains in the browser (unproven).** Chromium's parser stops nesting past 512 open
  elements, about 170 levels here; past that a script-built chain still draws its rows at the
  capped indent. No probe; no person builds such a chain by hand.
- **Rows reflow when the first chevron appears** (the column comes in for every row); expected.
- No open question blocks the build.

## 6. Verification strategy

**Tests** (`tests/test_subtask_rows.py`, new, on rights-before-render's `matrix` plus a `tree`
fixture: subtasks with and without due dates, a completed and a trashed subtask, a completed
parent with an open subtask, a sub-subtask chain, a parent in another project, field values on
subtasks). Red on the base unless marked *pin*:

| R-ID | Test |
|------|------|
| R1 | a row with live subtasks has the chevron and its count; one whose only subtask is trashed, and a row without, have the empty lead cell; the view-only person gets the chevron; *pin*: My Tasks and team rows have no lead cell (goldens frozen) |
| R2 | after opening, `#kids-P` follows the parent's row and holds full rows with assignee, due date and every `fv-row` cell; `aria-expanded` true and `aria-controls`; closing removes them; a fresh person sees the row closed; rows come in drawn order (document order of `id="task-N"`) |
| R3 | per person (parent's assignee, subtask's own assignee who can't change the parent, owning team down a chain, editor, view-only): each subtask row's title input, checkbox and cells appear exactly where `editing.can_edit(sub, TASK)` says, the marks otherwise; no grip in `.task-kids`; *pin*: a subtask edit sent `from=row` is refused with the pane's words and nothing written, and an allowed one logs the pane's activity rows |
| R4 | complete, reopen, rename, add and trash, from the row, the subtask's pane and the parent's pane: the parent's row comes back with the new count; the subtask's row (or its removal) only when the parent is open for that person, and none under a collapsed grandparent; the 0 ↔ 1 branch from a project, the row from My Tasks; the pane's `#subtask-N` when the parent's pane is open |
| R5 | *pin*: a subtask whose own section differs never appears as a top-level row; a sub-subtask sits in `#kids-mid` inside `#kids-top` with its own chevron; toggle off hides a completed subtask while the count reads done/total; a subtask under a hidden completed parent isn't drawn; under a grouping (once section-groups has landed) a subtask stays under its parent |
| R6 | due ascending and descending (empty last both ways) among siblings; manual is oldest first by id |
| R7 | a second session of the same person sees the rows open; another person's doesn't; beside a positive control (a visible task here: 200 and stored, so the test is red on the base), 404 with the route's own body and an unchanged store (`PRAGMA data_version`) for an unseen project, a missing task, a task in someone's private project, a visible task homed only elsewhere, a trashed task; opening writes no activity row; "Reset to the project's view" keeps it; a stale id is ignored; with the toggle on and a pane open (`HX-Current-URL` `/t/N`), expanding draws the completed subtask |
| R9 | rights-before-render's 2-versus-40 statement test on a page with every parent open (mixed depths, a subtask held through a grandparent's team, a hidden completed one, one closed parent) and on the expand route: rights statements equal and at least 1, totals equal, and every subtask row drawn (red on base); a 2-deep against 12-deep chain, totals equal |
| R10 | the add row is there for the parent's assignee and its owning team, absent for the subtask's own assignee and for the view-only person; posting it answers the new row, the parent's count, and the pane's line when the parent's pane is open; *pin*: the section's add row still adds a top-level task |

Also: `tests/test_projects.py`'s EXPLAIN check on `beneath` (no `SCAN` of `task`, `task_home`,
`user` or `team` under any alias, the walk's own `SCAN kid` and `SCAN json_each` allowed, the
parent index used, no temp B-tree); `tests/test_editing.py`'s route walk
(new route in `ALLOWED`) and a view-only page with an open subtask still showing no edit control;
rights-before-render's R2 by-key test over the new pages and fragments (its cases come from
`tests/test_row_html.py`'s `CASES`, which this cycle extends with `project-list-expanded.*`,
`expand.*`, a subtask completed from its row, the list's add row, a subtask's field cell, a
subtask completed from the parent's pane and renamed from its own pane with the parent open, a
trash, the 0 → 1 crossing from a project pane and from a My Tasks pane, and a pane add with the
parent open). R9's tests live in the new module and import rights-before-render's helpers.

**The goldens gate** (`spec/subtask-rows/verify/goldens.py`, every phase, its checks in its
docstring): the base is a landed tree holding the four earlier cycles; My Tasks and team goldens,
`rights.json`, `editing.py` and every test setting byte-identical to it; every earlier golden
equal once the cycle's three additions are taken out, each in its one place and shape; the golden
and rights harnesses pinned; no other test reaching into them; with `--expanded`, at least one
golden draws an open row. pytest runs with `CAIRN_GOLDEN` unset.

**The smoke** (P3): a new step 16, `tests/browser/subtasks.py`, its own data and server on port
8796, at desktop 1280 and phone 375 (touch), light and dark for the screenshots. It opens a task
with nested subtasks, walks them with `j`/`k`, edits a subtask's title and a field cell in place,
ticks one and sees the parent's count move, adds one from the add row, reloads and sees the same
rows open, then as a view-only person sees the subtask rows with the marks and no title input,
checkbox, grip or add row while the chevron still works. In the grouped list, every lane keeps its
count and stays shown after an expand and a tick. At both widths it compares the checkboxes' left
edges on rows with and without a chevron, measures the chevron's target (`elementFromPoint` 21 px
each way from its centre lands on it at phone width), the indent per level on a six-level chain
(growing to level 4 and holding at 5 at desktop; to level 2 and holding at 3 at phone width) and
`scrollWidth <= innerWidth` with the deepest level open. Screenshots of a sectioned,
grouped, sorted list with one task open, at both widths and both themes, for the PR's question.

**What no gate sees**, for a human in P3: whether the four screenshots read well (the chevron's
weight beside the checkbox, the indent steps, the add row's place) in both themes; whether the
chevron is comfortable with a thumb; whether `README.md`'s paragraph reads plainly.

---

*Backing research: [`research/00-digest.md`](research/00-digest.md).*
