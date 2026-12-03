# Review: row-meta-order

## Cycle 1: foreman, at 566425f (2026-12-03)

A foreman-scoped review: the change is a reorder of one row's items, its column heads and the
grid's tracks (`src/`: +25 / −22, code net 0), with every requirement held by a check that was
red on base.

- **R1, R3, R4:** `tests/test_row_order.py` (4 of 4 red on base) and `verify/row_meta.py`; at
  375 px all 16 dated rows lead with the date at 0 px and all 16 undated rows start at 0 px, in a
  project's list and in My Tasks, with no empty item.
- **R2:** at 1280 px both heads read Due date then Assignee over their cells; set widths (160 /
  220) and the starting widths stay on their own columns, as do My Tasks' narrow-view widths.
  The head-order pins in `test_column_widths.py` and `test_list_view.py` were red on base.
- **R5:** the goldens gate: 42 files, 172 rows and 26 heads moved, the due cell's surrounding
  spaces trimmed (the GOAL's 2026-12-03 sub-note), nothing else.
- **Mutants:** dropping the `:empty` rule, unswapping the wide grid's tracks, unswapping My
  Tasks' narrow tracks and editing one golden each went red.
- **Gate on the tree merged with main (#38, #39):** ruff; pytest 5,303, 0 failures, 244 s (base
  244.6 s); the smoke alone under the lock, 22 of 22.
- **Screens:** `after-phone-list.png` and `after-desk-list.png` read as intended: the date leads
  the phone line, and Due date sits left of Assignee on a wide screen. A long team name still
  clips in its column, as before (the `team-pill-ellipsis` seed).

## Foreman ruling (2026-12-03)

Approved. The trimmed due cell is a golden-only change and the GOAL records it.
