# PLAN — Keep the backup taken before a migration

> **Status:** Draft for review · **Last updated:** 2026-12-03
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Lean path (`appetite: small`, `kind:
> fix`, `skip research`): no `research/`.

## 1. Summary

A backup's name already says what it is: `migrate` names the one it takes `<stamp>-pre-v{N}.db`
(`-pre-v{N}-2.db` on a same-second collision), and every other run names its backup `<stamp>.db`
(`-2.db`). `cairn.backup` gets one function that reads a name and answers the schema version a
pre-migration backup was taken before, or nothing. Retention prunes only the backups it answers
nothing for; `cairn backups` and Admin → System print a mark for the others. Files from earlier
releases carry the same names, so they are covered without moving anything. Two phases: the
retention rule with its docs, then the marks.

## 2. Design

**The rule** (`src/cairn/backup.py`). A module-level pattern
`^\d{8}T\d{6}Z-pre-v(\d+)(?:-\d+)?\.db$` and a function `before(name: str) -> int | None` that
returns the `N` of a pre-migration backup's name and `None` for any other. `BackupFile` gains a
`before` property that calls it on its own name, so templates and the CLI read it from what
`listing` already returns. The pattern matches exactly what `_new_name(directory, f"pre-v{N}")`
writes; a name a person made up by hand is an ordinary backup.

**Retention** (`prune`). `doomed = [f.path for f in listing(directory) if f.before is None][keep:]`:
it counts and deletes ordinary backups only, so with `keep = N` the newest N ordinary backups stay
and every pre-migration backup stays. Nothing else in `run`, `_run`, the bucket copy or the lock
changes; the copy still sends only its own run's backup, and `migrate` still passes no bucket, so a
pre-migration backup stays on the disk alone (Q2).

**`cairn backups`** (`src/cairn/cli/data.py`, `Backups.run`). Each printed line keeps its current
columns (name, size, and with a bucket, where) and, when `backup.before(name)` answers, ends with
`  kept: taken before migrating to v{N}`. An ordinary backup's line is byte-for-byte as today, so
`test_listing_without_a_bucket_is_as_before` holds. The mark comes from the name, so it also reads
right for a name the bucket lists (none today, under Q2). The help text says what the mark means.

**Admin → System.** `admin/backups.html`: a pre-migration backup's file cell adds, beneath the
name, `<span class="small muted">Kept: taken before migrating to v{N}</span>`. `system.html`'s
retention sentence becomes "…, keeping the newest {keep}, and every backup taken before a
migration until someone deletes it." No route change: `_system_context` already passes
`backup.listing(...)`.

**Docs** (same commit as the behaviour each describes). `AGENTS.md` § 5 gains the retention rule
(what prune counts and keeps, and that a pre-migration backup leaves only by hand); § 3's "(keep
that backup)" points at it. `README.md` and `docs/deploy.md`'s `CAIRN_BACKUP_KEEP` rows say the
count is of ordinary backups; `docs/deploy.md`'s "On start the app applies any new migrations" note
says the backup it writes is kept until deleted from `backups/` by hand, and how to tell which ones
they are. Module docstrings of `backup.py` and `migrate.py` say the same in one line each.

### Design fit

- **Seam:** `cairn.backup`'s `listing`/`prune`, which every surface already reads.
- **Adds:** one rule: a backup's name says whether it was taken before a migration, and retention
  never counts or deletes those.
- **Cost:** about +20 production lines under `src/` (pattern, `before`, the property, a filtered
  prune, the CLI suffix, two template lines, help text), none removed.
- **Case analyses:** `prune` gains one filter on a backup's kind. The by-construction alternative is
  a separate directory (`backups/migrations/`) that `listing`'s non-recursive glob never sees.
  Rejected: files from earlier releases already sit in `backups/` and would need moving at start;
  `cairn backups`, Admin and `cairn restore <name>` would each gain a second directory to read; and
  a manual delete would need to know two places. See the deviation row.
- **Deleted:** none; the ad hoc `"pre-v" in b.name` checks in tests are left as they are (they
  assert a backup was written, which the new function doesn't change).

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1   | `prune` skips every backup whose `before` answers; the name pattern covers earlier releases' files |
| R2   | `prune` slices `[keep:]` over the ordinary backups alone |
| R3   | unchanged `migrate` writes the backup; `listing` lists it; `cairn restore <name>` resolves it in `backups/` as today; retention no longer removes it |
| R4   | `Backups.run` appends `kept: taken before migrating to v{N}` from `backup.before(name)` |
| R5   | `admin/backups.html` mark under the name; `system.html` retention sentence |
| R6   | `AGENTS.md` § 5 (§ 3 points to it), `README.md` row, `docs/deploy.md` row and start-up note |

## 3. Invariant gate (AGENTS.md constitution check)

Checked against § Invariants before design (intent) and after drafting. Touched: § 3, § 5, § 8,
§ 9; high-blast-radius paths touched: `src/cairn/backup.py` (and `src/cairn/db/migrate.py`'s
docstring only).

- **§ 3 (database)** — "keep that backup" becomes true; no migration, schema or write path changes.
  `migrate` keeps taking the backup before any migration runs, with `check_blobs=False`.
- **§ 5 (backups)** — the partial/`quick_check`/rename path, a failed run keeping every good backup,
  restore setting the current database aside, the blob check, the bucket copy (its own backup only,
  never a delete or overwrite) and the `.copy.lock` turn-taking are all unchanged. A pruning run
  under the lock now deletes a subset of what it deleted before, so "a run from pruning another's
  backup before it is copied" still holds. The new retention rule is written into § 5.
- **§ 8 (interface)** — two template lines inside existing components; the mark is text, reachable
  at every width (it wraps inside `soft-table__wrap`); no new route, no fragment logic.
- **§ 9 (tests)** — the new tests use `tmp_path` data directories and the existing invented admin
  (`ada@example.org`); no goldens change (Admin pages aren't goldens).
- **Conventions** — help text, README and `docs/deploy.md` change with the behaviour; § Invariants
  changes with the design; no spec ids in `src/` or `tests/`.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| `prune` filters on a backup's kind, read from its name | R1 covers files already on disk from earlier releases, which only the name identifies; the name is the one record a backup carries to the bucket, a restore and a manual copy | A separate directory for pre-migration backups needs a start-up file move for old ones, a second path in `listing`, `cairn backups`, Admin and `cairn restore`, and two places for an operator to look; a `backup_run` column misses files from earlier releases and doesn't travel with the file |

## 4. Rabbit holes (resolved)

- **Research triggers.** Trigger 1 (unknown cause) doesn't fire: the cause is reproduced (GOAL →
  Problem). Trigger 2 (high blast radius: `backup.py`) fires and is overridden by `skip research`;
  the confirmation reads stand in: `backup.py` whole, `migrate.py`, `cli/data.py` `Backups`,
  `routes/admin.py` `_system_context`, both templates, `tests/test_bucket.py`'s listing and
  pre-migration tests, smoke step 9. Trigger 3 (gate-shaped deliverable) doesn't fire: the
  deliverable is retention behaviour, not a gate or harness, so no adversarial pass is owed.
- **Collision names.** `_new_name` appends `-{n}` after the reason, so a pre-migration backup can be
  `…-pre-v9-2.db` and an ordinary one `…Z-2.db`; the pattern takes the optional `-\d+` and the
  tests pin both.
- **Several migrations at once.** `migrate` names the backup after the *last* pending version
  (`pre-v{todo[-1].version}`), so the mark says "before migrating to v{N}" for the target, which is
  accurate whether one migration or several ran.
- **Bucket listing.** With a bucket, `cairn backups` keeps `where` as the column before the mark, so
  the existing bucket tests' parse of ordinary lines is unchanged; a pre-migration line reads
  `… disk  kept: …`.

## 5. Risks & open questions

- **Disk growth** is one database copy per migrating upgrade, by the Q1 ruling; R6's docs say how
  to remove one. No warning (a GOAL non-goal).
- **Smoke step 9** asserts Back up now's file matches `\d{8}T\d{6}Z\.db` and restores it; neither
  changes, and the last phase runs the full smoke.
- No open questions.

## 6. Verification strategy

- **Red on base first (P1):** the GOAL's reproduction becomes
  `tests/test_backup_retention.py`: a database at the previous schema with a row in it, migrated by
  `cairn init`, then more than `keep` ordinary runs; on `origin/main` the pre-migration backup is
  gone (red), on the branch it stays, the newest `keep` ordinary ones stay, `cairn backups` lists it
  and `cairn restore <name>` brings the row back. Plus: a directory seeded with earlier releases'
  names (both collision forms) and several pre-migration backups, pruned at `keep = 2`, keeps
  exactly the two newest ordinary ones and every pre-migration one; and `backup.before` over named
  cases.
- **P2:** `cairn backups` lines (with and without a bucket, through the fake S3) carry the mark on
  pre-migration backups only; Admin → System shows the mark beside the file and the retention
  sentence; the full profile `verify`, smoke included.
- **For a human:** a glance at Admin → System at a phone width to see the mark wraps under the name
  and doesn't crowd the size column (P2 checklist item). The smoke screenshots `09-backup`.

---

*No `research/`: lean path.*
