# 01 — Limiter behaviour pins

Which existing tests pin R3 for each limiter, read on the branch base (`fe476d5`), and where the
gaps are. Test files read: `tests/test_auth.py`, `tests/test_mcp.py`, `tests/test_token_limits.py`,
`tests/test_api.py`, `tests/test_polish.py`, `tests/conftest.py`; a grep of `tests/` for
`limits`, `429`, `DOORS` and "too many" found no others (`tests/browser/smoke.py` walks a door with
a few wrong codes but never reaches a limit).

## The doors and their refusals (from source)

| Limiter | Caller | Key | Counts | Refusal |
|---|---|---|---|---|
| `SIGN_IN` (10 / 300 s) | `routes/auth.py:40` `login` | `client_ip` | every try, right or wrong (no `forgive`) | 429, `auth/login.html` with `error` = routes' `SLOW_DOWN` "Too many tries from here. Wait a few minutes, then try again." (login name and `next` kept) |
| `ACCOUNT` (10 / 300 s) | same line, `and`-ed after `SIGN_IN` (short-circuit: an address already refused does not spend the account's slot) | `user:<id>`, else `name:<stripped, lowered>` | every try | same as `SIGN_IN` |
| `DOORS` (10 / 300 s) | `routes/auth.py:152` `walk_door` | `client_ip` | every try | 429, `door/enter.html` with `error` = the same routes' `SLOW_DOWN`, token and email kept |
| `TOKENS` (20 / 300 s) | `api/token.py:29–34` | `client_ip` | reserve with `allow`, `forgive` on a right key | 429, JSON `{"error": "Too many tries. Wait a few minutes, then try again."}` (`api/token.py` `SLOW_DOWN`) |
| `MCP` (20 / 300 s) | `mcp.py:623–628` `authenticate` | `client_ip` | reserve, `forgive` on a right key; no slot taken for a missing/non-bearer header (401 `NO_KEY` comes first) | 429 via `_refuse`: `content-type: application/json`, body `{"error": token.SLOW_DOWN}`, no `www-authenticate` (that header is only on 401) |

## Pins per facet

| Limiter | Tries count | Window | Key | Right key costs nothing | Refusal status + body |
|---|---|---|---|---|---|
| `SIGN_IN` | **partial**: `test_auth::test_sign_in_is_rate_limited` (10 wrong, then right → 429) — but `ACCOUNT` (same 10, same name) refuses that try too, so `SIGN_IN`'s own threshold is not isolated; the 10 tries' statuses aren't asserted | **GAP** | **GAP** (no test that another address is still heard, nor that tries under different names from one address share a count) | n/a (counts every try; that is not pinned either — **GAP**) | status only (`test_sign_in_is_rate_limited`); message text **GAP** |
| `ACCOUNT` | `test_auth::test_account_limit_keys_on_the_person_however_the_name_is_typed` (ten 400s, then 429 with `SIGN_IN` reset: exactly 10) | **GAP** | same test (`user:<id>` across ten spellings; `name:` tidied to one key); "anywhere" via `SIGN_IN.reset()` as a stand-in for another address | n/a | status only; message **GAP** |
| `DOORS` | **GAP** | **GAP** | **GAP** | n/a | **GAP** — no test reaches the door limit at all |
| `TOKENS` | literal 20: `test_token_limits::test_twenty_wrong_secrets_for_one_key_stop_that_address`, `::test_twenty_unknown_key_ids_stop_that_address`, `::test_a_burst_of_wrong_tries_cant_slip_past_the_limit`; `test_api::test_token_exchange_counts_only_wrong_tries_per_address` (19 + 1) | literal 300: `::test_the_stop_holds_through_five_minutes_and_lifts_just_after`, `::test_spread_tries_come_back_one_at_a_time_as_each_ages_out`, `::test_a_right_exchange_gives_back_only_the_slot_it_took` | real two addresses: `::test_a_stopped_address_doesnt_stop_the_key_elsewhere`, `::test_wrong_tries_from_elsewhere_dont_stop_the_right_key` (no per-key-id limit only up to 10 — the separate seed) | `::test_right_exchanges_cost_nothing`, `::test_right_exchanges_for_several_keys_cost_nothing`, `::test_a_right_exchange_gives_back_only_the_slot_it_took`, `test_api::…counts_only_wrong_tries_per_address` | exact JSON: `::test_twenty_wrong_secrets…`, `::test_twenty_unknown_key_ids…`, `stopped()` helper in the window tests; `test_api` checks substring only |
| `MCP` | **constant-relative**: `test_mcp::test_failed_keys_are_rate_limited_per_address_only`, `test_mcp::test_a_burst_of_wrong_keys_cant_slip_past_the_limit`, `test_token_limits::test_misses_at_the_exchange_dont_spend_mcp_tries`, `::test_misses_at_mcp_dont_spend_the_exchanges_tries` all loop `limits.MCP.attempts` | **GAP** (no clock test drives `/mcp`) | **partial**: `test_failed_keys_…` simulates "another address" with `limits.MCP.reset()`, which a key-id keying would also pass; no two-address `/mcp` test. Separation from `TOKENS` pinned by the two cross tests | `test_failed_keys_…` (attempts + 5 right keys, then 25 exchanges, all 200) | exact JSON + 429: `test_failed_keys_…`; status only in the cross tests |
| `RateLimit` unit | `allow` threshold: `test_polish::test_the_rate_limit_forgets_keys_whose_attempts_aged_out` (2/60) and the three sweep tests | window edge (`>` not `>=`): `test_token_limits::test_a_sweep_keeps_a_key_whose_newest_try_is_exactly_one_window_old` | per key: `test_polish` (50 keys) | `forgive`: `test_token_limits::test_a_key_whose_slot_was_handed_back_is_swept_cleanly` (unit), `::test_a_right_exchange_gives_back_only_the_slot_it_took` (via HTTP) | sweep: `test_polish` (above), `::test_a_sweep_keeps_a_key_with_a_try_still_in_the_window`, `::…exactly_one_window_old`, `::…handed_back_is_swept_cleanly`; `__len__` used there; `reset` in `conftest::_fresh_rate_limits` (autouse) |

## Constants vs literals

`tests/test_token_limits.py`'s header says the numbers are written out, "never read back from
`limits.TOKENS`: a test that asks the code what to expect agrees with whatever the code does". The
`TOKENS` tests honour that (`WRONG_TRIES = 20`, `WINDOW = 300`). Every `/mcp` count does not: it
reads `limits.MCP.attempts` (test_mcp.py:223, 233, 269–270; test_token_limits.py:276, 282), so a
change to `MCP`'s `attempts=20` would leave the suite green. `SIGN_IN`/`ACCOUNT` use the literal 10.
`DOORS` has no test. No test reads `.seconds` from any production limiter.

## Gap verdicts under the non-goal

- **Sign-in, account, doors — new tests allowed.** The biggest R3 holes are here: `DOORS` is
  entirely unpinned; no window is pinned for any of the three; `SIGN_IN`'s own threshold and its
  per-address key aren't isolated from `ACCOUNT`; no refusal message is checked. If the plan wants
  behaviour proof rather than diff-scope proof, cheap additions (new tests only, R4-safe) would be:
  doors 10 wrong then 429 with the "Too many tries from here" text; sign-in 10 tries under ten
  different unknown names from one address then 429 (isolates `SIGN_IN` from `ACCOUNT`); one
  window test on the `Clock` stand-in (it patches `limits.time`, so it serves all five). Whether to
  add them is a scope call: the change can't alter these paths unless it edits `allow()`, the
  constants or `routes/auth.py`.
- **Token exchange — no new tests allowed, none needed.** Every facet is pinned with literals by
  `tests/test_token_limits.py` plus `test_api.py`; pointing to them suffices. The remaining hole
  (no per-key-id limit above 10) is the separate seed and out of scope.
- **`/mcp` — no new tests allowed.** Existing tests pin right-key-free, the refusal body, the burst
  and separation from `TOKENS`, but not the literal 20, the window, or real per-address keying.
  Handle by scope, not tests: R3 for `/mcp` holds if the diff leaves untouched `mcp.py`, the
  `MCP = RateLimit(attempts=20, seconds=300)` line, `allow()`, `forgive()` and `_sweep()`. The
  `/mcp` window and address keying ride on the shared `allow()`, which the `TOKENS` window tests and
  the `RateLimit` unit tests pin with literals. Suggested review evidence: `git diff fe476d5 --
  src/` confined to `src/cairn/auth/limits.py` docstring/comment text plus the removed `blocked()`
  lines 37–43 (and no `src/cairn/web/` change). A throwaway probe outside the suite would also
  satisfy a reviewer without adding a test, if wanted.

## `blocked` references outside `spec/`

`git grep -n blocked -- ':!spec/'`: only `src/cairn/auth/limits.py:37` (the definition), plus
the seed (`issues/rate-limit-blocked-unused.md`), its mention in
`issues/token-exchange-key-id-limit-coverage.md:49`, and `ROADMAP.md:73–79` (cycle entry). Nothing
in `tests/`, `docs/`, `bin/`, scripts or templates. `ROADMAP.md` and the seed's status are cycle
bookkeeping, not code references.

## Run

`UV_PYTHON=3.14 uv run pytest tests/test_auth.py tests/test_mcp.py tests/test_token_limits.py
tests/test_api.py tests/test_polish.py -q` on the branch (no `src/` or `tests/` diff from
`fe476d5`): **81 passed, 18.6 s wall** (includes a fresh env build).
