# REVIEW — Pin that the token exchange has no per-key-id limit, at any size

> Adversarial QA by `code-review`, run in an isolated, clean context (a subagent), graded against
> [`GOAL.md`](GOAL.md) and `AGENTS.md` § Invariants only. Every finding cites an executed command.

- **Reviewed commit:** 698de81  ·  **Base:** main (fe476d5)  ·  **Date:** 2026-12-02
- **Verdict:** changes-requested
- **Cycle:** 2 of ≤3 (cycle 1 at 9d57dbb, below)

## Verification run

The evidence is in the worktree's gitignored `.local/review1/`.

- **Gate:** ruff check, ruff format and pytest exit 0 (615 tests).
- **R1 on the real program:** 570 wrong tries from 30 addresses, then the right key from a fresh
  address, gets 200.
- **R4:** nothing changes under `src/`.
- **R5:** the three tests take 1.37 s in total.
- **Plants:**
  - Caught at every size: every limit routed through `RateLimit`, and every dict reachable from
    `cairn` modules or `app.state`.
  - Survive at 1,000,000: a closure, a class attribute, the framework's store, a database table, and
    a hashed counter array.
  - Survives at every size: a module dict that counts only *refused* tries.

## Findings

### [HIGH/CONFIRMED] F1: the planted limits beyond Cairn's own storage pass at 1,000,000

- **Where:** `tests/test_token_limits.py:350-360, 383-432`.
- **Ruling:** R2 is unbounded across storage, which is a contract defect. The maintainer amended
  R2 on 2026-12-01 to limits kept the way Cairn keeps them (see the GOAL's Clarifications). Under
  the amended R2, F1 is out of scope.

### [HIGH/CONFIRMED] F2: a limit counting only refused tries passes every size

- **Where:** T1–T3 never send a try the per-address limit refuses.
- **Evidence:** a planted module-dict limit counting refused tries per key id, at 21, refuses the
  owner on the real program (`drive-refused.log`), yet passes the full suite.
- **Routing (the class):** each test round includes tries the per-address limit refuses, so a
  count kept on refused tries changes state (T3) or blocks the owner (T1). Cover it at 21, 1,000
  and 1,000,000 in the plant harness.

### [LOW/PLAUSIBLE] F3: T3 runs on the real clock, so a sweep falling between rounds could flake it

- **Routing:** give T3 the `clock` fixture, as T1 has.

## Human-gate triggers

None. The tests touch `src/cairn/auth/` through tests only.

## Review cycle 2 (scoped): 698de81

The evidence is in `.local/review2/`.

**Closed:**
- **F2:** every refused-tries-only plant is red at 21, 1,000 and 1,000,000.
- **F3:** a 301 s clock jump between rounds leaves the guard green in 10 of 10 runs. The same jump turns the cycle-1 guard red.

**Gate:** `gate.sh full` exits 0. That covers 442 tests, a 13/13 smoke, all 30 plants red and 1.275 s of R5 budget.

**No new finding** from the remediation.

### [HIGH/CONFIRMED] N1: a fixed-size array of counters on a `cairn` module or the app passes

- **Where:** `tests/test_token_limits.py:420-440`. The guard records a list by its type, its size and the set of its values, not by where each value sits.
- **Failure scenario:** a 65,536-slot list indexed by a hash of the key id, on the module or in `app.state`. Each round moves a different slot from 0 to k, so the size and the set of values don't change, and the full suite stays green (`buckets:R:1000` and `W:1000000`, and `appbuckets` the same).
- **Origin:** this predates the remediation. Cycle 1's suite already let `buckets:W/E:1000000` through.
- **In scope:** R2, as amended, names the places ("a `cairn` module or the app") and leaves out only closures, class attributes, framework stores and tables.
- **Routing (the class):** a counter held anywhere in those places is seen whatever the container's shape. Record list values by index (lists only, so a deque of timestamps doesn't raise a false alarm). The reviewer's `probe_list_values.py` and `run_sketch.py` show this kills `buckets` and `appbuckets` while the clean tree stays green. Add both as gate plants.
