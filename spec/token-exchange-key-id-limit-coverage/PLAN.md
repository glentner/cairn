# PLAN — The suite holds the token exchange to its per-address limit, at any size

> **Status:** Draft for review · **Last updated:** 2026-12-01
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Backing detail is in
> [`research/`](research/). Every design element traces to a GOAL R-ID.

## 1. Summary

Three tests join `tests/test_token_limits.py` in a section of their own. Nothing under `src/`
changes. The first sends 1,007 wrong tries for one key id from 53 addresses over HTTP and expects
the owner to get a token from a fresh address. The other two are structural, so they hold at any
size:
- one records every question the exchange asks of a `RateLimit` and checks the questions don't
  change with the key id;
- the other walks the state Cairn holds and checks that wrong tries for a second person's key
  change nothing the first person's left alone.

A plant harness shows the three tests turn red for a limit keyed on the key id at 21, 1,000 and
1,000,000. It covers eight ways of storing and counting the tries.

## 2. Design

Everything lands at the end of `tests/test_token_limits.py`, under a section comment named for the
behaviour ("No limit keyed on the key id, at any size"). The section reuses what the file already
has:
- the helpers `exchange`, `miss`, `new_key` and `person`;
- the address dicts `A` and `B`, and `WRONG_TRIES`;
- the `settings` fixture, which trusts any proxy, so `X-Forwarded-For` picks the address through
  the real `client_ip`;
- the stand-in clock.

The existing tests stay as they are. Six names are added to the imports: `sys`, `deque`
(`collections`), `Mapping` and `Sized` (`collections.abc`), and `MethodType` (`types`). The drafted
section is [`research/prototype.patch`](research/prototype.patch).

**1. Many addresses, over HTTP (behaviour).**
`test_wrong_tries_from_many_addresses_dont_stop_the_right_key(client, key, clock)`:
- 53 addresses (`203.0.113.1`–`.53`, a documentation range) each send 19 wrong tries for one key
  id. That is one short of each address's own limit, 1,007 tries in all.
- Every try is inside one window, on the frozen stand-in clock, and each must be a 401 (`miss`
  asserts it).
- Then the right key from `A`, an address that has spent nothing, must get 200.

This is R1 as written. By behaviour alone, it also catches any limit on the key id of up to 1,007
tries, whatever it counts and wherever it stores the count, so it covers R2's 21 and 1,000. The
test costs 0.5–2.5 s on the development machine, depending on load ([02](research/02-cost-and-scale.md),
[00](research/00-digest.md)). It can't reach 1,000,000: that would take about 21 minutes over HTTP.

**2. The questions asked of the limits (structure).**
`asked_of_limits(monkeypatch)` replaces `RateLimit.allow`, `.blocked` and `.forgive` on the class,
for this test only. Each replacement records `(id(limit), method, key)` and then calls the real
method. Patching the class reaches every instance, the module-level ones and any added later,
because instance methods are looked up on the class.

`test_the_limits_asked_dont_depend_on_the_key_id(client, db, monkeypatch)`:
- For two people (`cy`, `di`), each with a fresh key, clear the record, send one wrong try and one
  right exchange from `A` (401, then 200), and keep the record.
- The two records must be equal: the same limits, methods and keys, in the same order.
- A precondition asserts that `A`'s address is in the first record, so a spy that sees nothing
  can't pass.

What it catches:
- Any `RateLimit` asked about the key id, a hash of it, or its owner gives two different records,
  at any size and under either counting rule. A wrong-tries-only limit is asked on the miss; an
  every-try limit is asked on both tries.
- Recording the limit instance also catches one address-keyed limit per key id
  ([01](research/01-limiter-observability.md)).

A limit keyed on a constant (one count across all addresses) gives equal records and passes. That
guard is Q1's option B, which was not taken.

**3. What the app keeps (structure).**
`state_entries(app)` walks from two roots: the globals of every loaded `cairn` module, and
`app.state`. It goes into:
- mappings: every entry is recorded and its value walked;
- sets, lists, tuples and deques: the container's size is recorded, its `str`, `int` and `tuple`
  members are recorded, and every member is walked;
- the attributes of objects whose class is Cairn's own;
- the object behind a bound method;
- the current size of a `functools.cache`.

Each entry maps its path to a fingerprint: the value for a scalar, the type and size for a
container. Objects of other libraries are not entered. That keeps the walk to about 0.01 s and away
from state that churns per request, such as pytest's captured log records
([01](research/01-limiter-observability.md)).

`changed(before, after)` returns the paths that were added or whose fingerprint moved.

`test_wrong_tries_for_another_key_change_nothing_new_in_memory(client, db)`:
- Mint keys for `cy` and `di` first, so making people and keys happens before any snapshot.
- Take a snapshot. Send two wrong tries from each of `A` and `B` for `cy`'s key, and take a second
  snapshot. Send the same tries for `di`'s key, and take a third.
- What changed in the second round must be a subset of what changed in the first.
- A precondition asserts that the first round changed an entry naming `A`'s address, which is its
  slot in `limits.TOKENS`. So a walk that reaches nothing can't pass.

What it catches:
- Any count kept per key id, per hash of it, per owner or per key row, in a `RateLimit`, a module
  dict or `app.state`. The second round adds or moves an entry the first never touched, at any
  size.
- That includes the shapes the spy can't see: a plain dict, a subclass, a bound method held at
  import.

Comparing changes, not the keys present, matters. User and key ids restart at 1 in every test's
database, so keys that only show what exists would already hold `1` and `2` from earlier tests.
The review found that hole (H1).

**The plant harness (R2's gate).** `spec/token-exchange-key-id-limit-coverage/verify/plants.py`:
- copies the staged tree to `.local/token-exchange-key-id-limit-coverage/lab/` (git-excluded) and
  syncs its environment once;
- runs `tests/test_token_limits.py` unplanted. It must pass, the cycle's three tests and the
  sentinel included;
- plants 24 limits into the copy's `token.py` and `limits.py`, one at a time, running the file
  after each.

The plants are three sizes (21, 1,000 and 1,000,000) times eight shapes:
- `RateLimit` (`TOKEN_KEYS`, the shape `main` had before #3), keyed by the key id: counting every
  try, counting wrong tries only, and counting wrong tries keyed by a SHA-256 of the id;
- a module dict counting every try by the key id;
- a module dict counting wrong tries, keyed by the key id, by its hash, or by the key's owner;
- a dict on `app.state` counting wrong tries by the key id.

Each plant must give pytest exit 1, and the failures must come from the plant:
- the sentinel `test_twenty_unknown_key_ids_stop_that_address` must pass. It drives the exchange
  over HTTP with a new key id on every try, so the app still works;
- at least one of the cycle's three tests must fail;
- at 1,000 and above, only the cycle's tests may fail, since no other test sends that many tries;
- at 1,000,000, a structural test must be among the failures.

Each anchor must occur exactly once in the pristine file, or the harness stops. It writes
`plants.log`.

How R2's planted limits are caught, measured on the prototype. "beh" is test 1, "asked" test 2,
"mem" test 3:

| Plant | 21 | 1,000 | 1,000,000 |
|---|---|---|---|
| `RateLimit` by key id, every try | beh, asked, mem (and existing) | beh, asked, mem | asked, mem |
| `RateLimit` by key id, wrong only | beh, asked, mem | beh, asked, mem | asked, mem |
| `RateLimit` by hash of id, wrong only | beh, asked, mem | beh, asked, mem | asked, mem |
| dict by key id, every try | beh, mem (and existing) | beh, mem | mem |
| dict by key id, wrong only | beh, mem (and existing) | beh, mem | mem |
| dict by hash of id, wrong only | beh, mem (and existing) | beh, mem | mem |
| dict by owner, wrong only | beh, mem (and existing) | beh, asked, mem | mem |
| `app.state` dict by key id, wrong only | beh, mem | beh, mem | mem |

The owner plant fails "asked" at 1,000 only because its counts carry over from earlier tests,
where owner ids repeat. That is incidental, not a design claim. The behaviour test catches every
shape at 21 and at 1,000. At 1,000,000 no test sends that many
tries; the structural tests catch every shape, and both catch each `RateLimit` plant. No request
count depends on the planted size.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1   | Test 1, `test_wrong_tries_from_many_addresses_dont_stop_the_right_key`. A pin: it passes on `main`, which already meets R1. Its red direction shows under the 21 and 1,000 plants. |
| R2   | Tests 2 and 3, with test 1 up to 1,007 tries; proven by `verify/plants.py` (24 plants red, the unplanted copy green). These are pins too: `main` has no such limit, so the plants show the red direction, not `main`. |
| R3   | The gate's `suite` mode: the profile's `verify` as written, with `--junitxml` added to pytest. |
| R4   | No `src/` edit. The gate's `scope` mode: the diff against the base, renames split, touches only `tests/`, `spec/`, `issues/token-exchange-key-id-limit-coverage.md` and `ROADMAP.md`. |
| R5   | The gate's `time` mode. It finds the tests added since the base by name and sums their times from the full run's junit file (setup + call + teardown). The junit file is stamped with its tree. Red over 5.0 s. Prototype: about 1.0–3.0 s. |

## 3. Invariant gate (AGENTS.md constitution check)

This was walked before research and again against this design. The change touches § 4 (read
only), § 9 and § Conventions. Nothing under `src/` changes, so the cycle can only pin § 4, not
break it.

- § 4, "API keys are limited by wrong tries, per address … there is no per-key-id limit": the
  three tests pin that clause exactly. None of them adds or changes a limit.
- § 4, "Rate limits are in memory, per process (`auth/limits.py`)": test 3 relies on this
  invariant, since it walks memory. A limit kept in the database breaks the invariant before it
  gets past the test. Up to 1,007 tries, test 1 catches it anyway.
- § 4, "the client's address comes only from `http.client_ip`": every new test picks its address
  through `X-Forwarded-For` and the real `client_ip`, as the file's existing tests do.
- § 9, tests never touch a real data directory: the `client` and `db` fixtures make their own. The
  plant harness copies the tree under the git-excluded `.local/` and runs there.
- § 9, made-up people only: `cy` and `di` at `example.org`, made through the file's `person`
  helper.
- § Conventions: no spec ids in source or tests; the section is named by behaviour. Docstrings
  and comments say why. Ruff at 100 columns. No trailers.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| The gate's spec-id scan reads only the lines this cycle adds to `src/` and `tests/`, not the whole tree. | `origin/main` (`fe476d5`) already fails the batch brief's whole-tree command: `tests/test_field_tools.py:35` reads "GOAL R3 and Q5" and landed with #7. A whole-tree scan is red before this cycle writes a line. | Editing that comment here would touch a file this cycle doesn't own and that sibling cycles may touch. The whole-tree scan can't pass without that edit. Open question 1 asks the foreman to choose. |
| Two structural tests (a spy on `RateLimit`, a walk of the app's state) in a file that so far tests only behaviour. | R2 asks for red at any size. Behaviour reaches only as far as the tries a test sends: about 1,500 over HTTP, or 250,000 by direct calls, inside R5's budget ([02](research/02-cost-and-scale.md)). | Raising the behaviour test's count: no count under 5 s reaches 1,000,000, and none reaches "any size". |

## 4. Rabbit holes (resolved)

- **Can a test reach 1,000,000 tries?** No ([02](research/02-cost-and-scale.md)). So the
  behaviour test is sized to clear R2's 1,000 (1,007 tries, 0.5–2.5 s), and 1,000,000 rests on
  structure.
- **Does a class-level spy see every limit?** It sees every `RateLimit` instance, because instance
  methods are looked up on the class. It misses a subclass that overrides the methods and a bound
  method captured at import ([01](research/01-limiter-observability.md)). Test 3 covers both.
- **Does the memory walk have false positives?** None on `main`, alone or in the full suite.
  Cairn's two `functools.cache` functions take no key id, and their sizes don't move between
  rounds ([01](research/01-limiter-observability.md)). The walk enters no library objects, so
  pytest's log records, whose shifting indices made a wider walk flaky in brief 01, are never
  reached.
- **Fails-on-base.** The cycle changes no behaviour, so no new test can fail on `main`. The R1 and
  R2 tests are pins, and the plants show their red direction on a copy, at the GOAL's three sizes.
- **The batch's spec-id scan is red on `origin/main`.** See the deviation row and open question 1.
- **Adversarial design review (ran once, small appetite).** One reviewer attacked the drafted
  tests and gates in a lab. What it changed:
  - H1: a count keyed on the owner passed the whole file, because ids repeat across tests' fresh
    databases. Test 3 now compares what each round changed, and the harness gains an owner plant.
  - H2, in part: test 3 now also walks `app.state`, `functools.cache` sizes and bound methods'
    objects, and the harness gains an `app.state` plant. Test 1 grew to 1,007 tries, so every
    other storage place is caught at 1,000. The rest are named risks, below.
  - M2: a plant counts as caught only when the sentinel exchange test passes, the failures are the
    cycle's at 1,000 and above, and a structural test is among them at 1,000,000.
  - M3: both keys are minted before the first snapshot.
  - L1–L5: the scope diff splits renames; R4's paths are named exactly; `full` refuses unstaged or
    untracked work in `src/` and `tests/`; the junit file is stamped with its tree, and a test
    added inside a class shows as missing; the walk records `int` members and iterates over copies.
  - Not folded: M1 (a limit that counts only the tries the address limit refused) and the H2 shapes
    in the risks below.

## 5. Risks & open questions

- **Open question 1 (for the foreman).** The batch brief's
  `! git grep -nIP '\b[RPQ][0-9]+\b' -- src tests` fails on `origin/main` today
  (`tests/test_field_tools.py:35`, "GOAL R3 and Q5", from #7). Every gate in the batch that runs it
  is red before it starts, and so is any `verify:` that inlines it. *Recommendation:* keep this
  cycle's added-lines scan as drafted, and separately fix that one comment on `main` (or in
  whichever sibling owns the file) so the whole-tree form works again.
- **Open question 2 (for the foreman).** R4 allows `tests/`, `spec/` and the seed's status only,
  and the `scope` mode enforces exactly that. code-plan says a last phase admits the `issues/` +
  `ROADMAP.md` pair a review routes in, and R4 would refuse a new seed file. *Recommendation:* keep
  R4 strict. If a review routes a seed into this cycle, rule then, by superseding the gate, rather
  than loosening it now.
- **What the structural tests don't see.** Test 1 catches all of these up to 1,007 tries, but not
  beyond:
  - a count in the database, which breaks § 4's "rate limits are in memory" first;
  - a count in a closure, a class attribute or a mutable default argument;
  - a count in another library's store, such as litestar's `RateLimitConfig` on `app.stores`;
  - a `RateLimit` subclass reachable only through a closure;
  - a limit that counts only the tries the address limit already refused (review M1). That is not
    a reading of R2's "wrong tries only or every try", since every-try limits are caught.

  They are named here and not guarded, as small-appetite scope.
- **Brittleness.** Test 3 goes red if a later change keeps state per key id or per owner on a wrong
  try for any reason, such as a lookup cache or a count per address and key id together. That is a
  deliberate tripwire, and its docstring says what it guards. A limit on a constant leaves it
  green, as Q1 rules.
- **Timing.** Test 1 is the cost: 0.5 s on a quiet machine and up to 2.5 s under load, against the
  5 s bound. A slower or busier host could push the three tests past it. If the build's `time` mode
  goes red, measure on a quiet machine before trimming. Dropping test 1 below 1,001 tries loses
  behavioural cover at R2's 1,000.
- **Smoke ports.** The full verify's smoke binds 127.0.0.1:8791–8793, so a sibling cycle running
  its smoke at the same moment would collide. Rerun; it is not a design issue.
- **Suite time.** The full suite takes 65–111 s on the development machine, depending on load
  (base: 439 tests, `time="97.903"`; prototype: 442 tests, `time="65.428"` on a quieter run and
  `time="110.751"` under load). Measured from the prototype's junit file, the three tests add
  1.108 s (0.687 + 0.278 + 0.143), so 1–2 %, well under the 10 % flag.

## 6. Verification strategy

The phase gate is `sh spec/token-exchange-key-id-limit-coverage/verify/gate.sh full`, run after
staging. It runs these modes in order:
- `staged`: the working tree matches the index in `src/` and `tests/`;
- `suite` (R3): the profile's `verify`, with `--junitxml` added;
- `scope` (R4): the diff's paths, plus the added-lines spec-id scan;
- `time` (R5): from that junit file;
- `plants` (R2): 24 plants red and the unplanted copy green.

There is no CLI to drive, because the change is tests only and the throwaway helper adds nothing.
The gate was dry-run on the prototype, a detached worktree at the GOAL commit, whose diff is
`research/prototype.patch`. Every mode was green and every plant red. The spec-id scan was also
self-tested on an added line carrying an id, and went red.

No gate can check whether the three tests read as plain statements of § 4 to someone who didn't
write them. The phase body asks build to reread the section comment and docstrings against § 4's
wording, as a human check.

---

*Backing research: [`research/00-digest.md`](research/00-digest.md).*
