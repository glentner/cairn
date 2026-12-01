# Research 03 — Docs and wording for the exchange's limit

## 1. docs/api.md, and the /mcp wording to match

Today (`docs/api.md:23-26`, end of § Keys and tokens):

> A wrong, unknown or revoked key, or a disabled account, gets the same 401. Tries are limited
> per address and per key id (429 when exceeded). Revoking a key ends its tokens at once, and
> a new password ends every token. A browser's session cookie doesn't work here, and a token
> doesn't work on the web pages.

`docs/mcp.md:21-24`:

> … gets a `401` before any MCP is spoken; twenty wrong keys from one address within five
> minutes get that address a `429` for a few minutes. Only wrong keys count, so a client with
> the right key is never slowed, and nothing anyone sends can lock a key out.

Numbers are stated for comparable limits (`mcp.md`: twenty per five minutes; `deploy.md:86`: ten
per person per five minutes), so api.md should state them too, spelled out as mcp.md does.
mcp.md's "never slowed" is loose (a right key at an over-limit address does get 429, R2); the
api.md line should be exact. Proposed replacement for the second sentence:

> A wrong, unknown or revoked key, or a disabled account, gets the same 401. Twenty wrong tries
> from one address within five minutes get that address a 429, whatever key it sends, until
> the oldest of them are five minutes old. Only wrong tries count: a right exchange costs
> nothing, and wrong tries from elsewhere never hold up a right key, so nothing anyone sends
> can lock a key out. Revoking a key ends …

(Keeps the paragraph's plain `401`/`429`; mcp.md backticks them, api.md doesn't here.)

## 2. Every hit, and whether it goes false

| Where | Says | After the change |
|---|---|---|
| `docs/api.md:23-24` | per address and per key id | **False — edit** (§ 1; R6) |
| `src/cairn/web/api/token.py:4-5` docstring | limited per client address and per key id, like sign-in per address and per account | **False — edit** |
| `src/cairn/auth/limits.py:78` | `TOKEN_KEYS … # per API key id, from anywhere` | **Goes** with the per-key-id limit |
| `src/cairn/auth/limits.py:79-81` | MCP comment: only misses, no per-key-id limit, why | True; **widen** to cover `TOKENS` |
| `src/cairn/auth/limits.py:73` | "Ten tries every five minutes from one address, for each form" | Already false for `TOKENS` (20); fix while there |
| `src/cairn/auth/limits.py:37-39` `blocked()` | "for `/mcp`" | Already stale: nothing calls `blocked()`. Note only |
| `src/cairn/web/mcp.py:12-14` docstring | failed tries count "against the token exchange's limits, per address and per key id" | **Already false** (code uses `limits.MCP` only); recommend fixing the words, not the code |
| `docs/architecture.md:75` | /mcp "failed tries share the exchange's rate limits" | **Already false**; same fix |
| `docs/deploy.md:56` | "Sign-in, doors, API tokens and wrong keys at `/mcp` are rate-limited per client address" | Still true; optional: "wrong API keys (at the token exchange and `/mcp`)" |
| `docs/deploy.md:86-88` | open origin: "the door and token limits, which are per address, are the ones that weaken" | Becomes exactly true. No edit |
| `tests/test_api.py:250-259` | `test_token_exchange_is_rate_limited_per_key_and_per_address` | Name and body describe the old rule; tests' job |
| `tests/conftest.py:54`, `tests/test_mcp.py:223` | `limits.TOKEN_KEYS` | Break if `TOKEN_KEYS` is removed; tests' job |

No hits in `README.md`, `src/cairn/web/templates/` (`account/settings.html:15` names the endpoint,
no limit), or `tests/browser/smoke.py` (it trades a key once and sends one wrong key to `/mcp`;
unaffected). No CHANGELOG exists.

Proposed `token.py` docstring, second paragraph:

> Every refusal (unknown key, wrong secret, revoked key, disabled person) is the same 401, so
> an answer never says which part was wrong. Only wrong tries count, per client address, the
> way `/mcp` counts wrong keys: a right exchange costs nothing, and there is no per-key-id
> limit, so knowing a key's id can't hold up its owner.

Proposed `limits.py` tail (keep `TOKENS` and `MCP` separate so `/mcp` is unchanged, a non-goal):

> `TOKENS = RateLimit(attempts=20, seconds=300)`
> `MCP = RateLimit(attempts=20, seconds=300)`
> `# Wrong API keys, per address: TOKENS at the token exchange, MCP at /mcp. Only misses count`
> `# (a right key costs nothing), and there's no per-key-id limit: a key's secret is 256 random`
> `# bits, so such a limit would protect nothing and would let anyone who knows an id lock the`
> `# real key out.`

with line 73 reading "Ten tries every five minutes from one address, for each form that takes
a password or a door code." (or listing per line).

Fixed `mcp.py:12-14` (words only):

> Wrong keys count against `/mcp`'s own limit, per address, and once it is spent every request
> from that address is a 429 until the window passes; a right key costs nothing, since a
> standing connection sends it on every call.

and `architecture.md:75`: "… before any MCP; wrong keys are limited per address, as at the
exchange."

## 3. AGENTS.md § Invariants

§ 4 says only that limits are in memory, per process. § 7 has "Wrong keys count against a
per-address limit; a right key costs nothing". This change is a design change to an auth rule
(§ Conventions: update § Invariants in the same commit), and § 4 is where the exchange lives.
Recommend one bullet in § 4, after the rate-limit bullet:

> - **API keys are limited by wrong tries, per address,** at the token exchange and at `/mcp`
>   alike: a right key costs nothing, and there is no per-key-id limit, so knowing a key's id
>   can't lock its owner out.

§ 7 can stay as is (it already holds for /mcp); optionally append "(the same rule as the token
exchange, § 4)".

## 4. spec/spike-0.1.0/

Frozen. It never states the per-key-id rule (`DESIGN.md:259` "Login and door forms are
rate-limited per IP", `:298` "the client IP the rate limits use"). No edit, nothing contradicted.
