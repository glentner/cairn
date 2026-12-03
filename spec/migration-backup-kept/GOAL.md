# GOAL — Keep the backup taken before a migration

> **Origin spec.** The *what* and *why* — the locked contract `code-review` grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md) (written by `code-plan`).
> Keep this at the right altitude: solved and bounded, but not over-specified — leave design
> freedom for the plan. Edit requirements here; do **not** silently drift them during build.

- **slug:** migration-backup-kept
- **kind:** fix
- **appetite:** small

## Problem

`AGENTS.md` § Invariants § 3 says the automatic backup `migrate.py` takes before migrating a
database that holds data is to be kept ("keep that backup"). Nothing keeps it. It is written into
the same `backups/` directory as every other backup, named `<stamp>-pre-v{N}.db`, and retention
treats it like any other: each scheduled run, *Back up now* and `cairn backup` keep only the newest
`backup_keep` backups in that directory, so the pre-migration copy is deleted once `backup_keep`
newer ones exist. Confirmed on `origin/main` 9946ec8: with `keep=1`, one ordinary run after a
`pre-v` backup leaves only the ordinary one. Pre-existing since the first commit.

A migration that turns out wrong is often noticed days later. By then the only copy of the
database as it was before the schema changed may be gone, and every backup left holds the
migrated schema. The first real multi-site deployment (a campus VM under systemd) is days away,
and its upgrades will run migrations on real data.

## Outcome / vision

An operator who upgrades Cairn can count on the copy taken before each migration still being
there when they notice something wrong, however many scheduled backups have run since, and can
tell those copies apart from the routine ones at a glance in the places they already look.
Routine retention goes on as before for the routine backups: `backup_keep` still means "this many
of the routine backups". Pre-migration backups sit outside that count, since a kept backup that
still counted would crowd the routine ones out until none were left.

## Acceptance criteria (the contract)

"A pre-migration backup" below is a backup Cairn writes before migrating a database that holds
data, including any already on disk from an earlier release. "Ordinary backups" are every other
backup in `backups/`: the scheduler's, *Back up now*'s and `cairn backup`'s.

- **R1** — WHEN retention runs after a backup (scheduled, *Back up now* or `cairn backup`), it
  SHALL NOT delete any pre-migration backup. [NEEDS CLARIFICATION: Q1, how long it is kept;
  under the recommendation R1 stands as written]
- **R2** — WHEN retention runs, it SHALL count only ordinary backups against `backup_keep`: with
  `backup_keep = N`, the newest N ordinary backups SHALL remain afterwards, however many
  pre-migration backups the directory holds.
- **R3** — WHEN a database holding data at schema version V−1 is upgraded to V, and then more
  than `backup_keep` ordinary backups run, its pre-migration backup SHALL still be on disk, SHALL
  be listed by `cairn backups`, and `cairn restore <that name>` SHALL restore it as it restores
  any backup.
- **R4** — `cairn backups` SHALL mark each pre-migration backup as one, with the schema version
  it was taken before, so an operator can tell it from an ordinary backup without decoding the
  file name. [NEEDS CLARIFICATION: Q3, what the two surfaces show]
- **R5** — Admin → System SHALL mark each pre-migration backup in its backup list the same way,
  and its retention line ("keeping the newest N") SHALL say that backups taken before a migration
  are kept apart from that count. [NEEDS CLARIFICATION: Q3]
- **R6** — `docs/deploy.md` (the `CAIRN_BACKUP_KEEP` row and its upgrade note), `README.md`'s
  `CAIRN_BACKUP_KEEP` row and `AGENTS.md` § Invariants § 5 SHALL state the retention rule: what
  is kept, what counts toward `backup_keep`, and how an operator removes a pre-migration backup
  they no longer want.

## Non-goals (no-gos)

- **A command or button that deletes backups.** An operator removes a pre-migration backup they
  no longer need from `backups/` by hand, as R6 documents.
- **Keeping attachment files for kept backups.** The 30-day sweep of unnamed blobs is unchanged;
  restoring an old pre-migration backup reports files no longer on disk, as any restore does.
- **Any change to how a pre-migration backup is taken**: when, its check (it skips the blob
  check, so a lost file never stops the app starting), or its name.
- **Any change to how ordinary backups are taken, checked, named or copied**, or to the bucket's
  rule that Cairn never deletes or overwrites there (`spec/object-storage` R6). What the bucket
  does with a pre-migration backup is Q2.
- **A disk-space warning** for kept backups.

## Clarifications

Open, for the gate (shaped 2026-12-03 by a foreman's subagent; none resolved yet):

- **Q1** — [NEEDS CLARIFICATION: how long is a pre-migration backup kept?] Options:
  (a) until an operator removes it by hand; Cairn never deletes one. Disk grows by one database
  copy per upgrade that migrates, which on a site this size is small next to `backup_keep`
  ordinary copies; (b) the newest K pre-migration backups, K fixed or a new setting, counted
  apart from `backup_keep`; (c) for a fixed time (say 30 days, like unnamed blobs), then pruned.
  **Recommended: (a).** It is what § Invariants § 3 and the seed's outcome say, it adds no
  setting, and a bad migration noticed late is exactly the case a count or a clock would lose.
- **Q2** — [NEEDS CLARIFICATION: what does the bucket do with a pre-migration backup?] Today it
  is never copied: `migrate` takes it with no bucket, and a good run copies only its own backup.
  Options: (a) unchanged: not copied, and `cairn backups` lists it as on `disk` only; (b) copied
  when it is taken, before the migrations run, and kept in the bucket for good under R6; (c) the
  next good ordinary run also copies any pre-migration backup the bucket lacks.
  **Recommended: (a).** The bucket already keeps, for good, the last ordinary backup before the
  upgrade, at most one interval older; (b) puts a network copy on the start-up path ahead of the
  migrations, in `bucket.py`/`backup.py`; (c) is the catch-up that `spec/object-storage` review
  cycle 1 withdrew after it caused two defects.
- **Q3** — [NEEDS CLARIFICATION: what do `cairn backups` and Admin → System show for it?]
  Options: (a) both mark each pre-migration backup and the schema version it preceded, and
  Admin's retention line says these are kept apart from `backup_keep` (R4, R5 as written);
  (b) `cairn backups` only, Admin → System unchanged; (c) neither changes: the file name's
  `-pre-v{N}` already says it, and R6's docs explain the name.
  **Recommended: (a).** Admin → System is where `backup_keep` is stated, so it is where an
  admin would otherwise read that every backup is pruned at N.

Settled by construction, not by a ruling (the gate may overturn): pre-migration backups don't
count toward `backup_keep` (R2). Under any answer to Q1, a backup that is kept but counted would
take a routine backup's place, and kept long enough would leave none.

## Earlier contracts

- `spec/spike-0.1.0/DESIGN.md` B14, "Retention keeps the newest N … and deletes older ones":
  narrowed by R1–R2 to the ordinary backups.
- `spec/object-storage/GOAL.md` R1 ("prune … exactly as before" with no bucket) and its non-goal
  "any change to how local backups are … pruned" bound that cycle; this cycle changes local
  pruning, with and without a bucket, and nothing else of theirs. Its R6 holds unchanged.

## Related materials

- Seed: [`issues/migration-backup-kept.md`](../../issues/migration-backup-kept.md)
- Found by: `spec/team-field/research/00-digest.md` and `PLAN.md` § risks (`pre-v7` backup not kept).
- `AGENTS.md` § Invariants § 3 (keep that backup) and § 5 (backups); both paths are on the
  high-blast-radius list.
- `src/cairn/db/migrate.py` (`migrate`), `src/cairn/backup.py` (`run`, `listing`, `prune`,
  `Scheduler`), `src/cairn/cli/data.py` (`Backups`), `src/cairn/web/routes/admin.py` and
  `src/cairn/web/templates/admin/system.html`, `admin/backups.html`.
- `docs/deploy.md`, `README.md` (`CAIRN_BACKUP_KEEP`).
