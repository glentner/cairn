# Review: milestones

## Cycle 1: blind, at 4bd9ec0 (2026-12-03)

One fresh reviewer worked from:
- the GOAL;
- the rubric, without Verdict & loop;
- the mutation guide;
- the diff against e00d7ed, with `spec/` excluded.

It ran the gate and the full smoke: 21 steps, green. It drove the real program in Playwright at
1440 and 375 px with touch, with four invented people:
- an owner with a public project and a private one;
- an assignee who can't see the private blocker;
- a member of the owning team;
- a viewer.

It ran 99 probe checks and planted 26 mutants; 25 were killed. Evidence is in
`.local/review1/`.

| ID | Grade | Where | Finding |
|---|---|---|---|
| F1 | LOW, CONFIRMED | `tests/test_milestones.py` → `logged` | The check that a milestone's activity row holds booleans ran after `json.loads`, where `0 == False`. A row storing `0`/`1` (mutant `activity-no-bool`) passed. No surface reads that row's `before`, so the mutant is equivalent on what anyone sees. |

**Requirements.** R1–R7 met.
- **Who can mark:** marking from the pane, the API and the MCP follows editing rights. A viewer
  sees plain text and gets a 403.
- **The diamond:** it shows on every list, a subtask row and the parent's subtask line, and the
  row's height is unchanged.
- **The count:**
  - it counts only the blockers the viewer can see, and follows add, trash, restore and ticks;
  - a milestone never shows both the count and the hourglass;
  - the parent's line has no count.
- **Completing:** the confirm counts the viewer's open blockers.
- **History and redraw:** each change writes one activity row with `via_api`. After every change
  the list and the pane match a reload.

**Scope.** None.

**Observation (not this change).** The API takes `1` for `true` on `milestone`, as it already
does on `completed`: msgspec's lax decoding.

## Foreman ruling (2026-12-03)

F1 is fixed by the foreman in 9cbcf81. `logged` now asserts that both sides are JSON booleans,
and the `activity-no-bool` mutant turns the milestone tests red. The file was restored from its
saved text. The change is test-only, so the foreman verified it directly.

**Verdict: approved.**
