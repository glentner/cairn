# Research 02 — the token exchange and its tests

Read-only findings for the plan step. Line numbers are on the cycle's base.

## 1. The exchange end to end

- `src/cairn/web/api/token.py:27` runs `limits.TOKENS.allow(client_ip(request)) and
  limits.TOKEN_KEYS.allow(data.key_id)` on **every** try, before the secret is checked. `and`
  short-circuits: once the address is refused the key id isn't recorded, but when the address
  allows and the key id refuses, the address slot is already spent. 429 → `SLOW_DOWN` (`:20`).
- `:29-31` `api_keys.verify`; `None` → 401 `NO_MATCH` (`:19`). `:32-35` touch, then mint.
- `src/cairn/db/api_keys.py:95-108` `verify` returns `None` for every miss and never raises:
  unknown id, revoked (`revoked_at IS NULL`), disabled owner (`u.disabled = 0`), wrong secret.
  A malformed id or an empty id/secret is just another miss: the row lookup finds nothing and
  the secret is compared against `_NO_HASH` (`:24`). Probed: `{"key_id": "", "secret": ""}` →
  401 and it spent an address slot. (`/mcp` skips `verify` on an empty secret,
  `mcp.py:408`; the answer is the same 401 either way.)
- `src/cairn/web/api/schemas.py:17-19` `TokenRequest(Struct, forbid_unknown_fields=True)`.
  Litestar rejects a bad body with **400 before the handler runs**, so it never reaches the
  limiter. Probed: missing field, extra field, wrong type → 400, no limiter entry; malformed
  JSON → 400 (`tests/test_api.py::test_malformed_json_is_a_400`). Such bodies aren't "tries"
  under R2; the docs should not imply they count.
- Target shape, from `src/cairn/web/mcp.py:405-411`: reserve `limits.X.allow(address)` → 429 if
  refused; `verify`; on a miss the slot stays spent; on a right key `limits.X.forgive(address)`.
  `forgive` (`src/cairn/auth/limits.py:45-52`) pops the newest entry.

## 2. Client addresses in tests

- `src/cairn/web/http.py:112-134` `client_ip`: the peer is the address unless it is a trusted
  proxy; only then are `CAIRN_CLIENT_IP_HEADER` / `X-Forwarded-For` believed. Default
  `trusted.proxies` is `127.0.0.1` (`src/cairn/config.py:24`).
- Litestar's `TestClient` hard-codes the scope peer as `("testclient", 50000)`
  (`litestar/testing/transport.py:137`); there is no option to change it. `"testclient"` isn't an
  IP, so `trusted_proxy` returns False (`http.py:155-158`) and every test request today comes
  from address `"testclient"`. Forwarded headers are ignored under the default settings.
- Existing precedent: `tests/test_auth.py:167-198` calls `client_ip` on a stub request;
  `tests/test_mcp.py:243-262` builds a raw scope with `"client": ("198.51.100.7", 1)`;
  `tests/test_mcp.py:235-237` fakes "another address" with `limits.MCP.reset()`, which a fix
  test must not do (it would hide R1/R3).
- **Recommended:** a new module, e.g. `tests/test_token_limits.py`, that overrides the
  `settings` fixture with `trusted_proxies="*"`, so `client_ip` believes `X-Forwarded-For`
  (with `*`, `http.py:134` returns its first entry). `client`, `db`, `browser` and the autouse
  limit reset in `tests/conftest.py` then work unchanged. Verified by probe:

  ```python
  from tests.conftest import make_settings

  A = {"x-forwarded-for": "192.0.2.10"}
  B = {"x-forwarded-for": "198.51.100.20"}


  @pytest.fixture
  def settings(tmp_path):  # overrides conftest's: believe X-Forwarded-For from the test peer
      return make_settings(tmp_path / "data", trusted_proxies="*")


  @pytest.fixture
  def key(client):  # a person and a key, made straight in the database
      with client.app.state.db.write() as conn:
          uid = users.create(
              conn,
              username="bo",
              display_name="Bo",
              email="bo@example.org",
              password_hash=passwords.hash_password(PASSWORD),
          )
          return api_keys.mint(conn, uid, "Laptop")  # NewKey(key_id, secret, ...)


  def exchange(client, key_id, secret, address):
      return client.post(
          "/api/v1/auth/token", json={"key_id": key_id, "secret": secret}, headers=address
      )
  ```

  Monkeypatching `cairn.web.api.token.client_ip` would also work, but it skips the real
  address path; the fixture override exercises it.

## 3. Existing tests and fixtures

- `tests/conftest.py`: `make_settings(data, **overrides)` `:16`; `settings` `:25`; `db` `:30`;
  `client` `:37` (`TestClient`, base URL `http://127.0.0.1:8000`); autouse
  `_fresh_rate_limits` `:45-57`, which **names `limits.TOKEN_KEYS`** (`:54`); `browser` `:84`.
- `tests/test_api.py`: `db` `:21`, `people` (Ada, Bo) `:26`, `mint(browser, label)` `:45`,
  `exchange(client, key_id, secret)` `:54`, `bearer` `:58`, `bo_api` `:67` (one right exchange
  already made).
- Exchange tests: `test_revoking_a_key_ends_the_exchange_and_its_tokens`,
  `test_every_refusal_is_the_same` (`:198`; wrong secret, unknown id, disabled → same 401),
  `test_token_exchange_is_rate_limited_per_key_and_per_address` (`:251`),
  `test_malformed_json_is_a_400` (`:488`). `tests/test_review.py:208` and `:225` (reset door
  revokes keys → 401; password change keeps keys → 200), `tests/test_editing.py:705` (route list)
  and `tests/test_polish.py:147` (GET → 405) don't touch the limit.
- **Turn red or need rewriting after the fix:**
  - `test_api.py::test_token_exchange_is_rate_limited_per_key_and_per_address` — asserts the right
    secret gets 429 after 9 wrong tries for the same key from the same address, then 429 on the
    19th address try. After the fix both are 200/401 (right exchanges forgiven, no per-key
    limit). Rewrite to the per-address, misses-only rule (its R2 half survives with 20 misses).
  - `test_mcp.py::test_failed_keys_are_rate_limited_per_address_only` (`:221-226`) uses
    `limits.TOKEN_KEYS.attempts - 1`; it passes today but raises `AttributeError` if
    `TOKEN_KEYS` is removed. Change the loop to e.g. `limits.TOKENS.attempts + 5` right
    exchanges (stronger: right exchanges cost nothing).
  - `conftest.py:54` — every test errors if `TOKEN_KEYS` is removed and this line stays.
- Also stale after the fix: `token.py:3-5` docstring ("per key id"), `limits.py:78`, and
  `docs/api.md:23-24` ("limited per address and per key id").

## 4. Tests per R-ID (probed against the base with the fixture above)

| R | Shortest test | Base result | Why |
|---|---|---|---|
| R1 | 10 wrong secrets for K from B (all 401), then right K from A → 200 | **429** | `TOKEN_KEYS` for K is full (10/10), whatever the address. |
| R2 | 20 unknown ids from B (all 401), then a wrong try and the right K from B → 429 + `SLOW_DOWN` | **passes** | `TOKENS` for B is full at 20. A guard, not a red test. |
| R2′ | 20 wrong secrets for **one** key K from B → each is 401, then 429 | **fails at try 11** | Tries 11–20 get 429 from `TOKEN_KEYS`. Pins "after the same number of tries". |
| R3 | 20 wrong secrets for K from B; B's right K → 429; A's right K → 200 | A gets **429** | Same per-key cause as R1. With unknown ids from B instead, A already gets 200 today, so the test must use K's own id. |
| R4 | wrong secret, unknown id, revoked, disabled → identical 401 body | **passes** | Nothing in the base makes it fail; `test_every_refusal_is_the_same` and the revoke test already guard it. Worth repeating from an address with spent slots, so a refactor can't let the 429 leak which part was wrong. |
| R5 | 21+ right exchanges for K from A, all 200 (say `TOKENS.attempts + 5`) | **429 at try 11** | Per-key-id limit first. Rotating 3 keys from one address, the first 429 is at try 21 (per-address). A test with one key fails at 11; add a multi-key variant to pin the per-address half. |
| R6 | docs | — | `docs/api.md:23-24`; no test. |

A concurrency guard like `test_mcp.py::test_a_burst_of_wrong_keys_cant_slip_past_the_limit`
(a raw scope through the handler from a thread pool) would show reserve-before-verify holds for
the exchange too. It passes on the base too: the base also reserves before verifying.

## 5. Baseline

`UV_PYTHON=3.14 uv run pytest -q -k "token or limit or mcp"`: **18 passed, 190 deselected**,
about 4 s in pytest (about 6 s wall). The `-k` filter misses `test_every_refusal_is_the_same`
and `test_malformed_json_is_a_400`; include them in the cycle's check.
