# GOAL — The token exchange throttles bad tries without refusing good ones

> **Origin spec.** The *what* and *why*, the locked contract review grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md), written at the plan step.

- **slug:** token-key-id-lockout
- **kind:** fix
- **appetite:** small

## Problem

`POST /api/v1/auth/token` trades an API key's id and secret for a bearer token, and it limits
tries so a secret can't be guessed. Today that limiting can refuse a valid exchange with 429
because of failed tries the key's owner never made. A script or client that holds the right
key can then be kept from getting a token for minutes at a time, through no fault of its own.

`/mcp` checks the same keys and was hardened against this during the MCP review; the token
exchange was listed then but not changed. The weakness is pre-existing: it has been in the
exchange since the API first landed. The evidence and detail are in the security lane's seed
for this slug, which stays out of the public tree.

## Outcome / vision

A client holding the right key id and secret gets its token, whatever anyone else has sent.
Guessing stays as slow as it is today: one client sending wrong secrets is still throttled
after the same number of tries in the same window. The exchange behaves like `/mcp` does,
so the two ways in with an API key follow one rule, and the API docs say what that rule is.

## Acceptance criteria (the contract)

- **R1** — WHEN a client sends a key's right id and secret, the exchange SHALL return a token
  (200), regardless of failed tries made from other client addresses in the last five minutes,
  for that key or any other.
- **R2** — WHEN one client address has sent 20 wrong tries (a wrong secret, or an unknown key
  id) within five minutes, the exchange SHALL refuse every further try from that address with
  429 and the existing "Too many tries" message, whatever key id and secret it carries, until
  enough of those tries are more than five minutes old.
- **R3** — WHILE one client address is refused under R2, a client at another address SHALL
  still get a token for a right key id and secret, including the same key's.
- **R4** — IF a try fails, THEN the exchange SHALL answer exactly as today: the same 401 and
  message for an unknown key, a wrong secret, a revoked key and a disabled account, never
  saying which part was wrong.
- **R5** — WHEN one client address sends more than 20 right exchanges within five minutes,
  each SHALL return a token (200).
- **R6** — `docs/api.md` SHALL describe the exchange's limit as it behaves after this change.

## Non-goals (no-gos)

- Clients that share one address (behind one NAT or proxy) are throttled together, as at
  sign-in and `/mcp`; telling them apart is out of scope.
- Retuning any limit's size or window: 20 wrong tries per five minutes per address stays.
- `/mcp`, sign-in, doors and their limits are unchanged.
- Persisting limits across restarts, or sharing them across processes (§ Invariants 4: in
  memory, one process, by design).
- Logging, alerting on, or reporting throttled clients.

## Clarifications

- **Q (2026-12-01):** The seed arrived `unshaped`; its draft R-IDs were input, not a contract.
  R1–R4 and R6 restate its two drafts as observable behaviour and add the 401-sameness and
  docs lines the profile already requires. Shaped here, pending sign-off.
- **Q1 (2026-12-01, foreman's ruling at GOAL sign-off):** Right exchanges do not count against
  the per-address limit: only wrong tries (a wrong secret or an unknown key id) use it up, as at
  `/mcp` (§ Invariants 7, "a right key costs nothing"). R5 stands. A right secret ends guessing,
  so this costs no resistance to it. Option (B), every try counting, was not taken.

- **Q2 (2026-12-01, foreman's ruling at the plan step's questions checkpoint):** R5 holds for
  exchanges from one address that are not more than 20 in flight at the same instant. Exchanges
  that overlap beyond that may see 429, as at `/mcp`, whose limiter holds a slot while it checks a
  key and gives it back on a right one. The window is one key check long, and a retry gets
  through. Read this way, both ways in with an API key keep one rule; serialising exchanges under
  a lock to meet R5 strictly (option B) was not taken.
  - *Sub-note (2026-12-01, Geoffrey's triage of review cycle 2's F-1):* the readings agree on the
    mechanism; the bound is stated exactly. The slots free to right exchanges in flight from one
    address are 20 less the wrong tries that address has in the window, so with 19 wrong tries two
    right exchanges at the same instant can see one 429, which a retry gets past. This is the same
    behaviour as `/mcp`, and it is accepted.

## Related materials

- Seed: the security lane's seed for this slug (undisclosed; not in the public tree).
- Source: `src/cairn/web/api/token.py` (the exchange), `src/cairn/auth/limits.py` (the limits),
  `src/cairn/web/mcp.py` → `authenticate` (the pattern the seed names).
- `docs/api.md` (the "Tries are limited…" paragraph).
- `AGENTS.md` § Invariants 4 (Auth) and 7 (The MCP); `src/cairn/auth/` and `src/cairn/web/mcp.py`
  are high-blast-radius paths, so the plan runs research and a confirmed finding needs a human
  decision.
