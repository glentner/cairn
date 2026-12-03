# PLAN — Split CI's tests into parallel shards

> **Status:** Draft for review · **Last updated:** 2026-12-03
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Lean path (appetite small): no
> `research/` fan-out; the prototype's diff is [`research/prototype.patch`](research/prototype.patch).

## 1. Summary

A `--shard I/N` option in `tests/conftest.py` keeps the tests of whole files that a small rule in
`tests/shards.py` assigns to shard I, and deselects the rest. The rule weighs each collected file
by its seconds in a checked-in record, `tests/shard-times.json`, or by the record's mean when the
record doesn't name it, and deals the files heaviest first to the lightest shard. Every collected
file gets exactly one shard because the rule assigns every collected file, not the files of a
list. CI's `check` job becomes a `lint` job (ruff, and `uv run python -m tests.shards`, the check
that the shards partition the collection) and a `tests` job whose matrix lists the four option
values, `1/4` to `4/4`. Nothing changes without `--shard`, and nothing is added to the
dependencies.

## 2. Design

**`tests/shards.py`** (new, about 110 lines with its docstring), one module for the rule, the
check and the record:

- `option(value) -> (i, n)`: the argparse type of `--shard`. `I/N`, whole numbers without a
  leading zero, 1 ≤ I ≤ N; anything else raises `argparse.ArgumentTypeError`, which pytest's
  parser turns into `error: argument --shard: …` and exit 4 (R5), before collection.
- `weights(files, record) -> {file: seconds}`: the record's seconds, or the record's mean for a
  file it doesn't name (1.0 when the record is empty).
- `split(weights, n) -> {file: shard}`: files sorted by weight descending, then name; each to the
  lowest-numbered shard with the least load so far. A pure function of the collected files and
  the record, so every shard job computes the same split.
- `select(nodeids, i, n) -> set`: the node ids whose file (`nodeid.split("::")[0]`, the path
  relative to the rootdir) is in shard `i`.
- `JOB`: the text of `ci.yml`'s `tests` job, with `SHARDS` for the matrix list.
- `matrix(workflow_text) -> values`: cuts the `tests` job out of `ci.yml` (from `  tests:` to the
  next line indented less than four spaces), reads its one `shard: [...]` line, requires the
  values to be exactly `1/N` … `N/N`, and requires the job to be `JOB` with those values, nothing
  added. So an `exclude:`, an `if:`, `continue-on-error`, an `env:`, or arguments appended to the
  pytest step all fail the check, as does `PYTEST_ADDOPTS` anywhere in the workflow. A deliberate
  change to the job changes `JOB` in the same commit; the check's message says so.
- A pytest plugin, the same module loaded with `-p tests.shards` and steered by its environment:
  `pytest_collection_finish` writes the session's node ids (after `--shard`'s deselection) to
  `$CAIRN_SHARDS_COLLECTED`; `pytest_runtest_logreport` adds each report's duration to its file,
  skipping `pytest.SubtestReport` (a subtest's time is already inside its test's call), and
  `pytest_sessionfinish` writes the record to `$CAIRN_SHARDS_TIMES` when the run is green.
- `collect(*args)`: `python -m pytest -p tests.shards --collect-only *args` in the repo root, with
  the repository's own `addopts`, as CI runs it; the node ids come from the plugin's file, never
  from parsing pytest's output, so warnings and verbosity can't add or hide one. Exit 5 (nothing
  collected) is an empty list; any other non-zero exit fails the check.
- `check()` (`uv run python -m tests.shards`): collect the whole suite (non-empty, or fail), then
  each matrix value; fail if a shard is empty, a node id is in two shards, in none, or in a shard
  but not the suite. Print one line per shard (tests, files, recorded seconds) and `ok: …`.
- `record()` (`uv run python -m tests.shards record`): run the whole suite with the plugin and
  rewrite the record from it, rounded to 0.1 s; a red suite leaves the record alone. Run once in
  P1, on the branch after `origin/main` is merged; a person reruns it when the suite's shape
  drifts.

**`tests/shard-times.json`** (new): each test file's seconds, written by `record` in P1.

**`tests/conftest.py`**: two hooks and a line in its docstring.

- `pytest_addoption`: `--shard`, `metavar="I/N"`, `type=shards.option`; its help says it splits
  the whole suite (given file paths, it splits only those files).
- `pytest_collection_modifyitems`: when `--shard` is given, keep `select(...)`'s items in
  collection order, and report the rest through `config.hook.pytest_deselected`, as `-k` does, so
  pytest's summary says `N deselected`. Without `--shard` it returns at once (R6).

**`.github/workflows/ci.yml`**: the `check` job's block is replaced, in place, by two jobs.

- `lint` (*Lint*), `timeout-minutes: 10`: checkout, setup-uv, `uv python install`,
  `uv sync --locked`, `uv run ruff check .`, `uv run ruff format --check .`, and a named step
  "Every test is in exactly one shard": `uv run python -m tests.shards`.
- `tests` (*Tests (1/4)* … *Tests (4/4)*), `timeout-minutes: 10`, `strategy.fail-fast: false`,
  `matrix.shard: [1/4, 2/4, 3/4, 4/4]`: the same set-up, then
  `uv run pytest --shard ${{ matrix.shard }}`.

The matrix lists the option values themselves, not shard numbers with N written elsewhere, so the
check reads exactly what CI passes, and the job must be `JOB` word for word, so nothing in it can
narrow or skip a shard while the check stays green. `fail-fast: false` lets every shard report when one fails.
The smoke and image jobs, the triggers, permissions and concurrency are untouched, and the edit
sits inside the old `check` job's lines, so PR #40's new `smoke-webkit` job merges beside it
(checked: `git merge-file` against `origin/test/safari-and-touch`, no conflict).

**`AGENTS.md`**: two command lines under `uv run pytest` (one shard; the check); the profile's
`ci` row names *Lint* and *Tests (1/4)* to *Tests (4/4)*; the release recipe's `gate` runs
`uv run python -m tests.shards` after `uv run pytest`, since that gate mirrors CI; § Invariants 9
gains a bullet: CI runs every test exactly once in four shards, the split is a rule, and
`tests/shards.py` says how to rewrite the record. The `verify` row is unchanged: `uv run pytest`
still runs everything.

### Design fit

- **Seam:** pytest's own collection: one option and the `pytest_collection_modifyitems` hook in
  the `tests/conftest.py` that already holds the suite's shared set-up; CI's existing workflow.
- **Adds:** one rule: a shard is the files the greedy split deals it, by recorded seconds.
- **Cost:** 0 production lines under `src/`. Tests and tooling: about 190 lines in
  `tests/shards.py`, 18 in `tests/conftest.py`, 55-line JSON record, about 90 lines of
  `tests/test_shards.py`; `ci.yml` +17 lines net.
- **Case analyses:** none grown. A file is weighed one way (recorded or mean), split one way.
- **Deleted:** none.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1 | `ci.yml`: `lint` and `tests` jobs, matrix `1/4`–`4/4`, both `timeout-minutes: 10`; smoke and image untouched |
| R2 | `split` assigns every collected file one shard in 1..N; `select` keeps whole files; four shards over 54 files, none empty |
| R3 | `python -m tests.shards` (`check`, `matrix` against `JOB`, `collect` through the plugin) in the lint job |
| R4 | `weights`: a file the record doesn't name weighs the mean; `split` iterates the collected files, never the record |
| R5 | `option` as `--shard`'s argparse type |
| R6 | the hook returns at once without `--shard`; no dependency edits |
| R7 | the record and the split; the gate's `partition` mode reads each shard's recorded seconds (≤ 75 s) |
| R8 | four shards of about 66 s of local test time each, ≈ 3.1 min a job on the runner (GOAL Q2); read on the PR's own run |
| R9 | `AGENTS.md` commands, `ci` row, release gate, § 9 |

## 3. Invariant gate (AGENTS.md constitution check)

Sections touched: § 9 Tests and § Conventions. Nothing under `src/`, so §§ 1–8 are untouched and
no high-blast-radius path is touched (research trigger 2 does not fire). The deliverable is a
gate, so trigger 3 does: the adversarial review below ran.

- **§ 9, tests never touch a real data directory:** the shards run the same tests with the same
  `tests/conftest.py` fixtures; only which tests run in a process changes.
- **§ 9, servers bind 127.0.0.1 only:** unchanged; each CI shard is its own runner, so shards
  can't contend for a port. Locally the gate runs the shards one after another.
- **§ 9, goldens:** untouched; `tests/test_row_html.py` runs whole in one shard.
- **§ Conventions, the release gate mirrors CI:** the gate gains the check, beside
  `uv run pytest` (which mirrors the four shards together).
- **§ Conventions, dependencies pinned:** none added (R6).
- **§ Conventions, a design change updates § Invariants in the same commit:** § 9's new bullet
  lands with the workflow.
- **§ Conventions, point to a rule, don't restate it:** the split's rule lives in
  `tests/shards.py`'s docstring; `AGENTS.md` and `conftest.py` point to it.
- **§ Conventions, public repo:** the record holds test file names and seconds only.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| A checked-in record of per-file seconds (data that goes stale) | Balance: by test count the heaviest of four shards holds 91.0 s against an even 66 s (GOAL Q1, ruled (a)) | Test count (no record) leaves one shard 38 % heavy; a path hash has no balance at all |
| The check reads `ci.yml` as text and holds the `tests` job's text (`JOB`), a second copy of it | The check must know the shards CI actually runs, and that nothing in the job narrows them (the review found `-k`, `exclude:`, `if:` and `PYTEST_ADDOPTS` passing a looser reading) | Parsing YAML needs PyYAML, only a transitive dependency here, and a parsed job still needs a full expected shape; a check that takes N as an argument can disagree with the matrix; a list of refused keys misses the next one |
| `tests/test_shards.py` adds 28 node ids to the collection, which R6 words as "the same node ids as on base" | The rule (R4, R5, the matrix reader) needs tests that live in the suite | No tests for the rule leaves only the CI check, which can't show R5. Read as a sub-note in GOAL's Clarifications: every base node id kept, none changed, the cycle's own tests added |

## 4. Rabbit holes (resolved)

- **Collection cost per shard.** Each shard collects the whole suite and deselects; collection is
  about 1.6 s here (about 3–4 s on the runner), against about 160 s of tests. Ignoring files at
  `pytest_ignore_collect` would skip their imports but split before the files' tests are known
  and behave differently with explicit paths. Not worth it.
- **Module-scoped fixtures.** Whole files per shard keep `tests/test_search.py`'s and
  `tests/test_palette.py`'s module apps built once, in one job.
- **Determinism.** The split depends only on the collected file set and the record, both the
  same in every job of one commit; ties break by name and by lowest shard number.
- **`--shard` validation.** As an argparse `type`, a bad value fails before collection, with
  pytest's own usage line and exit 4 (prototype: `5/4`, `0/4`, `4`, `a/b`, `1/0` all exit 4).
- **An empty shard.** pytest exits 5 when a shard deselects everything; `collect` treats exit 5 as
  empty, so the check reports "shard I/N collects no tests" rather than a bare exit status. A
  whole-suite collection of nothing fails ("the suite collects no tests"): the check can't pass
  vacuously.
- **PR #40.** Its `ci.yml` merges cleanly over this one. In `AGENTS.md` the one line both
  branches edit is the profile's `ci` row (each adds its own job names), a one-line resolution for
  whichever lands second; the Commands block and the release gate merge cleanly.
- **`pytest-xdist`.** Out (GOAL Non-goals), not measured.
- **Subtests in junit.** pytest 9.2 reports each subtest as a `call` report, and junit adds its
  time to its test's on top of the test's own call: the shaping record from junit counted
  `tests/test_field_reach.py` (3,976 subtests) at 33.1 s, more than it takes, and the suite at
  264 s, more than its 251 s wall time. The record is written by the plugin instead, which skips
  `pytest.SubtestReport`; the GOAL's Q2 arithmetic was in the inflated unit, which only overstates
  each shard (a sub-note in GOAL's Clarifications). The gate counts junit `<testcase>` elements,
  never the suite's `tests=`, which counts subtests too.
- **Adversarial review** (trigger 3, one pass, appetite small): see § 5 for what it found and
  what changed.

## 5. Risks & open questions

- **Runner concurrency.** A run now starts seven jobs, not four (eight with PR #40's WebKit job).
  On a private repository GitHub caps concurrent jobs per account (20 on the Free plan); with
  three or more PRs pushing at once, jobs can queue, and the 15-minute envelope includes queueing.
  Not something this cycle can gate; named for the foreman and the maintainer.
- **Billed minutes.** Each job's minutes round up: four shards of about 3 minutes and a lint job
  of about 1 bill about 13 minutes where the one job billed about 10.
- **The runner ratio.** R8's estimate rests on 2.4× the development machine. The PR's own CI run
  is the first measurement of a shard on the runner.
- **A stale record.** As the board and graph views add files, they weigh the mean (4.9 s) until
  someone reruns `record`; a heavy new file can make one shard a few tens of seconds longer. The
  check never fails for staleness, by design.
- **Adversarial review** (one fresh reviewer, given GOAL, PLAN, the gate scripts and the
  prototype; 2026-12-03). Ten findings, each folded:
  1. HIGH: the check matched the pytest step as a substring, so `-k`, a path, `|| true`, an
     `if:`, `continue-on-error`, a job `env: PYTEST_ADDOPTS`, or a plain `uv run pytest` beside a
     commented-out shard line all passed. Now the job must equal `JOB`, and `PYTEST_ADDOPTS` is
     refused anywhere; `tests/test_shards.py` has a case for each, and the gate's mutants add
     `extra-args` and `exclude`.
  2. MEDIUM: `exclude:` (and any line in another job) passed the matrix reader. Same fix.
  3. MEDIUM: the junit record double-counted subtests. The record now comes from the plugin
     (§ 4).
  4. MEDIUM-LOW: node ids parsed from stdout could pick up a warning line holding `::`. The
     check now reads the plugin's file; the gate's `same` mode, which collects the base tree
     without the plugin, reads only the lines before the first blank line.
  5. LOW: the check overrode `addopts`. It now collects with the repository's own, as CI does.
  6. LOW: the gate's `shards` mode compared counts. It now compares node id sets written by the
     plugin in each shard run, and counts only junit cases with a classname.
  7. LOW: the mutants mode's restore proof missed untracked files and a stale mutant. It now
     compares checksums of the planted files and refuses to start over a backup a stopped run
     left behind.
  8. LOW: `record` crashed on a junit case with no classname. Junit is no longer read.
  9. LOW: `workflow_check.py` didn't compare job names, `if`, `env` or `continue-on-error`. It
     now compares the lint and tests jobs whole.
  10. LOW: `--shard` with file paths splits only those files. Said in the option's help.

## 6. Verification strategy

`spec/ci-test-shards/verify/gate.sh MODE…` (modes in its header) and
`verify/workflow_check.py`, all run from the tree under test:

- P1: `lint unit shards same`. The `shards` mode runs the four shard
  commands one after another and proves from their junit reports that every collected test ran
  exactly once; `same` proves the unsharded collection kept every base node id and that no
  dependency moved.
- P2: `lint unit partition workflow mutants docs`: the check green on the real workflow; the
  parsed workflow against the base's; six mutants (a file the record doesn't name dropped, the
  hook dropping a file, the hook keeping a file in every shard, a matrix missing 4/4, a matrix
  with 4/5, an off-by-one in `select`), each killed by the check with its own message, plus a
  positive control (a new unrecorded test file: the check passes, its tests in exactly one shard).

What no local gate can see: GitHub Actions itself (the matrix expansion, job names, `${{ }}`
expansion, real runner times). `actionlint` is not installed here, and fetching it was refused,
so the YAML is reviewed by parsing it and comparing it with the base's (`workflow_check.py`). R8
is read by the foreman on the PR's own CI run: each *Tests (I/4)* job under 5 minutes, and the
run under 15.
