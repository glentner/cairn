# PLAN — Subtasks and sections through the MCP and `/api/v1`

> **Status:** Draft for review · **Last updated:** 2026-12-03
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Backing detail is in
> [`research/`](research/). Every design element traces to a GOAL R-ID.

## 1. Summary

Five action functions in `src/cairn/web/api/write.py`, one per change (create, update and delete
a section; create a subtask; section create already there, grown), each asking B19's rule, writing
and logging in one transaction. The web's five routes, the new and grown `/api/v1` routes and the
new MCP tools all call them; the web keeps only its forgiving way of reading a form. Two phases,
sections first (four changes, one seam), then subtasks.

## 2. Design

### The actions (`src/cairn/web/api/write.py`)

All take the row the surface already looked up (so each surface keeps its own 404), open one
`db.write()`, call `editing.require` first, then check the request's values, change, and log.
A value refused raises `Invalid` (400, rolled back).

- **`section_name(name) -> str`**: spaces folded; blank → `Invalid("A section needs a name.")`;
  over `NAME_MAX` (120, `routes/projects.py`) → `Invalid("Section names stop at 120
  characters.")`.
- **`_place(conn, section_id, project_id, after) -> None`**: puts a section right after
  `after` (a section id of the same project, not itself), or first (`None`). Any other `after` →
  `Invalid("That section isn't in this project.")`. It computes the order wanted from the order
  there is; only if they differ does it call `sections.move(above=…, below=…)` with the two
  neighbours of the wanted place, so a place it already has writes nothing.
- **`add_section(db, me, who, project, name, after=UNSET) -> int`**: `require(PROJECT,
  SECTIONS)`, `section_name`, `sections.create` (at the end), then `_place` unless `after` is
  `UNSET`; logs `section` `None → {id, name}`, as the web does (one row, whatever the place).
- **`change_section(db, me, who, section, changes: SectionChanges) -> None`**: `require`; a
  `name` given goes through `section_name` and, if it differs, `sections.rename` plus the
  web's `section` `{id, old} → {id, new}` row; an `after_id` given goes through `_place` and the
  web's `section_order` row (id lists before and after; `activity.record` skips it unchanged).
- **`delete_section(db, me, who, section) -> None`**: `require`, `sections.delete`,
  `views.forget_section`, and the web's `section` `{id, name} → None` row.
- **`add_subtask(db, me, who, parent, new: NewSubtask) -> int`**: `require(TASK, "this task's
  subtasks")` on the parent; then `new.project_id` given or `new.section_id` set →
  `Invalid("A subtask lives where its parent does.")`; `tasks.create(parent_id=…)`; logs
  `created` on the subtask with no `project_id` and `subtask` `None → {id, title}` on the parent
  (the web's two rows, exactly); then the other parts: a part counts as given only when it
  differs from `NewTask`'s default (no notes, no assignee, no team, no dates, not a milestone),
  so the web's title-only subtask asks nothing more; for those, `require_changes` on the new
  subtask on the writer connection (content is the parent's right inherited; an assignee or team
  needs `ASSIGN`, one of its projects' editors), `tasks.update`, `activity.task_edits`. A part
  refused raises inside the write, so nothing is kept.
- **`schemas.NewSubtask(NewTask)`** adds `project_id: int | UNSET`, only so the action can refuse
  it with the sentence on both surfaces, after the 404 and the 403, as it does `section_id`.

Today's `SUBTASKS = "this task's subtasks"` sentence moves to a constant beside `TASKS` in
`routes/tasks.py`, read by the action.

### The web (`routes/projects.py`, `routes/tasks.py`)

Each route imports `write` inside the handler, as `add_blocker` does (a top-level import is a
cycle: `write` imports these modules). What each keeps is reading its form the forgiving way:

- `create_section`: `_section_name` (fold, cut to 120) as now; calls `write.add_section`;
  `Invalid` (a blank name, after the rule passed) → the page unchanged, as now.
- `rename_section`: calls `write.change_section(SectionChanges(name=…))`; `Invalid` → 204.
- `move_section`: `_dropped_after` turns the page's `above` and `below` into the section the
  moved one then follows, or no move, by working out the order today's two-neighbour drop makes
  (the midpoint of the neighbours still in the project, renumbered first when they are too
  close, ties to the older section) and reading the predecessor off it; it calls
  `write.change_section(SectionChanges(after_id=…))`, or with no change. Every drop keeps the
  order it makes today (deviation row 1, amended at review 1). An `Invalid` (the section
  deleted between the read and the write) answers 204, as a stray drop does today; an
  `Invalid` that escapes a web route would be a 500, since only the API maps it.
- `delete_section`: calls `write.delete_section`, then draws the page.
- `add_subtask`: `task_or_404` as now (the trash quirk stays, seeded); calls
  `write.add_subtask(NewTask(title=…))`; `Invalid` → `_refuse`, as now.

### `/api/v1` (`write.py` routes, `schemas.py`)

- `schemas.NewSection` gains `after_id: int | None | UnsetType = UNSET`; new
  `schemas.SectionChanges(name: str | UNSET, after_id: int | None | UNSET)`, both
  `forbid_unknown_fields`.
- `POST /projects/{id}/sections`: passes `after_id`; answers the section, 201, as now.
- `PATCH /sections/{id}`: `section_or_404` (`routes/projects.py`), `change_section`, answers the
  section `{id, name}`.
- `DELETE /sections/{id}`: `section_or_404`, `delete_section`, answers the project as
  `GET /projects/{id}` gives it (`read.one_project_shape`), as `DELETE /comments/{id}` answers
  the task.
- `POST /tasks/{id}/subtasks`: `live_task_or_404` (a trashed parent is not found), body
  `NewSubtask` (its `project_id` and `section_id` refused by the action), `add_subtask`, answers
  `shape.task_detail`, 201.

### The MCP (`src/cairn/web/mcp.py`)

- `create_task` gains `parent_id`; `project_id` becomes optional (`title` moves first).
  Neither → `"Give project_id, or parent_id for a subtask."`. With `parent_id`, the arguments
  (`project_id` and `section_id` included, if sent) convert to `NewSubtask` before
  `live_task_or_404`, as the project path converts first, and `write.add_subtask` refuses a
  project or a section after the parent's 404 and 403, exactly as the route does.
- `after_id` (and `update_section`'s `name`) are declared `Raw` with a `MISSING` default
  factory, as `create_field`'s `options` is, so the tool schema shows no `null` default a client
  could echo back and move a section first by accident.
- `create_section(project_id, name, after_id?)`, `as_sent=True`, not destructive:
  `convert(sent(path=("project_id",)), NewSection)` → `write.add_section`; answers `{id, name}`.
- `update_section(section_id, name?, after_id?)`, `as_sent=True`, destructive, idempotent:
  `convert(sent(path=("section_id",)), SectionChanges)` → `write.change_section`.
- `delete_section(section_id)`, `as_sent=True`, destructive: answers the project as
  `list_projects` gives one.
- `INSTRUCTIONS`: how a subtask is made (`create_task(parent_id=…)`, living where its parent
  does) and that sections are created, renamed, moved and deleted by their project's editors.

### Docs

`docs/api.md`: the routes table (three new rows, the POST row's `after_id`), and a short
"Sections and subtasks" paragraph under Writing. `docs/mcp.md`: three new tool rows,
`create_task`'s `parent_id`. `docs/architecture.md` needs nothing (no module added).

### Design fit

- **Seam:** `src/cairn/web/api/write.py`, the module whose actions the API routes, the MCP's tools
  and (for dependencies) the web's routes already share.
- **Adds:** one concept, a section's place named by the one section before it (`after_id`,
  `null` = first), used by create and update alike.
- **Cost:** about +190 production lines (actions ~85, API routes ~30, MCP tools ~80, schemas
  ~8), about −40 from the web routes' inline writes: net ~+150.
- **Case analyses:** none grown. `create_task`'s project-or-parent choice is the one fork `add_link`
  already has (exactly one of two ids).
- **Deleted:** the web routes' inline require/write/log for sections and subtasks, and the
  API's copy of section create; one function each remains.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1 | `write.add_subtask`; `POST /tasks/{id}/subtasks`; `create_task(parent_id)` |
| R2 | `live_task_or_404` (404); `require(TASK, SUBTASKS)` and `require_changes` (403); the section/project refusal (400); one write, rolled back |
| R3 | `write.add_section(after=…)` + `_place`; `POST …/sections` `after_id`; `create_section` |
| R4 | `write.change_section`; `PATCH /sections/{id}`; `update_section` |
| R5 | `write.delete_section`; `DELETE /sections/{id}`; `delete_section` |
| R6 | `section_or_404`/`project_or_404`; `require(PROJECT, SECTIONS)`; `section_name`; `_place`'s refusal |
| R7 | the web routes call the same actions, keeping their forgiving form reading |
| R8 | tool descriptions and annotations; `INSTRUCTIONS`; `docs/mcp.md`, `docs/api.md` |

## 3. Invariant gate (AGENTS.md constitution check)

Walked before research (from the GOAL) and again on this design.

- **§ 1 Visibility.** Path ids go through `project_or_404`, `section_or_404` (visibility first)
  and `live_task_or_404`: 404 for missing or hidden. Body ids (`after_id`) answer 400 "That
  section isn't in this project." whether missing, hidden or elsewhere, as `create_task`'s
  `section_id` does: no existence is told. `_place` checks `after_id` against the project's
  section ids in Python and never binds it, so one past SQLite's range is that same 400 (R6);
  path ids past the range answer "not found" at both edges (`OverflowError`), as today.
- **§ 2 Editing and activity.** Every action asks `editing.require` inside its write before
  anything changes, and logs in the same transaction with `who.via_api` set by the surface
  (`actor(request)`, `Caller.who`). New unsafe routes join `test_every_write_route_asks_can_edit`'s
  walk (bodies added). No template draws a new control, so nothing new to settle.
- **§ 7 The MCP.** Tools are thin over the actions the API routes call; annotations per tool.
- **§ Conventions.** Ids from request text via `cairn.ids.read` (`_sibling` already does);
  docs in the same commit as the tools and routes; no spec ids in code.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| 1. The web's section drag goes through the action, which takes one neighbour (`after_id`), where today it places between the `above` and `below` it is sent. Amended at review 1: the route's `_dropped_after` works out the order today's drop makes from both neighbours (stale, deleted, stray and the section itself included) and names the predecessor in it, so every drop lands where it does today; the 16 pinned cases match base's own code. What still differs is the stored positions, never the order a drop makes from them: the action writes the midpoint of the new neighbours, and a drop that changes no order writes nothing. | One construction: the web's move goes through the same `change_section` as the API's. | A second, two-neighbour entry into the action would keep a web-only path beside the API's, the copy the GOAL removes. |
| 2. `POST /tasks/{id}/subtasks` takes `NewSubtask`, a `NewTask` with a `project_id` the action refuses when it names a project (`null`, as left out, names none: review 1). | R2 asks both surfaces to refuse a named project with the reason, after the 404 and 403; an unknown key would answer msgspec's "unknown field" on REST and the sentence on the MCP. | Leaving `project_id` an unknown key: two answers for one request across the surfaces. |

## 4. Rabbit holes (resolved)

- Import cycle between `write` and the web routes → handler-local import, the precedent of
  `add_blocker` ([`research/01-surfaces.md`](research/01-surfaces.md)).
- Keeping the web's order of checks (403 before a blank name is noticed) → each action asks the
  rule before checking values; the web turns the value refusals it forgives back into its old
  answers (01).
- "Left out" versus `null` for `after_id` on the MCP → `as_sent` tools, as `create_field` (01).
- A move to the place it has writing a new position → `_place` compares orders first (01).
- History wording → none needed; only rows the web already writes (01).
- Adversarial design review (one pass, appetite small, a fresh subagent with GOAL and PLAN):
  no HIGH; six MEDIUM and five LOW, all folded. A subtask's parts count as given only off their
  defaults (else the web's title-only subtask would ask `ASSIGN`, breaking R7); the project and
  section refusals moved into the action, after the 404 and 403, on both surfaces (`NewSubtask`,
  deviation row 2); `move_section` catches `Invalid`; `after_id`'s schema shows no `null`
  default; refusal cases pairing a non-editor with a bad value; the web's `created` row keeps no
  `project_id`; `after_id` past SQLite's range is a 400; deviation row 1 lists every edge;
  `create_task`'s `title` first; the no-op test spies `sections.rename`/`move`; the web-route
  test patches the actions to record only and shows the route then writes nothing.

## 5. Risks & open questions

- `create_task`'s `project_id` turns optional in the tool's schema: a client that relied on the
  schema to demand it now gets Cairn's sentence instead. Tested.
- Rights on a new subtask's other parts (Q2 (a)): the API's `create_task` on a project asks
  nothing beyond `PROJECT`; the subtask path asks `require_changes`, so a parent's assignee who
  sets `assignee_id` is refused (403) and nothing is made. Tested both ways.
- The API's subtask path reads the trash outside its write (`live_task_or_404` on `db.read`), as
  every API task route does; a task trashed between the read and the write still takes the
  subtask. Not new, and the web's own trash quirk is seeded
  (`issues/subtask-under-trashed-parent.md`).

## 6. Verification strategy

- Parity tests run through both surfaces (`surface` fixture, as `tests/test_field_tools.py`):
  `tests/test_section_tools.py` (with the adapter) and `tests/test_subtask_tools.py`, each test
  asserting the data, the answer, the refusal's words and the history rows (`via_api`). Drafted
  at plan and dry-run on the base: 65 of 76 red; the 11 green are API refusals the base already
  answers alike (a missing route's "not found", `POST`'s blank name).
- The web: the existing route tests (`tests/test_projects.py`, `test_subtask_rows.py`,
  `test_group_folds.py`, `test_editing.py`, `test_polish.py`) stay green untouched, plus one test
  that each web route goes through its action (the action patched to record its call).
- The route walk (`test_every_write_route_asks_can_edit`) gains the new routes' bodies and asserts
  it reached them; `tests/test_mcp.py::TOOLS` gains the three tools.
- The last phase runs the profile's whole `verify`, both smokes included, the Chromium one under the
  shared lock (the smoke adds sections and subtasks through the web).
- No gate sees a model actually reading the tool list; the descriptions are checked by phrase, and a
  person reads them once in the last phase's body.

---

*Backing research: [`research/00-digest.md`](research/00-digest.md).*
