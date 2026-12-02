---
slug: rate-limit-blocked-unused
title: Drop the limiter's unused blocked()
kind: refactor
appetite: small
status: in_review
branch: refactor/rate-limit-blocked-unused
base: main
current_phase: done
last_updated: '2026-12-01'
phases:
- id: P1
  name: One way to count tries, said plainly, every limit unchanged
  status: done
  satisfies:
  - R1
  - R2
  - R3
  - R4
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest && uv run python -m tests.browser.smoke && uv run --no-project python -I spec/rate-limit-blocked-unused/verify/limiter-unchanged.py all
review:
  last_reviewed_commit: 624c7b2
  verdict: changes-requested
  blocked_reason: F1 test docstring overstates /mcp coverage
  cycle: 1
---

# TECH.md — Drop the limiter's unused blocked()

The **context engine and finite-state machine** for building this refactor. The YAML frontmatter
above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/rate-limit-blocked-unused/TECH.md`);
the per-phase checklist below is the work. `code-build` executes the next actionable phase, runs
its `verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one atomic
code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract; read
  Clarification Q1 (only `blocked()` goes).
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Backing research:** [`research/00-digest.md`](research/00-digest.md) + briefs 01–02, and
  the prototype's diff, [`research/prototype.patch`](research/prototype.patch).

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
- `hill`: `uphill` → `crest` → `downhill`. A phase stuck `uphill` across builds is a raised hand.
- `attempts`: durable failed-verify counter (absent = 0), bumped by `set_phase.py --phase P<n>
  --record-attempt` on every red verify gate; `next_phase.py` warns at ≥3.
- `verify`: the exact command that proves the phase. A gate carrying `$( )` or quoting the calling
  shell would mangle is set with `set_phase.py --verify-file PATH`, not `--verify`.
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
- A PR body (when the profile's `landing` opens one) ends with an attribution naming the actual
  harness, model, and variant.
- A CLI/feature change obeys the profile's `same-commit rules` (§ Conventions in `AGENTS.md`): the
  help text, docs, or generated files it names change **in the same commit**.

---

## Phase P1 — One way to count tries, said plainly, every limit unchanged
**Satisfies:** R1, R2, R3, R4 · **Depends on:** —
**Goal:** `RateLimit` loses `blocked()`, the limiter's words and four docs say how wrong keys
count in a client's terms, and every limit is shown unchanged. One phase: the code change is a
deletion, and the words and pins that prove it belong in the same commit.

Tests first:
- [x] Add `tests/test_form_limits.py` as PLAN § 2 lays out: settings that trust any proxy,
  addresses A `192.0.2.10` and B `198.51.100.20` sent as `X-Forwarded-For` (and
  `203.0.113.1`–`.10` for the per-account test), `TRIES = 10` and `WINDOW = 300` written out
  (never read from `limits`), a stand-in clock patched over `limits.time`, one made-up person at
  `example.org`. Seven tests: the limiter's surface; and for each of sign-in per address, per
  account, and doors, the count (the eleventh try gets 429 and "Too many tries from here. Wait a
  few minutes, then try again.", the other address doesn't) and the window (still refused at
  exactly 300 s, back at 300.5 s). Door tries go to doors that don't exist, so only the door
  limit is met. No spec ids in the module; sections are named by behaviour.
- [x] Run it against the base's `limits.py`: only `test_the_limiter_offers_one_way_to_count_tries`
  is red (it finds `blocked`); the six pins are green, because R3 changes nothing.

The change:
- [x] `src/cairn/auth/limits.py`: delete `blocked()` with its docstring. Reword `allow`'s and
  `forgive`'s docstrings and the comment above `TOKENS`/`MCP` as PLAN § 2 gives them. Touch no
  code: the `structure` gate compares the syntax tree with the base's.
- [x] `docs/api.md`, `docs/mcp.md`, `docs/deploy.md`, `docs/architecture.md`: the passages PLAN
  § 2 names. The `words` gate requires, in `limits.py` and in each of the four docs, one phrase
  from each group (case-insensitive, line breaks read as spaces): "only wrong" or "only misses
  count"; "costs nothing"; "per address", "from one address" or "per client address"; "one at a
  time". It bans "blocked", "only failures are counted" and "without recording" in `limits.py`,
  "never slowed" in `docs/mcp.md`, and "doors, API tokens and" in `docs/deploy.md`.
- [x] Run the mutants PLAN § 4 lists against the new module (each threshold at 9 and 11, each
  window at 299 and 301 s, each key made constant, the account limit dropped, the refusal's words,
  the door's status) and confirm each is killed; restore the tree after each, and confirm it took
  effect before counting it. The plan's dry run killed 15 of 16; the survivor (a refusal that
  records a try) is killed by `tests/test_token_limits.py`'s window tests. Evidence in the
  worktree's ignored `.local/`.
- [x] Human checklist (no gate sees it): the reworded passages read plainly, in each page's own
  register; they agree with each other and with `token.py` and `mcp.authenticate`; and
  `docs/mcp.md` no longer promises that a right key is never slowed.
- [x] Deferral ledger: walk this phase's body and the build's notes for "do not fix here", "known
  limitation" or "left as a follow-up"; each needs an `issues/{slug}.md` from the `ISSUE.md`
  template and a `ROADMAP.md` entry (the security lane instead for anything sensitive). The plan
  filed one: `issues/mcp-limit-literal-coverage.md`, with its `ROADMAP.md` entry.
- Suite time, `--junitxml` on one loaded host (load average 10 to 11), base and prototype
  alternated: base 612 tests in 79.2 s and 104.5 s; prototype 619 in 97.6 s and 103.7 s. The
  host's noise (32 % between two base runs) swamps the change; the new module's own cases sum to
  3.6 s, about 3.5–4.5 % of the base, under the 10 % flag. Build re-measures back to back and
  quotes its own figures.
- Build notes (2026-12-01):
  - The new module ran red on the base for the stated reason only: 7 tests, 1 failure,
    `test_the_limiter_offers_one_way_to_count_tries` finding the extra name `blocked`; the six
    pins green. The structural gate run against the base's index: `structure`, `surface` and
    `words` red, `tests-kept` and `spec-ids` ok.
  - Mutants: 18 planted against the new module (each threshold at 9 and 11, each window at 299
    and 301 s, each of the three keys made constant, the account limit dropped, the refusal's
    words, the door's status), all killed (exit 1, 7 tests each). The known survivor, a refusal
    that records a try, survives the new module and is killed by `tests/test_token_limits.py`
    (16 tests). The gate's own teeth: `MCP` at 21, `forgive` popping the oldest, an edit to
    `mcp.py`, a spec id in the new test and "never slowed" put back each turn it red; a comment
    edit passes.
  - Amendment: beyond the prototype's diff, two doc lines the new sentences pushed past the
    docs' wrap width are reflowed (`docs/api.md` § Keys and tokens, `docs/architecture.md`
    § The MCP). Prose wrapping only; the `words` gate reads line breaks as spaces.
  - Suite time, `--junitxml`, one host, base and branch alternated (load average 4.5 rising to
    9.2): base 612 tests in 76.2 s and 80.1 s; branch 619 in 86.7 s and 70.6 s. The new
    module's seven cases sum to 1.7–2.7 s, about 2–3.5 % of the base.
  - Human checklist: the four passages and the limiter's comment agree with `token.py` and
    `mcp.authenticate` (reserve with `allow()` before the key is checked, `forgive()` for a right
    one, a refused `allow()` records nothing); `docs/mcp.md` now says a right key waits too from
    an address at its limit. A request with no key at all is refused before any slot is
    reserved, which "only wrong keys count" already covers.
  - Deferral ledger: nothing deferred by this build; the plan's seed
    `issues/mcp-limit-literal-coverage.md` and its `ROADMAP.md` entry are on the branch.
- Remediation, review cycle 1 (2026-12-01): P1 reopened for F1 alone, gate unchanged.
  - F1: `tests/test_form_limits.py`'s module docstring now says what is true: the file pins the
    sign-in, per-account and door limits; `/mcp`'s numbers are not yet pinned (seed
    `issues/mcp-limit-literal-coverage.md`); the numbers are the limiter's documented values, as
    `limits.py`'s comment gives them and, for the per-account ten, `docs/deploy.md`. No other
    live site carried either false claim.
  - The review's observation (the suite passes with `allow()`'s lock made a fresh lock per call)
    predates this cycle and is not fixed here: seed `issues/rate-limit-lock-unpinned.md`, with
    its `ROADMAP.md` entry. No production code changes.
  - Gate: the frontmatter's `verify:` unchanged, exit 0: ruff clean, pytest 619 tests in 71.2 s
    (`--junitxml`, no failures, errors or skips), the smoke's 13 steps passed, and the five
    `limiter-unchanged.py` checks ok.
- **Verify:** the frontmatter's `verify:` — ruff check and format over the whole tree, the full
  pytest run, the browser smoke, then
  `spec/rate-limit-blocked-unused/verify/limiter-unchanged.py all`: `structure` (only
  `limits.py` differs under `src/`, and its code is the base's minus `blocked()`), `surface`
  (`RateLimit` defines exactly `__init__`, `allow`, `forgive`, `_sweep`, `__len__`, `reset`;
  nothing names `.blocked(`), `words` (above), `tests-kept` (only added files under `tests/`, no
  added skip or xfail), and `spec-ids` (no added line under `src/` or `tests/` carries a spec
  id). The gate reads the index against `${GATE_BASE:-$(git merge-base HEAD origin/main)}`, so
  stage per code-build's staging rule (Step 6) before running it.
- **Touches:** `src/cairn/auth/limits.py`, `tests/test_form_limits.py` (new), `docs/api.md`,
  `docs/mcp.md`, `docs/deploy.md`, `docs/architecture.md`.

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
