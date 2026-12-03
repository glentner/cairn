# Research 02 — `/api/v1` and the MCP for task dependencies

Scope: R3, R4, R7, R8 (and R6's "API/MCP unchanged") on the API and MCP side. Paths are
repo-relative; line numbers are at the worktree's base (0c56a04). `main` has since moved one
commit (#21, site identity), which touches none of the files below. No branch in flight
(`refactor/list-region-refresh`, `feature/list-wide-columns`, `feature/milestones`) touches them
either.

## Recommendations

1. **`get_task`.** Add `blocked_by: list[Dependency] = []` and `blocking: list[Dependency] = []`
   to `schemas.TaskDetail` (`src/cairn/web/api/schemas.py:222`), with a new
   `class Dependency(Struct): id, title, completed`. Fill them in `shape.task_detail`
   (`src/cairn/web/api/shape.py:131`) only, never in `shape.task`/`task_list`: that keeps them
   out of `list_tasks` and `my_tasks` (non-goal) and puts them in every answer that already
   returns a task in full (PATCH, homes, comments delete, every MCP write via `_detail`).
2. **One read, both directions:** a `cairn.db.dependencies` function the pane shares, one
   statement: `… JOIN task t ON t.id = d.<other end> WHERE d.<this end> = :task AND
   t.deleted_at IS NULL AND {visibility.TASK_VISIBLE}`, the two directions `UNION ALL`ed with a
   side column. `TASK_VISIBLE` (`src/cairn/db/visibility.py:28`) is written for alias `t` and
   `:me`. The subject task is already checked live and visible by `read.task_for`
   (`read.py:187`), so only the other end needs the filter. Order by id, like subtasks
   (`src/cairn/db/tasks.py:276`), unless the pane picks another order: then use the pane's.
3. **Endpoints**, in the homes pattern:
   - `POST /tasks/{id}/blocked-by` with body `{"blocked_by": <task id>}`
     (`schemas.NewDependency(Struct, forbid_unknown_fields=True)`). It answers **201** with the
     blocked task in full, the duplicate add included (precedent: `POST /projects/{id}/fields`
     answers 201 when it changes nothing).
   - `DELETE /tasks/{id}/blocked-by/{blocker_id}`. It answers **200** with the blocked task in
     full (`delete` defaults to 200, `src/cairn/web/http.py:71`).
   - The action functions `write.add_dependency(db, me, who, task, blocker_id)` and
     `write.remove_dependency(…)` hold the order of checks, and the MCP calls the same two:
     (a) the path task: `live_task_or_404`, so 404;
     (b) `editing.require(conn, me, task_id, Action.TASK, "what this task waits on")`, so 403
     with "Only the assignee, the owning team and the project's editors can change what this
     task waits on.";
     (c) the body or path blocker: `read.live_task_or_404(conn, me, blocker_id)`, so 404 for a
     missing, invisible or trashed blocker (§ Invariants 1, ids inside a request);
     (d) a task naming itself: 400;
     (e) a cycle: **400** via `tasks.Invalid`, not 409.
     Asking (b) before (c) is what `add_home` does (`write.py:395–399`), and a 403 about a task
     the caller sees leaks nothing about the blocker.
   - Why 400: 400 is the house answer for "a change that can't be taken". `remove_home`'s "A task
     needs at least one project" is the same kind of state conflict and answers 400. 409 is
     reserved for `fields.Taken`, which carries a `field_id` (`src/cairn/web/api/__init__.py`
     docstring and `taken`). `Invalid` reaches the MCP as its sentence with no new code
     (`mcp.py` `tool.run`).
4. **The cycle walk must run over every stored row, trashed and invisible ends included.** Only
   the refusal is limited to the two chosen tasks. If the walk skipped trashed tasks, then with
   A blocked by B, B blocked by C and B in the trash, adding "C blocked by A" would pass, and
   restoring B (R4: "gets its dependencies back") would bring back a cycle. Tasks are never
   hard-deleted (no `DELETE FROM task` anywhere in `src/`), so the stored graph stays acyclic
   only if every insert is checked against all of it. GOAL accepts the residual signal: the
   refusal reveals that some path exists.
5. **A self-dependency gets its own sentence** ("A task can't wait on itself."). R3's sentence
   ("the chosen task already waits on this one") reads oddly when both are the same task. The
   plan should state this, since R3 says "directly".
6. **Removing a dependency that isn't there**, when both tasks are visible and the caller has the
   rights: recommend a no-op 200 with no activity row. It mirrors R3's duplicate add, a
   double-clicked web control redraws quietly, and the MCP tool can honestly carry
   `idempotentHint`. The precedent the other way is `remove_home`'s 404 for a project that isn't
   a home (`write.py:412–414`). The plan must pick one, state it, and test it.
7. **Activity (R7):** one `activity.task(conn, who, A, <field>, None, {"task": B})` on add and
   `({"task": B}, None)` on remove, inside the action's `db.write()`. This mirrors homes'
   `{"project": id}` (`write.py:405`, `:420`). Write it only when a row actually changed, as
   `add_home` does with `if tasks.add_home(…)` (`activity.record` also skips `before == after`).
   `via_api` comes from `Actor` (`mcp.py` `Caller.who`, `http.actor`). No API route reads
   history, so R4's "history" clause is web-only (research 01/03).
8. **MCP tools:** `add_dependency(task_id, blocked_by)` and `remove_dependency(task_id,
   blocked_by)`, both returning `_detail` (the task as `get_task` gives it, like `update_task`
   and `complete_task`).
   - Annotations: `@tool(idempotent=True, as_sent=True)` for add, which gives
     `destructiveHint: False, idempotentHint: True`, exactly `add_field_to_project`'s.
     `@tool(destructive=True, idempotent=True, as_sent=True)` for remove: it is the MCP's first
     tool that takes something away, and `update_task` is the only other destructive one.
   - `as_sent`: follow `add_field_to_project` (`mcp.py:671–683`). `path_id(task_id,
     "task_id")`, then `convert(sent(path=("task_id",)), schemas.NewDependency)` for add, and
     `path_id` for both ids on remove, so `true`, `null` or `"x"` are refused in the route's
     words.
   - Avoid `link`/`blocker` names that collide. `blocked_by` matches the `get_task` key and the
     API body key.
   - Extend `INSTRUCTIONS` (`mcp.py:75–112`): one model line ("a task can wait on other tasks:
     get_task's blocked_by and blocking") and one "Changing" line (it is the task's content).
     Also extend `get_task`'s docstring (`mcp.py:365`).
9. **Docs:** see Evidence § 5.

## Evidence

**1. Read shape.** `GET /tasks/{id}` → `read.one_task` → `task_for`
(`src/cairn/web/api/read.py:182–190`) → `shape.task_detail`, which builds `TaskDetail` with
`subtasks`, `people` and `comments` as extra kwargs to `shape.task` (`shape.py:131–166`).
`schemas.Task` (`schemas.py:170`) is the list shape. `TaskDetail(Task)` (`:222`) adds the three
lists with `= []` defaults. MCP `get_task` = `_detail` = `read.task_for` + attachments
(`mcp.py:364–371`, `:686`). No test pins `TaskDetail`'s key set; `tests/test_mcp.py:333–340`
checks individual keys.

**2. Write routing.** All `/api/v1` writes are in `src/cairn/web/api/write.py`, as an action
function plus a thin route, listed in `ROUTES` (`:555`). Homes are `POST
/tasks/{task_id:int}/homes` with `JSONBody[schemas.NewHome]`, answering `TaskDetail` (`:445`),
and `DELETE /tasks/{task_id:int}/homes/{project_id:int}`, answering `TaskDetail` (`:454`).
Litestar's `post` defaults to 201; `http.delete` is 200. Bodies are `forbid_unknown_fields`
Structs (`schemas.py:62`). Errors (`src/cairn/web/api/__init__.py`):
- `ClientException`: 400 for a malformed body.
- `Invalid`: 400.
- `Taken`: 409 with `field_id`.
- `PermissionDeniedException` from `editing.require` (`src/cairn/db/editing.py:237`): 403
  `{"error": sentence}`.
- 404 for anything invisible.

The wording table is at `editing.py:68–90`. People have web routes only
(`src/cairn/web/routes/tasks.py:763`, `:782`), with no API or MCP counterpart. Their pattern of
`require` before parsing the form is what the route walk needs (§ 4).

**3. MCP.** Tools are declared with `@tool(read_only=…, destructive=…, idempotent=…,
as_sent=…)` (`mcp.py:213–250`):
- `read_only=True` sets `readOnlyHint`; otherwise `destructiveHint` is set to the flag.
- `idempotent` adds `idempotentHint`.
- Errors become `ToolError`: `NotFoundException` → "not found",
  `PermissionDeniedException` → its sentence, `Invalid` and `msgspec.ValidationError` → the
  reason.

There are no homes or people tools. The comparable tools are `add_link` (plain `@tool`) and
`add_field_to_project` (`idempotent=True, as_sent=True`, `:671`).

Tests that pin tools:
- `tests/test_mcp.py:30–47`: the `TOOLS` set, matched exactly against `list_tools` at `:196`.
  Both new names must join it.
- `test_reads`' "not found" list (`:354–366`): add both tools with a hidden task, as either end.
- `test_refusals_carry_the_rule` (`:448–518`): add both, with the 403 sentence.
- `test_the_route_walk_leaves_mcp_to_this_file` (`:536`): MCP writes are walked in this file,
  not in `test_editing.py`.
- `tests/test_field_tools.py:1151–1157` and `:1591–1596` pin annotations for the field tools
  only. A new test should pin the two new tools' hints the same way.

Pending work: `test/mcp-limit-literal-coverage` (2 commits, spec files only so far). Its plan
deletes two limit tests and the `limits` import from `tests/test_mcp.py` and touches no
`src/`. It edits different hunks from the `TOOLS` set and the read/refusal tests, so a textual
merge should be clean whichever lands first.

**4. Route walk** (`tests/test_editing.py:756–885`). It visits every Litestar handler with an
unsafe method that is not in `ALLOWED` (`:712`) or admin-guarded. For each, it substitutes path
params from `values` (it fails if one is missing) and sends one request as Bo:
- web routes get `browser.post(url, form, htmx=True)`;
- API routes get `bodies[key]` (it fails if the key is missing).

Then it asserts that `can_edit` was asked from the handler's thread, and that the answer was
403 with no change: the `iterdump` snapshot and `PRAGMA data_version` are both unchanged.
`ANYONE_WHO_SEES` routes must succeed instead. Joining the walk takes:
- `values["blocker_id"] = w.owned`;
- `bodies[("POST", "/api/v1/tasks/{task_id:int}/blocked-by")] = {"blocked_by": w.owned}`;
- `bodies[("DELETE", …/blocked-by/{blocker_id:int})] = None`;
- a form key for the web add (e.g. `"blocker": str(w.owned)`);
- a seeded dependency (stray blocked by owned) in the setup, so the remove routes refuse a real
  row;
- `assert … in checked` lines for the new paths.

`w.stray` is the task Bo may not edit (`:73`, `:777`). The web routes must call
`editing.require` before they parse or 404 the blocker, or the walk sees a 400 or 404.

**5. Docs.**
- `docs/api.md` → Routes table (`:68–103`): entry style is ``| `POST /tasks/{id}/homes` | Add it
  to another project: `{project_id, section_id?}` (201; project editors). |``.
  - Add two rows after the homes rows, e.g. "Say what it waits on: `{blocked_by}` (201; who may
    change the task; adding one that exists changes nothing; 400 if it would wait on itself)".
  - Amend `GET /tasks/{id}` (`:85`, "with subtasks, people and comments").
  - Add a sentence after the "A task carries …" paragraph (`:105`) describing
    `blocked_by`/`blocking` (`{id, title, completed}`; only tasks you can see, never trashed
    ones).
  - Amend "What you can change" → task content (`:47`).
- `docs/mcp.md` → Tools table (`:57–74`): entry style is ``| `add_field_to_project(project_id,
  field_id)` | Show a field … ; one it already shows changes nothing. Returns the project's
  fields. |``.
  - Add two rows.
  - Amend `get_task`'s row (`:62`).
  - Amend Rights → Changing (`:125`).
- `docs/architecture.md`'s module map gets `cairn.db.dependencies` (Conventions).

**6. R6, unchanged.** Completion goes through `write.change_task`'s `completed` branch
(`write.py:100–110`, `editing.require … "whether this task is done"`) from:
- `PATCH /tasks/{id}`;
- MCP `update_task(completed=…)` (`mcp.py:525`);
- MCP `complete_task` (`mcp.py:598`).

None of these needs a change. They answer `TaskDetail`, which will now carry the two lists
(harmless, additive). `list_tasks`, `my_tasks` and `search` return `schemas.Task` or search
results and must not gain the fields. Leaving the lists out of `shape.task` is what guarantees
that.
