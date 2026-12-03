# PLAN — Put the due date first in a task's fields, so it sits in the same place on every row

> **Status:** Draft for review · **Last updated:** 2026-12-03
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). The prototype this plan was dry-run on
> is [`research/prototype.patch`](research/prototype.patch), its tests
> [`research/red-tests.patch`](research/red-tests.patch).

## 1. Summary

The row draws its fields once, in `components/task_row.html`; both layouts read that order. So
the fix is to move the due date's cell to the front of `.task-row__meta`, and have the two things
that name or size the columns, the heads (a project's list, My Tasks) and the grid tracks in
`cairn.css`, follow it. On a phone the line under the title already follows the markup, so the
date leads it. The one thing the reorder alone gets wrong is an undated row: its due cell still
holds a space and is still an item on the phone's line, now at the front (8 px in, measured). The
cell is drawn empty when there is no date, and the phone's line leaves out an empty item, one rule
that also covers the assignee's cell. One phase, about ten production lines changed, none added
net.

## 2. Design

Today, on base `1ebb682` (`.local/row-meta-order/probe.py`, and the red runs below):

- `task_row.html` draws `.task-row__assignee` (avatar, team pill), then `.task-row__due`, then a
  `.fcell` per field column, inside `.task-row__meta`: `display: contents` on a wide screen, so
  each is a grid cell; a wrapped flex line under the title on a phone (B18).
- The heads name the same order: `projects/list.html` (Assignee, Due date, then each field), and
  `mine/list.html` (Assignee, Due date). A team's and a person's page draw their rows on My
  Tasks' grid (`.list--mine`) with no head.
- The grid tracks name it a third time, in `cairn.css`: `.list`'s `--cols` (My Tasks, team and
  person lists: `156px 112px`), a project list's `--cols` from 720 px (`--w-assignee … --w-due`),
  and My Tasks beside the pane (`104px 84px`).
- On the phone's line, `.task-row__assignee:not(:has(*))` hides an empty assignee cell, and
  `.fcell:has(.is-empty)` an empty field; nothing hides an empty due cell, which holds a space.

Changes:

1. **`components/task_row.html`.** Move the `.task-row__due` span to the front of
   `.task-row__meta`. Trim the whitespace inside it (`{{-` … `-}}`), so an undated row's cell
   is `<span class="task-row__due"></span>`, and trim the assignee cell's the same way, so an
   unassigned, teamless row's is empty too. Rewrite the header comment's order sentences.
2. **`projects/list.html`, `mine/list.html`.** Swap the Assignee and Due date head cells; fix the
   comment's two order sentences. Sort keys, handles and widths are by each column's identity
   (`data-col`, `--w-due`, `widths` in the view store), never its place, so nothing else moves
   and no stored width changes (R2).
3. **`cairn.css`.** Swap the Due date and Assignee tracks in the three `--cols` (each keeps its
   own width: Due 112 px and Assignee 156 px, or 84 and 104 beside the pane, or the person's or
   project's set width). In the phone block, replace `.task-row__assignee:not(:has(*))` with
   `.task-row__meta > :empty { display: none; }`: an item with nothing in it takes no place on the
   line. A field's cell keeps its own rule, since it holds its editor even when empty. Fix the two
   comments that list the order.
4. **Tests** (red on base, from `research/red-tests.patch`):
   - `tests/test_row_order.py` (new): a dated row's cells are due, avatar, team pill, then field,
     in a project's list and in My Tasks, and the head names Due date before Assignee (before
     Room); an undated row's due cell is empty, a dated one's isn't.
   - `tests/browser/step10.py` (the phone smoke, step 10): on My Tasks and the workshop's list at
     393 px, every dated row's date sits at the start of its line, and no line holds an item drawn
     with no width (`lines_lead_with_the_date`).
   - Kept honest, by selector: `tests/test_teams.py:152` read a row up to its due cell to find the
     team pill before it; it reads to the row's end (`task-row__open`) instead.
     `tests/browser/widths.py`'s `_LINE` took the head's first `.list__col` for Assignee; it finds
     each built-in column by its handle (`data-col`), and now checks Due date's cell under its
     name as well as Assignee's and the first field's.
   - Pinning the new order: `tests/test_column_widths.py` (every named column's handle, in head
     order) and `tests/test_list_view.py` (every column name's sort button, in head order) list
     Due date before Assignee; the latter reads the sorted Due date button at its new place. The
     prototype's full suite found both.
5. **Goldens.** Rewritten with `CAIRN_GOLDEN=write`, in a commit of their own (§ Invariants 9).
   `verify/goldens_reorder.py` shows the rewrite is only the reorder (R5).

### Design fit

- **Seam:** `task_row.html`'s `.task-row__meta`, the one place a row draws its fields, which both
  layouts already read.
- **Adds:** no concept. One rule on the phone's line, "an empty item takes no place", which
  replaces the assignee-only one.
- **Cost:** production lines changed, not added: 3 in `task_row.html` (the move and two trims),
  2 head cells, 3 tracks and 1 rule in `cairn.css`; comments apart. Net about 0.
- **Case analyses:** none grown. The empty-item rule covers the due and assignee cells by one
  selector instead of one per cell.
- **Deleted:** `.task-row__assignee:not(:has(*))`, the assignee's own empty rule.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1   | The due cell first in `.task-row__meta` (task_row.html); the heads and the three `--cols` follow; no CSS `order`, so screen-reader order is the markup's. `test_row_order.py`; `verify/row_meta.py` (`phone`, `wide`). |
| R2   | Heads and tracks swapped together; widths by identity, untouched. `widths.py` `_LINE` (Due date and Assignee under their names, set widths); `verify/row_meta.py` `wide` (Ada's set widths, Bo's and My Tasks' starting widths, each on its own column). |
| R3   | The date leads the markup, so it leads the phone's line. `step10.py` `lines_lead_with_the_date`; `verify/row_meta.py` `phone`, all 32 combinations and My Tasks. |
| R4   | The due cell empty when undated; `.task-row__meta > :empty { display: none; }`. `test_row_order.py` (empty cell); `step10.py` (no zero-width item); `verify/row_meta.py` `phone` (first item at 0, every gap the line's). |
| R5   | Goldens rewritten alone; `verify/goldens_reorder.py` applies the intended change to the base's goldens and requires byte equality. |

## 3. Invariant gate (AGENTS.md constitution check)

Walked before the design and again after it. Touched: § 8 (the interface), § 9 (tests), §
Conventions. No high-blast-radius path; no coupled-core file (`static/` changes CSS only, no
asset the service worker names changes its list; `assets.VERSION` follows the file's content as
for every CSS change).

- § 8, every width from the start (B18): one set of templates still; the phone's line keeps its
  pills and taps; the 44 px targets and 16 px inputs are untouched; nothing new on hover.
- § 8, a change answers with the page: rows are drawn by the same template on load and on redraw,
  so a redraw draws the new order.
- § 9, goldens: rewritten by the command, in a commit of their own.
- § 9, made-up people only: the tests' and gates' names are invented, at `example.org`.
- § Conventions: no spec ids in `src/` or `tests/` (`verify/no-spec-ids.sh`); a user-visible
  change updates the docs it belongs to: no doc names the column order (grep of `README.md`,
  `docs/`), so none changes. The spike's `DESIGN.md` § List, which describes the old order, is
  frozen and is not edited.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| —         | —         | — |

## 4. Rabbit holes (resolved)

- **Research:** skipped by the brief (lean path, `kind: fix`, appetite small, root cause
  reproduced). The adversarial pass below ran.
- **Does the reorder alone fix the phone?** No. The probe's `--preview` (CSS `order: -1` on the
  due cell) put every dated row's date at 0 px and every undated row's first item 8 px in, since
  the empty cell moved to the front with its gap. Hence the empty-item rule (R4).
- **Why `:empty`, not a class.** Text can't be matched by `:has()`, and a whitespace-only cell
  isn't `:empty`; trimming the cell's whitespace makes the existing markup answer the question.
  The goldens' normaliser already drops whitespace between tags, so trimming the assignee cell
  changes no golden; trimming the due cell drops the spaces round a date's text (R5 names it).
- **Adversarial pass** (the planner's own, on the GOAL and this design, against the gates):
  - *A visual-only reorder* (`order: -1`): passes a screen check, fails R1's reading order. The
    gates read the markup's order (`test_row_order.py`, and `row_meta.py`'s item kinds in DOM
    order), so it goes red.
  - *Hiding the empty cell with `visibility` or a zero width*: still an item with a gap. Both the
    smoke and `row_meta.py` count any drawn item with no width as red, and `row_meta.py` checks
    every gap on a line equals the line's own.
  - *Heads swapped, tracks not*: every cell still sits under its name, since head and rows share
    the tracks, so an alignment check alone passes. `row_meta.py` checks the drawn widths per
    column (Ada's set 160/220, the starting 112/156), which swap. Mutant run on the prototype:
    red, `{'due': 220, 'assignee': 160}`.
  - *A narrow view* (My Tasks' `104px 84px`, beside a pane or on a tablet): the same swap, drawn
    only when the view is 720 px or narrower. `row_meta.py` adds My Tasks at 760 px, where the
    view's content is 696 px, and checks 84/104.
  - *The goldens gate passing a broader change*: it rebuilds each golden from the base's by the
    intended rewrite and needs byte equality; a file the rewrite can't parse stays as the base's
    and so differs. Mutant (one date's text changed): red. It is red when nothing moved, so it
    can't pass vacuously.
  - *A dropped rule found by a later reformat* (whitespace back in the due cell):
    `test_row_order.py`'s empty-cell test and both browser checks go red.

## 5. Risks & open questions

- **Sibling cycles.** `safari-and-touch` changes every `tests/browser/` file, `step10.py` and
  `widths.py` included; this cycle's edits there are a few lines each, in places its diff does
  not touch today, so a merge is textual at worst. `list-header-scrolls-off` changes `cairn.css`
  from line 694 and `tests/browser/columns.py`; this cycle's CSS hunks are at lines 643, 666,
  1762, 2040 and the phone block, and it does not touch `columns.py`. No new smoke step or port.
- **The pane and the menus keep their own order** (non-goal): the pane still reads assignee, team,
  due. `column-order` decides whether they follow.
- **R5's wording.** The goldens also lose the spaces round a dated cell's text, not only an
  undated cell's; the GOAL's R5 is reworded to say so, with a dated sub-note (a code fact the
  ruling didn't foresee; the readings agree).

## 6. Verification strategy

One phase; its gate, in order: `verify/no-spec-ids.sh`, ruff check and format, the new and the
touched tests (`test_row_order.py`, `test_teams.py`, `test_column_widths.py`,
`test_list_view.py`, `test_row_html.py`), the goldens gate, the
matrix gate (`verify/row_meta.py`, ports 9113+), `tests.browser.widths` and `tests.browser.step10`
on ports of this cycle's own (9115, 9112), the full pytest, then the smoke alone under the shared
lock.

Red on base (`1ebb682`, logs under `.local/row-meta-order/logs/`): `test_row_order.py` 4 of 4
(the row's order, the undated cell's space); the two head-order pins in `test_column_widths.py`
and `test_list_view.py` (index 1 is Assignee); step 10 (My Tasks, "Draft the call for papers" due at
28 px); `row_meta.py` (My Tasks row order `assignee, due`); `goldens_reorder.py` (36 files differ
from the intended rewrite). `widths.py` with its new selectors is green on base, as it should be:
it finds columns by identity, so it holds in either order.

What no gate sees, for a human at review: the before/after screenshots (phone list, My Tasks,
desktop list) under `.local/row-meta-order/`, for whether the date leading the line reads well and
the wide Due date column one place left looks right.
