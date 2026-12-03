---
status: adopted:migration-backup-kept
kind: fix
appetite: small
lane: public
---

# Keep the backup taken before a migration

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

`AGENTS.md` § Invariants § 3 says a migration runs only after the automatic backup that
`migrate.py` takes "before migrating a database that holds data (keep that backup)". Nothing
keeps it. `cairn.db.migrate.migrate` writes it with `backup.run(db, backups,
reason="pre-v{N}", check_blobs=False)` into the same directory as the scheduled backups, named
`<stamp>-pre-v{N}.db`. The scheduler's upkeep calls `backup.run(..., keep=self.keep)`, and
`backup.prune` deletes every `*.db` in that directory past the newest `keep`, by stamp, so the
pre-migration copy goes after `backup_keep` newer scheduled runs, the same as any other.

A migration that turns out wrong is often noticed days later. By then the only copy of the
database as it was before the schema changed may be gone, and every remaining backup holds the
migrated schema.

## Why it was deferred

Found while planning `team-field`, whose migration `007` rewrites no stored row and so relies on
the automatic backup alone. Changing what retention keeps is a change to `src/cairn/backup.py`
and `src/cairn/db/migrate.py`, both on the high-blast-radius list, and is outside that cycle's
GOAL. Pre-existing on `main`.

## Outcome / vision

The copy taken before each migration stays until someone removes it, and the scheduled
retention never counts it or deletes it.

## Sketch of the acceptance criteria

- **R1** — WHEN the scheduler prunes backups, it SHALL keep every backup taken before a
  migration, and SHALL count only scheduled backups against `backup_keep`.
- **R2** — `cairn backups` SHALL show which backups were taken before a migration, so an
  operator can remove old ones by hand.

## Notes

- Related: `src/cairn/backup.py` (`run`, `listing`, `prune`, `Scheduler`), `src/cairn/db/migrate.py`
  (`migrate`), `AGENTS.md` § Invariants § 3 and § 5.
- Found by: `team-field` plan (research brief 01, § 4).
