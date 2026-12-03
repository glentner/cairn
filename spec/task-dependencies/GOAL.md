# GOAL — Tasks that block other tasks

> **Origin spec.** The *what* and *why* — the locked contract `code-review` grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md) (written by `code-plan`).

- **slug:** task-dependencies
- **kind:** feature
- **appetite:** big · *a new stored relation between tasks, with a migration, the pane, a mark on
  every task row, the activity log, `/api/v1` and the MCP. It is held to the smallest dependency
  a team would use, so that milestones can follow in the same week; everything past that is a
  non-goal.*

## Problem

A team's work has an order: the contract can't be signed before the venue is chosen. Cairn has no
way to say so. A board moved in from another tool loses its "blocked by" links, and they survive
only as a line in each task's notes, which nobody sees from the list and nothing keeps true when
the other task is done.

The roadmap leans on this. Milestones (`issues/milestones.md`) are defined by the work that leads
to them, which is this relation; the graph view draws it. Both build on whatever this cycle
stores and shows, so it should be one plain relation that those can reuse, not a feature shaped
for one screen.

## Outcome / vision

A person opens a task and says what it waits on. From then on, the task's pane shows both
directions, **Blocked by** (what must finish first) and **Blocking** (what waits on it), each a
short list of the linked tasks with their completion state, one click from opening them. In the
list, a task that still waits on open work carries a quiet mark; once its blockers are done the
mark is gone, and that absence is what "ready" looks like. Nothing else about the list changes.

The concept is one directed relation between two tasks, stored once: "A is blocked by B" is the
same fact as "B is blocking A". It is a dependency, not a "link": `add_link` already means a URL
on a task, and the two must not share a word. Who may set it, who may see it and what it reveals
come from the rules Cairn already has (B8, B19), not from new ones. An agent moving a board in
over the MCP can carry its dependencies across.

Evidence for the gate: the PR's `question` carries screenshots of a pane with both lists and of a
project's list with a marked row, at desktop and phone widths, light and dark.

## Acceptance criteria (the contract)

- **R1** — WHERE the viewer may change a task's content (B19, § Invariants 2), its pane SHALL let
  them add a task it is blocked by, found by its title among the tasks they can see in any
  project, and remove one. WHERE they may not, the pane SHALL show the same list as plain text,
  with no add or remove control. At 375 px the add and remove controls' touch targets SHALL be
  at least 44 × 44 px (B18). The blocker need only be visible to them (Q2).
- **R2** — A dependency SHALL be stored once and shown on both tasks: in the blocked task's pane
  under "Blocked by", and in the blocker's pane under "Blocking". Each entry SHALL show the other
  task's title and whether it is complete, and SHALL open that task's pane. A direction with no
  entries takes no space beyond R1's add control.
- **R3** — IF a person adds a dependency that would make a task wait on itself, directly or through
  other tasks, THEN Cairn SHALL refuse it and change nothing, saying that the chosen task already
  waits on this one; the message SHALL name only the two tasks the person chose. Adding a
  dependency that already exists SHALL change nothing and not be an error.
- **R4** — A dependency SHALL exist for a viewer only where they can see both tasks (B8, § Invariants
  1), and only while neither is in the trash; a task restored from the trash gets its
  dependencies back. A task the viewer can't see SHALL never appear, by title or by count, in a
  pane, a row's mark, a task's history, an `/api/v1` or MCP answer, or R3's refusal. Naming a task
  the requester can't see, as either end of a dependency, SHALL answer 404, as for a missing task.
- **R5** — WHILE an open task has at least one open blocker the viewer can see, its row SHALL
  carry a quiet "blocked" mark wherever task rows are drawn (a project's list, its subtask rows, a
  team's page, My Tasks), with an accessible name that says how many open tasks block it; a task
  with no open blocker, and a completed task, SHALL carry none. The mark SHALL not make a row
  taller or the list scroll sideways at 375 px. After any edit that adds or removes a dependency,
  or completes, reopens, trashes or restores either task, the list SHALL show what a reload
  would, by the region redraw `list-region-refresh` puts in place.
- **R6** — WHEN a person completes an open task from any web control that completes one (its row
  in any list, My Tasks included; its pane; its line in a parent's pane) and it has at least one
  open blocker they can see, Cairn SHALL first ask them to confirm, saying how many open tasks
  still block it, counted under R4. Confirming SHALL complete it as today; declining SHALL change
  nothing. A task with no such blocker SHALL complete without asking, as today. Reopening SHALL
  never ask, and `/api/v1` and the MCP SHALL complete and reopen as today, without asking (Q1).
- **R7** — WHEN a dependency is added or removed, from the web, `/api/v1` or the MCP, Cairn SHALL
  write an activity row on the blocked task, in the same transaction (who, when, which task,
  added or removed, `via_api`), and the task's history SHALL show it (§ Invariants 2).
- **R8** — `get_task`, in `/api/v1` and the MCP, SHALL return a task's blocked-by and blocking
  tasks (id, title, completed), under R4. `/api/v1` and the MCP SHALL add and remove a dependency
  under the same rights, refusals and activity as the web (R1, R3, R4, R7), and a tool that
  changes one SHALL say so in its annotations (§ Invariants 7). `docs/api.md` and `docs/mcp.md`
  document them.
- **R9** — The reads a list page makes to draw R5's marks SHALL not grow with the number of rows
  it draws: the same number of statements for a project's list of 20 rows and of 200, within the
  list's per-request budget (one store read, one walk, one settle).

## Non-goals (no-gos)

- **Milestones,** and anything that counts or summarises a task's dependencies beyond R2's list
  and R5's mark (done/total, progress). `milestones` is the next cycle.
- **Setting a dependency from the blocker's side.** "Blocking" is read-only; a person adds the
  dependency from the task that waits. One place to set it keeps one rights question.
- **Kinds of dependency** (start-to-start, lag, "related to", "duplicates"). There is only
  "blocked by".
- **Dates.** No scheduling from dependencies, no warning when a blocker is due after the task it
  blocks, no moving dates when one slips.
- **Notifications,** to anyone, when a task becomes unblocked or a dependency changes.
- **Filtering, sorting or grouping** the list by blocked or ready. "Show completed" stays the only
  filter.
- **A ready mark.** Ready is the absence of R5's mark.
- **A dependency count or list in `list_tasks`, `my_tasks` or the row's columns.** `get_task`
  carries them (R8).
- **Bulk editing** dependencies, and an importer for other tools' boards. A migration uses R8.
- **The graph view and the board view,** which are their own roadmap entries.
- **A history row on the blocker.** R7 writes one row, on the task whose content changed.
- **The `list-region-refresh` refactor itself.** This cycle builds on it and adds no out-of-band
  row routing of its own.

## Clarifications

- **Q1:** What does completing a task with open blockers do? — **A:** on the web, it asks first:
  every web control that completes a task (a row, the pane, a subtask line) asks the person to
  confirm when the task has at least one open blocker they can see, with the count (R4's rule:
  visible, not in the trash, open). The API and the MCP don't ask and complete as today;
  reopening never asks. Written out as R6. Not "allowed with no prompt", and not a refusal.
  (resolved 2026-12-02, foreman's ruling at GOAL sign-off)
- **Q2:** Who may add or remove a dependency? — **A:** anyone who may change the blocked task's
  content, under B19 as it stands (its assignee, its owning team's members, the project editors
  of any of its homes, admins); the blocker need only be visible to them. No change to
  `editing.py`'s rules. (resolved 2026-12-02, foreman's ruling at GOAL sign-off, as recommended)
- **Shaping calls, upheld at the gate** (resolved 2026-12-02, foreman's ruling at GOAL sign-off):
  - Dependencies may cross projects. Tasks already have several homes, so "the same project" would
    need a rule of its own; R4's visibility rule is what keeps a private project private.
  - Any task may block or be blocked, subtasks included, and a subtask may block its own parent.
    No special case for the tree.
  - A refused cycle names only the two tasks the person chose (R3), never the path: a path can run
    through tasks they can't see.
  - A blocker in the trash neither shows nor counts (R4), as trashed tasks don't anywhere else.
  - Hidden blockers don't count toward R5's mark or R6's prompt, so neither can reveal that a
    hidden task exists.
  - The answer to the dependency-edit routes follows `list-region-refresh`'s model (redraw the
    region, morph it in); R5 states only what the page shows.
- **Size:** nine R-IDs, at the size breaker's edge. — **A:** accepted as one cycle, R8 kept.
  (resolved 2026-12-02, foreman's ruling at GOAL sign-off)
- **Q3:** Does R5's mark reach the person page (`templates/people/person.html`, opened from the
  search palette), which draws task rows but landed after this GOAL was anchored? — **A:** yes.
  It draws task rows, so it is one of the places "wherever task rows are drawn" names, beside a
  project's list, its subtask rows, a team's page and My Tasks. (resolved 2026-12-02, foreman's
  note at plan)
- **Q4:** `list-region-refresh` is signed off but not yet on `main` (Related materials says the
  plan stops). — **A:** the plan is written against its signed-off PLAN and TECH; this cycle's
  build starts only once it is on `main`, and rebases onto it first. (resolved 2026-12-02,
  foreman's note at plan)
- **Q5:** The confirm reads the open-blocker count from the page's last draw; may a tick go by a
  count that changed since? — **A:** yes. A blocker added or completed elsewhere after the draw
  shows at the next redraw or reload, as every other mark in Cairn does. (resolved 2026-12-02,
  foreman's ruling at plan sign-off, as recommended)
- **Q6:** What does naming a task as its own blocker do (only reachable over the API or the MCP)?
  — **A:** it is refused with a 400, "A task can't wait on itself.", and changes nothing.
  (resolved 2026-12-02, foreman's ruling at plan sign-off, as recommended)
- **Q7:** The confirm's OK button is the existing soft confirm's red one. — **A:** kept as it is;
  "Complete anyway" overrides a warning, and one confirm style serves the app. No code.
  (resolved 2026-12-02, foreman's ruling at plan sign-off, as recommended)
- **Q8:** Should the settled count carry done/total from the start, so `milestones` reads it
  without renaming it? — **A:** yes. It ships as `dependencies.blockers(conn, me, ids) ->
  dict[int, Blockers]`, where `Blockers` holds `done` and `total` and has an `.open` property,
  with the template global `blockers(id)`. Read the PLAN's and TECH's `open_blockers(…)` as
  `blockers(…).open`; no behaviour here changes. (resolved 2026-12-02, foreman's ruling at
  milestones' plan sign-off)

## Related materials

- Seed: `issues/task-dependencies.md`
- Next: `issues/milestones.md`, whose R3 reads a milestone's dependencies and their completion from
  what this cycle stores and shows.
- Lands first: `issues/list-region-refresh.md` (redraw the list region and morph it in), which
  runs after `list-wide-columns` and before `list-column-widths`. R5 relies on it. If it has not
  landed on `main` when this cycle's plan starts, the plan stops and says so (superseded by Q4:
  the build, not the plan, waits for it).
- Design: `spec/spike-0.1.0/DESIGN.md` → Visibility (B8), Editing (B19), B18.
- § Invariants 1, 2, 3, 7 and 8 in `AGENTS.md`. The change likely touches high-blast-radius paths
  (a migration, `src/cairn/db/visibility.py` or `editing.py` reads, `src/cairn/web/mcp.py`), so
  the plan runs research.
- Anchors on `origin/main` (9f100dc): `src/cairn/db/tasks.py` (`LIST_QUERY`, soft delete with
  `deleted_at`); `src/cairn/web/mcp.py` (`get_task`, `update_task`, `complete_task`, `add_link`);
  `src/cairn/web/templates/components/task_row.html`, `task_detail.html`, `task_history.html`;
  `src/cairn/web/routes/teams.py` (`team_page`), `routes/mine.py`.
