---
slug: sorted-list-fixes
title: 'Sorted lists: milestones end their ties, rows still change section'
kind: fix
appetite: small
status: in_review
branch: sorted-list-fixes
base: main
current_phase: done
last_updated: '2026-12-04'
phases:
- id: P1
  name: A milestone ends the rows it ties with
  status: done
  satisfies:
  - R1
  - R2
  - R3
  depends_on: []
  parallel: false
  hammerable: false
  hill: downhill
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_list_sort.py tests/test_list_groups.py && uv run pytest
- id: P2
  name: A sorted list drags a row to another section
  status: done
  satisfies:
  - R4
  - R5
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: downhill
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest tests/test_list_view.py && uv run pytest && python3 ../../.local/foreman/smokelock.py uv run python -m tests.browser.smoke --steps 14-14 && python3 ../../.local/foreman/smokelock.py uv run python -m tests.browser.smoke --steps 14-14 --engine webkit
review:
  last_reviewed_commit: ''
  verdict: ''
  blocked_reason: ''
  cycle: 0
---

# TECH.md — Sorted lists: milestones end their ties, rows still change section

The **context engine and finite-state machine** for building this fix. The YAML frontmatter
above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/sorted-list-fixes/TECH.md`);
the per-phase checklists below are the work. Each phase's state moves with
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …` in the phase's own
commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Authoritative design:** this file (lean cycle, appetite small: no PLAN).

## Conventions (apply to every phase)

- Commit conventions, code style, and load-bearing invariants come from the repo's `AGENTS.md`.
  This change walks § Invariants 8 (the interface) and 9 (tests: goldens in a commit of their
  own).
- One commit per phase holding the code and this file's state change.
- A user-visible change updates the docs it touches in the same commit (`docs/api.md` for the
  order `/api/v1` answers).
- The smoke steps in `verify:` run alone, under the foreman's shared smoke lock, after the steps
  before them pass on the same tree. Probes use ports 8851–8860 only.

---

## Phase P1 — A milestone ends the rows it ties with
**Satisfies:** R1–R3 · **Depends on:** —

**Construction.** `ordering._key` wraps the sort's own value (`_value`, the old `_key`) as
`(value, milestone)`, and keeps None for a row with no value. A tie on the value then compares
`False < True`: ascending, the milestone comes after the tasks it ties with; descending, Python's
`reverse=True` sort is stable and reverses the comparison, so it comes before them. Equal pairs
(two milestones, two tasks) keep the manual order both ways, and a valueless row, milestone or
not, stays in the manual-order tail. Every surface already calls `ordered`, so the list, its
lanes, the board's cards, `/api/v1` and the MCP get the one answer with no second pass. Every row
query that reaches `ordered` selects `t.milestone` (`tasks._ROW_COLUMNS`).

- [x] Red first, on the base: `tests/test_list_sort.py::test_a_milestone_ends_the_rows_it_ties_with`
  (due, assignee, team and a number field, both directions; milestones among themselves in manual
  order; an undated milestone unmoved) and `::test_a_milestone_ends_its_ties_in_each_lane`
  (grouped by assignee), log in `.local/p1-red.txt`.
- [x] `ordering._key` / `_value` as above; the module docstring names the exception to "ties keep
  the manual order".
- [x] `docs/api.md`: the tie rule for a milestone.

## Phase P2 — A sorted list drags a row to another section
**Satisfies:** R4, R5 · **Depends on:** P1

**Construction.** The list takes the board's sorted drop as it is. While sorted, an editor's rows
containers carry `data-sortable-tasks` with `data-no-reorder` (`components/section.html`), and
rows keep their grip (`components/task_row.html`); `cairn.css` loses the rule that hid a grip in a
sorted list. `cairn.js` is unchanged: its Sortable for a `data-no-reorder` list has `sort: false`,
so a drag within one section or lane puts the row back with no request (`dropped` sees the same
list and index), and a drop from another sends only the project and the section, no neighbours.
A grouped list's rows join only lanes of their own value (`taskGroup`), so "another lane" is the
row's lane in another section, as in the manual list. A viewer's containers carry neither
attribute, as before. The sort control already names the sort ("Sorted by …"), which is the cue;
no new message.

**Where a sorted drop lands in the manual order:** last in the target section. `/t/{id}/move`
with no `above` or `below` places the task at the end of the section (`write.place_task`), the
board's sorted drop exactly; the redraw then draws it in its sorted place.

- [x] Red first, on the base: `tests/test_list_view.py`'s sorted-list test (grips, Sortable and
  `data-no-reorder` for an editor, none for a viewer; a drop naming only the section lands last
  in it) and step 14 (`tests/browser/sorting.py`: a mouse drag within Program posts nothing; one
  into Venue moves the row there, drawn in its sorted place; a touch drag brings it back), logs
  in `.local/p2-red-*.txt`.
- [x] `components/section.html`, `components/task_row.html`, `projects/list.html`: the sorted
  list's drag, and the header comments that described the old rule.
- [x] `cairn.css`: drop `.list[data-sorted] .task-row__grip { visibility: hidden; }`.
- [x] The pins of the old rule follow it: `tests/test_board_view.py` (the list's drop targets,
  sorted: Sortable, no reorder) and `tests/test_group_folds.py` (sorted lanes keep their value
  and take no reorder).
- [x] Goldens: unchanged (no golden draws a sorted list), so no goldens commit.
- [x] Deferral ledger: nothing deferred.
