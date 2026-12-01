# REVIEW — Changes to the shared field library are logged

> Adversarial QA by `code-review`, run in an isolated, clean context (a subagent). The correctness
> pass grades the branch diff against [`GOAL.md`](GOAL.md) and the repo's `AGENTS.md` § Invariants
> **only**. It does not see `PLAN.md` or `TECH.md`. Every finding cites an **executed** command, not
> an assertion.

- **Reviewed commit:** 3128611  ·  **Base:** main  ·  **Date:** 2026-12-01
- **Verdict:** changes-requested
- **Cycle:** 1 of ≤3. Mirrors `review.cycle` in `TECH.md`.

## Verification run

The evidence is in the worktree's gitignored `.local/review1/`.

- **Profile `verify`, less the browser smoke:**
  `uv run ruff check . && uv run ruff format --check . && uv run pytest` exits 0 (`verify.log`).
  The new `tests/test_field_activity.py` alone: 12 passed, plus 26 subtests (`new-tests.log`).
- **Browser smoke**, run by the orchestrator on the same HEAD before the review:
  `uv run python -m tests.browser.smoke` passed all 13 steps.
- **Upgrade and HTTP drive**, `bin/throwaway.sh` with `probe_upgrade.sh` and `probe_http.py`
  (`probe_upgrade.log`):
  - Origin/main's own code built a version-5 database (init, fixtures, task edits over HTTP,
    including a restore).
  - This tree upgraded it. The `pre-v6` backup was taken. The schema only gained `field_activity`
    and its three indexes. All 185 dump lines of the old tables are identical. Nothing was
    back-filled.
  - 60 library requests then went over real HTTP: from two editors, an admin, and a person the
    rule refuses.
- **Fault injection** (`probe_atomic.py`): `activity.field` was wrapped to write its row and then
  raise. All 8 library routes answered 500, with the database unchanged.
- **Mutant sweep** over the diff's decisions (`mutate.py`; `mutants-full.log` for the full-suite
  survivor run). Every mutant was restored from saved bytes, and `git diff --quiet` passed after
  each run. `git status --porcelain` was empty at hand-back.

## Requirement → evidence matrix

| R-ID | Implemented by (file/commit) | Verified how | Status |
|------|------------------------------|--------------|--------|
| R1 | `activity.field`, `routes/fields.py` (47407ce, 3128611) | `test_an_entry_records_who_when_what_and_how`; HTTP: every entry holds actor, instant, field, option, what, before and after, and `via_api` 0 | ✅ behaviour · ❌ API mark pinned on rename only (F-1) |
| R2 | `add_column`'s new-field branch | HTTP: "+" with `High\nLow\n\nHigh` gives 3 entries, the blank and repeat dropped; a number field logs its settings; the project's `column` row is still written | ✅ |
| R3 | `update_field` | HTTP: rename gives 1 entry; places and unit give 2; rename with unchanged settings gives 1 | ✅ |
| R4 | `add_option`, `update_option`, `archive_option` | HTTP: add, rename, recolour, both in one save (2 entries), archive and restore | ✅ |
| R5 | `move_option` | HTTP: order `[1,2,3,7]`→`[1,3,2,7]` with the moved option's id; the test keeps archived options in place | ✅ |
| R6 | the equal-values skip; rows written after the 404, the rule and validation | 43 refused or no-op requests write 0 entries; `test_a_refused_or_empty_change_logs_nothing` (26 subtests) | ✅ |
| R7 | no change to `activity` readers | The task pane's history HTML is byte-identical after the upgrade and after 20+ library changes; `activity` gains only project `column` rows | ✅ |
| R8 | `field_activity` without a project column; `of_field` | A field in a private project is logged by id only; `of_field` finds entries after the field leaves every project and joins a new one | ✅ |

Every row was verified by the blind reviewer. No R-ID here is an artifact deliverable.

**Invariants:**
- **§ 2:** the rule is asked before every write, the rows are written in the same transaction
  (fault injection, 8 of 8), and the bullet is widened with the known-limitation line removed.
- **§ 3:** 006 is a new additive file. 001–005 are untouched, the new table follows the schema
  conventions, and `test_foundation` passes.
- **§ 9:** example.org names.
- **§ Conventions:** no spec ids in code, and the invariant update is in the same commit as the
  code.

All of these hold.

**Unmapped changes:** none in code. `issues/field-unit-clear.md` and its ROADMAP entry are a
deferral record (its claim holds on main and HEAD). The seed's `adopted:` status is bookkeeping.

## Findings

### [LOW/CONFIRMED] F-1: the API mark is pinned at route level on the rename route only

- **Where:** `src/cairn/web/routes/fields.py:288` (`add_option`), `:318` (`update_option`), `:343`
  (`archive_option`), `:360` (`move_option`).
- **Failure scenario:** a change that marks web option changes as made through the API (`actor(request)`
  replaced by `Actor(request.user.id, True)`) passes the whole suite.
- **Evidence:** mutants F16b, F20c, F25b and F30b survive the full suite (`mutants-full.log`). The
  same mutant on `update_field` (F31) is killed. The shipped code is correct: every entry driven
  over HTTP has `via_api` 0.
- **Touches:** R1 ("every entry … whether it came through the API"), on R4 and R5's routes.
- **Routing (the class):** every library route's entries carry the right actor and API mark. Pin
  the actor and `via_api` on the entries of every library route the tests drive: create (field
  and options), rename, places and unit, option add, rename, recolour, archive and restore, and
  move. Then sweep the actor mutant across all eight routes. Each must die.

### Coverage observations (no finding; the shipped code is correct)

- **FT, same-transaction write (`fields.py:263-269`).** A mutant that moves the log write into a
  second transaction survives the suite, so § 2's "same transaction" has no test. The shipped code
  rolls back on all 8 routes (fault injection). **Routed with F-1**, because it pins an invariant
  this diff widens: a test that makes the log write fail and asserts the library change rolled
  back, for every library route.
- **F10 / F24, the before value read outside the write.** These differ only when two requests
  interleave. The sequential layer of the class is pinned (F9, F19 and F26 are killed). Accepted
  as not testable without a concurrency harness. No seed.

### Out of scope

A pre-existing disclosure on `main`, reproduced there and untouched by this diff, is filed in the
security lane. R6 holds either way.

## Human-gate triggers

None. F-1 cites `src/cairn/web/routes/fields.py`, which is not on the high-blast-radius list. The
migration (`src/cairn/db/migrations/006_field_activity.sql`, which is on the list) carries no
finding. The plan's human sign-off on the schema change stands (2026-12-01).

## Review cycle 2 — changes-requested (2026-12-01)

- **Reviewed commit:** 21b78dd · **Mode:** a fresh blind pass over the full spec-excluded diff.
- **F-1 (cycle 1) is closed.** The actor and API mark are pinned on every library route, and
  each change and its entries commit together. The reviewer killed every per-route actor and API
  mutant, and every separate-transaction mutant on all six routes.
- **Verification:** `ruff check`, `ruff format --check` and `pytest` exit 0, with 238 passed and
  44 subtests. The new tests fail 12 of 14 on origin/main; the 2 that pass are R7's regression
  guards. An upgrade drive on a v5 database built by main's own code: backup equal to the v5
  dump, exactly four new objects, every row kept, `integrity_check` and `foreign_key_check`
  clean. 87 mutants planted, 78 killed, 6 ruled equivalent on every reachable input, and 3 left,
  which are F-2.

### [LOW/CONFIRMED] F-2: an entry's "when" is pinned by format only

- **Where:** `tests/test_field_activity.py:278`. The decision sits at
  `src/cairn/db/migrations/006_field_activity.sql:11` (the `at` default) and
  `src/cairn/db/activity.py:127-128`.
- **Failure scenario:** a default of a fixed instant, or of local time labelled `Z`, passes the
  whole suite. On this host local time is 5 hours off, which also breaks § 3's "instants as UTC".
- **Evidence:** mutants MG14, MG15 and AC10 survive (`.local/review2/evidence/at_probe.json`). The
  shipped default equals `cairn.db.now()`.
- **Routing (the class):** every entry's `at` is the moment of the change in UTC. Pin it against
  the clock at write time, within a bound that a fixed instant or a local-time offset can't meet.
  Then show MG14, MG15 and AC10 die. (The project and task log's `activity.at` has the same gap
  on main. It is outside this GOAL and is not routed here.)

### Human gate

F-2's decision sits in `src/cairn/db/migrations/`, which is on the high-blast-radius list.
The maintainer ruled on 2026-12-01: pin it, and verify the remediation in a scoped cycle 3 (the
reviewer re-runs F-2's mutants and the suite) instead of a third full pass.

## Review cycle 3 — approved (2026-12-01)

- **Reviewed commit:** 08578e6 · **Mode:** scoped to F-2's remediation, as the maintainer ruled at the
  human gate. The diff since 21b78dd changes only `tests/test_field_activity.py`.
- **F-2 is closed.** `test_every_library_entry_is_dated_at_its_change_in_utc` brackets each of the
  nine library changes between two readings of `cairn.db.now()`, with the process clock set 12 h
  west of UTC. MG14, MG15 and AC10 each die under the host's zone and under `TZ=UTC`. The
  expectation comes from the contract (the moment of the change, in UTC), and the test can't pass
  vacuously: it asserts an entry count per change and that the clock shift took effect.
- **Gate:** `ruff check`, `ruff format --check` and `pytest` exit 0, with 239 passed and 53
  subtests. No new issue.
- **Human gate:** F-2's path (`src/cairn/db/migrations/`) went to the maintainer, who ruled the
  remediation and this scoped check; nothing in the migration changed. The plan's schema sign-off
  stands. Nothing remains open for publish.
