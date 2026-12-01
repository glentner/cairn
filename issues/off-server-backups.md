---
status: unshaped
kind: feature
appetite: big
lane: public
---

# Copy backups off the server

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

Backups are written to `backups/` on the same volume as the database (`src/cairn/backup.py`). They protect against bad writes and make moving easy, but not against losing the disk or the server. The deploy guide asks the operator to copy one off by hand now and then.

## Why it was deferred

Out of the spike (design §4).

## Outcome / vision

After each good backup, Cairn can send it, and any attachment bytes it names, to a destination outside the server, and **Admin → System** shows the last copy's result.

## Sketch of the acceptance criteria

- **R1** — WHEN an off-server destination is configured and a backup passes its check, Cairn SHALL copy it and its new blobs there and record the result.
- **R2** — WHEN a copy fails, the local backup SHALL be kept and the failure SHALL be plain in Admin → System.

## Notes

- The destination (S3-compatible storage, an `rsync` target, …) is a question for shaping, as is retention there.
- Found by: the spike's end report (2026-11-30)
