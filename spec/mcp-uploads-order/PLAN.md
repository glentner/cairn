# PLAN — File uploads and a task's place in its section, through the MCP and `/api/v1`

> **Status:** Draft for review · **Last updated:** 2026-12-04
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Backing detail is in
> [`research/`](research/). Every design element traces to a GOAL R-ID.

**This cycle amends an invariant:** AGENTS.md § 6 (Attachments), a human-gated section, gains
how an MCP upload is bounded (Q3, ruled). The maintainer sees it at merge.

## 1. Summary

Two shared functions, each called by every surface that makes the change. A task's place:
`write.place_task`, which takes the pair of neighbours `db.tasks.move` already takes; the web's
drop passes the page's pair through untouched, and `PATCH /api/v1/tasks/{id}` and the MCP's
`update_task` resolve `after_id` / `before_id` strictly into a pair first. An upload:
`routes/attachments.attach_file`, the tail of today's upload once the bytes sit in the store's
partials; the multipart path (web and `/api/v1`) streams into it as now, and the MCP's new
`upload_file` decodes its argument into it. Two phases: the place first, then uploads with the
whole gate.

## 2. Design

### A task's place (`src/cairn/web/api/write.py`, `src/cairn/db/tasks.py`)

- **`place_task(conn, me, who, task, project_id, section_id, above, below) -> None`**, inside
  the caller's write: `editing.require(PROJECT, TASK_ORDER)` on the project; a subtask →
  `Invalid("A subtask lives where its parent does.")`; `place` (before); `tasks.move_to_end`
  when neither neighbour is named, else `tasks.move(above=…, below=…)`; `moved` (the `position`
  row, `via_api` from `who`). It is today's web drop body, moved, plus the rule inside the
  write and the subtask refusal. `TASK_ORDER = "the order of its tasks"` joins `SUBTASKS` and
  `TASKS` in `routes/tasks.py`.
- **`tasks.section_order(conn, project_id, section_id) -> list[int]`**: the section's live,
  top-level task ids in manual order (completed ones included: they keep their place in the
  manual order whether shown or not). Plain SQL in `cairn.db.tasks`.
- **`_move(conn, me, who, task, changes)`** (rewritten; `change_task` calls it when any of
  `section_id`, `after_id`, `before_id` is given, and refuses `project_id` alone with "Send
  project_id only with section_id, after_id or before_id, to say where to move it."):
  1. a subtask → refused (first, as today); both `after_id` and `before_id` →
     `Invalid("Give after_id or before_id, not both.")`;
  2. `section_id` given and not null: a visible section, of `project_id` if that is given (else
     "That section isn't in that project.", as today), and its project is the project;
     `section_id: null` without `project_id` → "To take a task out of its section, send the
     project_id too." (as today);
  3. a neighbour named (`after_id` or `before_id` an id): it fixes the project and the section
     (Q7 as ruled, and its sub-note). It must not be the task itself, must be in SQLite's range
     (checked in Python, never bound), live, top-level and in a home the caller can see: in the
     project already fixed if there is one, else its only visible home, else
     `Invalid("That task is in several projects: send project_id to say which.")`. Anything
     else → `Invalid("That task isn't in that section.")`, hidden and missing alike (§ 1). With
     `section_id` given, the neighbour must be in that section, else the same sentence;
  4. no neighbour named and no project fixed: the task's only visible home, else
     `Invalid("This task is in several projects: send project_id to say which.")`;
  5. the project must be one of the task's visible homes, else "The task isn't in that
     project." (as today); the section, when nothing named one, is the task's own there;
  6. `editing.require(PROJECT, TASK_ORDER)` (as today, before the no-op test, so a non-editor
     is refused even for a place the task has);
  7. the wanted place: `rows = section_order(…)` less the task; `at` = 0 for `after_id: null`,
     the end for `before_id: null`, right after / right before the neighbour otherwise. The
     pair is (`rows[at-1]`, `rows[at]`), each `None` past an edge; **the end of a section is
     `(None, None)`**, so `place_task` takes `move_to_end`, exactly what `section_id` alone does
     today;
  8. a place it already has writes nothing: `section_id` alone into its own section (as today),
     or the order already `rows[:at] + [task] + rows[at:]` in that section;
  9. else `place_task`.
- **`schemas.TaskChanges`** gains `after_id: int | None | UNSET` and `before_id: int | None |
  UNSET`.

### The web's drop (`src/cairn/web/routes/tasks.py`)

`move_task` keeps every check it makes today, in the same order (the task, its home in the
posted project, the project, the rule on `db.read`, the posted section: 404, 404, 404, 403,
404), then calls `write.place_task` with the page's `above` and `below` untouched, in one write
(handler-local import, as `add_subtask`). `Invalid` (only a subtask's, Q10) → `_refuse`, 400,
nothing written. Every other drop leaves the same rows as base, byte for byte: pinned by
`verify/web_drops.sh` (a seeded walk of 600 drops, renumbers included, on base and head) and by
ten drops in `tests/test_task_place_tools.py`.

### Uploads (`src/cairn/web/routes/attachments.py`, `src/cairn/web/api/attachments.py`)

- **`attach_file(db, store, me, who, target, received, name) -> int`**: today's `keep()` and
  the `drop` in its `finally`, lifted out of `upload` unchanged (blob into place outside the
  write lock; inside it, `require_attach` again, `attachments.add_file`, the re-keep or
  `Refused(503)`). `upload` calls it in a worker thread, as it calls `keep` now.
- **`file_on(db, config, me, who, target, name, *, content_base64=None, text=None) ->
  schemas.Attachment`** in `api/attachments.py`, beside `link_on`: `target_or_404(live=True)`,
  then `require_attach`, both on `db.read`, **before the content is touched**; then the bytes:
  `text.encode("utf-8")`, or `content_base64` with ASCII whitespace removed and decoded strictly
  (`base64.b64decode(…, validate=True)`; else `Invalid("content_base64 isn't valid base64.")`);
  past `config.max_upload` → `too_large(cap)` (`Refused(413, "Files stop at 25 MB.")`) before
  any of it is written; `store.incoming(cap)`, one `write`, `finish` (aborted on any error);
  `attachments.clean_name(name, "Untitled")`; `attach_file`; the attachment's `shape`.
- **`Settings` reach a tool**: `Caller` gains `config` (from `request.app.state.config` in
  `authenticate`), read at the call, so a test that swaps the app's config is seen.

### The MCP (`src/cairn/web/mcp.py`)

- **`upload_file(name, task_id?, project_id?, content_base64?, text?)`**, `@tool` (adds, not
  destructive): `_target` ("Give exactly one of task_id or project_id.") and exactly one
  content ("Give exactly one of content_base64 or text."), then `attachments.file_on`. Its
  description: who may (a task's: whoever may change the task; a project's: its editors), what
  it answers (the attachment as `list_attachments` gives it), and the size: one request carries
  at most 4 MB, so a file of up to about 3 MB as base64; larger files go to `POST
  /api/v1/tasks/{id}/attachments` or `/projects/{id}/attachments` as multipart.
- `tool()` also turns `Refused` into a `ToolError` with its sentence.
- **`update_task`** gains `after_id` and `before_id`, `Raw` with a `MISSING` default (no `null`
  default in the schema; `as_sent=("fields", "after_id", "before_id")`), added to the body only
  when sent, so `null` reaches `TaskChanges` as null. Its description and `project_id`'s say how
  a place is named. `INSTRUCTIONS` gains a line for each item.

### Docs and the invariant

- `docs/mcp.md`: the `upload_file(name, task_id or project_id, content_base64 or text)` row and
  the `update_task(…, after_id?, before_id?, …)` signature, with a short paragraph on both.
- `docs/api.md`: `PATCH /tasks/{id}`'s `after_id` / `before_id` paragraph (replacing the end of
  the `section_id` sentence); under Uploads, a line that the MCP's `upload_file` is the same
  upload for files under about 3 MB.
- `AGENTS.md` § 6, the uploads bullet gains: "An upload through the MCP (`upload_file`) can't
  stream: the MCP transport reads its one request whole, bounded at 4 MiB before Cairn sees it;
  the rule is asked before its bytes are decoded, and their size is checked against the cap
  before any of them is written."
- `tests/browser/smoke.py` step 13 counts 22 tools.

### Design fit

- **Seams:** `src/cairn/web/api/write.py` (the actions every surface shares) and
  `src/cairn/web/routes/attachments.py` (the upload pipeline the web and `/api/v1` share).
- **Adds:** no new concept. A place named by one neighbour, or `null` for an edge, is the one
  `update_section` already uses; `before_id` is its mirror.
- **Cost:** about +150 production lines: `_move` and `place_task` ~70 (net of today's `_move`
  and the web route's inline move), `section_order` 8, `file_on` ~30, `upload_file` and
  `update_task`'s arguments ~40, schema and `Caller` 4; `attach_file` moves, net 0.
- **Case analyses:** `_move` grows from (section given / null) to (section / neighbour / edge);
  the by-construction alternative, a `move_task` tool of its own, was ruled out (Q5). The pair
  passed to `place_task` is the one representation every surface meets.
- **Deleted:** the web route's inline move and log (one function remains), `upload`'s nested
  `keep`.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1 | `file_on` → `attach_file` (the multipart path's own tail); `upload_file` |
| R2 | `_target` and the content check; `target_or_404`, `require_attach` before decoding; strict base64; `too_large` before `incoming`; one write, rolled back; the partial aborted or dropped |
| R3 | the SDK's 4 MiB limit, unchanged; the description, the instructions, `docs/mcp.md` |
| R4 | `_move` steps 2–9 → `place_task`; `TaskChanges.after_id/before_id`; `update_task`'s arguments |
| R5 | `live_task_or_404`; `_move`'s refusals; the rule in step 6; one write, rolled back |
| R6 | `move_task` → `place_task` with the page's pair; `upload` → `attach_file`; the subtask refusal |
| R7 | descriptions, annotations, `INSTRUCTIONS`; `docs/mcp.md`, `docs/api.md`, AGENTS.md § 6 |

## 3. Invariant gate (AGENTS.md constitution check)

Walked from the GOAL before research, and again on this design.

- **§ 1 Visibility.** Path ids through `live_task_or_404` and `target_or_404` (404). Body ids:
  a neighbour that is hidden answers exactly as a missing one ("That task isn't in that
  section."); only homes the caller can see count, for the task and the neighbour, so neither
  "several projects" refusal can tell of a hidden one. A neighbour id past SQLite's range is
  that same 400, checked before any bind.
- **§ 2 Editing and activity.** `place_task` asks the rule inside its write before changing
  anything; `attach_file` asks it inside its write too (as today). Both log in the same
  transaction, `via_api` from the surface. No new unsafe route (`PATCH /tasks/{id}` and the
  upload routes are already in the walk).
- **§ 6 Attachments.** Type from the bytes (`Incoming` sniffs, as for multipart); nothing on disk
  named from input (the name is display only); the cap checked before a byte is written. The
  streaming bullet is amended (deviation 2).
- **§ 7 The MCP.** Both changes go through the functions `/api/v1` uses; `upload_file` is
  annotated `destructiveHint: false`; `update_task` stays destructive.
- **§ Conventions.** Docs in the same commit as the tools and routes; no spec ids in code; ids
  from request text are already ints in a JSON body.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| 1. The rule is asked twice on two paths: the web's drop asks it on `db.read` before its section 404 (today's order of answers) and `place_task` asks it again inside the write; `_move` asks it before its no-op test (a non-editor is refused even for a place the task has, as today) and `place_task` again. One indexed query each. | `place_task` asks it itself, inside the write, so no caller can move a task without it (§ 2); each caller's earlier ask keeps today's order of answers. | Callers asking and `place_task` not: a future caller could skip it. Dropping the web's early ask: a non-editor's drop on a bad section would answer 404 where it answers 403 today (R6). |
| 2. AGENTS.md § 6 amended (ruled, Q3): an MCP upload is not streamed; it is read whole by the transport (≤ 4 MiB) and decoded in memory, after the rule and before the cap check and any write. | Base64 in a JSON-RPC argument can't stream; the transport reads it before Cairn runs. | Raising the limit or streaming (ruled out, Q2); refusing MCP uploads (the order). |
| 3. `Caller` carries the app's `Settings`. | A tool needs the files directory and the cap, which live on the app. | A module-level settings read: a test's or an operator's config would not be the app's. |

## 4. Rabbit holes (resolved)

- The web's forgiving drop through a strict shared function (the prior cycle's F1) → the shared
  function takes the forgiving pair itself; strictness lives in the API's resolver
  ([`research/01-surfaces.md`](research/01-surfaces.md)). A seeded 600-drop walk compares base
  and head byte for byte (`verify/web_drops.sh`; on base against itself: 1,051 lines alike,
  seven renumbers).
- "The end" of a section → `(None, None)`, `move_to_end`, so `before_id: null` and `section_id`
  alone land identically, and identically to today (01).
- Rule before content for uploads → `file_on` asks both checks before decoding (01).
- The transport's 413 → plain text from the SDK before Cairn; documented, not wrapped (Q2).
- **Adversarial pass** (appetite small; the planner, on GOAL and this design, against the
  drafted tests). Found and folded: a neighbour id past SQLite's range (a 500 or a 404 if
  bound; now the 400, tested); a refused place with a title in the same request (one write:
  nothing kept, tested); a hidden home must not make a task "several projects" (tested with an
  assignee who sees one home); `section_id` alone must keep `move_to_end`, not the pair's
  midpoint (tested: lands after every row, as today); the web's subtask refusal must answer 400
  text, not a 500 (tested); base64 wrapped at 76 columns is accepted (tested); the rule before
  the bytes (a non-editor's bad base64 gets the rule's sentence; a hidden target's, "not
  found"); a drop pin chosen on a tie of positions was unstable and was replaced.
- Open after the pass (decided at build by measurement, tested both ways): whether `after_id`
  sent as a digit string is a number on both surfaces. `update_task` converts strictly, as
  today; the build checks what Litestar's body decoding does and makes the MCP match it.

## 5. Risks & open questions

- FastMCP runs these sync tools as it runs the others; a 3 MB decode and an fsync hold the call
  for milliseconds, as a write already does.
- The 413 past 4 MiB is the SDK's plain text, not `{"error": …}`; a client sees an HTTP error,
  not a tool error. Documented in the tool's description and `docs/mcp.md`.
- A task's manual order counts completed tasks: `after_id: null` puts it before a completed one
  the caller's view may hide. That is the order the list keeps; the docs say so.

## 6. Verification strategy

- Parity tests through both surfaces (`surface` fixture): `tests/test_task_place_tools.py`
  (drafted at plan, 61 cases; dry-run on 21fbf37: 47 red, each for the missing argument, field,
  function or refusal; 14 green, each pinning today's behaviour: the ten web drops, and
  `section_id` alone and `project_id` alone on both surfaces). The drafts wait in the worktree's
  `.local/mcp-uploads-order/drafts/` until their phase.
- `tests/test_upload_tools.py` (drafted at plan, 20 cases; dry-run on 21fbf37: 19 red on
  "Unknown tool" or the missing function; 1 green: the transport's 413, which pins R3).
- The web, unchanged: `verify/web_drops.sh` (the seeded walk, base against head) and the
  existing drop and upload tests untouched.
- `tests/test_mcp.py::TOOLS` gains `upload_file`; the smoke's step 13 counts 22.
- What no gate sees: a model reading the tool list. A person reads `upload_file`'s and
  `update_task`'s descriptions once, in P2's body.

---

*Backing research: [`research/00-digest.md`](research/00-digest.md).*
