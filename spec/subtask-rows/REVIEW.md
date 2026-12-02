# REVIEW — Subtasks as rows in the list

> Adversarial QA by `code-review`, run in an isolated, clean context (a subagent), graded against
> [`GOAL.md`](GOAL.md) and `AGENTS.md` § Invariants only. Every finding cites an executed command.

- **Reviewed commit:** 0881d32  ·  **Base:** feature/section-groups (e83f2ef)  ·  **Date:** 2026-12-02
- **Verdict:** changes-requested
- **Cycle:** 1 of ≤3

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
