# PLAN — Tasks that block other tasks

> **Status:** Draft for review · **Last updated:** 2026-12-02
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Backing detail is in
> [`research/`](research/) ([`00-digest.md`](research/00-digest.md) first). Every design element
> traces to a GOAL R-ID.

## 1. Summary

One table, `dependency(task_id, blocker_id)`, read by one module, `cairn.db.dependencies`, which
holds the whole rule: a dependency exists for a viewer while its other end is live and visible
to them. `/api/v1` and the MCP add, remove and read it first; then the pane's two lists; then the
row mark and the confirm, which both read one settled count, answered for every drawn row in one
statement beside the rights `http.settle` already answers. Every web change answers with
`list-region-refresh`'s `redraw`, so the marks follow without routing. Four phases; no new rights
concept, no edit to `visibility.py` or `editing.py`.

**Build order.** This cycle builds after `list-region-refresh` is on `main` (GOAL Q4), and after
`list-wide-columns`, which lands before it. Build starts by rebasing onto that `main`; every
reference below to `redraw`, `span.list__task` or the 20/200 statement test is to code those
cycles put there.

## 2. Design

### The relation (`src/cairn/db/migrations/011_dependency.sql`)

```sql
CREATE TABLE dependency (
    task_id    INTEGER NOT NULL REFERENCES task (id),   -- the task that waits
    blocker_id INTEGER NOT NULL REFERENCES task (id),   -- what it waits on
    PRIMARY KEY (task_id, blocker_id),
    CHECK (task_id <> blocker_id)
) STRICT, WITHOUT ROWID;
CREATE INDEX dependency_blocker ON dependency (blocker_id);
```

"A is blocked by B" is one row; "B is blocking A" is the same row read from the index. Shaped
like `task_home` and `task_person`. Additive; no FTS triggers (nothing in it is searched); no
`ON DELETE` (tasks are only ever trashed). Rows outlive the trash, so a restored task has its
dependencies back with no code (R4). Who added it and when live in the activity row (R7).

### The rule, in one module (`src/cairn/db/dependencies.py`, new)

The module docstring states the rule once: **a dependency exists for a viewer exactly when they
can see both tasks and neither is in the trash** (B8, R4). The subject task is checked at the
door (the route's 404); every read here filters the other end with `t.deleted_at IS NULL AND
{TASK_VISIBLE}`, the other end being named `t` so `visibility.TASK_VISIBLE` is reused as it is.

- `of_task(conn, me, task_id) -> tuple[list, list]` — blocked-by and blocking, each `(id, title,
  completed_at)`, in one `UNION ALL` statement with a side column, ordered by when the
  dependency's other end was created (task id). For the pane (R2) and `get_task` (R8).
- `open_blockers(conn, me, task_ids) -> dict[int, int]` — for each id, how many open, live,
  visible tasks block it, in one statement over `json_each`, the subject joined too so a trashed
  task counts nothing (its pane, and its subtasks trashed with it, never ask); every id asked
  is in the answer, 0 included. The one count behind the mark (R5) and the confirm (R6). Milestones widens this same statement to
  done/total; nothing else counts dependencies.
- `add(conn, who, task_id, blocker_id)` — inside the caller's `db.write()`: a task naming itself
  raises `tasks.Invalid("A task can't wait on itself.")` (Q2); a row already there returns
  quietly; the cycle walk below raises `Invalid` naming the two chosen tasks; otherwise `INSERT
  … ON CONFLICT DO NOTHING` and, when a row went in, `activity.task(conn, who, task_id,
  "blocked_by", None, {"task": blocker_id})`.
- `remove(conn, who, task_id, blocker_id)` — `DELETE … RETURNING`; when a row went,
  `activity.task(…, "blocked_by", {"task": blocker_id}, None)`. Removing one that isn't there
  changes nothing and is not an error (the mirror of R3's re-add).
- **The cycle walk** (R3): adding "`task` blocked by `blocker`" closes a cycle exactly when
  `task` is among what `blocker` already waits on:
  ```sql
  WITH RECURSIVE up(id) AS (
      SELECT :blocker UNION SELECT d.blocker_id FROM dependency d JOIN up ON d.task_id = up.id)
  SELECT 1 FROM up WHERE id = :task LIMIT 1
  ```
  Over every stored row, trash and visibility ignored, so a later restore can't close a cycle
  and the stored graph stays acyclic. `UNION`, never `UNION ALL`. It runs on the writer inside
  the same `db.write()` as the insert, so two crossing adds can't both pass. The refusal is
  "“{chosen}” already waits on “{this}”.", each title cut to 60 characters with "…" so the
  toast (which drops text of 240 characters or more) shows it; it names no third task (R3, R4).
  Measured ≤ 0.8 ms on a 20,000-edge graph ([01](research/01-store.md) § 4b).

### The API and the MCP (`src/cairn/web/api/`, `src/cairn/web/mcp.py`)

- `schemas.Dependency(id, title, completed)`; `TaskDetail` gains `blocked_by` and `blocking`,
  filled in `shape.task_detail` from `dependencies.of_task`, never in `shape.task`, so
  `list_tasks` and `my_tasks` don't carry them (R8, non-goal).
- `write.add_dependency` / `write.remove_dependency`: the action functions **all three doors**
  call (`/api/v1`, the MCP and the web), so the door is written once, on the writer, inside one
  `db.write()`: the path task by `live_task_or_404` (404) → the blocker by `live_task_or_404`
  (404 for missing, hidden or trashed: R4, whoever asks) → `editing.require(conn, me, task_id,
  Action.TASK, "what this task waits on")` (403, the existing B19 rule and wording table) →
  `dependencies.add`/`remove` (400 `Invalid` for itself or a cycle). The blocker is read before
  the rights, unlike `add_home`, so a hidden task is a 404 for everyone, as R4 words it; the 403
  then speaks only of a task the person can see.
- Routes: `POST /api/v1/tasks/{id}/blocked-by` with `{"blocked_by": id}` → 201 and the task in
  full (a re-add too); `DELETE /api/v1/tasks/{id}/blocked-by/{blocker_id}` → 200 and the task in
  full (a missing one too).
- MCP: `add_dependency(task_id, blocked_by)` as `@tool(idempotent=True, as_sent=True)` and
  `remove_dependency(task_id, blocked_by)` as `@tool(destructive=True, idempotent=True,
  as_sent=True)`, each calling the action function and returning `_detail` (§ Invariants 7).
  `INSTRUCTIONS` and `get_task`'s docstring say a task can wait on others. The word "link" is
  not used anywhere new.
- Complete and reopen, in `/api/v1` and the MCP, are untouched: they never ask (R6).

### The pane (`components/task_detail.html`, `components/task_dependencies.html` new, `routes/tasks.py`)

- `pane_context` adds `blocked_by, blocking = dependencies.of_task(…)` for a live task.
- `task_dependencies.html`, included in the pane after the subtasks:
  - **Blocked by**: each entry a still tick (`tick tick--still`, its completion, `role="img"`)
    and the title as a button that opens that task's pane, as a subtask line does; where
    `can_edit(detail.id, "task")`, a remove button per entry (44 × 44 px through the existing
    `::before` ring, not `.chip__x`'s 36 px) and the add control. Where not, the same list
    without add and remove: each title still opens its pane (R2), as it does for an editor.
  - **Blocking**: the same entries, read-only, never a control (non-goal: set from the waiting
    side only).
  - A direction with no entries draws nothing, except Blocked by's add control for an editor
    (R2). A trashed task's pane draws neither (R4).
  - Entries are never `check.html`, so they add no complete controls under R6.
- **The add control** (R1): a bare `<input type="search">` (no `<form>`, so the redraw's morph
  resets it after an add) with `hx-get="/t/{id}/blockers/choices"`, `hx-trigger="input changed
  delay:150ms, search"` and `hx-sync="this:replace"` (so its GETs neither queue behind writes
  in `#main`'s queue nor hold them up), into a `.picker` of up to eight `.picker__item` buttons (44 px on touch)
  that `hx-post="/t/{id}/blockers"` with `blocker=<id>`. Each choice shows its title and first
  visible home.
- Routes in `routes/tasks.py`:
  - `GET /t/{id}/blockers/choices?q=` — `task_or_404`; `search_for(conn, me, q, kind="task",
    limit=9 + len(blockers))` (visible, live tasks in any project), minus the task itself and
    its current blockers, cut to eight. A read: it shows only what the palette would.
  - `POST /t/{id}/blockers` (`blocker=`) and `POST /t/{id}/blockers/{bid}/remove` — each calls
    `write.add_dependency` / `write.remove_dependency` with the request's actor, so the order
    of checks above, the 404 for a trashed or hidden end and the cycle refusal are the API's own
    (the web door's `task_or_404` lets trashed tasks through to their pane; these routes go
    through the action's `live_task_or_404`). `Invalid` becomes `_refuse`'s 400 text, shown by
    the existing toast; nothing changes and nothing is redrawn. Success answers
    `redraw(request, db.read)`.
- **History** (R7, R4): `activity.of_task` gains one clause beside its project filter: a
  `blocked_by` row shows only when the task it names passes `TASK_VISIBLE` (an `EXISTS` over
  `task t` with `t.id` taken from the row's `before` or `after`). `history._describe` gains
  `case "blocked_by"`: "waits on “X”" / "no longer waits on “X”", the title looked up by
  `_Names`. Not in `RESTORABLE`, so a history line offers no put-back.

### The mark and the confirm (`web/http.py`, `components/task_row.html`, `check.html`, `done_button.html`)

- `http.settle(request, tasks=…)` already answers every drawn row's rights before rendering; it
  now also answers `dependencies.open_blockers(conn, user.id, ids)` into the request scope, one
  statement for the page however many rows, storing an answer (0 included) for every settled
  id. A template global `open_blockers(id)`, registered beside `can_edit` in `web/__init__.py`,
  reads the settled answer and, for an id nobody settled, asks for that one id, exactly as
  `can_edit` does; `tests/test_row_rights.py`'s watch on unsettled asks covers both globals, so
  a fragment that misses `settle` fails a test rather than reading per row. Every list drawer, `expand_view`
  and the redraw already call `settle` with every id they draw, so no drawer changes (R9). The
  pane, which doesn't settle (§ Invariants 2's known limitation), takes the one-id path for its
  button and its subtask lines, as it already does for their rights.
- **The mark** (R5), in `task_row.html` inside `.task-row__name` after the title (never a direct
  child of `span.list__task`, whose children are grid cells): when the task is open and
  `open_blockers(task.id)` is non-zero, `<span class="task-row__blocked" role="img"
  aria-label="Blocked by N open task(s)" title="…">` around a 12 px inline SVG in `currentColor`
  (an hourglass: not the lock, which means view-only, nor a chain). `flex: none`, quiet ink; no
  visible number, so it doesn't read as a count. Every list draws rows through `task_row.html`
  (a project's list and its subtask rows, a team's page, a person's page, My Tasks; GOAL Q3), so
  every list gets it.
- **The confirm** (R6): one include, `components/blocked_confirm.html`, writes `hx-confirm="N
  open task(s) still block this one. Complete it anyway?" data-confirm-label="Complete anyway"`
  when `open_blockers(id)` is non-zero, and nothing otherwise. The three web controls that
  complete a task include it when they would complete (never when they would reopen):
  `check.html` (the tick on every row and every subtask line in a parent's pane),
  `done_button.html` (the pane's button), and the history's Restore on a `completed` line whose
  restored value is done (`completed` is in `RESTORABLE`, so Restore completes). That is the
  existing soft confirm (`cairn.js`, `#confirm`): OK sends the same POST as today; Cancel, Escape
  and the backdrop send nothing. `section.html`'s conditional `hx-confirm` is the precedent.
- **After an edit** (R5): adding or removing a dependency, completing, reopening, trashing or
  restoring either task answers with `redraw`, which settles every drawn id again, so the marks
  and the confirms are what a reload draws, by construction.

### Docs and invariants (same commit as each change)

`docs/api.md` (two routes, `get_task`'s lists, "what you can change"), `docs/mcp.md` (two tools,
`get_task`, Rights → Changing), `docs/architecture.md` (`cairn.db.dependencies`; `settle`'s
second answer). AGENTS.md: § 1 gains the dependency rule (both ends visible, neither trashed)
pointing at the module; § 2's settle sentence names the counts beside the rights; § 8 names the
choices route as a second reader of `search_for`. README's feature list gains one line.

### Design fit

- **Seam:** the store's link-table pattern (`task_home`, `task_person`); `/api/v1`'s homes
  sub-resource and its action functions; `http.settle` and the `can_edit` global; `redraw`; the
  soft confirm.
- **Adds:** one rule, *a dependency exists for a viewer while they can see both tasks and neither
  is trashed*, held in one module; and one settled answer, a row's open-blocker count, which the
  mark and the confirm both read.
- **Cost:** about +320 production lines under `src/` (migration 15, `dependencies.py` 90, API and
  schemas 55, MCP 35, web routes 30, `settle` and the global 15, activity and history 15,
  templates 50, CSS 20), and about 40 lines of docs; nothing removed.
- **Case analyses:** none grown. The confirm is one include keyed on the count, not on where
  the control is drawn; the door is one action function per change, not one per surface; the mark is one condition in the one row template.
- **Deleted:** none; nothing existing becomes redundant (dependencies lived only as prose in
  notes).

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1 | `task_dependencies.html`'s add control and remove buttons under `can_edit(detail.id, "task")`, plain text otherwise; `/t/{id}/blockers/choices` over `search_for(kind="task")`; 44 px targets; smoke step 20 measures them at 375 px |
| R2 | one `dependency` row; `dependencies.of_task` both directions; entries with a still tick and a title that opens the pane; empty directions draw nothing |
| R3 | `dependencies.add`: self → "can't wait on itself", the `UNION` walk on the writer → "“X” already waits on “Y”", re-add a no-op; titles cut for the toast |
| R4 | the rule in `dependencies.py` (other end live and `TASK_VISIBLE`; a trashed subject counts nothing); one door for all three, `write.add_dependency`/`remove_dependency`, the blocker read by `live_task_or_404` before the rights → 404; history filter in `activity.of_task`; counts from `open_blockers` under the same rule; the refusal names only the two chosen tasks |
| R5 | `open_blockers` settled with the rights; the mark in `task_row.html` inside `.task-row__name`; every list through `task_row.html`; `redraw` after every change |
| R6 | `blocked_confirm.html` on `check.html`, `done_button.html` and the history's Restore of a completion, from the same count; the soft confirm; API and MCP complete untouched |
| R7 | `activity.task(…, "blocked_by", …)` in `dependencies.add`/`remove`, inside the write, only when a row changed; `history._describe` |
| R8 | `TaskDetail.blocked_by`/`blocking`; the two routes and the two tools on the shared action functions; annotations; `docs/api.md`, `docs/mcp.md` |
| R9 | one `open_blockers` statement inside `settle`, an answer for every settled id, flat in rows; `list-region-refresh`'s 20/200 statement test and `test_row_rights.py`'s 2/40 test extended with dependencies and an opened parent; the unsettled-ask watch extended to `open_blockers` |

## 3. Invariant gate (AGENTS.md constitution check)

Walked from the GOAL before research and again against this draft. Touched: § 1, § 2, § 3, § 4, § 7,
§ 8, § 9, § Conventions. High-blast-radius paths touched: `src/cairn/db/migrations/` (the new
file), `src/cairn/web/mcp.py` (two tools) and `src/cairn/web/__init__.py` (one line registering
the `open_blockers` global beside `can_edit`; nothing of § 4's auth, CSRF or handlers); trigger 2
fired and the research is
[`01`](research/01-store.md) and [`02`](research/02-api-mcp.md). `visibility.py` and
`editing.py` are read, not edited.

- **§ 1 Visibility** — one rule: the module reads the other end through `TASK_VISIBLE`
  unchanged; no route writes its own. An invisible id inside a request (the body's or the
  path's blocker) is a 404, never a 403. The refusal, the counts, the lists and the history
  never name or count a hidden task.
- **§ 2 Editing and activity** — every new unsafe route (two web, two API, two MCP) calls
  `editing.require(…, Action.TASK, …)` before writing (after the blocker's 404, so a hidden
  task is a 404 for everyone, § 1); the web and API routes join `tests/test_editing.py`'s walk, the MCP tools `tests/test_mcp.py`'s
  refusal test. The add and remove controls appear only where `can_edit` says so; otherwise
  plain text. Activity in the same transaction, on the blocked task only. List pages read the
  counts their handler settled, in a statement count that doesn't grow with rows.
- **§ 3 The database** — additive migration `011`; the write and the cycle walk in one `db.write()`;
  no `INSERT OR REPLACE` (and the table isn't indexed for search anyway); STRICT, schema
  conventions as `task_home`'s.
- **§ 4 Auth** (`web/__init__.py`) — one more template global in the existing `globals` mapping;
  sessions, CSRF, limits and handlers untouched. The new web routes are POSTs under the existing
  CSRF guard; the API routes under the bearer key.
- **§ 7 The MCP** — two thin tools over the `/api/v1` action functions; the change says so in
  `destructiveHint` (false for add, true for remove).
- **§ 8 The interface** — no new page; the choices route is a fragment; 44 px targets, 16 px input;
  the mark adds no height and no sideways scroll at 375 px; nothing only by hover (the mark's
  `title` repeats its accessible name). § 8 gains a clause naming the choices route as a second
  reader of `search_for`.
- **§ 9 Tests** — made-up people only; the smoke's step binds 127.0.0.1:8800; goldens that change
  (blocked rows only) are rewritten in a commit of their own.
- **§ Conventions** — docs in the same commit as each change; `docs/architecture.md`'s map gains
  the module; no spec ids in `src/` or `tests/`.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| R9's list pages spend one more statement (flat in rows) | The count must be read under the viewer's visibility, per drawn row | A correlated column on `_ROW_COLUMNS` (+0 statements, measured scan-free in [01](research/01-store.md)) threads `:me` through `for_project`, `beneath` and `row` (~22 call sites), needs a second copy in `_DETAIL` for the pane's button and subtask lines, and makes `/api/v1`'s lists pay for a column they mustn't show. R9 asks for flat, not zero |
| R6 asks with the count the page drew (Q1) | The soft confirm is client-side; the page holds the count from its last draw, which every own change refreshes | A server round trip before every tick (or a 409-then-confirm protocol) adds a request and a dialog flow for the case where someone else changed the blockers since the page was drawn; Cairn draws nothing live anywhere else |
| A task naming itself gets "A task can't wait on itself." (Q2) | R3's sentence, "the chosen task already waits on this one", is false when both are the same task | Reusing it would say "“X” already waits on “X”"; only `/api/v1` and the MCP can send it (the pane never offers the task itself) |

## 4. Rabbit holes (resolved)

- **Where the count lives** → settled with the rights, one statement, one global; both briefs'
  options weighed in [`00-digest.md`](research/00-digest.md) § 3.
- **Cycle check cost and correctness** → `UNION` walk ≤ 0.8 ms at 20,000 edges, terminates on a
  cyclic graph; `UNION ALL` blew up on a lattice; on the writer to close the race
  ([`01`](research/01-store.md) § 4b).
- **Trash** → rows outlive it; reads filter it; the walk ignores it, so restores are safe; the web
  door's `task_or_404` lets trashed tasks through, so the new routes check liveness themselves
  ([`01`](research/01-store.md) § 6).
- **History leaks** → filtered in `of_task`'s SQL, checked in the lab: a private blocker's row
  shows to its owner only ([`01`](research/01-store.md) § 5).
- **API shapes and codes** → the homes precedent; 400 not 409 ([`02`](research/02-api-mcp.md)).
- **The mark at 375 px** → inside `.task-row__name`, `flex: none`, 12 px; the title input shrinks
  first ([`03`](research/03-pane-mark-confirm.md) § 3).
- **A task picker for thousands of tasks** → an inline typeahead over the palette's search; a
  `<select>` can't, a popover sits under the phone keyboard ([`03`](research/03-pane-mark-confirm.md) § 4).
- **The refusal can vanish** → the toast drops text ≥ 240 characters; titles are cut to 60.
- **Adversarial review** → see § 7.

## 5. Risks & open questions

Questions the design carries by choosing a reading; each needs recording in the GOAL as a
clarification at this sign-off, since review grades the GOAL as worded.

- **Q1 — R6's count is the one the page drew.** "It has at least one open blocker they can see"
  is read at the page's last draw: if someone else adds or completes a blocker after this page
  was drawn, the tick asks (or doesn't) by the older count, until the next redraw (any change
  this person makes) or reload. **Recommendation:** accept; it is how every mark and control in
  Cairn behaves. The exact alternative (ask the server on every tick) costs a round trip and a
  second confirm path.
- **Q2 — A task naming itself.** Only `/api/v1` and the MCP can send it. **Recommendation:**
  refuse with "A task can't wait on itself.", a 400 that changes nothing; record it under R3.
- **Q3 — The confirm's OK button is red** (`btn--danger-solid`, as for deleting a section).
  "Complete anyway" in red overstates a reversible act. **Recommendation:** keep the dialog as it
  is (no code); if the maintainer wants a plain button, `data-confirm-tone` in the handler is
  about 3 lines in P3.
- **A removal that isn't there** answers 200 and changes nothing (the mirror of R3's re-add);
  `remove_home` 404s in the like case. Chosen so `remove_dependency` can be honestly idempotent
  and a double click on remove redraws quietly. Stated in `docs/api.md`.
- **The history names a trashed task by its title.** A history line records an event; it
  shows while the other task is visible, trashed or not. R4's "never appear" binds hidden tasks,
  which the filter covers.
- **The choices list also matches words in notes** (the search's own ranking); a person finds
  the task by its title (R1), and a notes match is one more candidate, never a hidden task.
- **The rebase.** Build begins on a `main` carrying `list-wide-columns` and
  `list-region-refresh`. Files this cycle shares with them: `components/task_row.html` (the
  mark inside the wrapped first cell), `routes/tasks.py` (`redraw`, `pane_context`),
  `web/http.py` (`settle`), `tests/browser/smoke.py` (step 20 after 19), the goldens
  (regenerated, never merged), `tests/test_row_rights.py` and `list-region-refresh`'s 20/200
  test. If `redraw` lands with a different name or signature, P2 follows it; that is not a
  GOAL contradiction.
- **The pane's counts take the one-id path** (one statement per open subtask line), inside the
  pane's known limitation (`issues/pane-rights-before-render.md`), which this cycle neither
  fixes nor grows in kind.
- **A tick pressed while a redraw is in flight** is judged by the page as drawn before it
  (htmx asks `htmx:confirm` before queueing): the same reading as Q1, for the moment between a
  change and its redraw.

## 6. Verification strategy

- **R3, R4, R7, R8 (P1)** — `tests/test_dependencies.py`, against `/api/v1` and the MCP:
  add/remove/read both directions; re-add and missing removal change nothing and write no
  activity; self and a three-task cycle refused with 400 and no write, the message naming the
  two chosen tasks only, a cycle through a trashed task and through a private task refused too;
  invisible or trashed task as either end → 404 (path and body); trashing either end hides the
  dependency in `get_task` and restoring brings it back; one activity row per change with
  `via_api`; a 403 for a viewer who can't edit; `TOOLS`, annotations, refusals and not-found
  lists in `tests/test_mcp.py`; the route walk in `tests/test_editing.py`; `get_task` carries the
  lists and `list_tasks`/`my_tasks` don't; an `EXPLAIN QUERY PLAN` test for `of_task`,
  `open_blockers` and the walk (no scan of `task` or `dependency`).
- **R1, R2, R3, R4, R7 (P2)** — `tests/test_dependency_pane.py` through the web: the pane's two
  lists, an editor's controls and a view-only viewer's list whose titles still open their pane
  (and the golden of each); a hidden, trashed or missing blocker named to add or remove is a 404
  and writes nothing, for an editor and for a viewer who can't edit; choices exclude the task,
  its blockers and hidden or trashed tasks, and still offer eight when the task has blockers; add and remove answer `redraw`'s headers
  and a pane equal to a fresh pane GET; the refusal is a 400 toast text under 240 characters for
  two 500-character titles; history shows the rows to someone who sees both tasks and hides them
  from someone who can't see the blocker.
- **R5, R6, R9 (P3)** — `tests/test_dependency_marks.py`: the mark on an open blocked row in
  each list kind (project, subtask row, team, person, My Tasks) with the count in its name, and
  not on a completed task or one whose blockers are done, trashed or hidden; `hx-confirm` on
  the tick, the pane's button, a pane subtask line and a history Restore that completes,
  exactly when the count is non-zero, never on a control that reopens, never in a trashed
  task's pane; after each of the six events (add and remove the dependency; complete, reopen,
  trash and restore) applied to the blocker and to the blocked task, the redraw's list equals a
  fresh load of the list URL (no mark where none is due). R9: `list-region-refresh`'s 20/200
  test and `test_row_rights.py`'s 2/40 test, seeded with dependencies (open, done, trashed,
  hidden blockers) on drawn rows and an opened parent, stay flat; `test_row_rights.py`'s
  unsettled-ask watch fails on any `open_blockers` read a handler didn't settle, in every case
  it walks (a chevron opening a parent included).
- **R1, R5, R6 (P4)** — smoke step 20, `tests/browser/dependencies.py` on 8800: at 375 and
  1440 px, add a blocker by typing its title and picking it, remove it; remove and add targets
  ≥ 44 px; a marked row's height equals an unmarked one's, with a title that nearly fills the
  cell at 375 px, for an editor and for a view-only viewer, and the list doesn't scroll sideways;
  ticking a blocked task opens the confirm with the count, Cancel and Escape change nothing, OK
  completes, reopening doesn't ask; ticking the blocker in the same list clears the mark on the
  redraw; a cycle shows the toast. `--shots` saves the eight shots the GOAL's evidence needs.

**What no gate sees (a human checks, in P4's body):** the mark's look and quietness beside the
subtask count and the clip, light and dark; the confirm's wording and button colour (Q3); the
typeahead's feel on a phone with the keyboard up; Safari, which the smoke doesn't run.

## 7. Adversarial review

A fresh reviewer read the GOAL and this draft (not the research) and attacked it for leaks under
R4, R-IDs missed as worded, tests that pass while the thing is broken, races and simpler
designs. Eleven findings; ten folded, one declined:

- **HIGH: the web routes didn't check the blocker's visibility** (only its trash), so an editor
  could store a dependency on a private task, read its title in the refusal, or remove one they
  can't see → the web routes call the API's action functions (the reviewer's DESIGN finding),
  one door for all three; P2 tests a hidden, trashed or missing blocker on the web.
- **History's Restore of a completion completed without asking** (R6's "any web control") →
  the confirm is one include, also on that Restore.
- **A viewer who can't edit got 403 for a hidden blocker,** where R4 says 404 → the blocker is
  read before the rights.
- **R9 could regress unseen:** ids with no blockers missing from the answer would each fall back
  to a read; fragments weren't watched → every settled id gets an answer, 0 included; the
  unsettled-ask watch covers `open_blockers`.
- **R5's "after add or remove" was untested on the list** → P3 compares the list after all six
  events on both tasks.
- Lesser, folded: a trashed task's pane and subtasks asked (the subject joined); view-only
  entries keep the title that opens the pane; the typeahead's `hx-sync="this:replace"`; choices
  that came up short after filtering; a near-full title in the smoke's height check; the
  in-flight tick race recorded beside Q1.
- **Declined: drop the per-id fallback and fail loudly on an unsettled id.** A missed `settle` in
  some later fragment would then be a 500 for a person rather than a slow read; the extended
  watch makes it a red test instead, as it does for `can_edit`.

---

*Backing research: [`research/00-digest.md`](research/00-digest.md).*
