---
status: adopted:row-meta-order
kind: fix
appetite: small
lane: public
---

# Put the due date first in a task's fields, so it sits in the same place on every row

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

On a phone, a row's fields are one wrapped line under the title (B18), in the order the row
draws its cells (`components/task_row.html`, `task-row__meta`): the assignee's avatar and the
team pill, then the due date, then the project's field columns. A field with nothing in it takes
no room. So the due date moves from row to row: it comes third after an avatar and a team, first
when neither is set, and on a second line when the pills before it wrap. Scanning a section for
what's due means reading every line. A wide screen draws the same order as columns: Assignee
(with the team), Due date, then the fields.

## Why it was deferred

Seen on a phone (375 px) in a real project on 2026-12-02, after `list-wide-columns` had landed.
The order is the spike's, on `main` since 0.1.0. It waits for `list-column-widths`, which reworks
the same header.

## Outcome / vision

- The due date comes first, on a phone and on a wide screen alike. On a phone it is the line's
  first item whenever a task has one, so dates line up down the list.
- The rest follow in a fixed order: assignee and team, then the project's fields.
- One order, drawn once, for both layouts. `column-order` builds on it.

## Sketch of the acceptance criteria

- **R1** — A task's due date SHALL be the first of its fields, in the phone's line and in the
  wide screen's columns.
- **R2** — On a phone, a row with a due date SHALL show it at the start of the line under the
  title, whatever else the row has set.

## Notes

- Rows with an avatar and a team pushed the date to the third slot; rows without them led with
  it.
- Open: whether the phone's line also needs a fixed slot (an empty date keeps its width), or
  whether "first when present" is enough. Start with "first when present"; it's the smaller
  change.
- Open: the team pill and the section often share a name. The section's header already says it,
  so the pill could be left out when the list is grouped by the team's section. That is a
  separate question; don't fold it in unless the shaping finds it's one rule.
- The row goldens (`tests/golden/rows/`) change on purpose (§ Invariants 9).
- Lands after `list-column-widths`, which touches the same header.
