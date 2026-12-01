# Research 01 — `RateLimit` and the `/mcp` reserve-and-forgive pattern

Scope: what `src/cairn/auth/limits.py` does exactly, how `/mcp` uses it, what the token
exchange would get from the same shape, and what else names the limiters. Read-only; a probe
ran `cairn.auth.limits` with a stubbed clock (no files changed).

## 1. `RateLimit` semantics (src/cairn/auth/limits.py)

- `allow(key)` (23–35): under the lock, sweeps the whole table if a window has passed since the
  last sweep (27–28), trims `key`'s aged timestamps (30–31), and returns False **without
  recording** when `len(seen) >= attempts` (32–33); otherwise appends `now` and returns True.
  Note `self._seen` is a `defaultdict` (19), so even a refused `allow` creates the key's
  (possibly empty) entry. Probe: after 2/2, a third `allow` → False, deque length stays 2.
- `blocked(key)` (37–43): read-only count of in-window entries; `.get`, so it creates nothing.
  **No caller anywhere in src/ or tests/** — its docstring ("for `/mcp`") describes a design
  `/mcp` no longer uses. Dead code; leave or remove, but don't build on it.
- `forgive(key)` (45–52): pops the **newest** timestamp for `key` if any; no-op on an absent
  or empty key (doesn't create it). Under concurrency it may pop another in-flight request's
  reservation rather than this one's. The count is still exact (one reservation returned per
  right try); only *which* timestamp remains shifts, so a concurrent miss can age out earlier
  by at most the overlap of the two requests (the time `api_keys.verify` takes). Harmless.
- `forgive` can and does empty a deque: an address that only ever sends right keys holds an
  empty deque (probe: 1000 right tries → `deque([])`, `len(L) == 1`).
- `_sweep(now)` (54–62): drops every key whose deque is empty (`not seen`) or whose newest
  entry is older than the window; runs at most once per window. So empty deques left by
  `forgive` are reclaimed on the next sweep (probe confirmed). Memory stays bounded.
- `reset()` (68–70) clears all keys; `__len__` (64–66) counts remembered keys (tests only).

## 2. Reserve-and-forgive at attempts=20 (worked out, then probed)

Shape (`src/cairn/web/mcp.py` `authenticate`, file lines 406–411): `if not MCP.allow(address):
429`; verify; on a miss return 401 and the slot stays spent; on a right key `MCP.forgive(address)`.

| Situation (one address, within 5 min) | Result |
|---|---|
| 20 misses, then try 21 with the right secret | **429** (allow refuses; nothing recorded) |
| 20 misses, then try 21 with a wrong secret | **429**; count stays 20 |
| 19 misses, then a right exchange | **200**; count back to 19 after |
| … then a 20th miss | 401; any further try (right or wrong) is 429 |
| 1000 sequential right exchanges, no misses | every one **200**; deque empty; never 429 (R5) |

One caveat for R5 to state honestly: a right try *holds* a slot while it is being verified.
So 429 is possible for a right try only when in-flight reservations plus in-window misses
reach 20 at once — e.g. 19 misses plus two concurrent right tries, or 20 truly simultaneous
right tries from one address. Sequential right exchanges (what R5 and the tests describe)
never hit it. This is exactly `/mcp`'s behaviour today and is the price of the atomic reserve
that closed the burst finding (`tests/test_mcp.py` `test_a_burst_of_wrong_keys_cant_slip_past_the_limit`).
Worth one sentence in TECH.md; not a reason to change the shape.

## 3. Tests that touch these limits

- `tests/conftest.py:46–57` autouse `_fresh_rate_limits` resets `SIGN_IN, ACCOUNT, DOORS,
  TOKENS, TOKEN_KEYS, MCP`. **Line 54 names `TOKEN_KEYS`**: removing the limiter without
  editing this line breaks every test (AttributeError in an autouse fixture).
- `tests/test_mcp.py:217–238` `test_failed_keys_are_rate_limited_per_address_only`: right
  keys at `/mcp` never count (MCP.attempts+5 × 200); then **line 223** runs
  `limits.TOKEN_KEYS.attempts - 1` (= 9) right token exchanges and asserts `/mcp` still
  answers 200 — i.e. *successful token exchanges don't spend `/mcp`'s tries* (the limiters are
  separate objects). The 9 is chosen only to stay under today's per-key-id ceiling. Then 20
  wrong keys → 401, right key → 429 with the exact message; after `MCP.reset()` (standing in
  for another address) the right key works. **Line 223 names `TOKEN_KEYS`** and needs a new
  count (any number works once right exchanges are forgiven; e.g. `limits.TOKENS.attempts + 5`,
  which also exercises R5 in passing).
- `tests/test_mcp.py:241–268` burst test: 100 concurrent wrong tries → exactly
  `MCP.attempts` 401s and the rest 429. A direct analogue for the exchange (call `token`'s
  logic from threads, or reuse the pattern) is the natural regression test for the reserve.
- `tests/test_polish.py:135–147` tests generic `RateLimit` (allow, refusal in-window, sweep
  of aged keys) on a private instance with a stubbed clock. Names neither `TOKENS` nor
  `TOKEN_KEYS`; unaffected.
- **`tests/test_api.py:248–259` `test_token_exchange_is_rate_limited_per_key_and_per_address`**
  does not name `TOKEN_KEYS` but asserts its behaviour: after 1 right + 9 wrong exchanges for
  one key id, the *right* secret gets 429. That contradicts R1/Q1 and must be rewritten (R2:
  20 misses → 429 for any id/secret; R5: right exchanges never spend the limit; R1/R3: misses
  from another address — simulate with `limits.TOKENS.reset()` as test_mcp.py does — don't
  stop the right key). Other exchanges in tests (`test_api.py:55` helper, `test_review.py:223,241`,
  `test_mcp.py:180`, `tests/browser/smoke.py:280,659`) are right exchanges and only get freer.

## 4. Other references (grep of src/, tests/, docs/, README.md, AGENTS.md)

- `TOKEN_KEYS`: only `limits.py:78`, `token.py:27`, `conftest.py:54`, `test_mcp.py:223`.
- `limits.TOKENS`: only `limits.py:77`, `token.py:27`, `conftest.py:53`.
- `src/cairn/auth/sessions.py`: no limit reference.
- Prose that describes the per-key-id rule and will be stale after the change:
  - `src/cairn/web/api/token.py:4–5` module docstring ("limited per client address and per key id").
  - `docs/api.md:23–24` ("Tries are limited per address and per key id (429 when exceeded)") — R6.
  - `src/cairn/web/mcp.py:12–14` module docstring says `/mcp`'s failed tries "count against
    the token exchange's limits, per address and per key id". **Already stale** (since `/mcp`
    got its own `MCP` limiter); a comment-only fix in a high-blast-radius file, so the plan
    should name it explicitly.
  - `limits.py:73` comment "Ten tries every five minutes … for each form" is loose next to
    `TOKENS`/`MCP` at 20; worth tightening when `TOKEN_KEYS` goes.
- `AGENTS.md` § 4 (line ~228) only says limits are in memory; § 7 (lines ~250–253) states the
  `/mcp` rule ("wrong keys count against a per-address limit; a right key costs nothing"). If
  the exchange now follows one rule with `/mcp`, a one-line § 4 invariant for it fits the
  "a design change updates § Invariants in the same commit" rule (AGENTS.md ~289).
- README.md: no reference.

## 5. Recommendation

- **Remove `TOKEN_KEYS` outright.** The comment at `limits.py:79–81` already gives the reason
  (a key's secret is 256 random bits, so a per-id limit protects nothing and lets anyone who
  knows an id lock the real key out). A miss-only per-id limit could not refuse a right try
  without breaking R1, and if right tries bypass it, it only turns some distributed misses
  from 401 into 429 — added code and a new answer path (R4 wants failures answered as today)
  for no protection. Removal touches `limits.py:78`, `token.py:27`, `conftest.py:54`,
  `test_mcp.py:223`.
- **Give `TOKENS` exactly the `/mcp` shape, as its own object:** `if not limits.TOKENS.allow(ip):
  429`; verify; miss → 401 with the slot kept; right → `limits.TOKENS.forgive(ip)` before the
  write/token mint. Forgive as soon as the key is known right, as `/mcp` does at line 411.
  `TOKENS` stays `RateLimit(attempts=20, seconds=300)` (non-goal: no retuning).
- **Don't share the `MCP` object.** Sharing would make wrong token exchanges spend `/mcp`'s
  tries and vice versa — a behaviour change to `/mcp` (non-goal) and against what
  `test_mcp.py:222` deliberately asserts. Separate objects keep each door at 20 misses per
  address per window, as today. ("One rule" in the GOAL is the rule, not the counter.)
- Optional, out of the GOAL's strict scope: delete or re-document the unused `blocked()`.
