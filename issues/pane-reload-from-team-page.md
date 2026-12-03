---
status: unshaped
kind: fix
appetite: small
lane: public
---

# A task opened from a team's or a person's page reloads as My Tasks

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

A team's page (`teams/team.html`) and a person's page (`people/person.html`) draw their rows as
My Tasks does (`mine=True` in `routes/teams.py` and `routes/people.py`), so a row opens the pane
at `/t/<id>?mine=1` and pushes that URL. A load of `/t/<id>?mine=1` draws My Tasks with the pane
open (`routes/tasks.py` → `task_view`), so reloading, or sharing the address, with a pane open
on a team's or a person's page lands on My Tasks, not the page the person was on. Closing the
pane returns to the right page, since it goes to the list's own URL (`data-list-url`).

The same holds, more mildly, on a project's list: a task with homes in several projects, opened
from the second one, pushes `/t/<id>`, which loads its first visible home.

## Why it was deferred

Found while planning `list-region-refresh` (2026-12-02), on `main` before it; that cycle redraws
the page from the list's own URL, not the address bar (its GOAL Q4), so it neither needs nor
changes what a load of `/t/<id>` draws, which its GOAL holds as a non-goal.

## Outcome / vision

The address a pane pushes loads the page it was opened from, with the pane open: a team's page,
a person's page, or the project on screen.

## Sketch of the acceptance criteria

- Reloading with a pane open on a team's page, a person's page, or a project's list that isn't
  the task's first home shows that same page with the pane open.
- Every pushed pane URL still loads by itself (§ Invariants 8).

## Evidence

- `components/task_row.html`: `open_url` is `/t/<id>?mine=1` whenever `mine` is set, which the
  team and person routes set.
- `routes/tasks.py` → `task_view`: `?mine=1` draws `mine_page`; otherwise the first visible home
  unless `p` names another, and rows never push `p`.
