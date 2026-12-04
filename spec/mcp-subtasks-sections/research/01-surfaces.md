# 01 — The surfaces this cycle extends (lean pass, read on 4649a84 + the shape commits)

Research ran because the change touches a high-blast-radius path (`src/cairn/web/mcp.py`); the
foreman kept it lean (2026-12-03). One brief, written by the planner from reads, no fan-out.

## `src/cairn/web/api/write.py`: where an action lives

- Each write is one action function taking `(db, me, who, <row or id>, <body>)`, opening its own
  `with db.write() as conn:`, asking `editing.require` inside it, changing data and logging with
  `activity.*` in the same transaction. A refusal is `PermissionDeniedException` (403 with the
  rule's sentence) or `tasks.Invalid` (400, rolls back); the route has already answered 404 for
  anything the caller can't see (`project_or_404`, `live_task_or_404`).
- Precedent for a web route calling an action: `routes/tasks.py` → `add_blocker` and
  `remove_blocker` call `write.add_dependency` / `write.remove_dependency`, importing `write`
  inside the function, since `write` imports `routes.projects` and `routes.tasks` at module level
  (a top-level import back would be a cycle).
- `add_section(db, me, who, project, name)` is today's API-only copy of section create: folds
  spaces, refuses blank ("A section needs a name."), no length cap, logs `section` `None →
  {id, name}`.
- `add_task` asks `Action.PROJECT` ("its tasks"), refuses a section outside the project with
  "That section isn't in this project." (400, existence not told apart), creates, logs `created`,
  then applies the other fields through `tasks.update` + `activity.task_edits`, with **no**
  `require_changes` (the project's editors hold `ASSIGN` anyway).
- Answers: `shape.task_detail` for a task, `schemas.Section(id, name)` for a section,
  `read.one_project_shape` for a project. `@post` routes answer 201.

## The web's section routes (`src/cairn/web/routes/projects.py`)

- `create_section`: `project_or_404`, `require(PROJECT, SECTIONS)` on `db.read`, then
  `_section_name` (fold spaces, cut to `NAME_MAX` = 120); blank → page unchanged, no error;
  `sections.create`, log `section` `None → {id, name}`.
- `rename_section`: `section_or_404`, require, blank → 204 doing nothing; `sections.rename`, log
  `section` `{id, old} → {id, new}`. It renames even to the same name (the log row is skipped by
  `activity.record`'s `before == after`).
- `move_section`: require; `above`/`below` each kept only if a section of the project
  (`_sibling`, which admits the moving section itself); `sections.move(above, below)`; log
  `section_order` (id list before → after, skipped when equal).
- `delete_section`: require; `sections.delete` (tasks, subtasks' homes included, to the end of no
  section, in order); `views.forget_section`; log `section` `{id, name} → None`.
- The order of checks on every route: visibility (404), then the rule (403), then the request's
  values. A non-editor posting a blank name gets 403, not a quiet page.

## The web's subtask route (`src/cairn/web/routes/tasks.py` → `add_subtask`)

- `task_or_404` (the trash isn't asked: `issues/subtask-under-trashed-parent.md`), `require(TASK,
  "this task's subtasks")` on `db.read`, then in one write: `tasks.create(parent_id=…)` (copies
  every parent home and its section), log `created` on the subtask (no `project_id`) and
  `subtask` `None → {id, title}` on the parent. A blank title raises `tasks.Invalid` → 400.

## `src/cairn/web/mcp.py`

- `@tool(read_only, destructive, idempotent, as_sent)`: annotations from the flags; refusals
  mapped to the API's sentences (`NotFoundException`/`OverflowError` → "not found").
- `as_sent`: the tool gets each argument as sent or `MISSING`; `sent(path=(…))` is the route's
  body, and `convert(…, schemas.X)` refuses as the route does. This is how "left out" and `null`
  are told apart (needed for `after_id`). `path_id(value, name)` reads a path id as the URL would.
- `create_task` is a plain (pydantic-checked) tool with `project_id` required; `_given` drops
  `None`s; it converts to `schemas.NewTask` and calls `write.add_task`.
- `INSTRUCTIONS` lists who may change what; "A project's structure (sections, creating tasks in
  it)" is already there.

## Tests that walk every surface

- `tests/test_editing.py::test_every_write_route_asks_can_edit`: every unsafe route, as Bo (no
  editor of Conference), must ask `can_edit` and answer 403 changing nothing; each API route needs
  a body in `bodies` or the test fails by name ("give this test a body for it").
- `tests/test_mcp.py::TOOLS` is the exact tool set; `test_refusals_carry_the_rule` and
  `test_writes_as_the_owner_logged_via_the_api` are the MCP's rights and log checks.
- `tests/test_field_tools.py` runs each test through both surfaces (`surface` fixture, `Api` /
  `Mcp` adapters); the pattern for this cycle's parity tests.
- `tests/test_id_text.py` checks ids past SQLite's range answer "not found" on both surfaces.

## History

- `web/history.py` draws task rows only; `subtask` reads `after['title']`. This cycle writes
  only the rows the web already writes (`created`, `subtask` with an `after`, and project rows
  `section`/`section_order`, which no screen draws yet: `issues/project-history.md`).
