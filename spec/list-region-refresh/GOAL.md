# GOAL — Answer an edit by redrawing the list and morphing it in, not by routing rows by hand

> **Origin spec.** The *what* and *why* — the locked contract `code-review` grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md) (written by `code-plan`).

- **slug:** list-region-refresh
- **kind:** refactor
- **appetite:** big · *the seed reads medium, which rounds up (Clarifications). The scope stays
  the seed's: one mechanism across the three list pages and the pane, seven R-IDs, and a smaller
  codebase at the end.*

## Problem

When a person changes a task, the answer carries copies of the rows around it out of band: the
task's own row, its parent's row with the new count, a parent's whole branch, a line in the
parent's pane. `routes/tasks.py` → `_around` picks them and `tasks/oob.html` draws them. Each copy
is meant for a row the requesting page draws, so the server has to guess which rows that page
draws. `_around`'s `is_drawn` guesses from the event, where the edit came from (row, pane,
subtask line, add row), the page (a project's list or My Tasks), who owns the task, and which
subtask rows the store says are open. `routes/fields.py` → `_value_changed` makes the same guess
for a field's cell, and `routes/attachments.py` borrows `_around`.

The grid of cases is where subtask-rows spent most of its review (cycle 1's F3, cycle 2's G1,
cycle 3's H1), and it still has holes, each logging `htmx:oobErrorNoTarget` in the console. All
are pre-existing on `main` (9f100dc):

1. **My Tasks, a completed parent.** With "Show completed" off, ticking your open subtask of your
   own hidden, completed task sends the parent's row.
2. **A project's list, a hidden completed subtask.** With "Show completed" off, unticking one's
   line in its parent's pane sends that subtask's row.
3. **My Tasks, the pane of a task that isn't yours.** An edit there sends the task's own row. The
   golden `tests/golden/rows/restore-mine.uma.html` draws that answer.
4. **Under the trash.** Restoring a live subtask under a trashed parent, or then editing it, sends
   the parent's branch in the list, or its row in My Tasks, which neither page draws.
5. **A field value from a subtask's pane.** Setting a column's value while the subtask's parent is
   closed sends the cell to a row the list doesn't draw (`_value_changed`).

The server can't get this right. Whether a row is on screen depends on the page's life, not only
on the database: a row ticked while the page is open stays drawn until a reload, even with "Show
completed" off. A rule that reads "Show completed" drops updates for rows that are on the page; a
rule that ignores it sends rows that aren't. The roadmap makes it worse. Dependencies,
milestones, the board view, the graph view and the TUI each show a task in another place, and
each would add a dimension to the same grid. The maintainer chose on 2026-12-02 to close the
class by design, before dependencies, so the features that show one task in several places build
on the simpler model.

## Outcome / vision

After a change, the server redraws what the person is looking at, with the code that draws it on
a load: the page's list (through `views.effective`, grouping, sort, "Show completed", subtask
rows) and the pane, if one is open. The page merges that into the screen with a morphing swap
(idiomorph, the htmx morph extension, vendored beside `htmx.min.js` under its BSD licence), which
keeps focus, scroll, the pane and a drag in progress. What a person sees after a change is what a
reload would show, by construction, for every row on the page, not only the one they touched.

The measure of success is as much what goes away as what keeps working. `_around`, `is_drawn`,
`tasks/oob.html`, the out-of-band flags on rows and branches, `_value_changed`'s guess at the list,
and the per-case routing in the handlers that call them are deleted, along with every error of
that class. A reader of `routes/tasks.py` should see a handler change a task and answer with
"the page, redrawn", with no table of cases to hold in mind. A new view (the board, the graph) is
a new render function, not new routing. The codebase ends smaller than it started.

The cycle builds nothing for `task-dependencies`, but its row marks and pane lists ride on this:
when completing one task changes the mark on another task's row in another section, or the
"Blocked by" list in an open pane, the redraw shows it, because the redraw doesn't choose rows.

The goldens in `tests/golden/rows/` change on purpose, in a commit of their own (§ Invariants 9).
That diff is the evidence that the redrawn list matches the list the page drew before, apart from
the answers that used to carry rows the page didn't draw.

## Acceptance criteria (the contract)

- **R1** — WHEN a person changes a task from a page that draws task rows (a project's list, a
  team's page, My Tasks) or from the pane beside it, the page's list and its open pane SHALL then
  show what a reload of the page's URL draws: every row, not only the changed task's (a parent's
  count and chevron, a branch's subtask rows, another task's row the change touched), with no
  exception: the list keeps no memory between loads (R3, R4). The changes are every change those pages and the pane offer on a task:
  editing its title or a field's value, completing or reopening it, adding a task or subtask,
  moving it, adding or removing a home, attaching a file, trashing and restoring it. A test SHALL
  check this by comparing each change's answer with a fresh load of the same URL, on each of the
  three pages, with "Show completed" on and off, under a sort, under grouping, and with subtask
  rows open.
- **R2** — WHEN the page merges a redraw, it SHALL keep the focused control (and, in a text field,
  its text and caret), the list's scroll position down and sideways, the open pane and its scroll,
  and a drag in progress, which either survives the merge or holds it until the drop. The browser
  smoke SHALL check each at desktop and at 375 px.
- **R3** — WHILE "Show completed" is off, a task completed during the page's life SHALL leave the
  list on the redraw, as a reload would draw it (Q1).
- **R4** — WHILE the list is sorted, a row whose sorted value changes, and a task added from a
  section's add row, SHALL take its sorted place on the redraw, and focus SHALL follow it (Q2).
  This supersedes `list-sort`'s Q5.
- **R5** — IF any step of the browser smoke logs `htmx:oobErrorNoTarget`, or any other htmx swap or
  target error, to the console, THEN the smoke SHALL fail. The smoke SHALL walk the five cases in
  Problem and pass.
- **R6** — No route that answers a change to a task SHALL choose what to draw from where the change
  came from, which page asked, who owns the task, or "Show completed": the page's URL decides what
  is redrawn, through the code that draws it on a load. `_around`, `is_drawn`, `tasks/oob.html`,
  the `oob` flag on `task_row.html`, `branch_oob` on `task_branch.html` and `_value_changed`'s
  `in_list` SHALL be gone, and § Invariants 8 SHALL state the rule. The landing's production lines
  under `src/` (vendored scripts excluded), measured on the PR's head against the cycle's base,
  SHALL be no more than at the start.
- **R7** — Each answer SHALL draw its list within the list's per-request budget (one view-store
  read, one subtask walk, one settle, § Invariants 2): the same number of statements for a
  project's list of 20 rows and of 200. The size and server time of the answer to ticking one
  task, on a project's list of 300 rows in 3 sections with 2 parents' subtask rows open and a pane
  open, SHALL be measured on the PR's head and on the cycle's base, and both stated in the PR. No
  bound is set; the maintainer judges.

## Non-goals (no-gos)

- **Updating other tabs or other people's pages.** No server push, no polling. Another tab shows
  what it showed until its own next change or reload, as today.
- **Out-of-band swaps outside task rows.** The admin tables, API keys, `project_clip` and the
  pane's own pieces (`done_button`, `detail_title`, `team_field`, `assignee_note`, `field_value`,
  `task_history`, `attachments`) answering a change made in that same pane keep their swaps; none
  guesses what the page draws. Ones the pane redraw makes dead are deleted; the rest are not
  reworked.
- **Changes to sections, columns and a person's view** (sort, grouping, folds, column settings)
  keep their answers; they already redraw the list (`views.current_list`).
- **Any change to what a load draws**: sort, grouping, visibility, rights and "Show completed" mean
  what they mean today. R3 and R4 only stop the page remembering anything between loads.
- **Draggable column widths** (`list-column-widths`) and **dependency marks**
  (`task-dependencies`), which build on this cycle after it lands.
- **The board, graph and TUI views.**
- **An undo** for completing or trashing a task.
- **Making the redraw cheaper** than R7's budget: no partial diffing, caching or ETags (gzip of
  the answers is in, Q5). If the measurement shows a cost the maintainer won't take, that is a
  seed.

## Clarifications

- **Q1:** With "Show completed" off, a task ticked complete during the page's life: does it stay
  visible, completed, until reload (today), or leave the list on the redraw? — **A:** It leaves
  the list on the redraw. The list always shows what a reload would; it keeps no memory between
  loads, so there are no rows the page keeps and R1's test has no exception. A mis-tick is put
  right from "Show completed" or a pane. Written out as R3. (Not chosen: the page remembers the
  rows ticked in its life and names them on every change.) (resolved 2026-12-02, foreman's ruling
  at GOAL sign-off, as recommended)
- **Q2:** `list-sort`'s Q5 ruled that under a sort an edited row, or a task added from a section's
  add row, stays where it is until the list next loads. Does that ruling stand? — **A:** No. Under
  a sort, an edited or added row takes its sorted place on the redraw, and focus follows it. Same
  rule as Q1: no memory between loads. Written out as R4; supersedes `list-sort` Q5. (Not chosen:
  the page sends the order of its rows and the server draws in that order.) (resolved 2026-12-02,
  foreman's ruling at GOAL sign-off, as recommended)
- **Shaping calls,** all upheld at the gate (resolved 2026-12-02, foreman's ruling at GOAL
  sign-off):
  - **Appetite.** The seed reads `medium`, which the shaping rule rounds up to `big` (rounding down
    would fail review's scope check against a contract a human accepted). The scope stays the
    seed's: seven R-IDs, one mechanism. Upheld at the gate.
  - **The region is the page's whole list, plus the open pane,** not "the affected section". A
    change can touch rows in other sections (under `task-dependencies`, a related task anywhere in
    the list), and naming the section would be the guess again. R7 measures what that costs.
  - **The team's page joins** My Tasks and the project's list. § Invariants 2 already names it a
    list page, it draws task rows the pane edits, and `task-dependencies`' R5 needs its marks
    right.
  - **The pane is redrawn too.** That deletes the pane-line routing (`oob_sub_line`,
    `oob_sub_append`, the row's `oob_pane`) and covers `task-dependencies`' pane lists.
  - **Field values and attachments join** (`_value_changed`, `routes/attachments.py`'s use of
    `_around`): the same guess, the same holes.
  - **One mechanism, the plan's choice.** The answer carries the redrawn list and pane, or it
    names what changed (`HX-Trigger`) and the page refetches its own list and pane (the seed's
    fallback). The plan picks one for every page from R7's measurement; not both.
  - **Earlier contracts.** `subtask-rows` R4 (a parent's count and row show a subtask's change
    without a reload) holds by construction under R1. `list-sort` Q5 is **superseded** by Q2 and
    R4: under a sort, an edited or added row now takes its sorted place on the redraw instead of
    staying put until the next load. `section-groups`'
    folds and `list-sort`'s store are what a load reads, so a redraw keeps them.
- **Q3:** R4 says focus follows a task added from a section's add row under a sort. Does focus
  move to the new task's row wherever it sorts, or stay in the add row? — **A:** The add row
  keeps focus, ready for the next task; the new row flashes at its sorted place. "Focus follows
  it" holds for an edited row: its focused title moves with the row. (Not chosen: focus moves to
  the new row, which ends quick entry under a sort.) (resolved 2026-12-02, maintainer's ruling
  at plan sign-off)
- **Q4:** In R1 and R6, is "the page's URL" the address bar? — **A:** No: it is the list's own
  URL (`data-list-url`, where closing the pane returns) plus the open pane's task. With a pane
  open the address bar reads `/t/<id>`, and a load of it forces "Show completed" on for a
  completed task (against R3), draws the task's first project rather than the one on screen, and
  draws My Tasks for a pane opened from a team's or a person's page. R1's test compares an answer
  with fresh loads of the list's URL and the pane's URL. (resolved 2026-12-02, maintainer's
  ruling at plan sign-off)
- **Q5:** R7's measured cost (about 35 ms and 750 KB of HTML per change at 300 rows): taken, or
  reduced? — **A:** Taken, with compression: the app compresses its HTML and JSON answers with
  gzip when the client accepts it, through Litestar's own compression, with attachments' bytes
  and `/mcp` left as they are. This is the one way the cycle makes an answer cheaper; the
  non-goal against partial diffing, caching and ETags stands. The PR states each answer's size
  raw and compressed. (resolved 2026-12-02, maintainer's ruling at plan sign-off)
- **Q (build):** R1's "a reload of the page's URL": with the pane open, the address bar holds the
  pane's URL (`/t/<id>`), and a direct load of a completed task's page turns "Show completed" on so
  that its row is drawn. Which reload does R1 mean? — **A:** the list at its own URL with the same
  pane open (PLAN § 6): the list the person was looking at, with their own "Show completed". The
  direct load's forcing exists so a shared link to a completed task finds its row. It is a
  page-load rule, and the redraw doesn't copy it. So completing the open task hides its row
  (unless "Show completed" is on) while its pane stays open, as a list reload does. (resolved
  2026-12-02, foreman's ruling at build)

## Related materials

- Seed: `issues/list-region-refresh.md` (subtask-rows review cycle 2, G2, widened by the
  maintainer 2026-12-02). It replaced `issues/oob-row-without-target.md`.
- Order: after `list-wide-columns` (sideways scroll, pinned task column; R2's sideways scroll is
  its), before `list-column-widths` and `task-dependencies` (`spec/task-dependencies/GOAL.md` on
  its branch: R2's pane lists and R5's row marks rely on this cycle).
- Earlier contracts: `spec/subtask-rows/GOAL.md` R4 (holds); `spec/list-sort/GOAL.md` Q5
  (superseded by R4).
- For the plan: `list-wide-columns` lands on `main` before this cycle's build, and `main` has
  moved past this branch's base (9f100dc); the plan step rebases.
- § Invariants 2 (settled rows, the list pages), 8 (the interface, vendored scripts) and 9 (tests,
  goldens) in `AGENTS.md`.
- Anchors on `main` (9f100dc):
  - `src/cairn/web/routes/tasks.py`: the module docstring; `_pane_shows` (l. 202); `_changed`
    (l. 314); `_around` and `is_drawn` (l. 353, 389); its callers (l. 544, 559, 649, 920).
  - `src/cairn/web/templates/tasks/oob.html`, `tasks/changed.html`; `components/task_detail.html`
    (l. 135), `task_row.html`, `task_branch.html`, `subtask.html`.
  - `src/cairn/web/routes/fields.py` → `_value_changed` (l. 488); `routes/attachments.py` (l. 74,
    129).
  - `src/cairn/web/routes/views.py` → `current_list` (l. 42): the list redrawn as the page shows
    it, which the column dialog already uses; `data-list-url` in the list templates and
    `static/js/cairn.js`.
  - `src/cairn/web/assets.py` (`HTMX`, `SORTABLE`, `SHELL`), where idiomorph's URL and version go.
  - `tests/golden/rows/` (46 files); `tests/browser/` (`smoke.py` and its steps), where a few
    steps of `grouping.py` and `sorting.py` listen for page errors and none for console errors.
