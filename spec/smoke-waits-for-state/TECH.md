---
slug: smoke-waits-for-state
title: The smoke waits for the state it checks
kind: test
appetite: small
status: in_progress
branch: smoke-waits-for-state
base: main
current_phase: done
last_updated: '2026-12-04'
phases:
- id: P1
  name: One wait for a still page, and a guard that keeps it the only one
  status: done
  satisfies:
  - R1
  - R6
  depends_on: []
  parallel: false
  hammerable: false
  hill: downhill
  verify: sh spec/smoke-waits-for-state/verify/no-spec-ids.sh && uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run python -m tests.browser.smoke && uv run python -m tests.browser.smoke --engine webkit && uv run python -m tests.browser.smoke --late-transitions 400 && uv run python -m tests.browser.smoke --engine webkit --late-transitions 400 && PYTHONPATH=. uv run python -P spec/smoke-waits-for-state/verify/mutants.py && PYTHONPATH=. uv run python -P spec/smoke-waits-for-state/verify/repro.py && sh spec/smoke-waits-for-state/remediation/C1-guards.sh
- id: P2
  name: Checks wait for their state, say what they saw, and match their own request
  status: done
  satisfies:
  - R2
  - R3
  - R4
  - R5
  - R7
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: downhill
  verify: sh spec/smoke-waits-for-state/verify/no-spec-ids.sh && uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run python -m tests.browser.smoke && uv run python -m tests.browser.smoke --engine webkit && uv run python -m tests.browser.smoke --late-transitions 400 && uv run python -m tests.browser.smoke --engine webkit --late-transitions 400 && PYTHONPATH=. uv run python -P spec/smoke-waits-for-state/verify/mutants.py && PYTHONPATH=. uv run python -P spec/smoke-waits-for-state/verify/repro.py && sh spec/smoke-waits-for-state/remediation/C1-guards.sh
review:
  last_reviewed_commit: f7ab558
  verdict: changes-requested
  blocked_reason: ''
  cycle: 1
---

# TECH.md — The smoke waits for the state it checks

The **context engine and finite-state machine** for building this cycle. The YAML frontmatter
above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/smoke-waits-for-state/TECH.md`);
the per-phase checklists below are the work. `code-build` executes the next actionable phase,
runs its `verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one
atomic code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Backing research:** none (lean path); the shaping probe becomes [`verify/probe.py`](verify/probe.py) at P2.

## Frontmatter field reference

- `status` (top): `planned | in_progress | blocked | in_review | done` (`done` is stamped by
  `code-publish` after confirmation, just before landing — the terminal state of the retained record)
- `appetite`: `small | big` — caps phase count and build-iteration budget (circuit breaker).
- `branch`, `base`: the cycle's branch (prefix per GOAL `kind`, from the profile's `branches`) and the
  profile's `base`.
- phase `status`: `pending | in_progress | done | blocked`
- `satisfies`: GOAL R-IDs this phase delivers (traceability anchor for `code-review`).
- `depends_on`: phase ids that must be `done` first (a phase is actionable only when met).
- `parallel`: `true` only for genuinely independent, non-coupled work. Any phase touching the
  profile's `coupled core` is always `false`.
- `hammerable`: `false` marks a correctness/security phase that scope-hammering must **never** cut.
- `hill`: `uphill` (still figuring it out) → `crest` (unknowns resolved) → `downhill` (just
  executing). A phase stuck `uphill` across builds is a raised hand → escalate to the human.
- `attempts`: durable failed-verify counter (absent = 0), bumped by `set_phase.py --phase P<n>
  --record-attempt` on every red verify gate; `next_phase.py` warns at ≥3.
- `verify`: the exact command that proves the phase. A gate carrying `$( )` or quoting the
  calling shell would mangle is set with `set_phase.py --verify-file PATH`, not `--verify`.
- `review.cycle`: completed review passes, auto-incremented by every `set_phase.py --verdict …`.

## Conventions (apply to every phase)

- Commit conventions, code style, and load-bearing invariants come from the repo's `AGENTS.md` — it
  is the constitution. Walk the sections of its § Invariants that this change touches; that is the
  curated footgun checklist.
- One phase per `code-build` invocation by default; one atomic commit containing **both** the code and
  the `TECH.md` state change. The branch commit subject is code-build's (`$KB/skill/code-build.md` →
  Step 6), not restated here; branch commits are squashed away at `code-publish` per the profile's
  `landing`. Trailers follow the profile's `branch commits`.
- The last phase carries the standing last-phase items: the deferral ledger (`code-plan` Step 6.8).
  No earlier cycle's last phase carried a project-level obligation this cycle inherits.
- A PR body (when the profile's `landing` opens one) ends with an attribution naming the actual
  harness, model, and variant.
- A change obeys the profile's `same-commit rules` (§ Conventions in `AGENTS.md`): the docs it
  names change **in the same commit**.
- Every smoke run in a gate runs alone under the shared smoke lock, after the gate's other steps
  (the foreman's brief); the probe and the mutants use ports 8911–8920.

---

## Phase P1 — One wait for a still page, and a guard that keeps it the only one
**Satisfies:** R1, R6 · **Depends on:** —
**Goal:** every settle, quiet and animation wait in the smoke is `waits.still`, which counts view
transitions from the moment one is asked for; the guard test fails on a `getAnimations()` wait
outside it or a one-shot request listener; the smoke takes `--late-transitions MS` and passes
under it in both engines.

- [x] Tests first: `tests/test_smoke_waits.py` (PLAN § 4's guard). Red on base, saved as
      `.local/smoke-waits-for-state/red/guard-base.txt`: 16 `getAnimations()` waits and step
      24's listener. The `--late-transitions` red on base is step 26 under the probe's
      `--late 400` (the same init script), 0 of 2 on cc06a95 at `graph.py:386`
      (`.local/smoke-waits-for-state/red/late400-graph-cc06.txt`).
- [x] `tests/browser/waits.py` as PLAN § 2.1 says (`TRACKER`, `still`, `settle`, `LATE`, `late`;
      `until`, `answered` and `sent` may land here or in P2).
- [x] Wiring and removals as PLAN § 2.2 says: `step10.watch` adds the scripts; one `settle`;
      `quiet` and every inline animation wait become `still`; step 24's listener filtered to the
      tick's request; `smoke.py --late-transitions MS` with its docstring lines.
- [x] Check WebKit has `document.startViewTransition` (one `evaluate` in a probe page); say which
      in the amendments.
- [x] Fail-once: delete the tracker's `transitions += 1` and see the `--late-transitions` smoke
      (or step 26 alone under it) go red; plant a `getAnimations` wait in a step module and see
      the guard go red. Restore both.
- [x] R7's first reading: the gate's Chromium smoke, its step times summed, against 416.6 s.
- **Verify:** the frontmatter's `verify:`; each smoke under the lock.
- **Touches:** `tests/browser/waits.py` (new), `tests/browser/*.py`, `tests/test_smoke_waits.py`
  (new).
- **Amendments (build):**
  - `origin/main` hadn't moved since the plan (`cc06a95`); nothing merged.
  - Red on base: the guard test fails listing the 16 `getAnimations()` waits and step 24's
    listener (`.local/smoke-waits-for-state/red/guard-base.txt`); step 26 under the probe's
    `--late 400`, 0 of 2 on cc06a95 at `graph.py:386` (`red/late400-graph-cc06.txt`), while
    step 18 passed it (as on 03096f5).
  - `waits.holding` (PLAN § 2.1, amended): the first step-26 run under `--late 400` failed in
    `still` with "htmx busy on button#detail-done-9…": its `press` now waits through `still`,
    and step 26 presses a node while the test holds a tick's request back on purpose. `Held`
    now counts what it holds, and `still` excuses requests out while it holds any. Step 26
    then passed under `--late 400`.
  - WebKit (Playwright's, 27.2) and Chromium (159) both have `document.startViewTransition`,
    so the tracker counts in both and `--late-transitions` holds transitions in both.
  - Fail-once: with the tracker's count removed, step 26 under `--late 400` failed 2 of 2 at
    its date drag, as on base (`p1/failonce-tracker.txt`); a `getAnimations()` wait planted in
    `board.py` turned the guard red naming it (`p1/failonce-guard.txt`). Both restored.
  - Gate: no-spec-ids, ruff, format, pytest (5549 tests, 260 s), and the four smokes alone
    under the lock (Chromium, WebKit, and each under `--late-transitions 400`), all exit 0
    (`.local/smoke-waits-for-state/p1/`).
  - R7's first reading: the Chromium smoke's step times sum to 481.4 s against base's 416.6 s
    (+64.8 s, +15.6 %), most in step 14 (+15.9 s) and step 19 (+13.5 s), whose settles now
    wait out a view transition (≈300 ms) where they didn't.

- **Remediation, review cycle 1 (2026-12-04):** reopened for F2 (R6) and closed with P2's
  combined run; see P2's remediation entry. The gate it ran is P2's, retuned.

## Phase P2 — Checks wait for their state, say what they saw, and match their own request
**Satisfies:** R2, R3, R4, R5, R7 · **Depends on:** P1
**Goal:** the five reads wait; a tap, press or drag that gets no answer says what lay under it and
whether a transition ran; the loose predicates match a method and a whole path; steps 18, 24 and 26
pass every injection the probe has, and still fail every one-line regression.

- [x] `until` at the five reads, `answered` at the acts, `sent` at the predicates, as PLAN § 2.3
      says.
- [x] `verify/probe.py`: the shaping probe, cleaned for the repo (no host paths; ports
      8911–8920 by default; Chromium). `--starts` and `--held` hook `waits.still` where it
      exists and `getAnimations` evaluates on base, start or release just as the wait looks, and
      print each run's injected count and the page's `started`.
- [x] `verify/repro.py`: the matrix of PLAN § 6, one probe at a time (two at once for the load
      runs), red unless every run passes and every injected run injected; its log under
      `.local/smoke-waits-for-state/`. Base's results for the same runs recorded in the
      amendments (shaping's and new).
- [x] `verify/mutants.py`: three one-line mutants under `src/` (the header's `h1` covered; the
      board's scroll reset when the tick's redraw lands; the graph's drop sending nothing), each
      graded by its step alone under the probe with no injection, killed when the step fails;
      the file restored in an EXIT path and compared byte for byte.
- [x] R7: the gate's Chromium smoke, step times summed, against 416.6 s and P1's; said against
      the 15-minute envelope (CI's Chromium job ≈9.8 min before).
- [x] Deferral ledger: walk P1 and this phase's bodies, the PLAN and the commit bodies after the
      plan for deferral words ("defer", "later", "follow-up", "not fixed here", "known
      limitation"); each names an `issues/` seed with a `ROADMAP.md` entry
      (`issues/input-lost-during-transition.md` is the one expected), or there are none.
- **Verify:** the frontmatter's `verify:`; each smoke under the lock.
- **Touches:** `tests/browser/*.py`, `spec/smoke-waits-for-state/verify/`.
- **Amendments (build):**
  - `origin/main` hadn't moved since P1; nothing merged.
  - `sent` also replaces redraw's `asked` (a named `"/blockers/choices" in r.url`, the same
    shape the sweep missed as it read only inline lambdas). `redraw.py`, `step10.py` and
    `graph.py` call it as `waits.sent` or rename a local `sent` (graph's two drags now say
    `posted`), so no local name shadows it.
  - The probe's `--starts` starts one transition per wait on the branch (at its first look,
    and again only after a wait has ended): started before every poll, it never let `still`
    end (`injected=426`, a 10 s timeout), which proves nothing about the step.
  - `probe.py` prints each run's injected count, not the page's `started` (PLAN § 4): the
    tracker's counting is proved instead by P1's fail-once (step 26 red under `--late 400`
    with the count removed) and by the `--late-transitions` smokes.
  - R4 on the branch (`verify/repro.py`, `.local/smoke-waits-for-state/p2/repro.txt`): every
    row green, 5/5 for steps 18, 24 and 26 under `--starts`, `--held` and `--late 400`, every
    injected run injected; step 24 10/10 under `--cpu 6 --hogs 3`, two at once.
  - R4 on the base, the same runs with the same probe on cc06a95
    (`.local/smoke-waits-for-state/base-matrix.log*`): step 18 0/5 under `--starts`
    (`columns.py:571`, `.project__header h1`, CI's error), 5/5 under `--held` and
    `--late 400`; step 24 5/5 under each injection, 9/10 under load (one "the board wasn't
    scrolled sideways", `board.py:377`, CI's error; shaping's runs: 4/10 on 03096f5, 1/10 on
    cc06a95); step 26 0/5 under each: `board.py:162` (the `opened` press, CI's error) under
    `--starts`, `graph.py:386` (the date drag sent nothing) under `--held` and `--late 400`.
  - R5 (`verify/mutants.py`, `p2/mutants.txt`): all three killed, the files restored and
    compared: `h1-covered` at step 18's header wait ("last saw [True, False]"),
    `board-scroll-reset` at step 24 ("moved the board from 120 px to 0 px"),
    `drop-sends-nothing` at step 26's first date drag, whose failure now carries `answered`'s
    report (the press and click landed on the node's `circle`, no view transition running,
    none started since): R2's report, shown on a real lost answer.
  - Gate: no-spec-ids, ruff, format, pytest (5549 tests, 256 s), `mutants.py` and `repro.py` as
    above, and the four smokes alone under the lock (Chromium, WebKit, each under
    `--late-transitions 400`), all exit 0 (`.local/smoke-waits-for-state/p2/`).
  - R7: the Chromium smoke's step times sum to 472.6 s at this phase, against 416.6 s on
    cc06a95 (+56.0 s, +13.4 %) and 481.4 s at P1; the growth is in the steps that settle most
    after swaps (14: +14.4 s, 19: +11.1 s, 22: +5.0 s, 16: +4.3 s, 26: +3.3 s), each settle now
    waiting out a running view transition. CI's *Browser smoke (§5)* job ran 9 min 34 s to
    9 min 51 s before; the same proportion on the whole job would be about 10.9 to 11.2 min,
    inside the 15-minute envelope. The pull request's own CI run is the measurement that
    counts (the foreman's).
  - Deferral ledger: the only deferral is the app's side of input lost during a view
    transition (PLAN § 3, "the deferred seed"), recorded as
    `issues/input-lost-during-transition.md` with its ROADMAP Part I entry (both at the
    rulings commit). No other deferral words in P1's or P2's bodies, the PLAN, or the commit
    bodies after the plan.

- **Remediation, review cycle 1 (2026-12-04; `REVIEW.md`, the foreman's ruling):** one commit
  for F1 to F3, which share `tests/test_smoke_waits.py`.
  - F1 (R2): `answered()` now raises `waits.Unanswered`, which carries its report apart;
    `waits.report_of` finds it anywhere in a failure's chain; and the smoke prints every FAIL
    line through `smoke.failed_line`, which cuts the message to 400 characters as before, then
    adds the report whole (" … the act: …") when the cut dropped it. Pinned by
    `test_the_fail_line_carries_the_report_whole` (a 500-character prior reason and a long
    Playwright line). Evidence end to end: the `drop-sends-nothing` mutant of `cairn.js` through
    the whole Chromium smoke, alone under the lock, failed step 26 with the cut at "; i" and
    then the report whole ("its last inputs: pointerdown at (1236, 176) on circle; … 0 view
    transition(s) started since; at (1260, 175) now: text"); `cairn.js` restored and compared
    (`.local/smoke-waits-for-state/r1/mutant-s26-nosend.txt`).
  - F2 (R6): `offences` takes the text apart from the path, and
    `test_only_waits_py_may_look_at_animations` writes a sample beside `waits.py` in
    `tests/browser/` (caught, then removed) and checks the same text as `waits.py` (not caught).
  - F3 (R2, R3): browser-free tests of `sent` (method; the whole path, with a query kept apart;
    a response's request) and `until` (polls until the state arrives; fails naming what it
    expected and the last answer). `sent` reads a response's request by attribute (a Playwright
    `Request` has none), so plain stand-ins serve the test.
  - Fail-once (`.local/smoke-waits-for-state/r1/mutate.txt`): the guard's exemption widened to
    `tests/browser/`, `fullmatch` → `search`, the method check dropped, `until` reading once,
    and the FAIL line's report dropped: each turns `tests/test_smoke_waits.py` red, then
    restored.
  - Fix check, N1 (2026-12-04): `test_the_fail_line_carries_the_report_whole` built
    `Unanswered` by hand, so `answered()` raising a plain `AssertionError` again (as at f7ab558)
    left every test green. `test_a_lost_act_reaches_the_fail_line_whole` sends Playwright's own
    `TimeoutError` through the real `answered()` (a stub page with only `evaluate`), inside a
    `StepFailed` with a 500-character prior reason, and finds the report whole at the end of the
    FAIL line. That mutant turns it red, then restored (`.local/smoke-waits-for-state/r1/
    n1-mutant.txt`); the checker lists it too. Gate: ruff, format, pytest; no smoke, since no
    step's runtime changed.
  - Checker `remediation/C1-guards.sh` finds each of the five new tests PASSED; both phases'
    `verify:` is P2's gate plus it.
  - The run (the foreman's gate for this fix): no-spec-ids, ruff, format, pytest (5554 tests,
    258 s), the checker, and the Chromium and WebKit smokes alone under the lock, both 26 of 26
    (Chromium's steps sum to 477.5 s). Not re-run, per the ruling: `repro.py` (R4, accepted on
    P2's record), `mutants.py` and the `--late-transitions` smokes; nothing a step runs changed
    but the FAIL line's text and the failure's type.

---

## How `code-build` drives this

1. `next_phase.py` prints the next actionable phase (statuses are authoritative; the
   `current_phase` pointer is reconciled against them).
2. Pre-flight: the cycle worktree is clean, on `branch`, and `base` is reachable.
3. Execute every `[ ]` in the phase (consult `PLAN.md` for detail).
4. Run the phase's `verify:` command — never advance on a checkbox alone.
5. Amend this file freely if reality diverges (regenerate frontmatter with `set_phase.py`; note the
   amendment in the commit body). STOP and escalate only on a **`GOAL.md` contradiction**.
6. Mark the phase `done`, advance `current_phase`, `--touch`; one `[test]` commit; stop and report.
