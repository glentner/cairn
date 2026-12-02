---
status: adopted:list-wide-columns
kind: feature
appetite: small
lane: public
---

# Let the list scroll sideways, with the task column pinned and columns sized to their content

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

A project with real fields outgrows the list. The list is capped at 1080 px. The task name column
takes what is left after the fixed columns. Each field column has a fixed width by type
(`fields.WIDTHS`: 120 px for a single select, 152 px for text and so on), whatever its labels
are. So once a project has several fields:
- names, pills and text are cut short;
- the task name column shrinks until titles are hard to read;
- a wide screen doesn't help, because the list never grows past its cap.

## Why it was deferred

The list-sort cycle took "no sideways scroll" as the reading of a review finding. Smoke step 14
and subtask-rows' layout checks assert it. Raised by the maintainer on 2026-12-02, after a real
project (imported from another tracker) filled the list.

## Outcome / vision

On a desktop or tablet, the list uses the width it is given. When its columns need more room
than that, it scrolls sideways, the way a spreadsheet does:
- **The task column stays pinned** on the left (checkbox, title, subtask chevron), so you always
  know which row you are on.
- **The column names stay pinned** at the top, as they do now.
- **Each column starts wide enough for what it holds.**
  - A select, team or person column's width comes from its longest label, up to a cap.
  - Dates, date-times and numbers keep their natural fixed widths.
  - Free text gets a plain default with a cap.

Phones keep today's layout, where field cells are hidden.

## Sketch of the acceptance criteria

- **R1** — WHEN a project's columns need more width than the list has, the list SHALL scroll
  sideways. The task column and the column names SHALL stay in view while it does.
- **R2** — A single-select, multi-select, team or person column's default width SHALL fit its
  longest label, up to a cap. Labels that still don't fit SHALL be cut with an ellipsis and show
  in full on hover or focus.
- **R3** — The list SHALL NOT be capped narrower than the window on wide screens.
- **R4** — At phone width the list SHALL look and behave as it does today.
- **R5** — Section and group headers, add rows, subtask rows and drag SHALL work as they do
  today, inside the scrolled list.

## Notes

- **Widths are computed on the server.** It knows every select's options, every team's name and
  every person a person column can hold. It can set `--field-cols` in `ch` units from the
  longest label, with no measuring in the browser.
- **The task column's own width** needs a floor, so a title stays readable even when many fields
  are present.
- **Reversals.** This deliberately reverses the "no sideways scroll" reading for the list.
  - List-sort's GOAL R8 (the phone header never scrolls sideways) still holds.
  - Smoke step 14's layout checks and subtask-rows' checks change on purpose. Say so in the GOAL.
- **Order.** Subtask rows (#15) reshaped the same grid and have landed, so this builds on them. Draggable widths
  (`issues/list-column-widths.md`) build on this.
- **Found by:** the maintainer, 2026-12-02.
