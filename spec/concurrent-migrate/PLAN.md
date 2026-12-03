# PLAN — Apply each migration once when two processes start together

> **Status:** Draft for review · **Last updated:** 2026-12-03
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Lean plan (`appetite: small`,
> `kind: fix`, root cause reproduced at shaping): no `research/`.

## 1. Summary

One function, `cairn.db.migrate.open_and_migrate(db, backups)`, becomes the way every process
starts on the database. It takes an exclusive `fcntl.flock` on `cairn.db.lock` beside the
database, then opens the database (the WAL switch), reads what is pending, takes the
pre-migration backup and applies, and only then lets go. A second process blocks on the lock,
logging once that it is waiting, and then finds nothing pending. The five call sites that
now open and then migrate (the app's lifespan, `init`, `restore`, `make_door` for `invite` and
`reset`, `fixtures`) call it instead. `migrate()` itself is unchanged. A source test keeps it
called from nowhere else in `src/`.

## 2. Design

**The turn** (`src/cairn/db/migrate.py`):

```python
def open_and_migrate(db: Database, backups: Path) -> list[Migration]:
    """Open `db` and bring it to the newest schema; returns the migrations this process applied.
    …one process at a time…"""
    with _turn(db.path):
        db.open()
        return migrate(db, backups)


@contextmanager
def _turn(database: Path) -> Iterator[None]:
    database.parent.mkdir(parents=True, exist_ok=True)
    with database.with_name(database.name + ".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            log.info("waiting for another process to finish migrating %s", database)
            fcntl.flock(lock, fcntl.LOCK_EX)
        yield
```

- The lock is taken **before the file is first touched**, so `Database.open`'s
  `PRAGMA journal_mode = WAL` (the `database is locked` failure on a fresh directory) and its
  `connect()` pragmas happen inside the turn. `Database.open` does not change.
- `migrate()` keeps its body and signature: it reads `pending()`, takes the backup through
  `backup.run` (which takes `backups/.copy.lock`, so the order is always this lock, then that
  one) and applies each migration in its own `db.write()`. Its docstring says that processes come
  in through `open_and_migrate`. Calling `migrate()` alone is left for tests that build a database
  step by step (about 20 call sites, unchanged).
- The waiting process uses no timeout and no new setting (Q3). The kernel drops a `flock` when
  its holder dies, so a crashed holder never leaves a stale lock. The file stays on disk, empty.
  Its presence means nothing.
- **Lock file** `cairn.db.lock` (`<database name>.lock`), beside the database in `CAIRN_DATA`.
  It is not under `backups/`, so `backup.listing` (`backups/*.db`) never sees it and neither
  does retention. `backup.restore` moves only `cairn.db`, `-wal` and `-shm`, so the lock file
  stays where it is: it belongs to the path, not to any copy. A restore's own
  `open_and_migrate` then takes it as usual.

**Callers** (each is a one-line change):

- `src/cairn/web/__init__.py` lifespan: `db.open(); migrate(db, config.backups)` becomes
  `open_and_migrate(db, config.backups)`. `db` is still created in `create_app`, because routes
  capture it.
- `src/cairn/cli/data.py` (`Init`, `Restore`), `src/cairn/cli/doors.py` (`make_door`),
  `src/cairn/cli/fixtures.py`: `with Database(p) as db: migrate(db, b)` becomes
  `with closing(Database(p)) as db: open_and_migrate(db, b)`. `Database.__enter__` opens, and
  the open has to happen inside the turn, so `contextlib.closing` keeps the close on exit
  without the early open.
- `cairn backup` opens the database and never migrates. It is left alone (§ 5).

### Design fit

- **Seam:** `cairn.db.migrate`, already the one module that migrates.
- **Adds:** one rule: a process starts on the database through `open_and_migrate`, which holds
  `cairn.db.lock` from before the open until the last migration commits.
- **Cost:** about +25 production lines in `migrate.py` (function, context manager, docstrings,
  imports) and a net of about 0 at the five callers (one line changed each, plus a `closing`
  import). Tests and docs are extra.
- **Case analyses:** none grown. There is no "already migrated?" branch at the callers: the
  waiting process runs the same `migrate()`, and `pending()` comes back empty.
- **Deleted:** the separate `db.open()` before `migrate()` at every caller.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1   | `_turn` around `db.open()` + `migrate()`; every entry point through `open_and_migrate` |
| R2   | a waiter's `migrate()` reads `pending()` after the holder's commits: `[]`, so `init` prints "(up to date)" |
| R3   | the backup is inside `migrate()`, inside the turn: the waiter has nothing pending, so it takes none; fresh databases are `version 0`, so none |
| R4   | the `LOCK_NB` attempt, then one `log.info` line, then a blocking `LOCK_EX` |
| R5   | `tests/test_migrate_together.py` (§ 6) |
| R6   | `AGENTS.md` § 3 new bullet; § 5's lock bullet names the order |

## 3. Invariant gate (AGENTS.md constitution check)

Walked before design and against it. Touched: § 3, § 4 (by path only), § 5, § 9.

- **§ 3, one process, one writer; every write in `db.write()`.** Unchanged: the turn is
  between processes and wraps the existing writes; nothing writes outside `db.write()`.
  "Nothing slow inside a write" holds: the wait happens before any transaction opens.
- **§ 3, migrations additive; automatic backup before migrating data.** Unchanged. The backup
  still runs before the first migration of a database that holds data, now once per upgrade.
- **§ 3, pragmas on every connection; WAL set at open by the writer.** Unchanged. `open()` still
  sets it, now inside the turn.
- **§ 4 (`src/cairn/web/__init__.py` is listed).** Only the lifespan's open-and-migrate line
  changes; no auth, CSRF or session code is touched.
- **§ 5, runs take turns under `backups/.copy.lock`, the pre-migration backup included.**
  Kept: `backup.run` still takes it. The new lock is always taken first and the copy lock inside
  it. The scheduler, *Back up now* and `cairn backup` take only the copy lock, so no cycle is
  possible. § 5 gains that sentence.
- **§ 9, tests never touch a real data directory; servers bind 127.0.0.1.** The new test makes
  its data directory under `tmp_path`, drops inherited `CAIRN_*`, and starts `cairn serve` on
  127.0.0.1 on a free port.
- **High-blast-radius paths:** `migrate.py` and `web/__init__.py` are on the list. Trigger 2 was
  overridden by the foreman's lean-plan brief ("skip research"). The contracts it would pin
  were read directly: `Database.open/write`, `backup.run`, the five callers.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| `migrate()` stays public, and a source test keeps it called only by `open_and_migrate` in `src/`, instead of a private name | About 20 test call sites build a database step by step on an open `Database`; renaming churns all of them for no product change | Making `migrate()` take the lock itself can't cover the WAL switch in `open()`, which comes earlier; moving the WAL switch into `migrate()` changes § 3's "set at open" and leaves `connect()`'s pragmas outside the turn |

## 4. Rabbit holes (resolved)

- **`flock` between two descriptors in one process.** BSD/Linux `flock` locks belong to the
  open file description, so a second `open()` + `LOCK_EX|LOCK_NB` in the same process fails
  while the first holds it. The in-process construction test relies on this. Confirmed on
  macOS in build (P1's red-on-base evidence). Linux has the same semantics, and CI is its
  first run there.
- **Does `connect()` before the WAL switch need the turn too?** It runs before the switch, so
  with the lock taken before `open()` it is inside. The repro never failed there, but the
  design doesn't depend on that.
- **The app's log.** uvicorn's logging config keeps the root handler, so the app's
  `cairn.db.migrate` lines reach stderr (seen in the shaping repro's `serve` output), and the
  waiting line is visible for the app too.
- **Adversarial pass (Step 5, done by the planner; small appetite, one pass).** Mutants of the
  construction, and whether the planned tests kill each *deterministically*:
  1. no `flock` (`yield` bare): the subprocess waves fail. No child says it is waiting, and the
     fresh database is created while the test "holds" the lock. **Killed.**
  2. `LOCK_SH`: both children share it and none waits. The in-process probe's `LOCK_EX|LOCK_NB`
     fails too, which is what the probe expects, but the subprocess waves fail on the missing
     waiting line. **Killed.**
     *Amended in build, 2026-12-03:* wrong. The test holds the lock exclusively, so shared
     children do wait and log it; on release they share it and may still pass. The mutant
     survived the first sweep. The probe now asks for `LOCK_SH|LOCK_NB`, which only an
     exclusive holder refuses, and kills it deterministically.
  3. `db.open()` moved before `_turn`: the fresh wave sees `cairn.db` created while the lock is
     held, and the in-process probe sees `open` outside the lock. **Killed.**
  4. `_turn` around `db.open()` only, `migrate()` after it: the subprocess waves **survive**.
     The old wave's holder migrates before release, and the fresh wave's children may happen to
     migrate in turn. So the in-process probe wraps `migrate` too and asserts the lock is held
     while it runs. **Killed by the probe.**
  5. the waiting `log.info` deleted: the waves' "waiting" wait times out. **Killed.**
  6. `pending()` read before the turn (an `open_and_migrate` that computes `todo` first):
     not expressible without changing `migrate()`'s signature. The probe's "lock held during
     `migrate`" covers its read. **Covered.**
  7. a caller left on `db.open(); migrate(...)` or a new entry point calling `migrate()`: the
     AST test over `src/cairn` fails. **Killed.** A new entry point that opens without
     migrating (like `cairn backup`) is outside this rule, by design.
  8. hollow-green shapes: the waves assert the children list is non-empty, that every child
     printed the waiting line *before* the release (read from its log at that moment), and
     that the app answered `/healthz` with `schema` = newest. "Exactly once" is counted from
     the `applied migration` lines across all children and compared with the full shipped
     list, not just checked as non-empty.

## 5. Risks & open questions

- **`cairn backup` opens without the turn.** It never migrates. On a fresh directory being
  migrated, its WAL switch could meet the same `database is locked`, but such a database has
  nothing to back up yet. On an existing database the switch does nothing. Accepted, not
  deferred.
- **Linux `flock` semantics** match macOS for this use; CI's Linux runner is the first run
  there (§ 4).
- **Suite time.** Two waves of real processes (3 and 4 children in parallel, about 1–2 s each
  on the dev machine) plus two in-process tests: a few seconds. Build measures the cost and
  reports it against base. Timing bounds are the maintainer's call.
- No open question blocks build.

## 6. Verification strategy

`tests/test_migrate_together.py`, deterministic. No test waits on a race:

1. **Fresh directory, real processes.** The test takes the lock on `cairn.db.lock` and starts
   `cairn serve` (free port), `cairn init` and `cairn invite --email …`, each logging to a file.
   It waits until each log says it is waiting, and checks that `cairn.db` doesn't exist yet. Then
   it releases the lock. Each must finish cleanly: `init` and `invite` exit 0, the app answers
   `/healthz` with the newest schema. Every shipped migration must be logged as applied exactly
   once across them, and no backup is written.
2. **Older schema, real processes.** The database is at the schema before the newest, holding a
   team. The test holds the lock and starts `serve`, `init`, `invite` and `reset`. It sees each
   waiting with the version unchanged and no backup. Then the holder migrates in-process (its own
   turn, taking the one pre-migration backup) and adds the person `reset` needs, and releases.
   Each child finishes cleanly, none applies anything, `init` prints "(up to date)", and
   `backups/` lists exactly one `-pre-v{N}` backup, holding the schema before the newest. The lock
   file stays beside the database and outside `backups/`, and retention (`prune`) leaves the
   backup.
3. **Construction, in-process.** `open_and_migrate` with `Database.open` and `migrate` wrapped:
   while each runs, a second descriptor's `LOCK_SH|LOCK_NB` on the lock file fails (amended
   from `LOCK_EX` in build, § 4 item 2). After it
   returns, the lock is free.
4. **Source rule.** No module under `src/cairn` except `cairn/db/migrate.py` calls `migrate`
   (an AST walk), and the five callers call `open_and_migrate`.

Red on base: on `abea868` there is no `open_and_migrate` (tests 3 and 4 fail to import, and the
waves fail with no waiting line). The *behaviour* red-on-base is the shaping repro rerun in
build (`.local/concurrent-migrate/repro.py`): failures on base, none after, numbers recorded.

The gate is the profile's `verify`, plus greps for the documented lock name and for spec ids
in added lines.

What no gate sees: nothing visual. The log line's wording is read by a person in the build
report.
