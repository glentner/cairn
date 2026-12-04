# GOAL — Two fixes to a sorted list: milestones end their ties, rows still change section

> **Origin spec.** The *what* and *why* — the locked contract `code-review` grades against.
> The *how* lives in [`TECH.md`](TECH.md) (lean cycle: no PLAN).

- **slug:** sorted-list-fixes
- **kind:** fix
- **appetite:** small · *the sort key in `cairn.db.ordering`, and the list's drag while sorted
  (its templates and one CSS rule). No schema, no API shape, no new store.*

## Problem

A sort is stable over the manual order (`cairn.db.ordering`): rows that tie on the sorted value
keep their manual order. A milestone usually shares its due date with the work that finishes on
it, so in a list sorted by due date the milestone lands wherever the manual order put it among
those ties, often in the middle of them. It reads as one more task rather than the stretch's end.

While a list is sorted, nothing drags but sections: rows have no grip and their containers no
Sortable (`projects/list.html`, `components/section.html`). That keeps a drag from writing a
manual order the sorted list doesn't show, but it also takes away the list's only way to move a
task to another section or lane. The board already does the other half: sorted, its cards drag
between columns but not within one (`data-no-reorder`).

Both found by the maintainer using a real project, 2026-12-04.

## Outcome / vision

A milestone that ties with tasks on the sorted value is drawn at the end of their run, read in
the sort's direction. Sorting changes how a list is read, not where a task can be moved: a row
drags to another section or lane as a board's card does, and lands where the sort puts it there.

## Acceptance criteria (the contract)

P1, milestone at the end of its ties:

- **R1** — WHEN a list is sorted and a milestone ties with other rows on the sorted value, the
  milestone SHALL come after them in an ascending sort and before them in a descending one. This
  applies to every sort key, not only dates.
- **R2** — Ties among milestones, and among tasks, keep the manual order, as now. Rows with no
  value still follow in manual order; a milestone with no value is not moved.
- **R3** — One answer from `ordering` for every surface (list, its lanes, the board's cards,
  `/api/v1`, the MCP), as today. Construct it in the sort key; don't add a second pass.

P2, a sorted list still moves a task between sections:

- **R4** — WHEN a list is sorted, an editor SHALL be able to drag a row to another section, or
  another lane of a grouped list, by mouse and by touch, and it SHALL land in its sorted place
  there, as a sorted board's card does. In the manual order it joins the target section where the
  board's sorted drop puts it (read the board's drop to match it, and say which in TECH).
- **R5** — A drag within one section (or lane) of a sorted list SHALL NOT reorder it (no request,
  or a request the server treats as no move). Rows regain their grip while sorted. No new message
  is required; if the existing sort control already names the sort, that's the cue. Add a cue
  only if it's a one-line, obvious change.
- Viewers still can't drag. Sections still drag as now.

## Non-goals (no-gos)

- Other sort changes.
- The board.
- The milestone's look.

## Clarifications

- The maintainer's rulings of 2026-12-04 settle both seeds' open notes: R1 holds for every sort
  key, not only dates; a sorted drop joins the target section where the board's sorted drop puts
  it in the manual order; the sort control, which already names the sort, is the cue that a
  drag within a section doesn't reorder (resolved 2026-12-04, the maintainer).

## Related materials

- Seeds: [`issues/milestone-bookends-sort.md`](../../issues/milestone-bookends-sort.md),
  [`issues/drag-between-sections-when-sorted.md`](../../issues/drag-between-sections-when-sorted.md)
