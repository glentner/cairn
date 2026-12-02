# Research 01: can a test observe a per-key-id limit at the exchange without sending its size?

Scope: hardening coverage for § Invariants 4 at `POST /api/v1/auth/token`. All probes ran on a
scratch export of the worktree's `HEAD` (b77ceff), Python 3.14.6. Plants were applied there one at
a time at size 1,000,000; no tracked file in the worktree was touched.

## 1. Does class-level patching of `RateLimit` reach every instance?

Yes, for every call that goes through `RateLimit.allow/blocked/forgive` as looked up on the class.
`RateLimit.__init__` (`src/cairn/auth/limits.py:16-21`) binds no methods on the instance, so a
`monkeypatch.setattr(limits.RateLimit, name, wrapper)` is seen by `TOKENS`
(`limits.py:83`), by any module-level instance a later change adds in `limits.py` or
`token.py`, and by instances made per request. Probe on current code, miss then right exchange
from X for K1 (owner U1), then for K2 (owner U2):

```
RUN1 [(<TOKENS>, 'allow', '192.0.2.77'), (<TOKENS>, 'allow', '192.0.2.77'), (<TOKENS>, 'forgive', '192.0.2.77')]
RUN2 [(<TOKENS>, 'allow', '192.0.2.77'), (<TOKENS>, 'allow', '192.0.2.77'), (<TOKENS>, 'forgive', '192.0.2.77')]
```

This matches `token.py:29` and `token.py:34`, the exchange's only limiter calls today. Paths that
bypass a class-level spy (all confirmed by plant, table below):

- a subclass that overrides `allow`/`blocked` without calling `super()` (P13);
- a bound method captured at import, e.g. `_allow = limits.TOKEN_KEYS.allow` in `token.py`: it holds
  the original function, so the patched class is never consulted (P14);
- direct `_seen` access from outside the class. `__len__` (`limits.py:64`), `_sweep` and `reset`
  are unpatched but read or clear only; nothing on the exchange path calls them today.

Record the limit **instance** (identity), not only the key: a dict of `RateLimit`s keyed by key id,
each keyed by address, consults only X but on a different instance per key id, and only the
instance identity tells K1 from K2 (P15, caught).

## 2. The state scan (C)

**False positives on current code: none found.** After 12 misses for K from four addresses plus a
right exchange from X, a walk over the globals of all loaded `cairn.*` modules (dict keys,
set/list/tuple/deque members, `__dict__`, `__slots__`; skipping modules, functions, classes)
found K nowhere and found X once:

```
KEY-ID hits=[] objects=4552 seconds=0.0083          (probe file alone, 52 cairn modules)
ADDR hits=[("cairn.auth.limits.TOKENS.__dict__['_seen']", 'dict-key')]
KEY-ID hits=[] objects=4652 seconds=0.0143          (last test of the full suite, 57 modules)
```

- The two `@cache` functions (`src/cairn/config.py:138` `settings()`, `src/cairn/web/http.py:137`
  `_networks(trusted)`) take no key id; their caches hold a `Settings` and the proxy string. A
  plain walk never enters them (functions skipped); reaching an `lru_cache` needs
  `gc.get_referents(wrapper)`, which on 3.14 does return the cache dict (probe:
  `[{'ck_abc': [0]}]`).
- No `cairn.*` global reaches the `Litestar` app or `app.state` (probe: `app reachable as member: []`).
  A widened walk (C2) that adds `client.app` as a root, enters module functions' closures, and reads
  `__slots__` across the MRO (litestar's `State` keeps its dict in `ImmutableState.__slots__`
  `_state`) walked 25.6k objects in 0.05 s (0.08 s in the full suite), still no hit for K.
- **Risk in C2:** through `app.logger` the walk reaches pytest's log-capture handler and its
  `LogRecord`s. A future log line that names the key id (`log.info("miss for %s", key_id)`) would
  put K in a record's `args` and turn C2 red with no limit present. Skip `logging.Logger`,
  `logging.Handler`, `logging.LogRecord` and `logging.Manager` if the app is a root.

Timing, `--durations` in the full suite: C 0.14 s call, C2 0.21 s call, each about 0.1 s setup
(app plus one password hash).

## 3. Plant matrix (FAIL = the test goes red = caught)

All plants at 1,000,000; "existing" is
`test_wrong_tries_from_elsewhere_dont_stop_the_right_key`, which passes under every plant, as the
GOAL says.

| plant (in `token.py` unless noted) | B spy | C scan | C2 wide scan |
|---|---|---|---|
| P1 `RateLimit` on key id in `limits.py`, every try (the 54eafeb shape) | FAIL | FAIL | FAIL |
| P2 same, wrong tries only (`blocked` then `allow` on a miss) | FAIL | FAIL | FAIL |
| P3 `Counter[key_id]` | pass | FAIL | FAIL |
| P4 `defaultdict(deque)[key_id]` in `limits.py` | pass | FAIL | FAIL |
| P5 `RateLimit` on `sha256(key_id)` | FAIL | pass | pass |
| P6 `RateLimit` on `key_id.lower()` | FAIL | pass | pass |
| P7 `RateLimit` on the owner's user id (int) | FAIL | pass | pass |
| P8 `Counter` on the key's row id (int) | pass | pass | pass |
| P9 closure-held `Counter[key_id]` | pass | pass | FAIL |
| P10 `lru_cache` bucket per key id | pass | pass | pass |
| P11 dict on `request.app.state` | pass | pass | FAIL |
| P12 count in a database table | pass | pass | pass |
| P13 `RateLimit` subclass overriding `allow`/`blocked` | pass | FAIL | FAIL |
| P14 bound method of a key-id `RateLimit` captured at import | pass | FAIL | FAIL |
| P15 dict key id → `RateLimit` keyed by address | FAIL | FAIL | FAIL |

B and C are complementary: B catches every key **derived** from the id or its owner when it
goes through `RateLimit` (P5–P7, P15); C catches every **raw** key-id string held in reachable
memory, inside or outside `RateLimit` (P3, P4, P13, P14). Together they miss P8, P10 (C2 with a
`gc.get_referents` step on cached functions would catch it), and P12.

Also tried, not recommended: a differential fingerprint (atoms in reachable containers after a K1
run vs a K2 run, after a warm-up run). It caught everything but P10 and P12, alone, yet went red
on current code in the full suite: list indices into pytest's captured log records shift between
runs. Too brittle.

**Black-box over HTTP:** 1,001 misses from 53 addresses (19 each), then the right key from a fresh
address, returned 200 in 0.71 s (about 0.7 ms a miss, logging plugin on or off). So an R1 test sending at least 1,001
tries catches the 21 and 1,000 plants of any shape that refuses the right key,
including P8, P10 and P12. Only the 1,000,000 size needs the structural tests.

## 4. Recommendation

**B + C, plus a black-box R1 test of at least 1,001 tries.** B with the instance in each record; C
over `cairn.*` globals with the narrow walk, or C2 with the app as a root and logging objects
skipped. Every R2 review plant of the "`RateLimit` on the key id" shape (P1/P2 at 21, 1,000 and
1,000,000) is caught by both B and C on its own, so either can be wrong without losing R2. Budget:
about 1.5 s total for the three tests, well inside R5's 5 s.

Main risks:

- **B forbids more than the GOAL asks.** Its "no consulted key depends on the id or the owner" rule
  also goes red on a later per-owner limit on right exchanges. That shape is a valid reading of
  § Invariants 4 ("can't hold up its owner"), but state it in the test's docstring. A limit keyed on
  one constant for all addresses (Q1, out of scope) leaves B green, which is correct.
- **B's precondition matters.** Assert X appears in the record, or a refactor that stops using
  `RateLimit` leaves B green while checking nothing. Same for C: assert X is found in
  `TOKENS._seen`.
- **C ties itself to `_seen`** only through that precondition; a rename of the attribute keeps C
  working (it walks `__dict__`) but changes the failing path text.
- **Residual gap, by design:** a key-id count kept in the database (P12) at a size above the
  black-box test's tries, or keyed on the row id (P8), passes all three. Note it in TECH as an
  accepted limit rather than chase it with a "a miss writes nothing to the database" assertion,
  which would also go red on a legitimate audit log of failed exchanges.
