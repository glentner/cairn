# Review: pane-rights-before-render

## Cycle 1: blind, at 51bb9d0 (2026-12-03)

One fresh reviewer worked from:
- the GOAL;
- the rubric, without Verdict & loop;
- the mutation guide;
- the diff against 53e6290, with `spec/` excluded.

It ran the gate (pytest 5,264, exit 0), the change's own gate, and the smoke alone under the lock
(22 of 22). It enumerated all 31 template asks and every handler that draws them, probed 50
surfaces on base and head (statuses, statements, HTML), drove the real program with 1,196 GETs as
four people (no 5xx, no `Unsettled` in the log), and planted 20 mutants: 17 killed, 3 survived.
Evidence is in `.local/review1/`.

| ID | Grade | Where | Finding |
|---|---|---|---|
| F1 | HIGH, CONFIRMED | `routes/tasks.py` `pane_context`; `web/http.py` `settle` | The pane in a page and `redraw` spend 1–2 more rights statements than base when the list already settles the pane's task and home (a task with no subtasks: the common case). `settle` asks again for keys already settled, and the pane and the list settle separately. R3 unmet on ordinary input; the spec gate's world (2 unsettled subtasks) hides it. |
| F2 | LOW, CONFIRMED | `http.settle(task=…)` | Every `task=` settle also counts blockers, so notes, people, attachments and the viewer spend a blocker statement no template on them reads (0 → 1). |
| F3 | LOW, coverage | the suite | Nothing in the suite pins R3: three mutants that only add rights statements on surfaces the probe doesn't record survive. |

**Requirements.** R1, R2, R4–R9 met; R3 not met on common data (F1). No production 500 found;
every answer equals `can_edit`'s, including a task in two homes.

**Scope.** `routes/views.py` changed by the forced keyword rename only.

## Foreman ruling (2026-12-03)

Changes requested. F1 and F2 are one class: a settle that asks for more than the request's
templates will read. Fix both by construction:

- **`settle` is idempotent per request:** a key already settled is never asked again, and a
  request that draws both a list and a pane settles their tasks in one statement per action, not
  two (collect the pane's ids into the list's settle, or the reverse; whichever reads simpler).
- **One keyword per question a template asks:** the blocker count is its own keyword
  (`blockers=[…]`), settled only where a template reads it; `task=` no longer implies it.
- **Pin R3 in the suite (F3):** for the surfaces F1 names (pane in a page and a redraw, for a
  task with no subtasks and one whose subtasks are on the list) and the three survivors' surfaces
  (a subtask's pane, the comment editor, a person and a team picker), assert the statements spent
  equal base's, written as the contract (no more than base) and checked against base's numbers
  in the build evidence. Each survivor is killed.
- R3's gate check gains the F1 world.
