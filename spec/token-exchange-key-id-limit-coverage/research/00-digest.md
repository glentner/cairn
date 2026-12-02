# Research digest — token-exchange-key-id-limit-coverage

Two briefs, run because `src/cairn/auth/` is on the high-blast-radius list (the cycle only reads
it), plus one adversarial design review (the deliverable is a set of assertions). Decisions:

1. **Behaviour alone can't reach R2's sizes.** A wrong try over the test client costs 0.7–1.4 ms,
   a direct handler call 8–9 µs; a million direct calls take 8.3 s, over R5's 5 s before any
   margin ([02](02-cost-and-scale.md)). So R2 at 1,000,000 rests on structural tests.
2. **The behaviour test sends 1,007 wrong tries** (53 addresses × 19), not 114. Both briefs
   measured it at 0.5–2.5 s, inside R5, and it then catches the 1,000 plants of any shape by
   behaviour alone, including shapes no structural test sees (a count in the database, in a
   library's store). Brief 02's 2× margin and brief 01's 1,001-try run agree on this size.
3. **A class-level spy on `RateLimit`** sees every instance, records the instance as well as the
   key, and needs a precondition that the address was asked about ([01](01-limiter-observability.md)).
   It misses a subclass that overrides the methods, a bound method captured at import, and any
   count outside `RateLimit`.
4. **A state walk from Cairn's module globals** has no false positives on `main` and costs about
   0.01 s ([01](01-limiter-observability.md)). The first draft compared keys present after each
   round. The review showed that a count keyed on the owner's id (an int that repeats across tests'
   fresh databases) escapes that form once the whole file runs. The design now compares what each
   round **changed** (entries added, or values and sizes moved), mints both keys before the first
   walk, and adds `app.state`, `functools.cache` sizes and bound methods' objects as places to look.
   Brief 01 dropped a wider differential that also walked pytest's captured log records: their list
   indices shift between runs. This walk enters no library objects, so it never reaches them; the
   full suite runs it green.
5. **Accepted gaps** (named in PLAN § 5, not guarded): a count in the database at more than 1,007
   tries (it would break § Invariants 4's "rate limits are in memory" first), in a closure, a class
   attribute, a mutable default, or a store of another library (litestar's `RateLimitConfig`);
   and a limit that counts only the tries the address limit already refused.
6. **The plant gate's evidence must be the plant's doing.** Each plant must leave a sentinel
   exchange test passing; at 1,000 and above, only the cycle's tests may fail; at 1,000,000, a
   structural test must be among them (review M2).
