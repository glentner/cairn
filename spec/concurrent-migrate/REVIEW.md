# Review: concurrent-migrate

## Cycle 1: blind, at 958c886 (2026-12-03)

One fresh reviewer worked from:
- the GOAL;
- the rubric, without Verdict & loop;
- the mutation guide;
- the diff against abea868, with `spec/` excluded.

It ran the gate (pytest 5,110, exit 0) and drove real processes: 160 multi-process trials (pairs
and six at once; fresh and an old schema with data; barrier and plain), all clean, against 17 of
30 failing on base. It SIGKILLed a holder at three points (10 of 10 clean), drove both locks
together with the scheduler, `cairn backup` and *Back up now* (no hang), checked the lock file
against listing, retention, restore and the bucket, and planted 16 mutants: 10 killed, 6
survived. Evidence is in `.local/review1/`.

| ID | Grade | Where | Finding |
|---|---|---|---|
| F1 | LOW, CONFIRMED | `tests/test_migrate_together.py` | The waiting line is checked for presence only: `log-twice` and `log-always` survive. The code is right (one line per waiter, none alone). |
| F2 | MEDIUM, PLAUSIBLE (mechanism CONFIRMED) | `db/migrate.py` `_turn`, `open("a")` | A lock file the service user can't write (left by `sudo cairn invite`, root-owned 0644) makes every later migrate, app start-up included, fail with a PermissionError; the service restart-loops. Before, a root-run command left nothing root-owned behind. `flock` needs no write access. |
| F3 | LOW, CONFIRMED | the source-rule test | It matches call names only: an aliased `migrate` import in `restore`, and `with Database(...)` opened before `open_and_migrate` in `restore` and `fixtures`, survive. |
| obs | — | wait path | `blocking-shared` survives; equivalent on every input driven. |
| obs | — | `cairn serve` waiting | Ignores SIGTERM until the turn ends (uvicorn's handling during start-up; the window is longer now). |
| obs | — | killed holder | The waiter takes a second `-pre-vN` of the midway schema, as an interrupted migration always did. |

**Requirements.** R1–R6 met; R4's pin weak (F1); R6's cited test weaker than `AGENTS.md` says (F3).

**Scope.** None.

## Foreman ruling (2026-12-03)

Changes requested.

- **F2:** fix it. Open the lock read-only, creating it if missing (`O_RDONLY | O_CREAT`, 0644);
  a test shows a lock file at 0444 still lets `init` migrate and still excludes a second process.
  This matters at the first deployment, where an operator runs commands beside the service.
- **F3:** fix it by construction, not by a stronger grep. `open_and_migrate` takes the database's
  path, opens it inside the lock and returns it open; no caller can open first. The source rule
  then only has to forbid importing `migrate` outside `db/migrate.py` (by name or alias), checked
  on the parse tree.
- **F1:** pin the count: exactly one waiting line per waiter, none for a process that found the
  lock free.
- **SIGTERM while waiting:** one sentence in `docs/deploy.md` where commands beside the service
  are described: a service waiting its turn stops once that turn ends.
- **Declined:** the `blocking-shared` survivor (equivalent), the second backup after a killed
  holder (unchanged behaviour), and routing the 2-minute race into the gate (the deterministic
  tests carry R5; CI's envelope is the maintainer's).

**Amended (2026-12-03, before the build):** the builder showed that returning an open database
moves the app's ownership of it (`create_app`, the `db` dependency, `app.state.db`) in a
high-blast-radius file. F3 is narrowed: `open_and_migrate` keeps taking an unopened `Database`
and raises at once, naming the rule, if it is already open; every caller's path is exercised by a
test, so an open-first edit fails the suite. The `ast` import rule stands.
