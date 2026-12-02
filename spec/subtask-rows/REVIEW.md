# REVIEW — Subtasks as rows in the list

> Adversarial QA by `code-review`, run in an isolated, clean context (a subagent), graded against
> [`GOAL.md`](GOAL.md) and `AGENTS.md` § Invariants only. Every finding cites an executed command.

- **Reviewed commit:** 0b4507c  ·  **Base:** main (aa1ae65)  ·  **Date:** 2026-12-02
- **Verdict:** approved
- **Cycle:** 4, a scoped quick check of the maintainer's ruling on cycle 3 (cycles 3, 2 and 1 below)

## Review cycle 4 — approved (2026-12-02)

A scoped quick check of remediation 3 (`git diff c2163e2..0b4507c`), after the maintainer's ruling
on cycle 3: pin H2 with tests, seed H1 into `issues/list-region-refresh.md`. Independent of the
builder; the evidence is in the worktree's gitignored `.local/review4/`.

- **Gate:** ruff passes; `tests/test_subtask_rows.py` passes 49 (the four new cases included).
  Remediation 3's full gate on this head: 886 tests, no failures, the smoke 16 of 16.
- **H2 is pinned.** The new test runs the real scenario: the task is drawn in My Tasks, reassigned
  to another person or to a team, shown gone from a fresh My Tasks, then trashed from the pane with
  what the pane really sends (`from=pane`, `mine=1`). Each case asserts the trash and the removal.
- **Mutants** at the trash's removal, planted in a scratch clone: n9 (`is_drawn` without the own
  row) and m2 (the own row only from the row) fail all four cases; m3 (the own row only while a
  person holds the task) fails the two team cases, so both parametrisations do work. The baseline
  passes.
- **The seed swap is clean:** no link to the old seed's path remains outside the spec record; the
  ROADMAP entry has its neighbours' shape and its link resolves.
- **Findings:** none. One naming nit, not a finding: the seed names the golden
  `restore-mine.uma`, whose file is `restore-mine.uma.html`.

## Review cycle 3 — changes requested (2026-12-02)

Scoped to what changed since cycle 2 (`git diff 3da9313..4eef2aa`): the move onto `main` with
the goldens gate run as frozen (8785622), and G1's fix with G2's seed (4eef2aa). A fresh
reviewer ran it. The scope asked it to read TECH's amendments 9 and 10 and to judge their
mutant rulings, so this pass is not blind to TECH. The evidence is in the worktree's gitignored
`.local/review3/`.

- **Gate:** green on 4eef2aa. These are the steps of P3's `verify:` plus P1's and P2's named
  selections:
  - the smoke `grep`;
  - the goldens gate, with every `ok` against `aa1ae65`;
  - ruff, and the format check on 224 files;
  - the named selections;
  - the suite: 882 tests, none failed, errored or skipped;
  - the smoke: all 16 steps, run last and alone under the shared lock.
- **The gate switch holds.** Every `verify:` runs `verify/goldens.py --expanded` as the plan
  froze it. That file is unchanged since the plan commit, and nothing still names the removed
  wrapper. On this base the gate has teeth: a one-byte change staged in `restore-mine.uma` fails
  `frozen`, and `GATE_BASE=HEAD` is refused (`goldens-teeth.log`).
- **G1 is fixed.** Cycle 2's `probe_mine2.py` now passes B2 (no row for the line's task, no
  console error), and A1, A2, B1 and D still pass. C fails, as seeded. The new
  `probe_g1_class.py` covers the subtask line from every pane in both pages, and each case is
  clean:
  - E1–E3, the list, with the parent open or closed and from a subtask's own pane;
  - E4, My Tasks, from a subtask's pane;
  - B3, My Tasks, where a listed line's row turns done live.
  - g1 is killed.
- **G1's class is not closed:** H1 below.
- **No regression of cycles 1–2.** Their probes were re-run from copies at this head:
  - F1, F2 and F3 hold;
  - G2's list case still fails, as seeded;
  - the row and pane origins are unchanged, because n3 and n10 are still killed by
    `restore-mine.uma`.
- **G2 is handled as cycle 2 routed it:** seeded, not fixed, as
  `issues/oob-row-without-target.md`
  (now [`issues/list-region-refresh.md`](../../issues/list-region-refresh.md)) with its
  `ROADMAP.md` entry. The seed's three paths match the code it cites. The third is on base too:
  base's `_changed` sends the pane's own row whenever the list is My Tasks.
- **Mutants:** 15 run in a clone of 4eef2aa (`mutants3.py`), the clone restored after each one.
  - **Killed (12):** g1, n1, n2, n3, o15, n7, n10 and n11 from cycle 2's sweep, re-aimed at this
    head, and g3, g4, g5 and g6, new on the rewritten line.
  - **Survived (3):**
    - n6 is equivalent, as amendment 10 rules. `is_mine` is asked only of the posted task (404
      unless visible), its parent, and the new subtask on add. A subtask's homes mirror its
      parent's: `create` copies them, home writes cascade, the routes and the API refuse home
      changes on a subtask, and nothing reparents a task.
    - g2 (`came_from == "pane"`) is equivalent on reachable input: no page sends another
      `from` where the own row is decided. Probes E1, B3, E4, T1 and T2 pass under it.
    - n9 is **not** equivalent: H2.
  - No mutant was unviable or timed out. The rest of cycle 2's sweep was not re-run, because this
    round changed none of its code.
- **Merge readiness: not observed.** `origin/main` is now at 05c8bf1, one commit past the gate's
  base. `git merge-tree` finds no conflict, but no gate ran on the merged tree.

### Findings

#### [LOW/CONFIRMED] H1: a task in the trash counts as drawn, so its row is sent to a page that doesn't draw it

- **Where:** `src/cairn/web/routes/tasks.py:389-395` (`is_drawn`), and `src/cairn/db/tasks.py:141-147`
  (`IS_MINE`).
  - The list's rule asks only whether the task's ancestors are open, never whether the task
    or an ancestor is in the trash.
  - `IS_MINE` leaves out the `deleted_at IS NULL` that My Tasks' own query has.
- **Failure scenario:** a parent is trashed, taking its subtask with it. Someone loads the
  subtask's URL, or reloads it, and presses Restore in its pane.
  - In the list, the answer sends the parent's branch (`#branch-N`).
  - In My Tasks, it sends the parent's row (`#task-N`).
  - Neither page draws the trashed parent, so htmx logs `htmx:oobErrorNoTarget`. The same
    happens when that live subtask is then changed: from its row in My Tasks, or from its
    pane in either page.
  - On base, none of these answers carries the parent.
- **Evidence:** `probe_g1_class.py` X1–X4 are red at 4eef2aa (`probe_x.head.log`) and green at
  base `aa1ae65` (`probe_x.base.log`).
- **Touches:** no R-ID. This is G1's class, on its other dimension: not where the request
  comes from, but whether the row is still on the page.
- **Routing (the class):** an answer carries out-of-band rows only for rows the requesting page
  draws, and no page draws a task in the trash or one under it. The one exception is the
  trash's own removal of the row it has just trashed. Both ways:
  - send nothing for a task in the trash, or under one;
  - keep the trash's removal, and every update for a live row the page draws.

  Pin these shapes, in My Tasks and in the list:
  - a subtask restored on its own under a trashed parent (the list's 0 → 1 branch, and the
    parent's row past it);
  - a live subtask under a trashed parent, changed from its row (My Tasks) and from its pane;
  - a trashed grandparent.

  Sweep these mutants: `IS_MINE` without the trash test; the list's rule without it, for the
  task and for each ancestor; and the trash's removal made to obey the new rule. X1–X4 are the
  probes.

#### [LOW/CONFIRMED] H2: n9 survives, and it breaks a reachable behaviour

- **Where:** `src/cairn/web/routes/tasks.py:399-401`, the trash's removal in `_around`. The plant:

  ```diff
  -        if is_drawn(task_id, own=True):
  +        if is_drawn(task_id):
               out["oob_remove"] = task_id
  ```
- **Failure scenario:** in My Tasks, a person opens their own task's pane. While the page is
  open, the task is reassigned to someone else, and the person trashes it from the pane.
  - Under n9, the row stays in My Tasks until a reload, because the removal is never sent.
  - At head, the row leaves. For a top-level task it left on base too.
  - Amendment 10's ruling ("every task My Tasks draws is the viewer's") holds only at page
    load. A row stays drawn after a reassignment, just as `IS_MINE`'s own comment says a ticked
    row does.
- **Evidence:** `mutants3.py n9`: the full suite passes (882 tests), and probes T1 (a top-level
  task) and T2 (a subtask) fail under it (`mutants/probe-n9.log`). Both pass at head
  (`probe_g1_class.head.log`), and T1 passes at base (`probe_g1_class.base.log`).
- **Routing:** a trash from the pane in My Tasks removes the row My Tasks draws, whoever the
  task belongs to by then.
  - Pin it for top-level and subtask rows, both for a task reassigned to another person and for
    one moved to a team the viewer isn't in.
  - Show n9 red, and any other variant that makes this removal in My Tasks ask
    `tasks.is_mine`.
  - H1's fix must keep this removal.

### Out of Scope

- **A field's cell is sent for a row the list doesn't draw.** This happens when a subtask's
  pane beside the list sets a column's value while its parent is closed
  (`src/cairn/web/routes/fields.py`, `_value_changed`'s `in_list`).
  - It is on `main` already, and the route is unchanged by this branch: probe F1 is red at base
    and at head.
  - It belongs to G1's class outside `_around`. Its home is a note under
    `issues/oob-row-without-target.md`
    (now [`issues/list-region-refresh.md`](../../issues/list-region-refresh.md)) → Notes, filed
    by the remediation round, so this commit stays REVIEW and TECH only.

### Dropped by the reviewer after checking

- **E3b**, reopening a hidden completed subtask from its line, is G2's list case, already
  seeded.
- **A subtask reassigned away during the page's life gets no row update** when its line is
  ticked in My Tasks. Base never sent that line's row, so nothing regressed. The cause is the
  page-life one the seed names.
- **n7 is killed by a `TypeError` in the test body,** not an assertion. The error comes from
  the missing row, which is the contract, so the kill counts.

### Human-gate triggers

None. Neither finding cites a path on § Invariants' high-blast-radius list or a `[human gate]`
section.

### Routing note

This is cycle 3 of ≤3, and only LOW findings remain. The bounded loop escalates to the
maintainer here. The LOW-only spot-fix route is available.

### Triage

- Maintainer ruling, 2026-12-02: H2 fixed by test pins; H1 deferred to
  [`issues/list-region-refresh.md`](../../issues/list-region-refresh.md), which removes the
  routing it lives in.

## Review cycle 2

Scoped to cycle 1's three findings and their remediation (8b2cb5d, d27177b). The evidence is in
the worktree's gitignored `.local/review2/`.

- **Gate:** green. ruff passes; pytest runs 876 tests with no failures; the smoke passes all 16
  steps.
- **F1 is fixed:** "Show completed" hides completed subtasks at every depth. w2, w9 and a new w10
  are each killed by the new test, and the probe fails under w2.
- **F2 is fixed:** a history restore of a subtask's completion moves its parent's count live. o13
  is killed by the new test.
- **F3's parent row is fixed** (n1, cycle 1's behaviour, turns both new tests red), but not its
  class: G1 and G2.
- **The sort step's probes** now skip `display:none` cells. Three visible-column mutants still turn
  step 14 red, so the filter hides no real regression.
- **Mutants:** 56, cycle 1's set plus new ones. Every cycle-1 verdict holds; o9, o10 and o15 were
  re-aimed at this head and are killed. Survivors are as in cycle 1, plus n6 (equivalent: a
  subtask's homes mirror its parent's), n7 (G2) and n9 (equal on reachable input).

### Findings

#### [MEDIUM/CONFIRMED] G1: ticking a subtask in the pane from My Tasks sends a row My Tasks doesn't draw

- **Where:** `src/cairn/web/routes/tasks.py:388-390` and `:398`. `is_drawn(task_id, own=True)` is
  true for the task's own row whenever the request comes from My Tasks.
- **Failure scenario:** open your own task from My Tasks and tick one of its subtasks in the pane.
  The answer sends that subtask's row out of band; unless the subtask is yours too, My Tasks has no
  such row, and htmx logs `htmx:oobErrorNoTarget`. On base, no row was sent. The GOAL leaves My
  Tasks unchanged. The new test runs only the row and pane origins, never the subtask line.
- **Routing (the class):** an answer carries out-of-band rows only for rows the requesting page
  draws, from every origin, the subtask line included. Fix the own row for My Tasks, and pin it.
  The frozen base golden `restore-mine.uma` bounds the fix.

#### [LOW/CONFIRMED] G2: a row hidden by "Show completed" counts as drawn

- **(a) My Tasks:** ticking your open subtask under your own completed, hidden parent sends the
  parent's row.
- **(b) The project list:** with "Show completed" off, unticking a hidden completed subtask's line
  in its parent's pane sends that subtask's row.
- **Why LOW:** the same console error, on edge paths. A row ticked during the page's life stays
  drawn, so the database alone can't tell whether it is on the page. Neither choice is pinned (n7).
- **Routing:** seeded, with the same error on main from the pane of a task that isn't yours.

### Dropped by the reviewer after checking

- A restore that takes a parent's count from 0 to 1 draws a completed subtask: its pane is open,
  so the list shows completed tasks, and a reload draws the same row.
- n6 is not a leak: the routes and the API refuse home changes on subtasks, and the home writes
  cascade to descendants.


## Verification run

The evidence is in the worktree's gitignored `.local/review1/`.

- **The gate is green:**
  - ruff;
  - pytest, 539 tests (junit);
  - the browser smoke, all 16 steps (step 16 runs 19 subtask checks).
- **Driven in a real browser,** every R-ID holds:
  - R1–R10 at 1440 px and 375 px;
  - layouts from 320 to 1440 px with no sideways scroll at the deepest level;
  - the rights matrix per subtask;
  - open rows kept across a reload and a second device;
  - statement counts the same for 2 subtasks and for 40.
- **Mutants:**
  - 44 in all, with 37 killed.
  - Two survivors are findings: F1 and F2.
  - Five are equivalent on every reachable input: w3, w4, w5, s2 and s7, each with its reason in the log.
- **The goldens wrapper** runs the frozen gate with only its base changed. It caught 8 of 9 planted
  changes; the ninth is the gate's own additive allowance.

## Requirement → evidence

| R-ID | Status |
|------|--------|
| R1–R3, R6–R10 | ✅, live and by mutant |
| R4 | partly met: F2 |
| R5 | partly met: F1 |

## Findings

### [LOW/CONFIRMED] F1: a completed subtask deeper than level 1 is unpinned under "Show completed" off

- **Where:** `src/cairn/db/tasks.py:88`, the recursive step of the walk.
- **Failure scenario:** mutant w2 drops the completed filter on the recursive step. A completed
  subtask two levels down then shows with "Show completed" off, and so does anything under a
  completed level-1 subtask. The suite and step 16 stay green, because the fixtures complete
  subtasks only at level 1.
- **Routing (the class):** "Show completed" hides completed subtasks at every depth. Pin it at
  depth 2 or more, and under a completed level-1 subtask. Show w2 red. The reviewer's
  `probe_depth_completed.py` kills it.

### [LOW/CONFIRMED] F2: restoring a subtask's completion from history doesn't pin the parent's count

- **Where:** `src/cairn/web/routes/tasks.py:913`, the event chosen in `restore_value`.
- **Failure scenario:** mutant o13 forces that event to `"edit"`. Restoring a subtask's completion
  from the pane's history then leaves the open parent's done/total count stale until a reload.
  The path is reachable, because `completed` is restorable.
- **Routing (the class):** every way a subtask's completion changes updates the parent's count
  live, history restore included. Pin it and show o13 red, using the reviewer's
  `probe_restore_completed.py`.

### [LOW/CONFIRMED] F3: completing a subtask from My Tasks sends its parent's row with no target

- **Where:** `src/cairn/web/routes/tasks.py:387-388` and `:401`. In `_around`, `is_drawn` is true for
  any task when the request comes from My Tasks.
- **Failure scenario:** a person completes a subtask from its My Tasks row while its parent isn't
  in their My Tasks. The answer carries the parent's row out of band, and htmx logs
  `htmx:oobErrorNoTarget`. On base, no parent row was sent. The GOAL leaves My Tasks unchanged.
- **Routing (the class):** an answer carries out-of-band rows only for rows the requesting page
  draws. Fix `_around` for My Tasks. Pin that the answer from My Tasks holds no parent row (see
  `probe_mine.py`), and that the list and the pane still get theirs.

## Not findings

- **The `#detail-done-N` / `#detail-title-N` console noise** after an in-place row edit comes from
  `hx-push-url` on rows. That is on main already, and `issues/row-controls-push-url.md` records it.
- **The chevron's touch area** is a 44 px circle, the same convention `button.tick` uses.

## Human-gate triggers

None.
