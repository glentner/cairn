---
status: adopted:ci-test-shards
kind: test
appetite: small
lane: public
---

# CI's one test job outgrows its 10-minute timeout

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

CI's *Lint and tests* job (`.github/workflows/ci.yml`, `timeout-minutes: 10`) runs ruff and then
the whole pytest suite, about 5,300 tests, in one job. The suite takes about 240 s on the
development machine and more than twice that on GitHub's runner. On 2026-12-03 the job's wall time
crept from 6m27s to 9m44s across the day's runs, and on PR #44 (run 47130854567, job
144339824710) it reached the 10-minute timeout and was cancelled. Two feature branches in flight,
the board and graph views, add more tests. The maintainer's standing rule is that every CI run
finishes in under 15 minutes of wall time, queueing included, and that parallel sharded jobs are
preferred to longer ones.

## Why it was deferred

Not deferred: filed by the foreman on 2026-12-03 to be promoted at once. Pre-existing: the suite
has grown into the timeout on `main`; no single change caused it.

## Outcome / vision

Lint runs as its own job, and the suite as a few parallel shards, each well inside its timeout with
room to grow. Every test runs in exactly one shard, a check proves it, and a new test file can't
fall between shards. Locally, `uv run pytest` still runs everything.

## Sketch of the acceptance criteria

- **R1** — CI SHALL run ruff in a job of its own and the suite as a matrix of parallel shards.
- **R2** — The shards SHALL partition the full collection: every test in exactly one shard. A check
  run in CI SHALL fail when they don't.
- **R3** — A test file no list names SHALL still go to exactly one shard.
- **R4** — Each shard SHALL take well under its 10-minute timeout on today's suite.

## Notes

- Related: PR #40 adds a WebKit smoke job to the same workflow.
- Found by: the foreman, from PR #44's cancelled run, 2026-12-03.
