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
