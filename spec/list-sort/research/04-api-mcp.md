# Research 04 — the `/api/v1` route and the MCP's `list_tasks` (R13, R14, Q4)

Read on `feature/list-sort` (base `main` @ 63cb502). Paths are repo-relative.

## 1. Today's signatures, call chain and order

- Route: `src/cairn/web/api/read.py:119-123`, `project_tasks(request, db, project_id:
  FromPath[int], completed: FromQuery[bool] = False)`, calls
  `tasks_of_project(db.read, request.user, project_id, completed=completed)`.
- Function: `read.py:126-136`, `tasks_of_project(conn, me, project_id, *, completed=False)`.
  It calls `project_or_404` first (`read.py:131`; `routes/projects.py:43-47`: missing or
  invisible is `NotFoundException`, so 404 `{"error": "not found"}`), then
  `tasks.for_project` (`db/tasks.py:132-136`, `LIST_QUERY` at `:49-62`, `ORDER BY
  h.section_id, h.position`), then re-sorts the rows stably by the sections' own order with
  no-section first (`read.py:133-135`), then `shape.task_list(..., in_project=project_id)`.
- MCP: `src/cairn/web/mcp.py:195-201`, `list_tasks(project_id: ProjectId, include_completed:
  Completed = False)`, calls `read.tasks_of_project(c.db.read, c.user, project_id,
  completed=include_completed)`: thin, as the key's owner (§ 7). Both lines (196, 201) sit at
  exactly 100 columns, so any new argument reflows them.
- Shape (`api/shape.py:96-117`, `schemas.py:141-161`): a task carries `section_id`/`section`
  for this project and the project's columns as `fields`/`field_ids`; **no position, no sort
  value**. Order is the only signal of list order.
- `completed` is a plain bool query (`?completed=true`); no pagination anywhere.
- `tasks_of_project` has one caller besides the route: the MCP (`grep` finds no other).

## 2. Errors: the shared path

- `Invalid` (`db/tasks.py:128`, a `ValueError`) is the API's "can't be taken" error. Under
  `/api/v1` it becomes **400 `{"error": str(exc)}`** (`api/__init__.py:42-47`, in
  `EXCEPTIONS`); in the MCP the `tool` wrapper turns it into `ToolError(str(error))`
  (`mcp.py:144-145`). **Raising `Invalid` inside `tasks_of_project` gives identical words on
  both surfaces with no new handler.**
- Litestar's own query validation goes through `refused` (`api/__init__.py:25-39`) with its own
  wording; the MCP's pydantic validation has another. So type `sort` as a plain `str | None` on
  both surfaces and parse it in one place: a `Literal`/enum would make each surface word a bad
  value its own way, and `field:<id>` can't be enumerated statically anyway.
- Precedents for one sentence whatever the reason: `"That section isn't in this project."`
  (`write.py:72`, the same for a missing section and another project's),
  `f"fields: {field_id} isn't one of this task's fields."` (`write.py:154`). Existing MCP
  input refusal: `_target` (`mcp.py:244-247`), tested by `refusal("list_attachments")`.
- **Wording:** `sort: "field:99" isn't one of this list's sorts.` (the `key: reason` form of
  `write.py:154`), echoing the value as sent. The check is "is it in the set built from this
  project's live columns" (`fields.columns`, `db/fields.py:307-315`, which already drops
  archived fields), so a missing id, another project's field, an invisible one and an archived
  one all fall through the same branch, as do `bogus`, `due:sideways` and `manual:desc`.
- **Order of checks:** `project_or_404` before parsing (as today), so an invisible project with
  any sort, good or bad, is 404 `not found` (§ 1, R14), never a 400 that confirms it exists.

## 3. Encoding

One string, the same on the route, the tool and (ideally) the web's links and store:
`manual`, or `<key>` / `<key>:asc` / `<key>:desc`, keys `due`, `title`, `assignee`, `team`,
`start`, `created`, `completed`, `field:<id>`. Parse by splitting off a final `:asc`/`:desc`;
no direction means ascending; `manual` takes none. Examples: `?sort=due`, `?sort=due:desc`,
`?sort=field:12:desc`, `?sort=manual`.

- `section-groups` R10/R11 will add `group` with `none`, `team`, `assignee`, `field:<id>`
  (its GOAL lines 82-91; Q3 makes an omitted group follow the caller's view, as here). Same
  `field:<id>` token, same "omitted means my view, explicit `manual`/`none` means off" rule:
  `?sort=due&group=field:7`, `list_tasks(project_id, include_completed, sort, group)`.
- Separate `key` and `direction` arguments for the MCP were considered: a `Literal` direction
  would be friendlier in the schema but brings pydantic's wording for a bad value (breaking
  "same words"), and doubles the arguments `group` must sit beside. `-due` prefix (Django
  style) is shorter but less legible to a model than `due:desc`. Recommend the one string,
  with a tool description that lists every form.
- Field sorts take ids only (from a task's `field_ids`, or `list_fields` once
  `mcp-field-tools` lands); names are ambiguous (`Name #<id>`, `shape.py:41-48`).

## 4. The default (Q4)

- Identity is at both entry points: `request.user` (`read.py:123`); `c.user`, the key's owner
  from `authenticate` (`mcp.py:397-417`, `Caller` at `:100-109`).
- `conn` is `db.read`, the per-thread `query_only` connection (`db/__init__.py:5`, `:86-95`), and
  the route runs in a worker thread (`web/http.py:43-53`). So the effective-view lookup (own
  setting, else project default, else manual) must be a pure `SELECT` in the new store's
  module: no lazy insert of a settings row. Put it inside `tasks_of_project` when
  `sort is None`, so the MCP inherits it.
- A **stored** setting that has gone stale (its field no longer a column) must not error:
  fall back as if unset (manual or the project's default), the way `section-groups` R9 treats a
  stale grouping. Only an explicit, invalid parameter is a 400.

## 5. Tests

- API (`tests/test_api.py`): the `bo_api` fixture (`:64-70`) gives `(key_id, secret, auth)`;
  data via `make_project`, `make_task`, `sections.create`, `tasks.update`/`set_done`,
  `fields` (imports `:11-14`); calls are `client.get(url, params={...}, headers=auth)`.
  `test_project_tasks_in_list_order_with_completed_on_request` (`:300-323`) is the
  manual-order regression guard (R5, R12) and must pass unchanged. 400 tests assert
  `answer.json()["error"]` (`:443-457`).
- MCP (`tests/test_mcp.py`): `session_for(client, browser, "bo")` (`:121-123`) mints a key in
  settings; `.call("list_tasks", project_id=..., sort="due")` returns data, `.refusal(...)`
  returns the `ToolError` text (`:86-110`). `test_reads` (`:284-362`) checks list order
  (`:320-326`) and walks "invisible is not found" (`:350-361`).
- No schema snapshot: `TOOLS` (`:30-43`) checks names only (`:192-193`), so a new argument
  breaks nothing. `tests/browser/smoke.py` uses `/api/v1/projects/{id}/tasks` without params
  (`:601-603`).
- On base the route ignores an unknown query param (manual order, 200), so sort-order and
  400 tests fail on base and pass after.

## 6. Docs

- `docs/api.md:76`, the routes-table row, gains "`?sort=` orders them (below)"; one short
  paragraph after the task-shape paragraph (`:99-105`) gives the forms, the default (your own
  sort, else the project's, else manual), ties in manual order within sections, and the 400.
- `docs/mcp.md:60`, the tools-table row, becomes `list_tasks(project_id,
  include_completed=False, sort?)` with "`sort` as `docs/api.md` → Routes gives it" (point to
  the rule, don't restate it). The Validation bullet (`:87-88`) may take the sentence as an
  example.

## 7. Overlap with `mcp-field-tools`

That branch has only its GOAL so far; its R1-R9 will touch: `mcp.py` `INSTRUCTIONS`
(`:65-90`), the argument aliases block (`:162-168`), `update_task` (`:288-333`), three new
tools (likely beside `list_tasks`/`list_attachments` and in Writes); `read.py` new routes and
`ROUTES` (`:163`); `write.py`, `schemas.py`; `tests/test_mcp.py` `TOOLS`; `docs/api.md` routes
table (`:67-97`) and Writing (`:121-130`); `docs/mcp.md` tools table (`:56-69`).

To keep this diff narrow and rebase-friendly:

- `mcp.py`: only `list_tasks` (`:195-201`): its signature, docstring and the one call. Declare
  the `sort` annotation inline in the signature, not in the shared aliases block. Leave
  `INSTRUCTIONS` alone.
- `read.py`: only `project_tasks`'s parameters and call and `tasks_of_project`'s body; keep both
  names, so `ROUTES` (`:163`) is untouched.
- Docs: edit inside the existing `list_tasks` and `GET /projects/{id}/tasks` rows; put the new
  paragraph after `:105`, away from the table rows the other cycle inserts.
- Tests: new test functions, not edits to `test_reads` or `TOOLS`.

## Recommendation

- **Encoding:** one string, `manual` | `<key>[:asc|:desc]`, keys `due title assignee team start
  created completed field:<id>`; the same parser for the web, the route and the tool.
- **Signatures after:**

```text
project_tasks(request, db, project_id: FromPath[int], completed: FromQuery[bool] = False,
              sort: FromQuery[str | None] = None)
tasks_of_project(conn, me, project_id, *, completed=False, sort: str | None = None)
list_tasks(project_id, include_completed=False,
           sort: Annotated[str | None, Field(description=...)] = None)
```

- **Error:** `Invalid('sort: "<as sent>" isn\'t one of this list\'s sorts.')`, raised after
  `project_or_404`, checked against the project's live columns; 400 on the API, the same
  `ToolError` text on the MCP.
- **Default:** `sort is None` gives the caller's effective view by a read-only query on `conn`;
  a stale stored sort falls back silently; `manual` forces manual order.
- **Tests:** `test_api.py`: `test_project_tasks_take_a_sort` (due ascending and descending,
  undated last both ways, ties in manual order, sections kept, `manual`),
  `test_project_tasks_follow_the_callers_view` (none, project default, own setting, own beats
  default), `test_an_unknown_sort_reads_the_same` (parametrized: `bogus`, `due:sideways`,
  `manual:desc`, `field:<missing>`, `field:<another project's>`, `field:<private project's>`,
  `field:<archived>`, each the same 400 text), `test_a_sort_on_a_hidden_project_is_not_found`.
  `test_mcp.py`: `test_list_tasks_takes_the_same_sort` (the same orders as the API, the
  refusal text equal to the API's `error` for the same value, the private project `not found`).
- **Docs:** the two table rows plus one paragraph in `docs/api.md`, as in section 6.
