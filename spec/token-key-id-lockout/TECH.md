---
slug: token-key-id-lockout
title: The token exchange throttles bad tries without refusing good ones
kind: fix
appetite: small
status: blocked
branch: fix/token-key-id-lockout
base: main
current_phase: done
last_updated: '2026-12-01'
phases:
- id: P1
  name: Only wrong tries count, per address
  status: done
  satisfies:
  - R1
  - R2
  - R3
  - R4
  - R5
  - R6
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  attempts: 1
  verify: uv run ruff check . && uv run ruff format --check . && uv run pytest && test -f tests/test_token_limits.py && ! grep -rnE 'TOKEN_KEYS|per_key_and' src tests && ! grep -nE 'and per key|exchange.s limits' docs/api.md src/cairn/web/mcp.py src/cairn/web/api/token.py && ! grep -n 'share the exchange' docs/architecture.md && grep -qi 'twenty wrong tries' docs/api.md && grep -q 'no per-key-id limit' AGENTS.md
review:
  last_reviewed_commit: be923f2d2869016737b81d6ab51cd43361338df5
  verdict: changes-requested
  blocked_reason: 'F1: R2''s numbers and window unpinned by the suite; F2: separate exchange and /mcp limits unpinned'
  cycle: 1
---

# TECH.md — The token exchange throttles bad tries without refusing good ones

The **context engine and finite-state machine** for building this fix. The YAML frontmatter
above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/token-key-id-lockout/TECH.md`);
the per-phase checklist below is the work. `code-build` executes the next actionable phase, runs
its `verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one atomic
code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract; read
  Clarifications Q1 (only wrong tries count) and Q2 (R5 under concurrency).
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Backing research:** [`research/00-digest.md`](research/00-digest.md) + briefs 01-03.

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

## Phase P1 — Only wrong tries count, per address
**Satisfies:** R1, R2, R3, R4, R5, R6 · **Depends on:** —
**Goal:** the token exchange limits wrong tries per client address the way `/mcp` does, a right
exchange costs nothing, there is no per-key-id limit, and every text that describes the limit says
so. One phase because the code, `docs/api.md` and AGENTS.md § Invariants must change in one commit.

Tests first, red on the base:
- [x] Add `tests/test_token_limits.py`. Override the `settings` fixture with
  `make_settings(tmp_path / "data", trusted_proxies="*")` and send `X-Forwarded-For` for address A
  (`192.0.2.10`) and B (`198.51.100.20`); make people and keys directly in the database
  (`users.create`, `api_keys.mint`), made-up names at `example.org`. Never call
  `limits.TOKENS.reset()` to stand in for a second address. Write the tests in PLAN § 2's table:
  R1, R2 (one key: red; unknown ids: guard; concurrent burst through the handler: guard), R3, R4
  (guard, including from an address with spent slots), R5 (one key, and three keys rotated).
- [x] Run the new module against the base tree and confirm R1, R2 (one key), R3 and both R5 tests
  are red for the reason PLAN gives (429 where 200 or 401 is expected); the guards are green.

The fix:
- [x] `src/cairn/auth/limits.py`: delete `TOKEN_KEYS`. Keep `TOKENS = RateLimit(attempts=20,
  seconds=300)` as its own object (never share `MCP`). Widen the comment above `MCP` to cover
  `TOKENS` and `MCP` both: wrong API keys, per address, a right key costs nothing, no per-key-id
  limit, and why. Correct the "Ten tries … for each form that takes a secret" comment so it no
  longer covers `TOKENS`. `RateLimit` is unchanged.
- [x] `src/cairn/web/api/token.py`: `address = client_ip(request)`; `limits.TOKENS.allow(address)`
  reserves a slot (refused → 429 `SLOW_DOWN`); `api_keys.verify` → `None` gives the same 401
  `NO_MATCH` and keeps the slot; a right key calls `limits.TOKENS.forgive(address)` before touch
  and mint. Comment the reserve and the forgive as `mcp.authenticate` does. Rewrite the module
  docstring: only wrong tries count, per client address, as at `/mcp`; it must no longer contain
  "and per key".
- [x] Tests that named the old rule: drop `limits.TOKEN_KEYS` from `tests/conftest.py`'s reset
  list; in `tests/test_mcp.py::test_failed_keys_are_rate_limited_per_address_only` loop
  `limits.TOKENS.attempts + 5` right exchanges; rewrite
  `tests/test_api.py::test_token_exchange_is_rate_limited_per_key_and_per_address` to the new rule
  under a new name, or remove it where `tests/test_token_limits.py` covers it (the gate bans the
  string `per_key_and` in `src` and `tests`).
- [x] `docs/api.md` § Keys and tokens (R6): replace "Tries are limited per address and per key id
  (429 when exceeded)" with the rule as it now behaves. The gate requires the phrase "twenty wrong
  tries" (case-insensitive) and bans "and per key". Suggested wording is in
  [research/03](research/03-docs-and-wording.md) § 1.
- [x] `src/cairn/web/mcp.py` module docstring (words only; no code in this file changes) and
  `docs/architecture.md`'s `/mcp` paragraph: correct the descriptions that say `/mcp`'s failed
  tries count against the exchange's limits (per key id). The gate bans "exchange's limits" in
  `mcp.py` and "share the exchange" in `docs/architecture.md`. `/mcp` has its own per-address
  limit on wrong keys; a right key costs nothing.
- [x] `AGENTS.md` § Invariants 4: add one bullet after the rate-limit bullet. The gate requires the
  literal phrase "no per-key-id limit". Suggested: "**API keys are limited by wrong tries, per
  address,** at the token exchange and at `/mcp` alike: a right key costs nothing, and there is no
  per-key-id limit, so knowing a key's id can't hold up its owner." Re-read § 4 from the current
  tree first; the base moved under this branch.
- [x] Human checklist (no gate sees it): `docs/api.md`'s new sentences read plainly, in the doc's
  own register, and agree with `docs/mcp.md` and the code. Builder's read: they follow
  research/03 § 1 and match the handler; the reviewer's read stands.
- [x] Deferral ledger: walk this phase's body and the build's notes for "do not fix here", "known
  limitation" or "left as a follow-up"; each needs an `issues/{slug}.md` from the `ISSUE.md`
  template and a `ROADMAP.md` entry (the security lane instead for anything sensitive). The plan filed
  none, and the build found none.
- **Verify:** the frontmatter's `verify:` — ruff check and format, the full pytest run, the new
  module present, the old rule's names and wording gone from `src`, `tests`, `docs/api.md`,
  `mcp.py`, `token.py` and `docs/architecture.md`, and the two required phrases present. Stage
  per code-build's staging rule (Step 6) before running it. The browser smoke is the cycle's end
  gate and CI's; it exchanges only right keys.
- **Touches:** `src/cairn/auth/limits.py`, `src/cairn/web/api/token.py`, `src/cairn/web/mcp.py`
  (docstring), `tests/conftest.py`, `tests/test_mcp.py`, `tests/test_api.py`,
  `tests/test_token_limits.py` (new), `docs/api.md`, `docs/architecture.md`, `AGENTS.md`.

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
