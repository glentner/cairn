---
slug: token-exchange-key-id-limit-coverage
title: The suite holds the token exchange to its per-address limit, at any size
kind: test
appetite: small
status: in_review
branch: test/token-exchange-key-id-limit-coverage
base: main
current_phase: done
last_updated: '2026-12-02'
phases:
- id: P1
  name: No limit keyed on the key id, at any size
  status: done
  satisfies:
  - R1
  - R2
  - R3
  - R4
  - R5
  depends_on: []
  parallel: true
  hammerable: false
  hill: downhill
  verify: sh spec/token-exchange-key-id-limit-coverage/verify/gate.sh full
review:
  last_reviewed_commit: 09d487f
  verdict: approved
  blocked_reason: ''
  cycle: 3
---

# TECH.md — The suite holds the token exchange to its per-address limit, at any size

The **context engine and finite-state machine** for building this cycle. The YAML frontmatter
above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/token-exchange-key-id-limit-coverage/TECH.md`);
the per-phase checklist below is the work. `code-build` executes the next actionable phase, runs
its `verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one atomic
code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract; read
  Clarifications Q1 (key-id limits only) and Q2 (the 5 s bound, R5).
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Backing research:** [`research/00-digest.md`](research/00-digest.md) + briefs 01–02, and
  [`research/prototype.patch`](research/prototype.patch), the drafted tests.

## Frontmatter field reference

- `status` (top): `planned | in_progress | blocked | in_review | done` (`done` is stamped by
  `code-publish` after confirmation, just before landing — the terminal state of the retained record)
- `appetite`: `small | big` — caps phase count and build-iteration budget (circuit breaker).
- `branch`, `base`: the cycle's branch (prefix per GOAL `kind`, from the profile's `branches`) and the
  profile's `base`.
- phase `status`: `pending | in_progress | done | blocked`
- `satisfies`: GOAL R-IDs this phase delivers (traceability anchor for `code-review`).
- `depends_on`: phase ids that must be `done` first (a phase is actionable only when met).
- `parallel`: `true` only for genuinely independent, non-coupled work (docs, tests, isolated leaf
  modules). Any phase touching the profile's `coupled core` is always `false`.
- `hammerable`: `false` marks a correctness/security phase that scope-hammering must **never** cut.
- `hill`: `uphill` (still figuring it out) → `crest` (unknowns resolved) → `downhill` (just
  executing). A phase stuck `uphill` across builds is a raised hand → escalate to the human.
- `attempts`: durable failed-verify counter (absent = 0), bumped by `set_phase.py --phase P<n>
  --record-attempt` on every red verify gate; `next_phase.py` warns at ≥3 — the circuit breaker
  runs on this file, not on session memory.
- `verify`: the exact command that proves the phase. A gate carrying `$( )` or quoting the calling
  shell would mangle is set with `set_phase.py --verify-file PATH`, not `--verify`.
- `review.cycle`: completed review passes, auto-incremented by every `set_phase.py --verdict …`;
  REVIEW.md's "Cycle {n}" mirrors it and the ≤3-cycle bound is graded against it. `--verdict approved`
  also clears `review.blocked_reason` unless one is passed explicitly.

## Conventions (apply to every phase)

- Commit conventions, code style, and load-bearing invariants come from the repo's `AGENTS.md` — it
  is the constitution. Walk the sections of its § Invariants that this change touches; that is the
  curated footgun checklist.
- One phase per `code-build` invocation by default; one atomic commit containing **both** the code and
  the `TECH.md` state change. The branch commit subject is code-build's (`$KB/skill/code-build.md` →
  Step 6), not restated here; branch commits are squashed away at `code-publish` per the profile's
  `landing`. Trailers follow the profile's `branch commits`.
- The last phase carries the standing last-phase items: the deferral ledger (`code-plan` Step 6.8),
  and every item the previous cycle's last phase carried for a project-level obligation.
- A PR body (when the profile's `landing` opens one) ends with an attribution naming the actual
  harness, model, and variant.
- A CLI/feature change obeys the profile's `same-commit rules` (§ Conventions in `AGENTS.md`): the
  help text, docs, or generated files it names change **in the same commit**.

---

## Phase P1 — No limit keyed on the key id, at any size
**Satisfies:** R1, R2, R3, R4, R5 · **Depends on:** —
**Goal:** three tests in `tests/test_token_limits.py` that turn the suite red for a limit keyed on
the key id of any size, with nothing under `src/` changed.

- [x] Add the section from [`research/prototype.patch`](research/prototype.patch) to the end of
      `tests/test_token_limits.py`, after the sweep tests, with its imports (`sys`;
      `collections.deque`; `collections.abc.Mapping`, `Sized`; `types.MethodType`). The section
      comment is named for the behaviour, "No limit keyed on the key id, at any size". Keep the
      existing tests as they are.
- [x] The three tests, by these exact names, since the `time` mode and `verify/plants.py` find
      them by name:
      `test_wrong_tries_from_many_addresses_dont_stop_the_right_key` (R1: 53 addresses × 19 wrong
      tries, 1,007 in all, on the frozen stand-in clock, then 200 from `A`);
      `test_the_limits_asked_dont_depend_on_the_key_id` (R2: a class-level spy on
      `RateLimit.allow`, `.blocked` and `.forgive` recording the instance, the method and the key;
      two people's keys; equal records; a precondition that `A`'s address was asked about);
      `test_wrong_tries_for_another_key_change_nothing_new_in_memory` (R2: both keys minted first;
      a walk from `cairn` module globals and `app.state`; what changed in round two must be a
      subset of what changed in round one; a precondition that round one changed an entry
      naming `A`'s address). All three are top-level functions, not methods in a class.
- [x] Keep the plant harness's sentinel as it is: `test_twenty_unknown_key_ids_stop_that_address`
      must pass under every plant.
- [x] No spec ids in the tests or comments. The `scope` mode scans every line this cycle adds to
      `src/` and `tests/` for a capital R, P or Q followed by digits as a whole word, and goes red
      on one.
- [x] Nothing under `src/` changes. The `scope` mode lists the changed paths against the base,
      renames split, and goes red on any path outside `tests/`, `spec/`,
      `issues/token-exchange-key-id-limit-coverage.md` and `ROADMAP.md`.
- [x] Human check, which no gate sees: reread the section comment and the three docstrings against
      § Invariants 4's wording ("limited by wrong tries, per address … no per-key-id limit").
      They should read as statements of that clause, in the file's plain voice, worded as
      hardening.
- [x] Deferral ledger: walk this phase's body and the build commit's body for "do not fix here",
      "known limitation", "left as a follow-up", "deferred" and "out of scope". Each one needs an
      `issues/{slug}.md` from the `ISSUE.md` template and a `ROADMAP.md` entry. PLAN § 5 records
      the shapes the structural tests don't see as named risks, not deferrals, so none is seeded.
      If one is, R4's path list must be amended first, as open question 2 says.
- [x] Stage by path, as code-build Step 6 says, then run the gate.
- **Verify:** `sh spec/token-exchange-key-id-limit-coverage/verify/gate.sh full`, after staging.
  It runs these modes in order and stops at the first red:
  - `staged`: no unstaged change and no untracked file in `src/` or `tests/`, because `suite` runs
    the working tree while the other modes read the index.
  - `suite` (R3): `uv run ruff check . && uv run ruff format --check . && uv run pytest
    --junitxml=.local/token-exchange-key-id-limit-coverage/suite.xml && uv run python -m
    tests.browser.smoke`, then stamps the junit file with `git write-tree`. Prints `ok suite`.
  - `scope` (R4, spec ids): the base is `${GATE_BASE:-$(git merge-base HEAD origin/main)}`. Prints
    the changed paths, then `ok scope`.
  - `time` (R5): the tests whose `def test_…` name is in `tests/` now but not at the base, with
    their junit times (setup + call + teardown) summed from that run. It is red if the junit file's
    stamp isn't the current tree, if no added tests are found, if one is missing from the junit
    file, or if the sum is over 5.0 s. Prints each test's time, then `ok time`.
  - `plants` (R2): `verify/plants.py` on a copy of the staged tree under
    `.local/token-exchange-key-id-limit-coverage/lab/`.
    - The unplanted copy must pass `tests/test_token_limits.py`, with the three tests and the
      sentinel passing.
    - Each of the 48 plants (sixteen shapes × 21, 1,000 and 1,000,000) must give exit 1, with the
      sentinel passing and at least one of the three tests failing.
    - At 1,000 and above, only the three tests may fail; at 1,000,000, one of the two structural
      tests must be among them.
    - Prints `ok plants` and logs to `.local/token-exchange-key-id-limit-coverage/plants.log`.
  - Then `ok full`. Each mode also runs alone (`gate.sh scope|plants|time|suite`); `time` needs a
    junit file from `suite` or `full` on the same staged tree. Logs:
    `.local/token-exchange-key-id-limit-coverage/gate-<mode>.log`.

  Measured on the prototype: about 4–5 min in all. The suite takes 65–110 s, the plants about
  2 min, and the smoke the rest.
- [x] Remediation, review cycle 1 (F2): each test sends tries the per-address limit refuses,
      at `SPENT`, an address that has used up its twenty on key ids nobody has: the behaviour
      test sends twice the limit's worth for the key after its 1,007 wrong tries; each round of
      the two structural tests sends refused tries for that round's key. A count kept on
      refused tries then blocks the owner (behaviour test, at 21) or changes state in round two
      only (structural tests, at any size). `verify/plants.py` gains the refused-tries shape as
      a `RateLimit` and as a module dict, at all three sizes.
- [x] Remediation, review cycle 1 (F3): the in-memory test takes the `clock` fixture, and spends
      `SPENT` before its first look, so a sweep due runs there and never between rounds.
- [x] Remediation, review cycle 2 (N1): the in-memory test's walk records a list's members by
      place, as it records a mapping's by key, so a count in a list of slots that never grows is
      seen when only a slot's value moves. Tuples, `bytearray`s, `array`s and deques of a fixed
      length go the same way; a deque that grows stays walked as a collection, since a limit's
      deque of times shifts its places as it is used. `verify/plants.py` gains a list of 65,536 slots indexed by a hash of the key id, on
      the module and on the app's state, in all three counting modes, at all three sizes.
- **Touches:** `tests/test_token_limits.py`; `spec/token-exchange-key-id-limit-coverage/TECH.md`
  (state).

---

## How `code-build` drives this

1. `next_phase.py` prints the next actionable phase (statuses are authoritative; the
   `current_phase` pointer is reconciled against them).
2. Pre-flight: the cycle worktree is clean, on `branch`, and `base` is reachable.
3. Execute every `[ ]` in the phase (consult `PLAN.md` / `research/` for detail).
4. Run the phase's `verify:` command — never advance on a checkbox alone.
5. Amend this file freely if reality diverges (regenerate frontmatter with `set_phase.py`; note the
   amendment in the commit body). STOP and escalate only on a **`GOAL.md` contradiction**.
6. Mark the phase `done`, advance `current_phase`, `--touch`; one `[{category}]` commit; stop and report.

---

## Amendments

- **2026-12-02, at publish (the foreman):** `main` dropped `RateLimit.blocked()` as unused (#9)
  after this cycle was built on `fe476d5`. Rebased onto `c19c1ce`, the tests' spy now watches
  `allow` and `forgive`, the methods that remain. The planted limiter in `verify/plants.py` brings
  its own check (`token_keys_blocked`, the same test without recording a try), so the "wrong tries
  only" and "refused tries only" plants keep their shapes and fail for the tests' reason, not an
  `AttributeError`.

- **2026-12-01, remediation of review cycle 1.** P1 reopened for F2 and F3; F1 is settled by the
  maintainer's amendment of R2 (GOAL, Clarifications), which covers limits kept in a
  `RateLimit` or on a `cairn` module or the app, counting wrong, every or refused tries.
  - **F2:** the three tests now send tries the per-address limit refuses (P1's checklist).
    `verify/` is this cycle's own and not frozen, so `verify/plants.py` gains two shapes,
    "limiter, refused tries only, by key id" and "dict, refused tries only, by key id", at 21,
    1,000 and 1,000,000: 30 plants in all, up from 24, with the same pass rules. Its log line
    now also gives the junit file's `tests=` count and the first `E ` line of the first failure.
    On the reviewed tests the dict shape passed at all three sizes (exit 0); the `RateLimit`
    shape was already red through the spy test.
  - **F3:** the in-memory test takes the `clock` fixture. The review's sweep-boundary scenario,
    adapted to the new rounds, passes on the fixture; the same body off the fixture, with a
    sweep stepped into round two, is still red, so the clock is what holds it.
  - The gate (`verify:`) is unchanged: `gate.sh full` runs the larger plant set.
  - The review's own sweep of its shapes over the new tests: every `RateLimit` and module-dict
    shape, in all three counting modes, is red at every size; the closure, class-attribute,
    framework-store, database-table and hashed-bucket shapes, which amended R2 no longer
    covers, still pass at 1,000,000, as the review recorded.
- **2026-12-02, remediation of review cycle 2.** P1 reopened for N1, the one finding, routed as
  a class: a count held anywhere on a `cairn` module or the app is seen, whatever the
  container's shape. Tests only; nothing under `src/` changes.
  - **The walk.** `state_entries` now records each member of a list by its place, as it records
    a mapping's by its key, and walks into it there. Tuples, `bytearray`s, `array`s and deques
    with a `maxlen` go the same way. A deque that grows (each `RateLimit` keeps one per address)
    is still walked as a collection, by size and members: indexed by place, it is red on the
    clean tree, since round two appends to the same address's deque at places round one never
    used. PLAN § 2's description of test 3 ("sets, lists, tuples and deques: the container's
    size is recorded") is superseded by this for those containers.
  - **The plants.** `verify/plants.py` gains two shapes, a list of 65,536 slots indexed by a
    CRC-32 of the key id on the token module, and the same list on `app.state`, each in all
    three counting modes (every try, wrong tries only, refused tries only), at 21, 1,000 and
    1,000,000: 18 plants, 48 in all, up from 30, with the same pass rules. On the cycle-2 tests
    (698de81) 8 of the 18 passed (refused tries at 1,000 and every mode at 1,000,000, for both
    shapes); the rest were already red through the behaviour test.
  - The gate (`verify:`) is unchanged: `gate.sh full` runs the larger plant set.
