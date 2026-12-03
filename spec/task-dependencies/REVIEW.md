# Review: task-dependencies

## Cycle 1: blind, at 202b2ec (2026-12-03)

One fresh reviewer worked from:
- the GOAL;
- the rubric, without Verdict & loop;
- the mutation guide;
- the diff against 547abf6, with `spec/` excluded.

It ran the gate and the full smoke: 20 steps, green. It drove the real program in Playwright at
1440 and 375 px on throwaway servers, with four invented people:
- an owner with a public project and a private one;
- an editor;
- a viewer who can't see one of the two linked tasks;
- an assignee on a team who can't edit the blocked task.

It ran 99 probe checks and planted 34 mutants; 32 were killed. Evidence is in
`.local/review1/`.

| ID | Grade | Where | Finding |
|---|---|---|---|
| F1 | LOW, CONFIRMED | `tests/test_dependency_pane.py`, `test_the_choices_are_tasks_it_could_wait_on` | The check that the choices leave out the task and its blockers could not fail. Its fixture made them the oldest matches, so a search ranked them past the eight choices either way. Two mutants of the filter in `routes/tasks.py` → `blocker_choices` survived. |

**Requirements.** R1–R9 met. The evidence matrix, by person and width, is in the reviewer's
hand-back. In short:
- **Statements per request:** R9 is flat. 20 and 200 rows cost the same on the project, team,
  My Tasks and person pages.
- **Hidden tasks:** they don't show in panes, marks, counts, history, the API or the MCP.
- **Loops:** loops are refused, including a loop through a task the viewer can't see.
- **Completing a blocked task:** every web control that completes it asks first, and completing
  over the API never asks.
- **Redraw:** after every change, the list and the pane match a reload.

**Scope.** None found. Asking before a History "Restore" that would complete a task counts as R6
("any web control that completes").

**Observations.**
1. **Two quick picks on a slow network:** one POST goes out, and the pane matches a reload.
2. **A redraw empties the choices but keeps the text.** If a redraw lands while choices are open,
   the morph keeps the typed text (held) but empties the choices. No R-ID covers it, so it is
   seeded as `held-search-choices` for the next roadmap tidy. The rule belongs in the morph's
   held-state rule, not in this control.
3. **High-blast-radius list:** `db/dependencies.py` now holds a § 1 visibility rule (it splices
   `TASK_VISIBLE`). It is not on AGENTS.md's high-blast-radius list. `activity.py` is a precedent
   for an invariant file off that list, so it is left as it is. Widening the list is for a later
   tidy.

## Foreman ruling (2026-12-03)

F1 is fixed by the foreman in 6e088a7. The test now makes the task and its three blockers last,
so a search ranks them first. Each of the two surviving mutants now turns it red:
- `taken = {task_id}`: first `E` line `AssertionError: [19, 18, 17, 14, 13, 12, ...]`;
- `taken = {blocker ids}`: first `E` line `AssertionError: [20, 14, 13, 12, 11, 10, ...]`.

The file was restored from its saved text. The change is test-only and smaller than a second
blind pass, so the foreman verified it directly.

**Verdict: approved.**
