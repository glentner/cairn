---
status: unshaped
kind: fix
appetite: small
lane: public
---

# A row's title and checkbox push the task's URL

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

A list row carries `hx-push-url="/t/<id>"` so a click on the row opens the pane at the task's
URL (`components/task_row.html`). htmx inherits that attribute, so the controls inside the row
push it too: renaming a task in its row (Enter or blur) and ticking its checkbox
(`components/check.html`) each change the address bar to `/t/<id>` while the pane stays shut.
A reload then lands on the task's pane, not the list; on a completed task that page shows
"Show completed" on, since `/t/<id>` draws its own row. Field cells already opt out
(`components/field_cell.html`, `hx-push-url="false"`), and so does the subtask chevron, which
is how the row is meant to behave: nothing inside it pushes a URL.

Seen in the subtask-rows browser smoke (step 16, `tests/browser/subtasks.py`), which loads the
list by its URL after editing for that reason. It holds on top-level rows of `main` as much as
on subtask rows.

## Why it was deferred

Pre-existing, on `main` before subtask-rows; outside that cycle's GOAL, and a change to every
row's controls that the goldens would show on every list.

## Outcome / vision

Renaming or ticking a task in its row leaves the address bar on the list; only opening the
pane pushes `/t/<id>`.

## Sketch of the acceptance criteria

- **R1** — WHEN a person renames a task or ticks its checkbox in a list row, the page's URL
  SHALL stay the list's.
- **R2** — WHEN a person clicks a row outside its controls, the pane SHALL open and the URL
  SHALL become `/t/<id>`, as today.

## Notes

- Related: `spec/subtask-rows/` (the chevron sets `hx-push-url="false"` for this reason).
- Found by: `subtask-rows` P3, the browser smoke.
