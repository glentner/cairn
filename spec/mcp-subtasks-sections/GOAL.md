# GOAL — Subtasks and sections through the MCP and `/api/v1`

> **Origin spec.** The *what* and *why*, the locked contract review grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md), written at the plan step.

- **slug:** mcp-subtasks-sections
- **kind:** feature
- **appetite:** small · *item 1's creating half and item 2 of `issues/mcp-parity.md`, set by
  the foreman; reparenting was split out at the gate (Clarifications, 2026-12-03). The cycle
  touches a high-blast-radius path (`src/cairn/web/mcp.py`), so its plan runs research.*

## Problem

A caller loaded a whole plan into a project over the MCP on 2026-12-03 and could not make a
subtask or a section with it: a person finished those in the browser, or they stayed undone (a
checklist went into a task's notes as `- [ ]` lines). The web makes a subtask, and creates,
renames, moves and deletes a section; `/api/v1` creates a section and nothing else; the MCP
does none of it.

Measured on `origin/main` (4649a84) by `.local/mcp-subtasks-sections/probe.py` (a fresh
database, the app in process, one project editor signed in to the web and holding a key):

| Change | Web | `/api/v1` | MCP |
|---|---|---|---|
| Add a subtask | `POST /t/{id}/subtasks`: 204, made | `parent_id` on `POST /projects/{id}/tasks`: 400 unknown field; `POST /tasks/{id}/subtasks`: 404 | `create_task(parent_id=…)`: unexpected argument |
| Put a task under another, or take it out | no control | `parent_id` on `PATCH /tasks/{id}`: 400 unknown field | `update_task(parent_id=…)`: unexpected argument |
| Create a section | at the end: 200 | at the end: 201, logged through the API; `after_id`: 400 unknown field | no tool |
| Rename a section | 204 | `PATCH /sections/{id}`: 404 | no tool |
| Move a section | 204 | `POST /sections/{id}/move`: 404 | no tool |
| Delete a section | 200, its tasks kept | `DELETE /sections/{id}`: 404 | no tool |

The MCP has 18 tools, none naming a section; neither `create_task` nor `update_task` takes
`parent_id`.

Confirmation reads beside the probe:

- **Each web change is written inline in its route** (`routes/projects.py`: `create_section`,
  `rename_section`, `move_section`, `delete_section`; `routes/tasks.py`: `add_subtask`), and
  the API's `write.add_section` is a second copy of the first. The two already disagree: a blank
  name is ignored on the web and refused by the API (400, "A section needs a name."), and a
  200-character name is cut to 120 on the web and stored whole by the API. Both pre-factory
  (`2df2c08`, "Scoped editing (B19) and the activity log").
- **No surface can reparent a task.** The web makes a subtask only by creating it under its
  parent, and `subtask-rows` kept reparenting, promoting and demoting out of the list
  (its Non-goals). A subtask lives where its parent does: it is made with a copy of its parent's
  homes, kept in step as the parent gains or loses one (`cairn.db.tasks`), and every API route
  that changes a home refuses a subtask ("A subtask lives where its parent does.").
- **The rights the web asks:** adding a subtask is a change to the parent's content
  (`Action.TASK`, "this task's subtasks"), which a subtask inherits up its parents
  (`cairn.db.editing`); every section change is project structure (`Action.PROJECT`, "its
  sections"). Nesting has no depth limit on the web.
- **A section's delete** moves its tasks, in order, to the end of the project's "no section"
  group, strips it from everyone's folds (`views.forget_section`), and logs one row on the
  project, the section and its name before, nothing after (`sections.delete`,
  `routes/projects.py`). A move logs the project's section order before and after.
- **History:** a task's history draws "added the subtask …" from a `subtask` row and reads its
  `after` (`web/history.py`); a row that takes a subtask away (`after` null) has no wording yet,
  and nothing logs a task's own parent.

Where the gap came from: pre-factory. The MCP was built to a first set of tools (`c44631c`, "An
MCP service at /mcp, in-process"), and the API's writes with B19 (`2df2c08`); neither carried a
spec, and the web grew past both.

## Outcome / vision

A model or a program with a key can lay out a project's sections and its subtasks in the calls a
bulk load makes, with exactly its owner's rights, leaving the history a person in the browser
would leave, marked as made through the API.

Each change is made in one place. The web route, the `/api/v1` route and the MCP tool call the
same function for it, which asks the rule, changes the data and logs it; a surface only reads
its own request and draws its own answer. Today's inline web code and the API's copy of section
create become that one function, not a third copy beside them. Reparenting has no web control,
so it waits for the cycle that takes homes (Non-goals).

This cycle draws no control on the web.

## Acceptance criteria (the contract)

"The caller" is the key's owner. "Through the API" means the history marks the change as made
through the API (`via_api`). Each new MCP tool has a `/api/v1` route that does the same thing
with the same rights and answers, and each criterion holds for both. "Nothing changes" means
nothing is written and nothing is logged.

**Subtasks**

- **R1** — WHEN the caller creates a task with a parent (the MCP's `create_task` with
  `parent_id`; the API's route for it, Q1), Cairn SHALL make it a subtask of that task, living in
  each of its parent's homes as one the web adds does, set each other part given as `create_task`
  sets it, and answer with the new task as `get_task` gives it. Its history SHALL hold its
  creation and its parent's "added the subtask", both through the API.
- **R2** — IF the parent is missing, can't be seen or is in the trash, THEN creating SHALL answer
  "not found". IF the caller may not change the parent's subtasks, or may not set a part given
  (Q2), THEN it SHALL answer 403 with the rule's sentence. IF the request also names a project or
  a section, THEN it SHALL answer 400 with the reason (a subtask lives where its parent does). In
  each case nothing changes.

**Sections**

- **R3** — WHEN one of a project's editors creates a section (`create_section`; `POST
  /api/v1/projects/{id}/sections`), Cairn SHALL add it at the end, or right after a section of
  the same project the caller names, or first (Q5), log it on the project as the web logs a new
  section, through the API, and answer as Q6 says. A request without a place SHALL behave exactly
  as `POST` does today.
- **R4** — WHEN one of a project's editors renames or moves a section (`update_section`; `PATCH
  /api/v1/sections/{id}`, Q5), Cairn SHALL change what is given and log it on the project as the
  web logs a rename and a new order, through the API. A name or place it already has changes
  nothing.
- **R5** — WHEN one of a project's editors deletes a section (`delete_section`; `DELETE
  /api/v1/sections/{id}`), Cairn SHALL do what the web's delete does: its tasks move, in their
  order, to the end of the project's tasks in no section, no one's folds keep it, and the
  project's history shows it deleted, through the API (Q8). It SHALL answer as Q6 says.
- **R6** — IF the section or the project can't be seen or doesn't exist, THEN the change SHALL
  answer "not found". IF the caller can see it but isn't one of its editors, THEN 403 with "Only
  this project's editors can change its sections.". IF the name is blank or longer than 120
  characters, or the place named isn't another section of the same project, THEN 400 with the
  reason (Q7). In each case nothing changes. `POST /api/v1/projects/{id}/sections` SHALL refuse
  a name over 120 characters too, which today it stores whole.

**Both**

- **R7** — Each web control for these changes (the pane's and the list's "Add subtask…", a
  section's name, drag, delete and the "Add section" row) SHALL behave exactly as it does today,
  a blank name doing nothing and a long one cut to 120 characters included, and SHALL make its
  change through the same function as its `/api/v1` route and MCP tool.
- **R8** — The MCP's tool list SHALL describe each new tool and argument well enough to use it
  without the docs: what it takes, who may call it, what it answers. `create_section` SHALL be
  annotated as changing data but not destructive, `update_section` and `delete_section` as
  destructive, and the server's instructions SHALL say how a subtask is made and how sections are
  made, renamed, moved and deleted. `docs/mcp.md` and `docs/api.md` SHALL describe every new
  tool, route and argument.

## Non-goals (no-gos)

- **Reparenting, on any surface: a later cycle, "reparent + homes".** Putting a task under
  another parent or taking it out of one (`parent_id` on `update_task` and `PATCH
  /api/v1/tasks/{id}`) leaves this cycle (ruled 2026-12-03, below): no surface has it today, and
  its rules for homes belong with item 6 (homes). What shaping found, for that cycle to start
  from:
  - *Homes* (shaping's Q3). A subtask lives where its parent does, so a reparented task, and
    everything beneath it, would join its new parent's projects and leave its others; taken out
    of a parent, it keeps its projects. Options weighed: (a) homes follow the parent, the move
    needing `Action.TASK` on the task, its old parent and its new one, plus `Action.PROJECT`
    ("its tasks") on each project joined or left, a hidden project counting as not edited
    (shaping's recommendation); (b) only between tasks with the same homes, so no home ever
    changes; (c) split out, which the gate took.
  - *Depth and loops* (shaping's Q4). The web nests without a depth limit; a move under the task
    itself or anything beneath it must be refused, since a loop has no top-level task to be seen
    through (and the rights walk up a task's parents would not end). Recommended: no depth limit,
    loops refused (400); the alternative weighed was a four-level cap matching the list's indent.
  - *History.* `web/history.py` draws a `subtask` row from its `after` and would raise on one
    that takes a subtask away (`after` null); nothing logs a task's own parent yet. This cycle
    writes neither row, so the guard moves with reparenting.
- **Reparenting on the web.** No drag, menu or pane control; `subtask-rows`' non-goal stands.
- **The rest of `issues/mcp-parity.md`:** file uploads, a task's place within a section, creating
  and updating projects, homes, people on a task, project settings, field and team edits,
  trash and cleanup, and the compact answer for writes. Each is a later cycle's.
- **A compact answer.** These writes answer in today's shapes (Q6); a later cycle offers a
  compact one, and nothing here shapes it.
- **Ordering subtasks.** A parent's subtasks stay in the order they were made.
- **The milestone marker** and its look.
- **New rights.** Every refusal is one the web's rule (B19) already makes.

## Clarifications

- **The maintainer's order (2026-12-03, a signed directive to the foreman).** For each item, an
  MCP tool and a `/api/v1` route to match, under the same rights rule the web uses, logged in
  the activity history as made through the API; `docs/mcp.md` and `docs/api.md` updated.
  Subtasks: `parent_id` on `create_task`, and moving a task under another parent or out of one on
  `update_task`. Sections: create (at the end, or after a given section), rename, move, delete;
  the web already has all four, REST has create only.
- **The foreman's brief (2026-12-03).** This cycle takes items 1 and 2 of
  `issues/mcp-parity.md` only, appetite small; the MCP tool and the REST route call the same
  function the web route calls (one construction, in one place). A later cycle adds a compact
  answer for writes: not designed here, and not made harder.
- **The foreman's rulings (2026-12-03).**
  - *Size: split.* Reparenting on `update_task` (shaping's R3, R4 and the reparenting part of
    its R11) leaves this cycle for a later "reparent + homes" cycle with item 6; its analysis is
    kept under Non-goals. This cycle takes creating a subtask, and sections. R-IDs renumbered.
  - *Research: run it.* `AGENTS.md`'s high-blast-radius rule governs over the brief's "skip
    research": a lean pass over what the plan needs from `mcp.py`, `api/write.py`, the section
    routes and the history.
  - Q1, Q2, Q5, Q6, Q7 and Q8: **(a)**, as recommended. Q3 and Q4: moot here; they go with the
    reparenting cycle.
  - *The history guard* for a `subtask` row with no `after` stays only if this cycle can write
    one; it can't, so it moves with reparenting.
  - *The web quirk* (a subtask added under a task in the trash): probed once, real; filed as
    `issues/subtask-under-trashed-parent.md` with a ROADMAP entry, not fixed here.

Shaping's questions, as asked and ruled:

- **Q1 (2026-12-03): How a subtask is created through the API.**
  **Ruled (a), by the foreman, 2026-12-03.**
  - **(a) Ruled.** The MCP's `create_task` takes `parent_id`, and exactly one of
    `project_id` or `parent_id` (as `add_link` takes a task or a project). The API's route is
    `POST /api/v1/tasks/{id}/subtasks` (201), the web's path under `/api/v1`, with
    `create_task`'s body less `section_id`. A subtask's project and section come from its parent
    alone, so the request names neither.
  - **(b)** `POST /api/v1/projects/{id}/tasks` takes `parent_id`, and the project in the path
    must be one of the parent's homes. One route, but its path then names a project the subtask
    doesn't choose, and the MCP's `project_id` stays required for nothing.
- **Q2 (2026-12-03): The rights for the other parts of a new subtask.**
  **Ruled (a), by the foreman, 2026-12-03.**
  - **(a) Ruled.** Making it needs what the web asks, the right to change the parent's
    subtasks. Each other part given needs what changing it on the new subtask would
    (`require_changes`): content (notes, dates, milestone) is covered, since a subtask inherits
    its parent's; an assignee or a team needs one of its projects' editors. A part refused
    refuses the whole request.
  - **(b)** The parent's right covers every part. Simpler, but a parent's assignee could then
    assign the new subtask, which no update would let them do.
- **Q3 (2026-12-03): What moving a task under another parent does to its homes, and who may.**
  The web has no reparenting to match, so this composes rules it has.
  **Moot here (2026-12-03): it goes with the reparenting cycle; see Non-goals.**
  - **(a) Recommended at shaping. Homes follow the parent.** Under a new parent, the task and
    everything beneath it live exactly where the parent does: they join the parent's projects (in the
    parent's section) and leave the others, as a subtask always has. Taken out of a parent, a
    task keeps the projects it is in. The move needs the right to change the task, its old
    parent's subtasks and its new parent's (`Action.TASK`, as the web asks to add a subtask),
    and, for each project it joins or leaves, to change that project's tasks (`Action.PROJECT`,
    as adding or removing a home asks). A project the caller can't see counts as one they don't
    edit, so a task with a hidden home can't be moved under a parent by them (403, the sentence
    naming no project).
  - **(b) Same homes only.** A task may move under a parent only when they live in exactly the
    same projects; anything else is refused (400) with a reason that says to change its homes
    first. Rights: the three `Action.TASK` checks. No home ever changes, but a model would have
    to fix homes first, and the MCP can't change homes until item 6.
  - **(c) Out of this cycle.** Reparenting goes to its own cycle with item 6 (homes); this one
    takes creating subtasks and sections only.
- **Q4 (2026-12-03): Depth and loops.**
  **Moot here (2026-12-03): it goes with the reparenting cycle; see Non-goals.**
  - **(a) Recommended at shaping.** No depth limit, as the web nests without one; a move that would put a
    task under itself or anything beneath it is refused (400), since a loop has no top-level
    task to be seen through.
  - **(b)** A depth cap (four levels, the list's indent cap). Nothing on the web enforces one, so
    a web-made tree could be deeper than the API allows.
- **Q5 (2026-12-03): Section tools, routes and how a place is named.**
  **Ruled (a), by the foreman, 2026-12-03.**
  - **(a) Ruled.** Three tools in the MCP's `verb_noun` style beside `update_task`:
    `create_section(project_id, name, after_id?)`, `update_section(section_id, name?,
    after_id?)` (rename, move, or both), `delete_section(section_id)`. Routes: `POST
    /projects/{id}/sections` (gains `after_id`), `PATCH /sections/{id}`, `DELETE
    /sections/{id}`. A place is one neighbour: `after_id` a section of the same project puts it
    right after that one, `null` puts it first, and left out puts a new section at the end and
    leaves a renamed one where it is. A section named as its own neighbour, or one of another
    project, is refused (400, "That section isn't in this project.", as `create_task` says of a
    section), not ignored as a stray drop is on the web.
  - **(b)** Four tools and the web's verbs: `rename_section`, `move_section(section_id, above?,
    below?)` with `POST /sections/{id}/move`. Closer to the web's drag, which sends both
    neighbours; a model has two ids to agree, and a fourth tool to learn.
- **Q6 (2026-12-03): What a section change answers.**
  **Ruled (a), by the foreman, 2026-12-03.**
  - **(a) Ruled.** Create and update answer the section, `{id, name}`, as `POST` does
    today (201 and 200); delete answers its project as `GET /projects/{id}` gives it, with the
    sections left in order, as `DELETE /comments/{id}` answers the comment's task. A caller who
    moved a section reads the order from `list_projects` or `GET /projects/{id}`.
  - **(b)** Every section change answers the project, so the new order shows after a move; a
    created section's id then has to be picked out of the list, where names may repeat. `POST`'s
    answer would change.
- **Q7 (2026-12-03): A blank or long section name.**
  **Ruled (a), by the foreman, 2026-12-03.**
  - **(a) Ruled.** The API and the MCP refuse a blank name (as `POST` does today) and one
    over 120 characters, after folding spaces, with the reason (400, "Section names stop at 120
    characters."); `POST` stops storing long names whole. The web keeps its forgiving form (a
    blank name does nothing, a long one is cut) by cleaning its form before it calls the shared
    function, so no template changes.
  - **(b)** The API cuts a long name to 120, as the web does. Nothing is refused, but the caller
    is never told the name it sent isn't the one stored.
  - **(c)** The web refuses too, with a toast. One rule on every surface, but it changes the web,
    and the "Add section" row lives in `list.html`, which another cycle is changing.
- **Q8 (2026-12-03): What deleting a section does with its tasks.**
  **Ruled (a), by the foreman, 2026-12-03.**
  - **(a) Ruled. As the web does.** Its tasks move, in their order, to the end of the
    project's tasks in no section; the project's history shows the section deleted, and each
    task's history no move (the web logs none). The section's subtasks follow their parents, as
    they always have.
  - **(b)** Refused while it holds tasks, unless the request names a section to move them to.
    Safer for a model's mistaken id, but the web has no such rule.

## Related materials

- Seed: `issues/mcp-parity.md`, items 1 and 2 (multi-cycle; its status stays `unshaped`).
- Probe: `.local/mcp-subtasks-sections/probe.py` (gitignored), run line in its docstring.
- Prior contracts on the same paths: `spec/mcp-field-tools/GOAL.md` (the pattern for tools and
  their routes, `as_sent`), `spec/subtask-rows/GOAL.md` (no reparenting on the web; no depth
  limit), `spec/task-dependencies/GOAL.md` (a loop refused at any distance).
- Shares `src/cairn/web/mcp.py`, `src/cairn/web/api/` and `docs/` with the later
  `mcp-parity` cycles. Avoids the files `touch-head-one-target` (`cairn.css`, `list.html`,
  `widths.py`, `sorting.py`) and `safari-drag-scrolls-back` (`cairn.js`, `columns.py`) change.
- Invariants: `AGENTS.md` § Invariants § 1 (ids inside a request answer like missing), § 2 (one
  editing rule; activity in the same transaction, with `via_api`), § 7 (the MCP's tools are thin
  over `/api/v1`), and the high-blast-radius path `src/cairn/web/mcp.py`.
- Source paths: `src/cairn/web/mcp.py`, `src/cairn/web/api/write.py`,
  `src/cairn/web/api/schemas.py`, `src/cairn/web/routes/projects.py` (sections),
  `src/cairn/web/routes/tasks.py` (`add_subtask`), `src/cairn/db/sections.py`,
  `src/cairn/db/tasks.py` (homes, `descendants`), `src/cairn/db/editing.py`,
  `src/cairn/db/views.py` (`forget_section`), `src/cairn/web/history.py`, `docs/api.md`,
  `docs/mcp.md`.
