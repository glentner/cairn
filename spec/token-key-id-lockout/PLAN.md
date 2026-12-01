# PLAN — The token exchange throttles bad tries without refusing good ones

> **Status:** Draft for review · **Last updated:** 2026-12-01
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Backing detail is in
> [`research/`](research/). Every design element traces to a GOAL R-ID.

## 1. Summary

The token exchange takes `/mcp`'s limiter shape: reserve a slot per client address before the key
is checked, keep it on a miss, hand it back on a right key. Only wrong tries count, per address;
the per-key-id limit goes. One phase: the code, its tests, `docs/api.md` and the § Invariants line
must land in one commit under § Conventions, and the whole change is a few dozen lines.

## 2. Design

**`src/cairn/auth/limits.py`.** Delete `TOKEN_KEYS`. Keep `TOKENS` as its own `RateLimit`, still
20 tries per 300 s, separate from `MCP` so a wrong exchange never spends `/mcp`'s tries (a non-goal
to change `/mcp`). Widen the comment above `MCP` so it covers both: wrong API keys are limited per
address, a right key costs nothing, and there is no per-key-id limit, and why. Correct the comment
above `SIGN_IN` ("Ten tries … for each form that takes a secret"), which `TOKENS` at 20 already
contradicts. `RateLimit` itself is unchanged.

**`src/cairn/web/api/token.py`.** The handler becomes:

1. `address = client_ip(request)`; `limits.TOKENS.allow(address)` reserves a slot; refused →
   429 with the existing `SLOW_DOWN`, whatever the body carries (R2).
2. `api_keys.verify(...)`; `None` → the same 401 `NO_MATCH` as today, and the slot stays spent (R2,
   R4).
3. A right key → `limits.TOKENS.forgive(address)`, then touch and mint as today (R1, R3, R5).

The module docstring says only wrong tries count, per address, as at `/mcp`. A body that fails
`schemas.TokenRequest` still gets Litestar's 400 before the handler and never reaches the limiter
(unchanged).

**Words.** `docs/api.md` § Keys and tokens states the rule (R6): twenty wrong tries from one
address within five minutes get that address a 429, whatever key it sends, until the oldest age
out; a right exchange costs nothing; wrong tries from elsewhere never hold up a right key. The
`src/cairn/web/mcp.py` module docstring (lines 12-14) and `docs/architecture.md`'s `/mcp`
paragraph both describe `/mcp`'s misses as counting against the exchange's limits per key id,
which `/mcp`'s code hasn't done since its review and which this change removes: their words are
corrected to `/mcp`'s own per-address limit. No `/mcp` code changes. AGENTS.md § Invariants 4
gains one bullet: wrong API keys count per address at the exchange and at `/mcp` alike, a right
key costs nothing, and there is no per-key-id limit.

**Tests.** `tests/conftest.py` drops `TOKEN_KEYS` from its reset list. `tests/test_mcp.py`'s
`test_failed_keys_are_rate_limited_per_address_only` loops `limits.TOKENS.attempts + 5` right
exchanges instead of `TOKEN_KEYS.attempts - 1`. `tests/test_api.py`'s
`test_token_exchange_is_rate_limited_per_key_and_per_address` asserts the old rule and is
rewritten to the per-address, misses-only rule (or moved into the new module). A new
`tests/test_token_limits.py` overrides the `settings` fixture with
`make_settings(tmp_path / "data", trusted_proxies="*")` and sends `X-Forwarded-For` (address A
`192.0.2.10`, address B `198.51.100.20`), so the real `client_ip` path picks the address
([research/02](research/02-token-exchange-and-tests.md) § 2). No test fakes a second address with
`limits.TOKENS.reset()`: that would hide R1 and R3.

| R-ID | Test (in `tests/test_token_limits.py` unless named) | On `origin/main` |
|------|------|------|
| R1 | 10 wrong secrets for key K from B (each 401), then right K from A → 200 | **red**: 429 (per-key-id limit) |
| R2 | 20 wrong secrets for one key K from B, each 401; then a wrong try and the right K from B → 429 and `SLOW_DOWN` | **red**: 429 from try 11 |
| R2 | the same with 20 unknown key ids | green on base; guard |
| R2 | 100 concurrent wrong tries from one address → exactly `TOKENS.attempts` × 401, the rest 429 (the `/mcp` burst test's shape, driven through the handler) | green on base; guard for the reserve |
| R3 | 20 wrong secrets for K's own id from B; right K from B → 429; right K from A → 200 | **red**: A gets 429 |
| R4 | wrong secret, unknown id, revoked key, disabled owner → identical 401 body, from a fresh address and again from one with spent slots below the limit | green on base; guard |
| R5 | `TOKENS.attempts + 5` right exchanges for K from A, each 200 | **red**: 429 at try 11 |
| R5 | the same rotating three keys from A | **red**: 429 at try 21 |
| R6 | `docs/api.md`, graded by reading it against the code; the phase gate greps the old wording away | — |

R5 is tested sequentially: Clarification Q2 reads R5 for exchanges not more than 20 in flight
from one address at once.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1 | `TOKEN_KEYS` removed; a right key is checked against its own address's slots only, and given back |
| R2 | `TOKENS.allow(address)` reserves before the check; a miss keeps its slot; refused → 429 `SLOW_DOWN` |
| R3 | the limit is keyed by `client_ip` only; another address has its own slots |
| R4 | `api_keys.verify` and the single `NO_MATCH` 401 unchanged; the 429 doesn't depend on the key |
| R5 | `TOKENS.forgive(address)` on a right key (sequential exchanges, per Q2) |
| R6 | `docs/api.md` § Keys and tokens; the `token.py` docstring, AGENTS.md § 4 and the `/mcp` descriptions agree with it |

## 3. Invariant gate (AGENTS.md constitution check)

Checked against § Invariants before research and again against this design.

- **§ 4 Auth, rate limits in memory, per process; address only from `http.client_ip`** — `TOKENS`
  stays an in-memory `RateLimit`, keyed by `client_ip(request)`. Secrets stay hashed and
  `api_keys.verify` is untouched.
- **§ 4 Auth, a refusal never says which part was wrong** — every miss is still the one 401; the
  429 is decided before the key is read.
- **§ 7 The MCP** — `/mcp`'s code, limit and tests' expectations are unchanged; only the module
  docstring's description of the limit is corrected. The exchange now matches § 7's rule.
- **§ 9 Tests** — the new module uses conftest's per-test data directory and reset; made-up names at
  `example.org`; documentation addresses (`192.0.2.0/24`, `198.51.100.0/24`).
- **§ Conventions** — the API change updates `docs/api.md`, and the design change updates § 4, in
  the same commit as the code. No module added, moved or split (`docs/architecture.md`'s map is
  edited only to correct the `/mcp` sentence).

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| — | — | — |

R5's concurrent reading is the GOAL's own Clarification Q2, not a deviation.

## 4. Rabbit holes (resolved)

- Exact `RateLimit` semantics under reserve-and-forgive → probed at 20: 20 misses make try 21 a
  429 whatever it carries; 19 misses then a right key → 200 and back to 19; 1000 sequential right
  keys → all 200. `forgive` pops the newest entry, not necessarily this request's; the count stays
  exact ([research/01](research/01-ratelimit-and-mcp-pattern.md)).
- Share `MCP` or keep `TOKENS` → keep separate; sharing would change `/mcp` ([research/01](research/01-ratelimit-and-mcp-pattern.md) § 5).
- Two client addresses in tests → `trusted_proxies="*"` plus `X-Forwarded-For`; Litestar's
  `TestClient` peer is fixed at `"testclient"` ([research/02](research/02-token-exchange-and-tests.md) § 2).
- Which existing tests break → `conftest.py`, `test_mcp.py:223`, and the old per-key test in
  `test_api.py` ([research/02](research/02-token-exchange-and-tests.md) § 3).
- Every text describing the limit → `docs/api.md`, `token.py`, `limits.py`, and two already-wrong
  descriptions of `/mcp` ([research/03](research/03-docs-and-wording.md)).
- R5 under concurrency → raised at the questions checkpoint and ruled as Clarification Q2 (option A).
- Adversarial design review: not run. Trigger 3 doesn't fire (the deliverable is a limit, not a
  gate or test harness), and the review is that trigger's.

Digest: [research/00-digest.md](research/00-digest.md).

## 5. Risks & open questions

- **Concurrent right exchanges past 20 from one address** may see 429 for the overlap, as at
  `/mcp` (Q2). Accepted by the ruling.
- **High-blast-radius paths touched:** `src/cairn/auth/limits.py` (code) and
  `src/cairn/web/mcp.py` (docstring only). A CONFIRMED review finding in either needs a human
  decision before landing.
- **Shared addresses** (one NAT or proxy) are throttled together: a GOAL non-goal, as at sign-in
  and `/mcp`.
- The browser smoke exchanges right keys only, so it is unaffected; it runs at the cycle's end gate
  and in CI, not in the phase gate (it needs a local bind).

## 6. Verification strategy

The phase gate is the profile's lint and suite plus text checks: ruff check and format, the full
pytest run (about 30 s), the new test module present, and greps that the old rule's wording and
`TOKEN_KEYS` are gone from code, tests and docs. Each red-on-base test above is confirmed red on
`origin/main` by build (run the new module against the base tree) before the fix lands, as
code-build's fail-once step does. The smoke (`uv run python -m tests.browser.smoke`) is the end gate's.

What no gate sees: whether `docs/api.md`'s new sentence reads plainly and matches `docs/mcp.md`'s
register. That is a checklist item in P1's body for a person (the reviewer reads it against the
code).

---

*Backing research: [`research/00-digest.md`](research/00-digest.md).*
