# 01 — The contracts the design leans on (uploads, the MCP transport, a task's place)

Research for a high-blast-radius plan (`src/cairn/web/mcp.py`; § 6's attachment paths), done by
the planner itself, read-only, on 21fbf37 plus the shaping probes in `.local/mcp-uploads-order/`.

## Uploads today: one pipeline for the web and `/api/v1`

- `routes/attachments.upload(request, target, live=…)`: `allowed()` on `db.read`
  (`target_or_404`, then `require_attach`) **before a byte is read**; `receive_form` streams the
  multipart body into `Store.incoming(cap)` (hashed, counted, the first 8 KiB sniffed by
  `files.detect`; `TooLarge` past the cap, nothing kept); `attachments.clean_name(field name,
  file name or "Untitled")`; then `keep()` in a worker thread: `store.keep(received)` outside
  the write lock, and inside `db.write()` the rule again, `attachments.add_file` (blob row
  deduplicated by hash, attachment row, `attachment` activity row with the surface's
  `via_api`), and a re-keep if upkeep swept the blob meanwhile (else `Refused(503)`); finally
  `store.drop(received)` whatever happened.
- `api/attachments._upload` calls the same `upload(…, live=True)` (a trashed task is not found)
  and answers `shape(row)`, 201; `Refused` becomes `{"error": …}` with its status.
- `files.py` needs nothing new: `Store.incoming(cap)` → `Incoming.write(chunk)` (checks the cap
  before writing a chunk) → `finish()` gives `Received(sha256, bytes, mime, partial)`; `abort()`
  removes the partial. An MCP upload can hand it the decoded bytes as one chunk.
- `require_attach`'s sentences: `WHAT = {"task": "this task's attachments", "project": "its
  attachments"}` under `Action.TASK` / `Action.PROJECT`.

**For the design:** the part of `upload` after the bytes are in the store's partials (`keep`
and the `drop` in its `finally`) is the one function both paths share; nothing in `files.py`
changes.

## The MCP transport

- `/mcp` is Cairn's `@asgi` handler: the key is checked (`authenticate`, in a thread), then the
  scope goes to FastMCP's Starlette app. Litestar's `request_max_body_size` doesn't apply to an
  ASGI handler.
- The MCP SDK's `StreamableHTTPSessionManager` wraps its handler in `RequestBodyLimitMiddleware`
  (default `max_request_body_size` = 4 MiB): a declared or streamed body past it is a plain-text
  413 "Request body too large", before parsing; anything at or under it is read whole into
  memory. FastMCP 4.2.6's subclass passes no size, so Cairn has no knob (ruled: none reached for).
  Measured: 4,194,304 bytes → 200, 4,194,305 → 413, in process and on `cairn serve`.
- Tools are sync functions wrapped by `tool()`, which turns `NotFoundException`,
  `PermissionDeniedException`, `Invalid` and msgspec errors into `ToolError` with the API's
  sentence. `Refused` (the upload's own refusal) isn't caught yet.
- A tool reaches the database through `Caller(db, user)` in the scope; nothing gives it the
  app's `Settings` (the files directory, the cap) yet. `authenticate` has the Litestar request,
  so `request.app.state.config` can ride in the `Caller`.
- `as_sent` arguments (`Raw`, `MISSING` default) let `null` mean null (`update_section`'s
  `after_id`), with no `null` default shown in the schema.

## A task's place

- `task_home(task_id, project_id, section_id, position)`: a place per project. Subtasks carry a
  copy of their parent's homes (positions included) but are drawn under the parent, never by
  position; the list query reads top-level, live rows in `(section_id, position)` order.
- The web's drop, `routes/tasks.move_task`: `task_or_404` → the task's home in the posted
  project, else 404 → `project_or_404` → `editing.require(PROJECT, "the order of its tasks")` on
  `db.read` (403) → the posted section must be the project's, else 404 → in one write: `place`
  (before), `tasks.move_to_end` when neither neighbour is named, else `tasks.move(above, below)`,
  then `moved` (one `position` row; `activity.record` skips it when nothing changed). It never
  refuses a subtask (probe: a crafted post separates a subtask from its parent's section).
- `tasks.move`'s forgiveness: a neighbour not in the target section is ignored; both ignored
  (and one was named) → right after the section's last row; crossed (`below` above `above`) →
  `below` dropped; crowded gap → `_renumber` the section, then re-read. Positions count every
  row of the section, subtasks' and trashed tasks' included.
- `PATCH /tasks/{id}` (`write.change_task` → `_move`): subtask refused first; `section_id` given
  must be a visible section (and of `project_id` if that is given); `null` needs `project_id`;
  the project must be one of the task's visible homes; then the rule; then nothing if already in
  that section, else `move_to_end` and `moved`. `project_id` alone is refused ("Send project_id
  only with section_id, …"; `tests/test_api.py` matches that prefix).
- The MCP's `update_task` builds the body from pydantic-checked arguments (`_given` drops
  `None`), `fields` alone `as_sent`, and converts it strictly to `TaskChanges`.

## Tests that pin today's behaviour (to stay green untouched)

`tests/test_attachments.py` (uploads, the cap, partials, dedup), the task drops in
`tests/test_projects.py`, `test_board_view.py`, `test_list_view.py`, `test_editing.py` and
`test_group_folds.py`, `tests/test_api.py::test_patch_validation`,
`tests/test_mcp.py` (tool names, the rule's sentences), the smoke's step 13 (counts 21 tools).
