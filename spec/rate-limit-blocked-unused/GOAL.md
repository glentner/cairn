# GOAL — Drop the limiter's unused `blocked()`

> **Origin spec.** The *what* and *why*: the locked contract `code-review` grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md) (written by `code-plan`).
> Edit requirements here; do **not** silently drift them during build.

- **slug:** rate-limit-blocked-unused
- **kind:** refactor
- **appetite:** small

## Problem

`RateLimit` in `src/cairn/auth/limits.py` carries a method, `blocked()` (line 37), that nothing in
`src/` or `tests/` calls. Its docstring says it is "for `/mcp`, where every request carries the
key, so only failures are counted". That is no longer how `/mcp` works: `/mcp`
(`src/cairn/web/mcp.py`, `authenticate`, lines 623 and 628) and the token exchange
(`src/cairn/web/api/token.py`, lines 29 and 34) both reserve a slot with `allow()` before they
check a key, and hand it back with `forgive()` when the key is right. So the docstring describes a
design the code dropped, and a check that records nothing sits beside the reserve-first one that
replaced it, where a later change could pick it up by mistake and let a burst of wrong keys slip
past the limit.

The defect is pre-existing on `main`, and harmless today because nothing calls the method.
`src/cairn/auth/` is on the profile's high-blast-radius list (§ Invariants, item 4 governs), so
this cleanup gets its own small cycle, and its first duty is to leave every limit exactly as it is.

Confirmation reads on `origin/main` (`fe476d5`): every anchor above still holds. `blocked(` appears
in `src/` only at its definition. `reset()` and `__len__` are the class's other methods with no
caller in `src/`; both are called from `tests/` (`tests/conftest.py` resets every limiter between
tests, and the sweep tests count remembered keys). The user docs (`docs/api.md`, `docs/mcp.md`,
`docs/deploy.md`, `docs/architecture.md`) and the comment above `TOKENS` and `MCP` already describe
counting as the code does it: only wrong keys count, per address.

## Outcome / vision

`RateLimit` offers only the methods something uses, and every docstring and comment in the module
describes the limiter as the code uses it. Someone adding a new limited door finds one way to count
tries, the reserve-first one, and nothing that reads like a second, safer-looking option. Nobody
outside the code can tell the change happened.

## Acceptance criteria (the contract)

- **R1** — `RateLimit` SHALL have no method that nothing in `src/` or `tests/` calls.
  [NEEDS CLARIFICATION: Q1, which callers count]
- **R2** — Every docstring and comment in `src/cairn/auth/limits.py`, and every passage in
  `docs/` that says how `/mcp` or the token exchange counts tries, SHALL describe the behaviour a
  client sees: only wrong keys count, per address, a right key costs nothing, and a burst of
  concurrent wrong keys is held to the same limit as wrong keys sent one at a time.
- **R3** — Each of the five limiters (sign-in, per account, doors, the token exchange, `/mcp`)
  SHALL admit and refuse exactly the attempts it does on `origin/main` at `fe476d5`: the same
  number of tries, the same window, the same key (address or account), a right key at the token
  exchange or `/mcp` still costing nothing, and the same answer (status and body) when a limit is
  hit.
- **R4** — WHEN the change is built, the profile's `verify` command SHALL exit zero with no
  existing test edited, skipped or removed.

## Non-goals (no-gos)

- **No limiter's behaviour changes.** No threshold, window, key, sweep, locking or response
  changes for any of the five limiters; `allow()`, `forgive()` and the sweep keep their behaviour.
  `src/cairn/auth/` is a high-blast-radius path, so anything beyond removing the dead method and
  correcting the words around it is out of scope and goes back as a seed.
- No new tests of the token exchange's or `/mcp`'s limits: that coverage is its own seed,
  `issues/token-exchange-key-id-limit-coverage.md`.
- No edits to earlier cycles' records (`spec/token-key-id-lockout/`), which mention `blocked()` as
  history.
- No move of the limiter out of memory or out of one process (§ Invariants 4).

## Clarifications

- **Q1:** [NEEDS CLARIFICATION: the seed's draft R1 reads "no method without a caller in `src/`",
  but `reset()` and `__len__` have callers only in `tests/`, so read literally it would remove the
  test hooks that `tests/conftest.py` and the sweep tests depend on, and contradict R4. Which
  callers count?
  - **(a)** A caller in `src/` or `tests/` counts: only `blocked()` goes; `reset()` and `__len__`
    stay as test support. **Recommended**: it matches the seed's own Problem ("no callers in
    `src/` or `tests/`") and keeps R4 reachable without touching tests.
  - **(b)** Only a caller in `src/` counts: `reset()` and `__len__` go too, and the tests that use
    them are rewritten. This breaks R4 and widens a high-blast-radius change for no user-facing
    gain.]

## Related materials

- Seed: `issues/rate-limit-blocked-unused.md` (found by the `token-key-id-lockout` remediation
  build, review cycle 1, 2026-12-01).
- Earlier contract on the same module: `spec/token-key-id-lockout/GOAL.md`, R1–R6. This GOAL
  changes none of them; R3 here keeps them as they stand.
- Sibling seed, same module: `issues/token-exchange-key-id-limit-coverage.md`.
- Source: `src/cairn/auth/limits.py`; callers `src/cairn/web/mcp.py`,
  `src/cairn/web/api/token.py`, `src/cairn/web/routes/auth.py`; tests `tests/conftest.py`,
  `tests/test_token_limits.py`, `tests/test_polish.py`.
- Docs that describe the counting: `docs/api.md`, `docs/mcp.md`, `docs/deploy.md`,
  `docs/architecture.md`.
- Profile: `AGENTS.md` § Invariants → High-blast-radius paths and item 4 (Auth). `src/cairn/web/mcp.py`
  is on the high-blast-radius list too, as a caller this change reads but should not need to edit.
- Not touched: the list page, `mcp.py`'s `list_tasks`, or the migrations, so no rebase overlap with
  the sort, groups, team field or subtask-row branches in flight.
