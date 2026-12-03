# GOAL — Split CI's tests into parallel shards

> **Origin spec.** The *what* and *why*, the locked contract review grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md), written at the plan step.

- **slug:** ci-test-shards
- **kind:** test
- **appetite:** small

## Problem

CI's *Lint and tests* job (`.github/workflows/ci.yml`, job `check`, `timeout-minutes: 10`) runs
`ruff check`, `ruff format --check` and then the whole pytest suite in one job. The suite has
grown into that timeout:

- On 2026-12-03 the job's wall time crept from 6m27s to 9m44s across the day's runs. Of the 30
  latest CI runs, its pytest step took 384–596 s on the runner, lint and set-up about 15 s more.
- On PR #44 (run 47130854567, job 144339824710) it reached the 10-minute timeout and was
  cancelled.
- Two feature branches in flight, the board and graph views, add more tests.

Measured at shaping on base `66b164a` (probe under Related materials): the suite is 1,207 tests
(and 4,096 subtests, which is where "about 5,300" comes from) in 54 files. It ran in 251 s of
wall time on the development machine, and its tests' own times (junit's per-test total, set-up
and teardown included) sum to 264 s. The runner is slower: in the day's runs since 13:00 its
pytest step took 478–563 s against 251 s here (1.9–2.2×), and PR #44's ran past 576 s before it
was cancelled (over 2.3×). The arithmetic below takes 2.4.

The time is not spread by test count: one file, `tests/test_field_reach.py`, has 7 tests and takes
33 s, while `tests/test_palette.py` has 16 and takes 0.2 s. Split four ways by seconds, the
heaviest shard holds 66.1 s; split four ways by test count, it holds 91.0 s.

The maintainer's standing rule is that every CI run finishes in under 15 minutes of wall time,
queueing included, and that parallel sharded jobs are preferred to longer jobs. The *Browser smoke
(§5)* job takes 378–504 s and the *Container image* job 33–45 s; queueing has been 3–5 s, once
20 s.

Where it came from: the single job landed in `5d4505f`, the commit that adopted the factory
(pre-factory), and has not changed shape since; the suite grew into it.

## Outcome / vision

Lint runs as a job of its own, and the suite as a few parallel shards, each well inside its
timeout with room for the tests the next features bring. Every test runs in exactly one shard,
and a check CI runs proves it, so a split that loses a test can't pass quietly. A new test file
needs no edit anywhere: it lands in a shard by rule. Locally nothing changes: `uv run pytest` runs
everything, and one shard can be run exactly as CI runs it. The CI run as a whole stays under 15
minutes, with the smoke, not the tests, as its longest job.

## Acceptance criteria (the contract)

N is the number of shards (Q2). "The collection" is the set of node ids `uv run pytest
--collect-only` collects.

- **R1** — The `CI` workflow SHALL run `ruff check .` and `ruff format --check .` in a job of
  their own, and the pytest suite as a matrix of N parallel jobs, the job for shard I running
  `uv run pytest --shard I/N`, each with `timeout-minutes: 10`. The smoke and image jobs SHALL be
  unchanged.
- **R2** — WHEN `uv run pytest --shard I/N` is run for each I from 1 to N, the shards' collected
  node ids SHALL partition the collection: each node id in exactly one shard, and no shard
  empty. A shard SHALL be whole test files.
- **R3** — A partition check SHALL run in CI on every run. It SHALL take N from the workflow's
  own matrix, collect the whole suite and each shard, and exit non-zero, naming the node ids,
  IF a test is in two shards or in none, a shard is empty, or the matrix doesn't run every shard
  from 1 to N. It SHALL exit 0 and say so when the shards partition the collection.
- **R4** — WHEN a test file is added that no list or record in the repository names, the shards
  SHALL still partition the collection (R2), with that file in exactly one shard, and with no
  edit to the workflow, the split's code or its record.
- **R5** — IF `--shard` is given anything but `I/N` with whole numbers 1 ≤ I ≤ N, THEN pytest
  SHALL exit with a usage error (status 4) naming the option, and run no test.
- **R6** — WHEN run without `--shard`, `uv run pytest` SHALL collect the same node ids as on
  base and run them all, and the change SHALL add no dependency: `pyproject.toml`'s dependency
  lists and `uv.lock` unchanged.
- **R7** — On the suite at `66b164a`, measured on the development machine, no shard SHALL hold
  more than 75 s of the per-file test times the split weighs files by: 264 s over four is 66 s,
  and the shaping measurement's heaviest shard is 66.1 s. (A bound on the split's balance, for the
  N of Q2; it holds over this suite's files, not over files built to defeat a greedy split.)
- **R8** — WHEN the PR's own CI run completes, each shard job SHALL have finished in under 5
  minutes, and the run in under 15 minutes from its creation to its last job's end, queueing
  included. (Measured on that run, read by the foreman; not a local gate.)
- **R9** — `AGENTS.md` SHALL say how CI runs the suite (a lint job, N shards, the partition check)
  and give the local commands: `uv run pytest` for everything, `uv run pytest --shard I/N` for
  one shard, and the partition check's own command. The profile's `ci` row SHALL name the
  workflow's jobs as they now are.

## Non-goals (no-gos)

- `pytest-xdist` or any in-process parallelism. Tests bind ports (`tests/test_deploy_unit.py`'s
  port range, `tests/s3fake.py`) and share process-wide state (rate limits, logging, cmdkit's
  error map), and nothing here measures the suite safe under it.
- A new dependency (`pytest-split`, `pytest-shard` and the like).
- Making slow tests faster, or moving tests between files. `tests/test_field_reach.py` at 33 s is
  the floor on any one shard; that is a separate cycle if it ever binds.
- The *Browser smoke (§5)* job, the *Container image* job, and PR #40's WebKit smoke job. The
  edit to `ci.yml` stays inside the `check` job's lines, so PR #40 merges beside it.
- Refreshing the per-file times automatically in CI. The split stays a partition however stale
  they get; staleness costs balance only.
- Caching (uv's, pytest's) and GitHub's required-check settings. The repository has none to
  update today.
- Splitting below the file (by test or by class).

## Clarifications

- **Q1:** What weighs a file when the shards are balanced?
  - **(a) A checked-in record of each file's measured seconds; a file the record doesn't name
    weighs the mean of those it does. Recommended.** Balances to within 0.1 s at N = 4 on
    today's suite (66.1 s heaviest against 66.0 s lightest). One small JSON file, rewritten by a
    command from a junit report when the suite's shape drifts; a stale or missing entry costs
    balance, never a test.
  - (b) Each file's number of collected tests, with no record at all. Nothing to refresh, but
    at N = 4 the heaviest shard holds 91.0 s against 51.8 s for the lightest (38 % over the
    even 66 s), because the costly files are not the long ones.
  - (c) A hash of the file's path, modulo N. No record, no weighing, and no balance either.
- **Q2:** How many shards? The arithmetic, from the shaping
  measurement (local per-file seconds, split by Q1 (a)), the runner ratio at its worst observed
  2.4, and about 25 s per job outside the tests (set-up, `uv sync`, collection):

  | N | heaviest shard, local | × 2.4 on the runner | job, with set-up | growth before 5 min |
  |---|---|---|---|---|
  | 3 | 88.1 s | 211 s | ≈ 3.9 min | 1.3× |
  | **4** | **66.1 s** | **159 s** | **≈ 3.1 min** | **1.7×** |
  | 5 | 52.9 s | 127 s | ≈ 2.5 min | 2.2× |

  - **(a) N = 4. Recommended.** Each shard about 3 minutes, the suite can grow by about 70 %
    before any shard reaches 5 minutes and by about 3.5× before the 10-minute timeout. Four
    shards and a lint job replace one job, so each run starts four more; on a private
    repository each job's minutes round up, about 3 billed minutes more per run.
  - (b) N = 3. About 3.9 minutes a shard: under 5, but not comfortably, with the board and graph
    views' tests still to come.
  - (c) N = 5. More room, and one more runner per run for every PR the foreman has open at
    once.
- **Q3:** Where does the partition check run?
  - **(a) A step in the new lint job, `uv run python -m tests.shards`, and in the release
    recipe's gate beside `uv run pytest`, since that gate mirrors CI. Recommended.** It reads N
    from the workflow's matrix and collects N + 1 times (about 1.6 s each here); the lint job is
    not the run's longest, so it costs no wall time.
  - (b) A test in the suite. It runs wherever `uv run pytest` runs, but adds N + 1 collections to
    one shard and to every local run.
  - (c) A join job after the shards that compares the node ids each shard actually ran
    (uploaded as artifacts). It proves what ran rather than what was collected, at the cost of
    another job and the artifact plumbing.

- **Rulings, 2026-12-03** (foreman, in the brief that opened the cycle, whose constraints stand
  in for the rulings):
  - **Q1 → (a).** "If balance needs durations, keep a checked-in durations file with a rule for
    files missing from it." Balance needs them: by test count the heaviest of four shards is 38 %
    over even. A file the record doesn't name goes to a shard by rule, never into a gap.
    (resolved 2026-12-03)
  - **Q2 → (a), N = 4.** The brief has N picked from measured per-file durations, each shard
    comfortably under 5 minutes on today's suite with room to grow, the arithmetic shown: the
    table above. (resolved 2026-12-03)
  - **Q3 → (a).** The brief asks for "a check, run in CI too", that the shards' collected node
    ids partition the full collection, and leaves its place to the plan; the lint job, with the
    release gate mirroring it, is the shaper's recommendation taken under that. (resolved
    2026-12-03)
  - **Also from the brief:** lint (ruff check and format) is its own job; no new dependency;
    `pytest-xdist` is ruled out (Non-goals); each shard keeps `timeout-minutes: 10`; the
    `ci.yml` edit stays inside the `check` job, for PR #40; the expected wall time of the whole
    run is reported against 15 minutes. (resolved 2026-12-03)
  - *Sub-note, plan, 2026-12-03:* R6's "the same node ids as on base" meets a code fact the
    rulings didn't foresee: the rule's own tests (`tests/test_shards.py`) are new node ids. The
    readings agree: without `--shard`, every node id base collects is still collected and run,
    none is changed, and the only ids added are this cycle's tests of the split. PLAN § 3 records
    it as a deviation row.
  - *Sub-note, plan, 2026-12-03:* the shaping measurement's per-file seconds came from junit,
    which under pytest 9.2 adds each subtest's time to its test's on top of the test's own call.
    So `tests/test_field_reach.py` (3,976 subtests) read 33.1 s and the suite 264 s, above its
    251 s wall time; the Problem's and Q2's figures overstate the heaviest files and shards, never
    understate them, so Q2's choice of four stands. The record the split uses is measured without
    the double count (PLAN § 4), and R7's 75 s bound reads against that record.

## Related materials

- Seed: [`issues/ci-test-shards.md`](../../issues/ci-test-shards.md)
- The workflow: `.github/workflows/ci.yml` (`check`, lines 16–27); `pyproject.toml`
  (`[tool.pytest.ini_options]`); `tests/conftest.py`
- Probes (gitignored, base `66b164a`): `.local/ci-test-shards/file_times.py` (per-file seconds
  and test counts from a junit run, and the greedy split for 2–8 shards; run line in its
  docstring; result in `.local/ci-test-shards/table-base.txt`), `.local/ci-test-shards/ci_times.py`
  (per-job and pytest-step times of the latest CI runs)
- CI evidence: PR #44's run 47130854567, job 144339824710 (cancelled at 10 minutes)
- In flight beside it: PR #40 (`smoke-webkit` job in the same workflow; `AGENTS.md`'s profile
  `ci` row)
