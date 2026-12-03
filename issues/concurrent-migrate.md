---
status: adopted:concurrent-migrate
kind: fix
appetite: small
lane: public
---

# Two processes migrating one database at once

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

`cairn.db.migrate.migrate` reads `pending()` outside the writer, then applies each migration in
its own `db.write()`. The app migrates as it starts, and so do `cairn init`, `cairn invite` and
`cairn reset` (`cairn restore` too, though it asks for the app stopped). If `cairn serve` starts
(an upgrade restarts the service) while one of those commands is migrating the same database,
both may read the same pending list, and the second re-runs DDL the first already applied and
fails. Not reproduced.

## Why it was deferred

Found while shaping `backup-same-second-race` (#31), 2026-12-03, whose GOAL named it a separate
question. That cycle covers only the backups two such migrations take: each now ends as a good
backup of its own. Whether the migrations themselves are safe is outside its GOAL.

## Outcome / vision

Migrations on one database are applied once, whoever starts first; a second process waits, then
sees nothing pending. Likely one lock around reading what is pending and applying it (a file
lock like the backups' `backups/.copy.lock`, or SQLite's `BEGIN IMMEDIATE` around the check).

## Sketch of the acceptance criteria

- **R1** — WHEN two processes migrate one database at once, each migration SHALL be applied
  exactly once, and neither process SHALL fail for it.

## Notes

- Matters at the first real deployment, where an operator runs CLI commands beside the running
  service (`docs/deploy.md`, **Without a container**).
- Reproduce first.
