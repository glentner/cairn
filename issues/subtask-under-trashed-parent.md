---
status: unshaped
kind: fix
appetite: small
lane: public
---

# Don't add a subtask under a task in the trash

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

The web adds a live subtask under a task in the trash. Measured on `origin/main` (4649a84),
in process: a project's owner trashes a task (204, `deleted_at` set), then posts the pane's
"Add subtask…" form for it (`POST /t/{id}/subtasks`): 204, and a subtask is stored with no
`deleted_at`, under a parent no list shows. The trashed task's pane still draws the form.

`routes/tasks.py` → `add_subtask` looks the parent up with `task_or_404`, which doesn't ask
whether the task is in the trash, and `task_detail.html` draws the form whenever the viewer may
change the task (`may_task`), trashed or not. Pre-factory (`eafcafd`, `09b58fd`).

The API's way in (`POST /api/v1/tasks/{id}/subtasks`, cycle `mcp-subtasks-sections`) answers
"not found" for a trashed parent, as every API task id does.

## Why it was deferred

Found while shaping `mcp-subtasks-sections` (2026-12-03); that cycle changes no web behaviour.

## Outcome / vision

A task in the trash takes no new subtasks, on any surface; its pane says so by not offering one.

## Sketch of the acceptance criteria

- **R1** — IF a person posts "Add subtask…" for a task in the trash, THEN Cairn SHALL make
  nothing and answer as it does for a task that isn't there.
- **R2** — A trashed task's pane SHALL draw no "Add subtask…" row.

## Notes

- Probe: `.local/mcp-subtasks-sections/probe_trashed.py` in the shaping cycle's worktree.
