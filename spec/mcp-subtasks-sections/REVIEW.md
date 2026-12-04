# Review: mcp-subtasks-sections

## Cycle 1: blind, at 0c9b903 (2026-12-03)

One fresh reviewer worked from:
- the GOAL;
- the rubric and the mutation guide;
- the diff against 4649a84, with `spec/` excluded.

It ran the gate (pytest 5,639) and the full smoke alone under the lock, 26 of 26 in Chromium and
in WebKit. It drove a real `cairn serve` as five invented people (an owner of a public and a
private project, a listed editor, an assignee, a viewer, someone who can't see the private one),
about 90 steps over `/api/v1` and the same over MCP streamable HTTP with a key: the two surfaces
match on every step (outcome, sentence, activity rows; nothing changed on any refusal; hidden and
missing answer alike). It compared the web's section and subtask controls with the base tree, 51
steps, and planted 46 mutants: 45 killed. Evidence is in `.local/review1/`.

| ID | Grade | Where | Finding |
|---|---|---|---|
| F1 | MEDIUM, CONFIRMED | `routes/projects.py:522-523` (`move_section`) | The web's section drop now reads only `above` and drops `below`; a stale or missing `above` becomes "first". Base passed both neighbours to `sections.move`. A section dropped beside a neighbour another editor deleted goes to the top instead of where it was dropped (above deleted, below B: base ACBDE, HEAD CABDE; stale page, above A below E: base no move, HEAD ACBDE). Breaks R7 ("exactly as it does today"). The comment at :523 is wrong. No test covers it. |
| F2 | MEDIUM, CONFIRMED | `api/write.py:461` (`section_name`) | Mutant `name-unfolded` (`" ".join(name.split())` → `name.strip()`) survives 94 tests. The code is right (the HTTP probe stores "a b" and accepts a name that folds to 120); the folding has no test. |
| O1 | LOW, CONFIRMED | `api/schemas.py:45` (`NewSubtask.project_id`) | An explicit `"project_id": null` on `POST /api/v1/tasks/{id}/subtasks` is a 400 type error, while the MCP's `project_id=None` succeeds and `"section_id": null` is accepted on the same route. |

Not graded: base logged a cut name with a trailing space where HEAD logs it stripped (better);
the four web handlers import `write` inside the function to break an import cycle (no simpler
design shown).

**Requirements.** R1–R6 and R8 met; R7 partly (F1). **Invariants** §§ 1, 2, 7 hold. The only
high-blast-radius path touched is `web/mcp.py`; no finding is in it. **Scope.** None.

## Foreman ruling (2026-12-03)

Changes requested.

- **F1:** the web's drop keeps base's meaning, by construction: one resolver turns the page's
  (`above`, `below`) into the shared action's `after_id`, or into no move, reproducing what
  `sections.move` did with both neighbours on base, including a stale or stray neighbour. The
  test is the reviewer's table: every case in `.local/review1/moves-base.json` gives base's
  order. Fix the comment.
- **F2:** pin it: a name with runs of spaces is stored folded, and a name that folds to 120
  characters is accepted.
- **O1:** make it consistent: on the REST subtask route an explicit `null` `project_id` is the
  same as leaving it out, as `section_id` and the MCP already are. A number is still refused with
  the action's sentence.

## Cycle 2: blind fix check, at 21fbf37 (2026-12-04)

A fresh reviewer checked the fix (8d0aae5..c461950) and the merge of main (03096f5) against cycle
1's findings and the ruling, reusing cycle 1's harnesses. Gate green (pytest 5,660); the smoke
alone under the lock, 26 of 26 in Chromium and in WebKit. Evidence is in `.local/review2/`.

- **F1:** carried out. `probe_moves.py` matches base on 14 of 14; the two added rows' expectations
  come from base's route; 5,603 of 5,603 random drops applied to copies of base's own state
  (stale, deleted, self, junk and other-project neighbours, ties, crowded pairs) give base's order.
  The comment is accurate.
- **F2:** carried out; `name-unfolded` is killed.
- **O1:** carried out; a null `project_id` gives 201 on REST as on the MCP; a number is refused
  with the action's sentence.
- **REST and MCP** unchanged from cycle 1 (0 of 81 and 0 of 85 steps differ). **The merge**
  resolved no conflicts and disturbed nothing.

| ID | Grade | Where | Finding |
|---|---|---|---|
| D1 | DESIGN | `routes/projects.py:527, 532, 556-557` | The `NO_MOVE` sentinel is removable: `write._place` already makes a place the section holds a no-op. 11,582 random drops with and without it differ in nothing (mutant `drop-no-nomove` equivalent). |
| O1 | OBSERVATION | the drop's stored positions | Runs of drops can end in a different order than base, only after a drop from a stale page: base wrote the midpoint of the page's two neighbours, HEAD that of the section it follows and the next. No first difference ever comes from a fresh page; HEAD's result is the one the stale page showed. |
| O2 | LOW, coverage | the resolver | Mutant `drop-self-not-a-neighbour` survives; only a hand-made request naming the section as its own neighbour reaches it, and the code is right there. |

## Foreman ruling (2026-12-04)

Approved.

- **D1:** accepted as simpler, not worth a cycle of its own: the next cycle that changes
  `routes/projects.py`'s drop removes the sentinel.
- **O1:** R7's "exactly as today" is met per drop, which is what a person sees; a run's order
  after a stale page follows that page, which is the better outcome. Accepted.
- **O2:** unreachable from the page; noted, no seed.
