# PLAN — Drop the limiter's unused `blocked()`

> **Status:** Draft for review · **Last updated:** 2026-12-01
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Backing detail is in
> [`research/`](research/). Every design element traces to a GOAL R-ID.

## 1. Summary

Delete `RateLimit.blocked()` and its stale docstring, reword the limiter's comments and four
docs so each says how wrong keys count in a client's terms (the burst clause is the one missing
everywhere today), and prove no limit moved two ways: a structural gate that finds
`limits.py`'s code identical to the base's but for the removed method, and new behaviour pins,
with the numbers written out, for the three limiters the suite left loosely pinned (sign-in per
address, per account, doors). The token exchange is already pinned by literal tests; `/mcp` is
held by the structural gate, and its missing literal pins go to a new seed, since the GOAL rules
out new `/mcp` limit tests. One phase.

## 2. Design

**Code (`src/cairn/auth/limits.py`), the only file under `src/` that changes.**
- Remove `blocked()` (lines 37–43), docstring and all. `allow()`, `forgive()`, `_sweep()`,
  `__len__`, `reset()` and the five limiter objects keep every token of their code.
- Docstrings and comments (R2), wording from [research/02](research/02-wording-audit.md) § 1:
  - `allow`: "Record an attempt for `key`; False, recording nothing, once it has had too many in
    the window, so a refused try never lengthens the wait."
  - `forgive`: end with "Reserving first holds a burst of concurrent wrong secrets to the same
    limit as wrong secrets sent one at a time."
  - The comment above `TOKENS`/`MCP`: add "Each reserves a try before it checks the key and hands
    it back for a right one, so a burst of wrong keys sent at once meets the same limit as wrong
    keys sent one at a time." Keep "Only misses count", "a right key costs nothing" and the
    per-key-id sentence.
  - The module docstring, `_sweep`, `__len__` and the comment above `SIGN_IN` stay.

**Docs (R2).** Every passage that says how `/mcp` or the token exchange counts tries states all
four clauses (only wrong keys count; per address; a right key costs nothing; a burst meets the
same limit as tries one at a time). The passages, and the edit each needs
([research/02](research/02-wording-audit.md) § 2):
- `docs/api.md` § Keys and tokens (lines 23–27): add "Wrong tries sent all at once meet the same
  limit as tries sent one at a time."
- `docs/mcp.md` (lines 21–24): replace "a client with the right key is never slowed", which is
  false from an address at its limit, with "the right key costs nothing (though from an address
  at its limit it waits too)", say "per address", and add the burst sentence.
- `docs/deploy.md` § The client's address (lines 56–57): "API tokens" becomes "wrong keys at the
  token exchange and at `/mcp`", followed by one sentence with the other three clauses. Lines
  85–88 (which limits weaken when the origin is open) name which limits are per address and
  gain `/mcp`, which they leave out today.
- `docs/architecture.md` § The MCP (line 81): "only wrong keys count … per address, as at the
  exchange: a right key costs nothing, and a burst … one at a time (`docs/mcp.md` says how)".

**Tests.** One new module, `tests/test_form_limits.py`, and no edit to any existing test (R4).
It trusts any proxy and sends `X-Forwarded-For`, as `tests/test_token_limits.py` does, so two
addresses are really two; its numbers are written out (`TRIES = 10`, `WINDOW = 300`), and a
stand-in for the limits' clock drives the window. Its tests, named by behaviour:
- `test_the_limiter_offers_one_way_to_count_tries`: `RateLimit`'s public names are exactly
  `allow`, `forgive`, `reset`. Red on the base (`blocked` is there), green after.
- Sign-in per address: ten tries with ten different unknown names from address A, then the
  eleventh is a 429 with "Too many tries from here. Wait a few minutes, then try again.", while
  B gets the usual 400; and the window, refused at exactly 300 s and back at 300.5 s.
- Per account: ten wrong passwords for one person from ten addresses, then the right password
  from an eleventh address is that 429; and the window, the same edges, after which the right
  password signs in.
- Doors: ten tries at doors that don't exist from A (each a 403, so the door's own tries never
  come into it), then the eleventh is the 429; B still gets its 403; and the window.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1   | `blocked()` removed; `RateLimit` defines `__init__`, `allow`, `forgive`, `_sweep`, `__len__`, `reset`, each with a caller in `src/` or `tests/` (Q1). Test: `test_the_limiter_offers_one_way_to_count_tries` (red on base). Gate: `verify/limiter-unchanged.py surface`. |
| R2   | The limiter's docstrings and comment, and the four doc passages above. Gate: `verify/limiter-unchanged.py words` (red on base: no file says the burst clause), plus the human read in TECH. |
| R3   | No code but `blocked()` changes. Structural pin for all five: `verify/limiter-unchanged.py structure`. Behaviour pins: the new module for sign-in, per account and doors; for the token exchange, the existing literal tests in `tests/test_token_limits.py` and `tests/test_api.py`; for `/mcp`, the existing `tests/test_mcp.py` and cross tests (relative to `limits.MCP.attempts`), with the literal gap seeded. See § 6. |
| R4   | Only an added test file under `tests/`. Gate: `verify/limiter-unchanged.py tests-kept`, then the profile's full verify. |

## 3. Invariant gate (AGENTS.md constitution check)

Checked against `AGENTS.md` § Invariants before research and again after this design was drafted.

- **High-blast-radius paths.** `src/cairn/auth/limits.py` is on the list, so research ran
  (trigger 2) and a confirmed review finding there needs a human before landing. The design
  keeps the code diff to the method's removal; the `structure` gate proves it. `src/cairn/web/mcp.py`
  is read, never edited.
- **§ 4 Auth.** "Rate limits are in memory, per process": unchanged. "API keys are limited by
  wrong tries, per address … a right key costs nothing, and there is no per-key-id limit":
  unchanged in code (gate) and restated, never contradicted, in the new words. The client's
  address still comes only from `http.client_ip` (the new tests reach it through a trusted proxy
  header, as `test_token_limits.py` does).
- **§ 7 The MCP.** "Wrong keys count against a per-address limit; a right key costs nothing":
  `authenticate` is untouched; `docs/mcp.md` now says it without the "never slowed" overstatement.
- **§ 9 Tests.** The new module uses pytest's own data directory, binds nothing, and uses
  made-up people at `example.org` and documentation-range addresses (RFC 5737). No golden
  changes: no rendered list HTML moves, so none are regenerated.
- **§ Conventions.** No user-visible behaviour changes (R3), so the same-commit rule doesn't
  force a doc edit; the doc edits are R2's own. `docs/api.md` and `docs/mcp.md` are in the
  profile's coupled core, so the phase is `parallel: false`. "Point to a rule; don't restate
  it": `docs/deploy.md` and `docs/architecture.md` restate the four clauses in one sentence each,
  because R2 reads "every passage"; the burden is recorded below.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| The four clauses are restated in four docs and the limiter's comment, though § Conventions prefers pointing to a rule | R2 requires every passage that says how `/mcp` or the exchange counts tries to describe all four | Pointing from `deploy.md` and `architecture.md` to `docs/mcp.md` would leave those passages short of R2's wording; a reviewer reading R2 literally would fail them. The cost is a same-commit obligation in five places, all named in the `words` gate. |

| The spec-id scan reads only the lines the cycle adds under `src/` and `tests/` (the gate's `spec-ids` mode), not `git grep` over the whole of both | `tests/test_field_tools.py:35` already carries "GOAL R3 and Q5" on the base, so a whole-tree scan is red before any build, and R4 forbids editing that test | A whole-tree `! git grep -nIP '\b[RPQ][0-9]+\b' -- src tests` can never pass this cycle. The added-lines scan holds the same rule for everything the cycle writes (code-plan's "scan what the cycle adds"). |

Read against R1–R4: the first row narrows nothing; it widens R2's edits to the strictest reading.
The second keeps R4 whole: no existing test is edited to satisfy a scan.

## 4. Rabbit holes (resolved)

Research trigger 2 fired (`src/cairn/auth/` is high-blast-radius); two read-only briefs, sized to
the small appetite. No `skip research`.

- **Which tests pin each limiter today?** → Sign-in per address is pinned only together with
  the account limit; doors' limit has no test at all; no form limit has a window test or checks
  the refusal's words. The token exchange is fully pinned with written-out numbers. `/mcp`'s
  tests read `limits.MCP.attempts`, so its twenty and window are pinned only relative to the
  code ([`research/01-limiter-pins.md`](research/01-limiter-pins.md)).
- **What do the words say today?** → Every number in the docs is right; no text anywhere says
  the burst clause in client terms; `docs/mcp.md` overstates "never slowed"; `docs/deploy.md`
  says "API tokens" and leaves `/mcp` out of the limits that weaken
  ([`research/02-wording-audit.md`](research/02-wording-audit.md)).
- **How to pin `/mcp` without new `/mcp` tests?** → Structurally. The `structure` gate compares
  `limits.py`'s syntax tree (docstrings dropped, comments absent) with the base's minus
  `blocked`, and requires every other `src/` file unchanged, so `MCP = RateLimit(attempts=20,
  seconds=300)`, `allow()`, `forgive()` and `authenticate` are exactly the base's. Prototype
  dry run: of thirteen mutants of the gate's own decisions (MCP at 21, TOKENS' window at 301,
  `>=` to `>`, `pop` to `popleft`, a new method, an edit to `mcp.py`, an edited test, an added
  skip, an added spec id, the burst words dropped; and three that must pass: a comment edit, a docstring edit, the
  clean prototype), all thirteen gave the right verdict. The literal pins `/mcp` lacks go to the
  new seed `issues/mcp-limit-literal-coverage.md`.
- **Do the new pins bite?** → Prototype dry run, 16 mutants against the new module alone: every
  threshold (9 and 11), window (299 and 301 s) and key change for the three form limits, the
  account limit dropped, the refusal's words, and the door's status were killed. The one
  survivor, a refusal that records a try, is killed by the existing
  `tests/test_token_limits.py` window tests through the shared `allow()`, and by the
  `structure` gate.
- **The adversarial review (trigger 3)** did not fire: the deliverable is a refactor, not a gate.
  The drafted gate was attacked by its own mutants instead (above).

## 5. Risks & open questions

- **`/mcp`'s numbers are held for this cycle by the gate only.** The suite still doesn't pin
  twenty or five minutes at `/mcp`; the GOAL's non-goal names
  `issues/token-exchange-key-id-limit-coverage.md` as that coverage's home, but that seed covers
  only the exchange's per-key-id case. This plan files `issues/mcp-limit-literal-coverage.md`
  with a `ROADMAP.md` entry for it.
- **The base moves at rebase.** The gate grades against `git merge-base HEAD origin/main`. If a
  sibling cycle that lands first edits `src/` or `limits.py`, the merge-base moves with it and
  the comparison stays fair; if a rebase is done against a base that still lacks `blocked()`,
  the gate says so ("wrong base?") instead of passing. None of the in-flight siblings (sort,
  groups, team field, subtask rows) touches `src/cairn/auth/` or the four docs' limit passages.
  No migration.
- **Two pre-existing quirks, kept by R3** ([research/02](research/02-wording-audit.md) § 1):
  `forgive()` takes back the newest timestamp, which under concurrency may be another request's
  (the count stays exact); and a right key holds a slot while it is checked, so at nineteen
  misses a concurrent request can see a momentary 429. The new words say "a right key costs
  nothing", which holds once each request is answered. Not defects this cycle may touch.

## 6. Verification strategy

One phase, gated by the profile's full verify (ruff, the suite, the browser smoke) and `spec/rate-limit-blocked-unused/verify/limiter-unchanged.py all`
(`structure`, `surface`, `words`, `tests-kept`, `spec-ids`), which reads the index against the merge-base
and so runs after staging.

Per R-ID: R1's test is red on the base and green after; R2's `words` mode is red on the base and
green after; R3 is a no-change R-ID, pinned by the `structure` mode and by behaviour pins that
pass on the base and after (new for the three form limits; existing literal tests for the
exchange; existing relative tests for `/mcp`); R4 is the `tests-kept` mode and the full verify.

Suite time, measured with `--junitxml` on one host, back to back: see TECH § P1 for the figures.

What no gate sees, for a human in the phase body: that the reworded passages read plainly in each
page's own register, agree with each other and with the code, and that `docs/mcp.md` no longer
promises more than `/mcp` does.

---

*Backing research: [`research/01-limiter-pins.md`](research/01-limiter-pins.md),
[`research/02-wording-audit.md`](research/02-wording-audit.md); the prototype's diff is
[`research/prototype.patch`](research/prototype.patch).*
