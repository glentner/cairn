# REVIEW — Subtasks as rows in the list

> Adversarial QA by `code-review`, run in an isolated, clean context (a subagent), graded against
> [`GOAL.md`](GOAL.md) and `AGENTS.md` § Invariants only. Every finding cites an executed command.

- **Reviewed commit:** d27177b  ·  **Base:** feature/section-groups (4b869ad)  ·  **Date:** 2026-12-02
- **Verdict:** changes-requested
- **Cycle:** 2 of ≤3, scoped (cycle 1 at 0881d32, below)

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
