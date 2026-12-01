# Research digest — token-key-id-lockout

Three briefs, fanned out because the change touches `src/cairn/auth/` (a high-blast-radius path,
research trigger 2): [01](01-ratelimit-and-mcp-pattern.md) the limiter and `/mcp`'s pattern,
[02](02-token-exchange-and-tests.md) the exchange and its tests, [03](03-docs-and-wording.md)
every place that describes the limit. The briefs agree; one question for the GOAL is below.

## Decisions

1. **Shape: `/mcp`'s reserve-and-forgive, on `limits.TOKENS`.** The exchange reserves a slot with
   `limits.TOKENS.allow(address)` (429 + `SLOW_DOWN` when refused), checks the key, keeps the slot
   on a miss, and hands it back with `limits.TOKENS.forgive(address)` on a right key. Only wrong
   tries count, per address. Probed at 20 (01 § 2): 20 misses → try 21 is 429 whatever it carries;
   19 misses then a right exchange → 200 and the count is back to 19; 1000 sequential right
   exchanges → all 200.
2. **`TOKEN_KEYS` goes.** No per-key-id limit, for the reason the comment at `limits.py:79-81`
   already gives for `/mcp`. Its three references go with it: `token.py:27`, `conftest.py:54`,
   `test_mcp.py:223` (01 § 3, 02 § 3).
3. **`TOKENS` stays its own object.** Sharing `MCP` would make wrong exchanges spend `/mcp`'s tries,
   which changes `/mcp` (a non-goal) and contradicts `test_mcp.py:222` (01 § 5). Size and window
   unchanged: 20 per 300 s.
4. **Two addresses in tests:** a new `tests/test_token_limits.py` overrides the `settings` fixture
   with `make_settings(..., trusted_proxies="*")` and sends `X-Forwarded-For`, so the real
   `client_ip` path picks the address (02 § 2). Never `limits.TOKENS.reset()` to fake a second
   address: it would hide R1 and R3.
5. **Red-on-base tests:** R1 (10 misses for K from B, right K from A → 429 today), R2′ (20 misses
   for one key from one address each 401 → 429 today from try 11), R3 (misses for K's own id from
   B, right K from A → 429 today), R5 (`TOKENS.attempts + 5` right exchanges from one address →
   429 today at try 11). R2 with unknown ids and R4 already pass on the base: kept as guards, said
   so plainly (02 § 4).
6. **Rewrite** `test_api.py::test_token_exchange_is_rate_limited_per_key_and_per_address`: it
   asserts the old rule and goes red (02 § 3).
7. **Words (R6 and § Conventions):** `docs/api.md:23-24` (R6), the `token.py` docstring,
   `limits.py`'s tail comment (widened to cover `TOKENS`) and its line-73 comment (already wrong:
   `TOKENS` is 20, not 10). Two descriptions of `/mcp` are already wrong and name the exchange's
   per-key-id limit, which this change removes: `mcp.py:12-14` (docstring only; `mcp.py` is a
   high-blast-radius path) and `docs/architecture.md:75`. Fix their words, not `/mcp`'s code.
   One bullet in AGENTS.md § Invariants 4, the same commit (03 § 2-3).
8. **Not counted, not changed:** a body that fails the request schema gets 400 before the handler
   and never reaches the limiter (02 § 1); the docs say "wrong tries", which doesn't imply it does.

## Question for the GOAL (ruled: option A, GOAL Clarification Q2)

**R5 under concurrency.** Reserve-and-forgive holds a slot while a right key is being checked. So
an address with more than 20 exchanges *in flight at the same instant* (or 19 misses plus two
simultaneous right tries) can see 429 for the overlap, though every one of them is right (01 § 2).
Sequential exchanges never do. `/mcp` behaves the same today; the reserve is what closed the burst
finding there (`test_mcp.py::test_a_burst_of_wrong_keys_cant_slip_past_the_limit`). R5 as worded
is unconditional ("each SHALL return a token"), so reading it as "exchanges not all in flight at
once" adds a precondition: a question, not a deviation row.

- **(A) recommended:** `/mcp`'s shape; a clarification reads R5 as exchanges that don't overlap
  more than the limit in flight. Matches the outcome's "one rule" for both ways in; the window is
  the time a key check takes (milliseconds); a client that retries gets through.
- **(B):** meet R5 strictly by holding the limiter's lock across the key check (reserve, verify and
  record as one step), which serializes every exchange behind one lock, or behind per-address
  locks with their own bookkeeping, in `src/cairn/auth/`. Strict, but it departs from `/mcp`'s
  shape and adds code to a high-blast-radius module for a case no real client hits.

Ruled (A) at the questions checkpoint and recorded as GOAL Clarification Q2; PLAN and TECH follow it.
