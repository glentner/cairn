# REVIEW — The token exchange throttles bad tries without refusing good ones

> Adversarial QA by `code-review`, run in an isolated/clean context (a subagent). The correctness
> pass grades the branch diff against [`GOAL.md`](GOAL.md) + the repo's `AGENTS.md` § Invariants
> **only** — it does not see `PLAN.md`/`TECH.md`. Every finding cites an **executed** command, not
> an assertion.

- **Reviewed commit:** be923f2  ·  **Base:** main  ·  **Date:** 2026-12-01
- **Verdict:** changes-requested
- **Cycle:** 1 of ≤3 — mirrors `review.cycle` in `TECH.md`

## Verification run

Evidence is in the worktree's gitignored `.local/review1/`.

- The profile's `verify`, less the browser smoke: `uv run ruff check . && uv run ruff format --check . && uv run pytest` → exit 0; ruff clean, 104 files formatted, 216 passed (`verify.log`).
- The browser smoke, run by the orchestrator on the same HEAD before the review: `uv run python -m tests.browser.smoke` → all 13 steps passed.
- `bin/throwaway.sh bash .local/review1/probe_http.sh` → exit 0, 20/20 checks. Two `cairn serve` instances, one trusting the local proxy (so `X-Forwarded-For` names the client) and one trusting nothing local (so the header is ignored); keys minted by `seed_keys.py`, driven over real HTTP by `drive_http.py` (`probe_http.log`).
- A fake-clock probe of the window against the real exchange: `pytest .local/review1/probe_window.py` → 4 passed.
- The new `tests/test_token_limits.py` against the merge base (`git archive` of `bb62f3a`): 5 failed, 3 passed (guards), so the new tests are not hollow.
- A mutant sweep over `src/cairn/auth/limits.py` and `src/cairn/web/api/token.py` against the branch and base suites (`mutate.py`, `mutate.log`; survivors re-run against the probe, `mutate_probe.log`). Every mutant restored byte-identical; `git status --porcelain` empty on hand-back.

## Requirement → evidence matrix

| R-ID | Implemented by (file/commit) | Verified how | Status |
|------|------------------------------|--------------|--------|
| R1 | `src/cairn/web/api/token.py`, `src/cairn/auth/limits.py` (568ea15) | `test_wrong_tries_from_elsewhere_dont_stop_the_right_key`, `test_a_stopped_address_doesnt_stop_the_key_elsewhere`; HTTP: 75 misses for one key from 11 addresses, then the right key from A and from a fresh address → 200 | ✅ |
| R2 | same | `test_twenty_wrong_secrets…`, `test_twenty_unknown_key_ids…`, the burst test; HTTP: exactly 20×401 then 429 "Too many tries"; a 60-request concurrent burst → 20×401, 40×429; fake clock: the stop lifts after 300 s, not at it | ✅ behaviour · ❌ suite pin (F1) |
| R3 | same | `test_a_stopped_address_doesnt_stop_the_key_elsewhere`; HTTP: the same key and another from A → 200 while B → 429 | ✅ |
| R4 | unchanged `NO_MATCH` path in `token.py` | `test_every_refusal_is_the_same_with_tries_spent_or_not`; HTTP: wrong secret, unknown id, revoked key, disabled account → identical status, body and content type, from fresh and nearly spent addresses | ✅ |
| R5 | `forgive` on a right key in `token.py` | `test_right_exchanges_cost_nothing`, `…for_several_keys…`, `test_api::test_token_exchange_counts_only_wrong_tries_per_address`; HTTP: 30 rights → 200 with 20 misses still left; 40 concurrent rights → all 200 | ✅ behaviour · timing layer unpinned (F1) |
| R6 | `docs/api.md` | Read against the HTTP and fake-clock results | ✅ |

All verified by the blind reviewer; no R-ID here is an artifact deliverable.

Invariants: § 4 (the address comes only from `client_ip`; a forged `X-Forwarded-For` to the untrusted server is ignored; limits stay in memory; the new bullet matches the code), § 7 (`mcp.py` changes only in its docstring; the MCP limit tests pass), § 9 (example.org names, documentation addresses) and § Conventions (no spec ids in code or docs; the invariant update in the same commit as the code) all hold.

Unmapped changes (possible scope creep): none. The `docs/architecture.md` sentence and the `mcp.py` docstring corrected a restatement of the limit rule that was already wrong on the base; § Conventions asks for it in the same commit.

## Findings

### [MEDIUM/CONFIRMED] F1 · The suite doesn't pin R2's numbers or its window
- **Where:** `tests/test_token_limits.py` (every loop sized by `limits.TOKENS.attempts`), `tests/test_api.py:250-260`; the surviving mutants sit in `src/cairn/auth/limits.py`.
- **Failure scenario:** the code is right at HEAD, but the suite stays green if it drifts. All 58 tests in the limit and API files pass with `TOKENS` at 21 or 19 tries, with its window at 60 s or 3000 s, and with `forgive` dropping the oldest entry instead of the slot it reserved (then a right exchange can push a miss out early and a later miss is refused while only one wrong try is in the window).
- **Evidence:** `mutate.log` (L1–L5 survive the branch suite); `probe_window.py` kills all five. L1/L2 are a regression of this diff: the base suite's hard-coded 9+1+9+1 pinned 20; the rewrite reads the expectation from the code under test. L3–L5 also survive on the base, but R2 now names the window.
- **Touches:** R2 (and R5 for L5, under Clarification Q1).
- **Routing (the class):** the exchange's limit is pinned by the contract's literals, never by the code's own constants: 20 wrong tries, a five-minute window that lifts strictly after 300 s, per address. Pin the window with a controllable clock, both edges. Pin that a right exchange gives back exactly the slot it reserved, so it never shortens a miss's stay in the window. Then sweep every decision in `RateLimit` (`allow`, `forgive`, the window comparison) and in the exchange's limit path under the new tests, recording any equivalent mutant and why.

### [LOW/CONFIRMED] F2 · Nothing checks that the exchange and `/mcp` keep separate limits
- **Where:** `src/cairn/auth/limits.py` (`TOKENS`, `MCP`); `tests/test_mcp.py`.
- **Failure scenario:** with `TOKENS = MCP` (one shared object), 20 misses at the exchange would put `/mcp` at 429 for that address, against the GOAL's non-goal "`/mcp` … and their limits are unchanged". The base suite caught it (right exchanges used to count); the branch suite doesn't.
- **Evidence:** mutant L6 survives the branch suite, killed on the base by `test_mcp.py::test_failed_keys_are_rate_limited_per_address_only` and on the branch by `probe_window.py::test_misses_at_the_exchange_dont_spend_mcp_tries`.
- **Touches:** the GOAL's non-goals; § Invariants 7.
- **Routing:** pin that misses at either way in never spend the other's tries, in both directions.

### Coverage observation (seeded, not a finding)
- **T8:** a per-key-id limit re-added at 21, counting misses only, survives suite and probe. It is a deeper layer of a class already pinned (the same limit at 10 is killed by `test_wrong_tries_from_elsewhere_dont_stop_the_right_key`), and the real code was checked over HTTP. The remediation build files it as a seed.

### Note (Outcome prose, not graded)
The GOAL's Outcome says guessing is throttled "after the same number of tries". On the base, one address guessing one key's secret was stopped after 10 tries by the per-key-id limit; now it is stopped after 20 by the per-address limit. R1, R2 and the non-goals set this, and the secrets are 256-bit, so it doesn't matter in practice.

## Human-gate triggers

- **Triggered.** F1's surviving mutants are in `src/cairn/auth/limits.py`, on § Invariants' high-blast-radius list; F2 cites the same file. Geoffrey's sign-off is required before publish, whatever later cycles find.

## Optional completeness sub-pass

Not run.

## Review cycle 2 — approved (2026-12-01)

- **Reviewed commit:** f9ac6ab  ·  **Mode:** a fresh blind pass over the full spec-excluded diff (the default), by a new reviewer with the same curated inputs.
- **Prior findings, re-verified by the orchestrator:** the cycle-1 mutation harness (`.local/review1/mutate.py`) re-run against f9ac6ab kills L1–L6 and T1–T7, T9; T8 survives and is seeded. The cycle-1 window probe passes (4/4).

### Verification run

Evidence in `.local/review2/`.

- `uv run ruff check . && uv run ruff format --check . && uv run pytest` → exit 0; 224 passed (`verify.log`). Browser smoke (orchestrator, same HEAD) → 13/13.
- Real HTTP through `bin/throwaway.sh` (`http_probe.py`, `http-probe.log`, `http-window.log`): R1–R5 as in the matrix below, including the window on the real clock (still 429 at ~290 s, 200 at ~302 s).
- The new tests against `origin/main`'s source: 10 of 16 fail (`develop-control.log`), so they are not hollow.
- A mutant sweep on a copy of the tree (`mutants.py`, `mutants.log`): size 19/21, window 299/301, the edge comparison, check-then-record, no limit, the slot return dropped, doubled, keyed by key id or made before the check, a shared exchange and `/mcp` limit in either direction, and the address taken from the peer are all killed. One survivor, below.

### Requirement → evidence matrix

| R-ID | Verified how | Status |
|------|--------------|--------|
| R1 | HTTP: 55 wrong tries for one key id from 17 addresses, then 200 from a fresh address; `test_wrong_tries_from_elsewhere_dont_stop_the_right_key` | ✅ |
| R2 | HTTP: 20 mixed wrong tries then 429 for any key; 19 leave the address open; 100 concurrent wrong tries → 20×401, 80×429; window on the real clock and on the stand-in clock; size, window and edge mutants killed | ✅ |
| R3 | HTTP: the same key from another address → 200 while one address is refused; `test_a_stopped_address_doesnt_stop_the_key_elsewhere` | ✅ |
| R4 | HTTP: four failure causes from fresh and spent addresses, 8 answers identical byte for byte | ✅ |
| R5 | HTTP: 30 sequential and 5 bursts of 20 concurrent right exchanges → all 200; slot-return mutants killed; the in-flight bound per Q2 and its sub-note | ✅ |
| R6 | `docs/api.md` read against the observed behaviour | ✅ |

Invariants § 4, § 7, § 9 and § Conventions hold. Unmapped changes: none blocking (the stale `/mcp` restatements, a comment, and the two seeds with their ROADMAP entries).

### Findings

- **F-1 · PLAUSIBLE · LOW · dropped by Geoffrey's triage (2026-12-01).** With 19 wrong tries in the window, two right exchanges in flight at once can see one 429 until a retry, because each holds a slot while its key is checked; `/mcp` behaves the same. Q2 accepts the mechanism but stated its bound as "not more than 20 in flight". Ruling: not a defect; Q2 gained a sub-note stating the exact bound (d5a565e). No code or docs change.
- **Survivor, graded a coverage observation:** a per-key-id limit sized 21 that counts wrong tries only passes the suite. Its neighbours (the old limit at 10, size 20 misses-only, size 21 every-try) are killed, so it is a deeper layer of a pinned class; the code has no per-key-id limit (checked over HTTP). Seeded: [`issues/token-exchange-key-id-limit-coverage.md`](../../issues/token-exchange-key-id-limit-coverage.md).
- No CONFIRMED findings.

### Human-gate triggers

- Cycle 1's trigger (F1's mutants in `src/cairn/auth/limits.py`, on § Invariants' high-blast-radius list) holds until publish. **Signed off by Geoffrey, 2026-12-01**, in the foreman's session, after cycle 2's clean pass.

### Suite time

29.8 s on `main`, 31.0 s on this branch, back to back on one host (+4%). Judged acceptable by Geoffrey, 2026-12-01.
