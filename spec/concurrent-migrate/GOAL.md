# GOAL — Apply each migration once when two processes start together

> **Origin spec.** The *what* and *why* — the locked contract `code-review` grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md) (written by `code-plan`).
> Keep this at the right altitude: solved and bounded, but not over-specified — leave design
> freedom for the plan. Edit requirements here; do **not** silently drift them during build.

- **slug:** concurrent-migrate
- **kind:** fix
- **appetite:** small

## Problem

Every process that opens Cairn's database brings it up to date first: the app as it starts
(`cairn.web.create_app`'s lifespan), and `cairn init`, `cairn invite` and `cairn reset`
(`cairn restore` too, though it asks for the app stopped). `cairn.db.migrate.migrate` reads what
is pending (`pending()`, `PRAGMA user_version` on a reader) outside any lock, takes the
pre-migration backup when the database holds data, then applies each pending migration in its
own `db.write()`. Two processes starting on one database at once can both read the same pending
list; the second then re-runs DDL the first already applied, and fails. The operator meets this
at the first real deployment, where CLI commands run beside the service and an upgrade restarts
the service (`docs/deploy.md`, **Without a container**).

**Reproduced** (2026-12-03, on base `abea868`), with a repro that starts two real `cairn`
processes on one data directory (untracked, under `.local/`). Pairs: `init`+`init`, `init`+`invite`,
`serve`+`invite`, `serve`+`init` (`reset` migrates through the same path as `invite`), each on a
fresh directory and on a database at schema v9 holding a team (v10–v12 pending, so each process
backs up first). What it shows:

- **Commands started together** (each waits for one shared instant after importing): a process
  failed in 2–5 of 5 trials per pair, fresh and old alike (old `init`+`invite`: 5 of 5).
- **Commands launched plainly, no barrier** (what an operator types): a process failed in 3–5 of
  5 trials for every `init`/`invite` pair.
- **The app**: its start-up migrate runs ~0.12 s after `cairn serve` begins, so it collides only
  when a command starts in that window. Lined up (`--lag 0.12`), 1 of 5 trials failed in three
  of the four pairs, and up to 2 of 3 in a sweep around it; launched plainly, 0 of 5. When it loses,
  the app exits (uvicorn, exit 3) and does not serve until restarted; the example unit's
  `Restart=on-failure` brings it back about 5 s later.
- **The errors**, from whichever process lost: `table user already exists` (fresh, re-running
  `001`), `duplicate column name: copy_finished_at` (old, re-running `010`), and on a fresh
  directory only, `database is locked` from `Database.open`'s `PRAGMA journal_mode = WAL`, raised
  without waiting while the other process holds the file. That last one fails before `migrate`
  is reached.
- No migration was ever applied twice: every shipped migration begins with DDL that collides,
  so the loser fails instead. The final schema was always v12.
- The loser's pre-migration backup is wrong too. On an old database both processes back up (one
  after the other, under `backups/.copy.lock`); of 26 trials that left two `-pre-v12` backups,
  25 had the loser's holding v12 and one v11, so a backup retention keeps forever as "taken
  before v12" held the schema from after (or midway through) the migration. On a fresh
  directory the loser re-reads the version once the winner has begun, so 3 trials left a lone
  `-pre-v12` backup holding v12.

**Where it came from:** `pending()`, `migrate()` and `Database.open` are unchanged since the
repository's root commit `f330fae` ("Skeleton: … SQLite layer, migrations, backups"), which
carries no `spec/` and has no parent to reproduce on: `pre-factory`.

## Outcome / vision

Whoever starts first migrates; any other process that starts on the same database meanwhile
waits for it, then finds nothing pending and gets on with its own work, as if it had started a
moment later. The rule that keeps them apart is one construction in one place, so a reader of
`migrate.py` sees at a glance that reading what is pending, the backup and applying it happen as
one turn. Nothing changes for a single process.

## Acceptance criteria (the contract)

- **R1** — WHEN two processes among the app's start-up, `cairn init`, `cairn invite` and
  `cairn reset` start together on one database with migrations pending (a fresh data directory,
  or a database at an older schema that holds data), each pending migration SHALL be applied
  exactly once, the database SHALL end at the newest schema, and neither process SHALL fail:
  the app serves `/healthz`, and the command exits 0 with the output it gives when run alone.
- **R2** — WHEN `cairn init` starts while another process is migrating the same database, it
  SHALL report the database up to date at the newest schema version, having applied nothing
  itself.
- **R3** — WHEN two processes start together on a database that holds data and needs migrating,
  exactly one pre-migration backup (`<stamp>-pre-v{N}.db`) SHALL be
  written, holding the schema from before the migration; and WHEN they start together on a fresh
  data directory, none SHALL be written.
- **R4** — WHILE a process waits for another's migration, it SHALL log one line saying it is
  waiting for another process to finish migrating that database, and it SHALL wait for as long
  as that process's turn takes (Q3).
- **R5** — The test suite SHALL hold a test that starts two real processes migrating one
  database together, fresh and at an older schema, and that fails on `abea868` and passes after
  the fix, deterministically (Q5).
- **R6** — § Invariants 3 in `AGENTS.md` SHALL state the one rule that keeps two processes'
  migrations of one database apart; where that rule meets the backups' lock, § 5 SHALL say how
  the two are taken.

## Non-goals (no-gos)

- Two hosts, or a database on a network filesystem. `docs/deploy.md` already requires local
  disk; one host is the design.
- Windows. `cairn.backup` already uses `fcntl.flock`, so Cairn runs only where that exists
  (Linux in the image and the unit, macOS for development), and the lock this fix adds is the
  same kind (Q4).
- Making `cairn restore` safe beside a running app. It replaces the database file and asks for
  the app stopped; its migrate gets whatever this fix gives every caller, nothing more.
- Two processes *writing* at once after migrating (the app plus `cairn invite`): SQLite's
  `BEGIN IMMEDIATE` and `busy_timeout` already serve that, and the repro shows no failure there.
- Changing what any migration does, or the backups' naming, retention or bucket copy.

## Clarifications

Ruled by the foreman, 2026-12-03, each as recommended at shaping; the options stay as asked.

- **Q1:** What keeps two processes' migrations apart? The fix must
  also cover `Database.open`'s switch to WAL on a fresh file, which fails before `migrate` runs.
  - (a) **Recommended.** One exclusive file lock (`fcntl.flock`) on a lock file of the
    database's own, held around the whole turn: the WAL switch, reading what is pending, the
    pre-migration backup and applying. One construction, the same kind the backups use; the
    kernel drops it when a process dies, so it never goes stale. Lock order is fixed: this lock,
    then `backups/.copy.lock` inside it; nothing takes them the other way.
  - (b) `BEGIN IMMEDIATE` around the check: each migration's `db.write()` re-reads
    `user_version` and skips what is applied. Smallest diff, but the wait is `busy_timeout` (5 s,
    then `database is locked`), the backup still runs outside it (so both processes still back
    up, Q2 (b) by default), and the WAL switch at open is not covered.
  - (c) One `BEGIN IMMEDIATE` transaction for the whole migrate, backup included. The backup
    writes `backup_run` through `db.write()` (same connection, a non-reentrant lock), so it
    would need restructuring inside a human-gate file; same 5 s wait and open gap as (b).

  **A:** (a). One exclusive `fcntl.flock` on one lock file per database, held around the WAL
  switch, the pending read, the backup and the apply; this lock first, then `backups/.copy.lock`
  inside it. Written in one place that opening and migrating go through, so no entry point can
  migrate without it; the lock file has an obvious, documented name beside the database and is
  never taken for data or a backup (backup listing, restore and retention ignore it)
  (resolved 2026-12-03).
- **Q2:** Does the pre-migration backup belong inside the turn?
  - (a) **Recommended.** Yes: a process that waited finds nothing pending and takes no backup,
    so one upgrade leaves exactly one `-pre-v{N}` (R3 as written).
  - (b) No: each process backs up before taking its turn. R3 becomes "each backup is good"
    (already `backup-same-second-race` R3), and the loser's `-pre-v{N}`, which retention keeps
    forever, may hold the schema from after the migration.

  **A:** (a). The backup goes inside the turn; a process that waited takes none
  (resolved 2026-12-03).
- **Q3:** What does a waiting process do, and for how long?
  - (a) **Recommended.** Wait as long as the other's turn takes, with the one log line of R4.
    The turn is bounded by the backup plus the migrations, work the waiting process would
    otherwise do itself; a process that dies frees the lock. No new setting.
  - (b) Wait up to a fixed bound (e.g. 60 s), then exit with a message naming the lock file.
    Guards against a hung holder, at the cost of a constant, a new failure path and a test for
    it.
  - (c) Don't wait: exit at once with "another process is migrating; try again". Simplest, but
    an upgrade restart that collides with a command still leaves the app down until systemd
    restarts it, which is the failure R1 removes.

  **A:** (a). Wait for the holder's turn with one log line and no new setting; the lock dies
  with its holder (resolved 2026-12-03).
- **Q4:** Platforms: is POSIX-only (`fcntl`) acceptable here?
  - (a) **Recommended.** Yes, as the Non-goal says: Cairn already needs `fcntl` for its backups,
    and every deployment it documents is Linux.
  - (b) No: add a Windows path (`msvcrt.locking`) for both locks, as its own scope.

  **A:** (a). POSIX only, as `cairn.backup` already is; the Non-goals say so
  (resolved 2026-12-03).
- **Q5 (R5, from the ruling):** How is the test made reliable? **A:** The committed test is
  deterministic, never a timing race: the test process holds the lock while real processes
  (the app, `cairn init`, `invite`, `reset`) start, checks each says it is waiting and has
  touched nothing, then releases it and checks each finishes cleanly with one correct
  `-pre-v{N}` backup, on a fresh directory and an older schema. "Fails on `abea868`" is shown
  by the timing repro in the build evidence, with its numbers. A test or a small gate also pins
  that every entry point goes through the lock; the suite time it adds is reported
  (resolved 2026-12-03).

## Related materials

- Seed: [`issues/concurrent-migrate.md`](../../issues/concurrent-migrate.md); its `ROADMAP.md`
  entry, "Apply each migration once when two processes start together".
- Source: `src/cairn/db/migrate.py` (`pending`, `migrate`), `src/cairn/db/__init__.py`
  (`Database.open`, `write`), `src/cairn/backup.py` (`run`, the `.copy.lock`), and the callers:
  `src/cairn/web/__init__.py` (lifespan), `src/cairn/cli/data.py` (`init`, `restore`),
  `src/cairn/cli/doors.py` (`make_door`: `invite`, `reset`), `src/cairn/cli/fixtures.py`.
- Earlier contracts: `spec/backup-same-second-race/GOAL.md` (R3, Q1, Q2: backups at once take
  turns under one lock, the pre-migration one included; its Non-goals named this question),
  `spec/migration-backup-kept/GOAL.md` (R3: one pre-migration backup per upgrade, kept). Under
  Q2 (a), two pre-migration backups at once no longer arise from two migrations; the earlier R3
  still holds for any that do.
- `AGENTS.md` § Invariants 3 (one writer per process; migrations) and § 5 (the backups' lock);
  `docs/deploy.md`, **Without a container**; `deploy/cairn.service` (`Restart=on-failure`).
