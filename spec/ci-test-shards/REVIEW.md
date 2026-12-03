# Review: ci-test-shards

## Cycle 1: foreman, at 34665db..fa51633 (2026-12-03)

A foreman-scoped review of a CI change that touches no production code. The design and its
gate had an adversarial review at the plan (ten findings folded in), and the deliverable is
itself a gate, so the evidence is the gate's own mutants plus the pull request's own CI run.

- **The split:** `--shard I/N` assigns whole test files, heaviest first, each to the lightest
  shard so far, weighted by `tests/shard-times.json`; a file the record doesn't name weighs the
  record's mean, so a new file lands in exactly one shard by rule. `uv run pytest` alone runs
  everything as before. No new dependency.
- **Partition proof:** `python -m tests.shards` (in the Lint job and the release gate) collects
  the suite and each shard the workflow names: every test in exactly one shard. Each shard run
  for real collected the same node ids as the whole suite, 1,280 = 1,280. The check also pins
  the tests job's text, so an `exclude:`, `if:`, `-k` or `|| true` cannot narrow a shard.
- **Mutants:** 8 of 8 killed (a dropped file, a file dropped or doubled by the hook, an
  off-by-one shard, a wrong matrix size, a short matrix, extra arguments, an `exclude:`), and a
  control (an unrecorded new file lands in one shard) passes.
- **Arithmetic:** four shards at 68.7–68.9 s locally; about 2.5–3.5 min each on the runner. The
  smoke job becomes the longest; the run should take about 7–9 minutes (11–13 with the WebKit
  job of #40), against 15.
- **Not added:** a Playwright browser cache. The one stall seen was apt (12 min 31 s for
  35.1 MB); the browser download takes seconds. Seeded as `issues/ci-apt-install-stall.md`.

## Foreman ruling (2026-12-03)

Approved, subject to the pull request's own run: all four shards and Lint green, and the run's
wall time under 15 minutes.
