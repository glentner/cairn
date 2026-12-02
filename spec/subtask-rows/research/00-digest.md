# 00 — Digest: the decisions the four briefs settle

Briefs: [01 rows and layout](01-rows-and-layout.md), [02 out-of-band updates](02-oob-updates.md),
[03 store, query and rights](03-store-query-rights.md), [04 tests and smoke](04-tests-and-smoke.md).
Where they disagree, or the planner chose between options a brief left open, the decision is here.

## 1. The DOM: a branch wrapper per row (01 § 3, 02 § 3)

Every row the project list draws sits in `<div class="task-branch" id="branch-N"
data-task-id="N">`. An expanded row adds `<div class="task-kids">`, holding `<div
class="task-kids__rows" id="kids-N">` (its subtasks' branches) and then, for someone who may
change N, the "Add subtask…" form. The flat alternative breaks drag (subtask ids posted as drop
neighbours) and has no single element to collapse. Neither the wrapper nor the add row uses class
`task-row`, and `id="task-N"` stays on the row (04 § 1: `j`/`k`, step 10's locators and the
tests' row splits all key on them).

## 2. Rendering without recursion (03 § 2; the planner's choice)

03 measured a recursive Jinja include failing with `RecursionError` between 500 and 1000
levels. Q1 says every level expands, so a depth cap would narrow the GOAL (a question, not a
row). Decision: the handler flattens each branch into **steps** (`open` and `close`, each with
its task, its depth from the branch's root and whether its kids are shown), built with an
explicit stack, and `task_branch.html` is one loop over them that opens and closes the
wrappers. No Python or Jinja recursion at any depth. Residual risk, unproven: Chromium's HTML
parser stops nesting past 512 open elements (three per level here, so about 170 levels); past
that a script-built chain's rows still draw, at the capped indent.

## 3. The chevron column only where it is needed (01 § 2; the planner's choice)

01 recommended a lead column on every project list, at a cost of 28 px (desktop) and 52 px
(phone) of title width even in a project with no subtasks. The GOAL's outcome says nothing about
the list's shape changes for someone who never expands anything. Decision: the column (and the
head's matching cell) is laid out only while the list holds a row with a chevron
(`.list:has(.task-row__chev)`), with its own `--cols` and phone grid; lists without subtasks lay
out exactly as today. Every project-list row still draws its lead cell (button or empty span), so
the checkboxes line up whenever the column is on (R1). `:has()` is in every browser Cairn
supports (it needs `light-dark()`, § Invariants 8).

## 4. Indent from nesting (01 § 2)

Each `.task-kids` level sets `--indent` (step 28 px, cap 112 px desktop; 16 px and 32 px at
phone width); the row's `padding-left` reads it, the `1fr` title column absorbs it, and every
column to its right stays aligned with the head. The server sends no depth, so a row redrawn out
of band indents by where it sits.

## 5. "Show completed" on the expand route (02 § 5 vs the code)

02 proposed adding `completed` to `.list`'s `hx-vals`; the draft chose `HX-Current-URL` instead,
as `routes/fields.py:69` does. The adversarial review (PLAN § 4.1) showed the URL is `/t/N` once
a pane is open, so the final design is 02's, narrowed: `.list`'s `hx-vals` carries
`"completed": "1"` only while the toggle is on, so every golden (toggle off) keeps its markup.

## 6. The store, route and query (03 § 1-3)

- `expanded` is personal list state in list-sort's `view_personal`: no migration `010`. Its
  write goes through section-groups' `views.mark` (PLAN § 2), with its own prune and no cap.
- `POST /p/{project_id}/view/expanded/{task_id}`, `open=1` to open, anything else to close.
  404 in order: unseen project, unseen or missing task, trashed task or no home in this project.
  One `db.write()`: read, add or drop, prune to live tasks homed in the project, upsert.
- One recursive statement walks down from the drawn, expanded top-level rows through expanded
  ids, live, honouring the toggle, homed in the project, written `t.id IN (SELECT id FROM kid)`
  (a plain join scans `task`); an EXPLAIN test beside `LIST_QUERY`'s.
- One `views.effective` read per request feeds both the sort and `expanded`; one `values_of`
  over every drawn id; one `ordering.ordered` call over all subtask rows in id order, then
  grouped by parent (manual order is `t.id`, as the pane).

## 7. Out-of-band answers (02 § 3)

One helper in `routes/tasks.py` decides every piece around a changed task, drawn by one shared
`tasks/oob.html`: the task's own row where it is drawn (top-level with `p`, every ancestor
expanded, or My Tasks); the parent's row whenever the parent's count changes, from any origin;
the parent's whole branch only when its live count crosses 0↔1; a new subtask's branch appended
to `#kids-P` where P is drawn and expanded; the pane's `#subtask-N` line when the parent's pane is
open; on trash, `delete:#branch-N,#task-N`. "Drawn" walks the ancestors (one statement), so no
piece is sent for a row that isn't on the page. No other answer replaces a branch, so an edit open
in a row is never lost to someone else's redraw.

## 8. Sort and live rows (list-sort Q5)

list-sort ruled that under a sort a row stays where it is until the list next loads, and an added
task appears at its section's end. Subtask rows follow the same rule: an edit leaves the row in
place, and a new subtask is appended to its parent's rows; the next draw (reload, expand, sort
change, the toggle) orders them (R6).

## 9. Tests and goldens (04 § 1-2; the planner's gate)

- `tests/test_subtask_rows.py` on rights-before-render's `matrix` plus a `tree` fixture.
- 04 proposed rewriting goldens in their own commit and gating later phases by commit subject;
  the plan skill forbids subject-found bases (squash-unsafe). Decision: each phase that changes
  row HTML rewrites the goldens in its own phase commit, and every phase runs
  `spec/subtask-rows/verify/goldens.py`, which compares against the merge-base: My Tasks, team
  goldens, `rights.json` and `editing.py` byte-identical; every earlier golden equal once the
  cycle's three additions (lead cell, head lead cell, branch wrapper, each of one fixed shape) are
  taken back out; the golden harness's functions unchanged.
- R9 extends rights-before-render's 2-versus-40 statement test to a page with expansions and to
  the expand route, asserting the drawn row count too (so it is red on the base).
- The smoke step is a new module, `tests/browser/subtasks.py`, step 16 on port 8796 (list-sort
  takes 14/8794; section-groups is assumed to take 15/8795).
