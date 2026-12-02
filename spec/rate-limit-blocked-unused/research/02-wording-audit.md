# 02 — Wording audit

R2's four clauses, used as columns below: **W** only wrong keys count · **A** per address ·
**R** a right key costs nothing · **B** a burst of concurrent wrong keys meets the same limit as
wrong keys sent one at a time. Source of truth: `src/cairn/web/api/token.py` 28–34 and
`src/cairn/web/mcp.py` `authenticate` 622–634 (both `allow()` before the check, `forgive()` on a
right key, 429 body `{"error": "Too many tries. Wait a few minutes, then try again."}`);
`TOKENS`/`MCP` are `RateLimit(attempts=20, seconds=300)`. `allow()` records nothing when it
refuses, so a 429 never lengthens the wait.

**Headline:** nothing in `limits.py` or `docs/` states **B** in client terms. Only the `forgive`
docstring touches it, in implementation terms. No doc mentions `blocked` or a "check without
recording" design (grep of `docs/` and `src/` outside `limits.py`: no hits). Every number in the
docs checks out.

## 1. `src/cairn/auth/limits.py`

| Text | Accurate after removal? | Change |
|---|---|---|
| Module docstring, l.1 "per client address and per kind of attempt" | Mostly; `ACCOUNT` is keyed per account, not address. Rest (memory, restart, sweep) accurate | Optional: `"""A small in-memory rate limit, per client address (or account) and per kind of attempt.` (89 cols) |
| `allow` "Record an attempt for `key`; False once it has had too many in the window." | Yes, but silent that a refusal records nothing (what makes api.md's "until the oldest of them are five minutes old" true) | Optional, see below |
| `blocked` docstring "for `/mcp` … only failures are counted" | Goes with the method; it is the stale "check without recording" text | Delete with the method |
| `forgive` "…Reserving first keeps concurrent requests from slipping past the limit between the check and the record." | Yes. "between the check and the record" describes the hazard of the dropped design; reads fine without `blocked` but is implementation-speak. States **B** only indirectly | Recommended, see below |
| `_sweep` | Yes | None |
| `__len__` "How many keys are remembered (for tests)." | Yes; stays (Q1) | None. `reset()` has no docstring; stays (Q1), none needed |
| Comment above `SIGN_IN` "Ten tries every five minutes from one address, for each form that takes a password or a door code." | Yes (`SIGN_IN`, `DOORS` count every try, per address; `ACCOUNT` has its own inline comment) | None |
| Comment above `TOKENS`/`MCP` | W ✓ A ✓ R ✓ **B ✗** | Required, see below |

Proposed wording (all ≤100 cols, checked):

```python
    def allow(self, key: str) -> bool:
        """Record an attempt for `key`; False, recording nothing, once it has had too many in
        the window, so a refused try never lengthens the wait."""
```

```python
    def forgive(self, key: str) -> None:
        """Take back the newest attempt for `key`: a slot reserved with `allow()` before
        checking a secret, returned when the secret was right. Reserving first holds a burst of
        concurrent wrong secrets to the same limit as wrong secrets sent one at a time."""
```

```python
# Wrong API keys, per address: TOKENS at the token exchange, MCP at /mcp, apart so a miss at one
# never spends the other's tries. Only misses count (a right key costs nothing, and a standing
# /mcp connection sends its key on every request). Each reserves a try before it checks the key
# and hands it back for a right one, so a burst of wrong keys sent at once meets the same limit
# as wrong keys sent one at a time. There's no per-key-id limit: a key's secret is 256 random
# bits, so such a limit would protect nothing and would let anyone who knows an id lock the
# real key out.
```

Nuance, not for the docs: `forgive()` pops the *newest* timestamp, which under concurrency may
be another request's; the count is exact, only which timestamp ages out first shifts. And a right
key holds a slot while in flight, so with 19 misses recorded a concurrent request can see a
transient 429. Both are pre-existing behaviour (R3 keeps them); "costs nothing" is true once
answered.

## 2. `docs/`

**`docs/api.md` 23–27.** "Twenty wrong tries from one address within five minutes get that
address a 429, whatever key it sends, until the oldest of them are five minutes old. Only wrong
tries count: a right exchange costs nothing, and wrong tries from elsewhere never hold up a right
key, so nothing anyone sends can lock a key out." Numbers ✓ (20, 300 s, 429, "whatever key it
sends" true since the reserve precedes the check; "until the oldest … five minutes old" true
because refusals aren't recorded). W ✓ A ✓ R ✓ **B ✗**. Edit: after "lock a key out." insert
"Wrong tries sent all at once meet the same limit as tries sent one at a time." (Line 27 is
already overlong prose; rewrap the paragraph while there.)

**`docs/mcp.md` 21–24.** "…twenty wrong keys from one address within five minutes get that
address a `429` for a few minutes. Only wrong keys count, so a client with the right key is never
slowed, and nothing anyone sends can lock a key out." Numbers ✓ ("a few minutes" is vague but ≤5,
true). W ✓ A ✓ R ✓ **B ✗**. Also a mild overstatement: "never slowed" is false for a right key
sent from an address that already has its twenty misses (it gets the 429 too; api.md says this
with "whatever key it sends"). Edit: replace the last sentence with "Only wrong keys count, so
the right key never uses up an address's tries (though from an address at its limit it waits
too), and nothing anyone sends can lock a key out. Wrong keys sent all at once meet the same
limit as keys sent one at a time."

**`docs/deploy.md` 56–57.** "Sign-in, doors, API tokens and wrong keys at `/mcp` are
rate-limited per client address (and sign-in per account too)." A ✓; "API tokens" is loose (it is
wrong tries at the token exchange, not tokens). Edit: "Sign-in, doors, and wrong keys at the token
exchange and at `/mcp` are rate-limited per client address (and sign-in per account too)."

**`docs/deploy.md` 85–88.** "…The per-account sign-in limit still holds (ten tries per person per
five minutes …); the door and token limits, which are per address, are the ones that weaken."
Numbers ✓ (`ACCOUNT` 10/300). Omits `/mcp`, which is per address and weakens the same way. Edit:
"the door, token-exchange and `/mcp` limits, which are per address, are the ones that weaken."

**`docs/architecture.md` 79–82.** "…checked like the token exchange before any MCP; wrong keys
count against `/mcp`'s own limit, per address, as at the exchange." A ✓; W implied, R and B
absent. Edit: "only wrong keys count against `/mcp`'s own limit, per address, as at the exchange
(`docs/mcp.md` says how)." Line 16 auth tree ("rate limits") is accurate; no change.

**Planner's call on B in deploy/architecture.** Read literally, R2 wants all four clauses in
every passage that says how the two doors count. deploy.md's passages are about *which address*
counts, and architecture.md's is a map entry; § Conventions says "Point to a rule; don't restate
it. A rule restated in N places is a same-commit obligation in all N." Recommended: state all four
in `limits.py`, `docs/api.md` and `docs/mcp.md`; in deploy.md and architecture.md fix the
inaccuracies above and point to api.md/mcp.md rather than restate B. If the reviewer reads R2
strictly, the fallback is one clause each: "…per address, a burst held to the same limit".

Reference only (outside R2's scope): `README.md` says nothing about limits. `AGENTS.md` § 4
(l.238–240) and § 7 (l.262–264) state W, A, R, not B; both accurate. `token.py`'s module docstring
states W, A, R; its inline comments ("reserve a slot first, so a burst can't slip past") cover B.
None needs an edit; `mcp.py` stays untouched.

## 3. Conventions and coupled core

- **Same-commit rule** (§ Conventions: "A user-visible change updates `README.md` (or the `docs/`
  page …) in the same commit"): this cycle has no user-visible change (GOAL Outcome, R3); removing
  `blocked()` changes no API, tool or setting. So no doc edit is *forced* by the code change; the
  doc edits are R2's own wording corrections. No module is added or moved (architecture map
  unchanged); no design change, so § Invariants needn't change.
- **Coupled core:** the profile pairs `src/cairn/web/api/` with `src/cairn/web/mcp.py`,
  `docs/api.md` and `docs/mcp.md`. `limits.py`, `deploy.md` and `architecture.md` are not in it,
  but a phase editing `docs/api.md` or `docs/mcp.md` touches the coupled core, so by the TECH
  convention used in earlier cycles it is `parallel: false`. Keeping both docs in one phase (or
  the whole cycle in one phase, given the small appetite) avoids the question.
- `limits.py` is high-blast-radius (§ Invariants): a CONFIRMED review finding there needs a human
  decision before landing, so keep the code diff to the method removal plus docstrings/comments.
