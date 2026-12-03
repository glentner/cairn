# GOAL — Milestones: a task that marks the end of a stretch of work

> **Origin spec.** The *what* and *why* — the locked contract `code-review` grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md) (written by `code-plan`).

- **slug:** milestones
- **kind:** feature
- **appetite:** big · *a mark on a task, drawn in every place a task is drawn, with a count read
  from the dependencies `task-dependencies` stores. It is held to the smallest milestone a team
  would use, so the roadmap's next views can build on it; everything past that is a non-goal.*

## Problem

A plan has gates: "Venue selected", "Call for papers published". Cairn can only write them as
ordinary tasks, so nothing on the screen tells a gate from a chore, and nothing says how close the
team is to one. A board moved in from another tool loses its milestones the same way it lost its
"blocked by" links: they become tasks like any other.

`task-dependencies` gives Cairn the relation a gate needs, "this waits on that". What is missing is
a way to say "this task is a gate", and to see, on the gate, how much of the work leading to it is
done. The graph view (`issues/graph-view.md`) lays milestones out along time, so it needs them to
exist first.

## Outcome / vision

A person opens a task and marks it a milestone. From then on it is drawn with a diamond where a
task has its round checkbox, in every list and in the pane, so a reader scanning a section sees the
gates as bookends between stretches of ordinary work. The work that leads to a milestone is what
it is blocked by, set the way `task-dependencies` sets any dependency: open the milestone, add the
tasks it waits on. The milestone then shows how much of that work is done, "3/5", on its row and in
its pane. Ticking the diamond completes it like any task.

**The concept: a milestone is a task, not a new object.** It keeps everything a task has: its
homes and sections, dates, assignee, team, fields, notes, attachments, comments, history, search,
the trash, visibility (B8) and editing rights (B19). Its "work" is its blocked-by dependencies,
not a new relation, and its progress is a count of them under `task-dependencies`' visibility rule
(its R4). The one new fact Cairn stores is a yes/no on the task. Chosen because a separate object
would need its own visibility, rights, activity, trash, API and MCP surface, each a copy of a rule
Cairn already has (§ Invariants: point to a rule, don't restate it), and because every view that
draws tasks then draws milestones with one change to how a task is drawn, not a second kind of row.

What a person sees after an edit is what a reload shows, by `list-region-refresh`: ticking a
blocker in another section, or in another project, updates the milestone's count on the redraw.
Nothing in this cycle routes rows.

Evidence for the gate: the PR's `question` carries screenshots of a project's list with a
milestone between two stretches of tasks (one open with a count, one completed), and of a
milestone's pane, at desktop and phone widths, light and dark.

## Acceptance criteria (the contract)

- **R1** — WHERE the viewer may change a task's content (B19, § Invariants 2), its pane SHALL let
  them mark it a milestone and unmark it. WHERE they may not, the pane SHALL say whether it is a
  milestone as plain text, with no control. At 375 px the control's touch target SHALL be at least
  44 × 44 px (B18). Marking or unmarking SHALL change nothing else about the task (Q2).
- **R2** — A milestone SHALL be drawn with a diamond in place of the round checkbox wherever task
  rows are drawn (a project's list, its subtask rows, a team's page, a person's page, My Tasks),
  in its pane, and in its line in a parent's pane. The diamond SHALL be its completion control,
  drawn open or done as the checkbox is, with an accessible name that says it is a milestone. A
  milestone's row SHALL be no taller than a task's, and no list SHALL scroll sideways at 375 px
  for it.
- **R3** — WHILE a milestone has at least one blocker the viewer can see (counted under
  `task-dependencies` R4: visible, not in the trash), its row and its pane SHALL show how many of
  those blockers are complete out of how many, with an accessible name that says so ("3 of 5 done").
  A milestone with no such blocker SHALL show no count. A milestone's row SHALL carry this count
  in place of `task-dependencies`' "blocked" mark (its R5), never both.
- **R4** — WHEN a person completes a milestone, Cairn SHALL complete it as it completes any task,
  by hand, including `task-dependencies` R6's confirmation on the web while it has open blockers
  they can see. Completing or reopening a blocker SHALL never complete or reopen a milestone (Q1).
- **R5** — WHEN a task is marked or unmarked a milestone, from the web, `/api/v1` or the MCP, Cairn
  SHALL write an activity row on the task in the same transaction (who, when, the before and after,
  `via_api`), and the task's history SHALL show it (§ Invariants 2).
- **R6** — `get_task`, `list_tasks` and `my_tasks`, in `/api/v1` and the MCP, SHALL say whether
  each task is a milestone. `create_task` and `update_task` SHALL set and clear it under the same
  rights and activity as the web (R1, R5). `docs/api.md` and `docs/mcp.md` document it. A
  milestone's progress over the API is its blocked-by list, which `get_task` already returns
  (`task-dependencies` R8); no new count is added.
- **R7** — The reads a list page makes to draw R2's diamonds and R3's counts SHALL not grow with the
  number of rows it draws: the same number of statements for a project's list of 20 rows and of
  200, within the list's per-request budget (`task-dependencies` R9).

## Non-goals (no-gos)

- **A separate milestone object,** table, page or list of a project's milestones. A milestone is a
  task (Outcome).
- **Suggesting or choosing a milestone from a task's due date** (the seed's R4). The maintainer:
  "maybe we don't need to do this now". It needs milestones to exist first; it can be a seed.
- **Counting work transitively.** R3 counts a milestone's direct blockers only. A team that wants
  the whole chain counted links it to the milestone; a milestone that waits on another milestone
  counts it as one item.
- **A separate "add milestone" control** in a section's add row. A person adds a task, then marks
  it (R1); `create_task` can do both at once (R6).
- **Placing milestones in the list:** no pinning to a section's end, no sort or grouping by
  milestone, no filter for them. A milestone sits where its section, sort and grouping put it, as
  any task does.
- **Dates.** No warning when a blocker is due after its milestone, no rolling dates forward, no
  milestone date that drives anything.
- **Progress anywhere but the milestone:** no project-level or section-level progress, no sidebar
  stack (`issues/progress-cairns.md` stays its own question).
- **A diamond in the search palette's results** and anywhere else that names a task without
  drawing its row. They name it as today.
- **Notifications** when a milestone's work is all done, or when it is completed.
- **Special rules for the tree.** A subtask may be a milestone and a milestone may have subtasks;
  neither changes what R3 counts.
- **The graph view and the board view,** which build on this.
- **Bulk marking,** and an importer for other tools' milestones. A migration uses R6.

## Clarifications

- **Q1:** How does a milestone get completed? — **A:** by hand, like any task. Ticking the
  diamond completes it, and while it has open blockers the viewer can see, the web asks first
  (`task-dependencies` R6). No new rule; a person, not Cairn, says the gate is passed. Written out
  as R4. (Not chosen: it completes and reopens itself with its last blocker; it is refused while
  blockers are open.) (resolved 2026-12-02, foreman's ruling at GOAL sign-off, as recommended)
- **Q2:** Who may mark a task a milestone? — **A:** anyone who may change the task's content,
  under B19 as it stands (its assignee, its owning team's members, the project editors of any of
  its homes, admins), as for a dependency (`task-dependencies` Q2). No change to `editing.py`'s
  rules. Written out as R1. (Not chosen: project editors of its homes and admins only.) (resolved
  2026-12-02, foreman's ruling at GOAL sign-off, as recommended)
- **Shaping calls,** all upheld at the gate (resolved 2026-12-02, foreman's ruling at GOAL
  sign-off):
  - **A milestone is a task** with a yes/no mark, not a separate object (Outcome). The seed left
    the model to the plan; the governing decision (design for human understanding) prefers the
    concept Cairn already has. How the mark is stored is the plan's.
  - **The work is the blocked-by list,** set from the milestone's pane by `task-dependencies` R1.
    No second way to tie work to a milestone.
  - **The count replaces the blocked mark on a milestone's row** (R3): both would say "open work
    remains" twice. Ready is the count reading "5/5".
  - **The count is direct blockers only,** under `task-dependencies` R4, so a hidden or trashed
    task never shows in it.
  - **Unmarking keeps the dependencies.** A milestone turned back into a task is a task blocked by
    the same work, and its row shows the blocked mark again.
  - **The seed's R4 (suggest a milestone from a due date) is a non-goal,** on the maintainer's own
    note in the seed.
- **Earlier contracts.** `task-dependencies` R5 names four places task rows are drawn; a person's
  page (landed since, in the search palette's cycle) draws them too, and R2 names it (kept at the
  gate, 2026-12-02; the same note goes to `task-dependencies`' plan). R3 narrows
  `task-dependencies` R5 for milestones only: their row carries the count, not the mark.
  `list-region-refresh` R1 holds by construction: a count is part of the row a load draws.
- **Q3:** Neither `list-region-refresh` nor `task-dependencies` is on `main` when this cycle's
  plan starts (Related materials says the plan stops). — **A:** the plan is written against their
  signed-off PLAN and TECH; this cycle's build starts only once both are on `main`, and rebases
  onto that `main` first. (resolved 2026-12-02, foreman's note at plan)
- **Q4:** Does a milestone named in another task's Blocked by or Blocking list draw a diamond?
  — **A:** no. Those lists name tasks without drawing their rows, which the non-goal covers.
  (resolved 2026-12-02, foreman's ruling at plan sign-off, as recommended)
- **Q5:** Does `task-dependencies` ship the count as done/total from the start? — **A:** yes,
  recorded there as its Q8: `blockers(…) -> Blockers(done, total)` with `.open`. This plan's
  rename and its deviation row fall away; P3 reads `blockers` as it lands. (resolved 2026-12-02,
  foreman's ruling at plan sign-off, as recommended)
- **Q6:** Does a milestone's line in its parent's pane show the count? — **A:** no, the diamond
  only; R3 names its row and its pane. (resolved 2026-12-02, foreman's ruling at plan sign-off,
  as recommended)
- **Q7:** Marking moves `updated_at`, which `/api/v1` returns. — **A:** expected. R1's "change
  nothing else" means no other property a person sets. (resolved 2026-12-02, foreman's ruling at
  plan sign-off, as recommended)

## Related materials

- Seed: `issues/milestones.md`
- Lands first: `list-region-refresh` (`spec/list-region-refresh/GOAL.md` on its branch), then
  `task-dependencies` (`spec/task-dependencies/GOAL.md` on its branch). R2–R4 and R7 build on its
  R1, R4, R5, R6 and R9. If either has not landed on `main` when this cycle's plan starts, the
  plan stops and says so (superseded by Q3: the build, not the plan, waits for both).
- Next: `issues/graph-view.md`, which lays milestones out along time.
- Design: `spec/spike-0.1.0/DESIGN.md` → Visibility (B8), Editing (B19), B18.
- § Invariants 2, 3, 7, 8 and 9 in `AGENTS.md`. The change likely adds a migration and touches
  `src/cairn/web/mcp.py`, so the plan runs research.
- Anchors on `main` (0c56a04): `src/cairn/db/migrations/001_initial.sql` (`task`);
  `src/cairn/web/templates/components/check.html`, `task_row.html`, `task_detail.html`;
  `templates/people/person.html`, `teams/team.html`, `mine/list.html`; `src/cairn/web/mcp.py`
  (`my_tasks`, `list_tasks`, `get_task`, `create_task`, `update_task`, `complete_task`).
