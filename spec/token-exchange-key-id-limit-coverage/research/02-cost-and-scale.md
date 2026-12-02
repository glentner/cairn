# Research 02: cost and scale of many wrong tries at the token exchange

What it costs to send wrong tries for one key id to `POST /api/v1/auth/token` from the
suite, how many fit inside R5 (the added tests take at most 5 s of `uv run pytest` wall time
together), and what the full suite costs today. Every figure is from a run on the development
machine on 2026-12-01, Python 3.14, pytest 9.2.0, with the exchange as it is on `main`.

## Method

A throwaway probe, `$LAB/probe_cost.py`, imports the fixtures and helpers from
`tests/test_token_limits.py` (`settings` trusting any proxy, `db`, `bo`, `key`, `exchange`,
`miss`) and `client` plus the autouse `_fresh_rate_limits` from `tests/conftest.py`. It ran from
the worktree root as `uv run python -m pytest $LAB/probe_cost.py --rootdir=$LAB -p no:cacheprovider
-s --durations=0`, with the virtualenv placed in `$LAB` and bytecode writing off, so the worktree
was left unchanged. Wrong tries rotate the address every 19 tries (`10.a.b.c` via
`X-Forwarded-For` over HTTP, or the scope's `client` directly), so no address reaches the
per-address limit of 20; each run ends with the right key from a fresh address, which got 200
every time. Timings are `time.perf_counter()` around the loop only.

## 1. Over HTTP (litestar `TestClient`, the `exchange` / `miss` helpers)

| Probe                                      |    N | Loop time | Per call | junit `time` (setup+call+teardown) |
|--------------------------------------------|-----:|----------:|---------:|-----------------------------------:|
| wrong tries (`miss`)                       |   50 |   0.060 s |  1.20 ms |                            0.187 s |
| wrong tries (`miss`)                       |  200 |   0.273 s |  1.36 ms |                            0.392 s |
| wrong tries (`miss`)                       | 1000 |   1.241 s |  1.24 ms |                            1.363 s |
| right exchanges (`exchange`, 200 each)     |  200 |   0.276 s |  1.38 ms |                            0.391 s |
| one right exchange after the wrong tries   |    1 | 0.9–2.7 ms |        — |                                  — |

Per-call cost over HTTP is flat at about **1.2–1.4 ms** from 50 to 1,000 tries; a right
exchange costs the same order. In the full suite the existing tests imply somewhat more,
about 1.5–2.5 ms a request (e.g. `test_twenty_wrong_secrets_for_one_key_stop_that_address`, 22
requests, 0.186 s with setup).

**Fixture setup** (`client` app start with migrations, `db`, a person with an argon2
password hash, a minted key): **0.09–0.12 s** a test once warm; 0.19–0.26 s for the first test
in a process (imports and first app build). Teardown is under 0.01 s.

## 2. Direct to the unwrapped handler (single-threaded)

As `test_a_burst_of_wrong_tries_cant_slip_past_the_limit` does it:
`inspect.unwrap(token.token.fn)` called with a hand-made `Request(scope)`, `app.state.db`,
`app.state.config` and a `TokenRequest`.

| Probe                          |         N | Loop time | Per call | junit `time` |
|--------------------------------|----------:|----------:|---------:|-------------:|
| wrong tries                    |     1,000 |   0.009 s |   9.0 µs |      0.232 s |
| wrong tries                    |    10,000 |   0.080 s |   8.0 µs |      0.201 s |
| wrong tries                    |   100,000 |   0.798 s |   8.0 µs |      0.920 s |
| wrong tries                    | 1,000,000 |   8.330 s |   8.3 µs |      8.444 s |
| right exchanges                |     1,000 |   0.062 s |  61.8 µs |      0.228 s |

Linear to a million (the limiter table held about 52,600 addresses at the end; no slowdown).
Inside a direct wrong try, `RateLimit.allow` alone is **0.4 µs** (100,000 calls, 0.036 s) and
`api_keys.verify` on a miss (one indexed SQLite read plus a SHA-256) is **3.3 µs** (20,000
calls, 0.065 s); the rest, about 4 µs, is building the `Request` and `TokenRequest` and the
handler's own work. A right exchange is dearer (62 µs) because it writes `last_used_at` and
signs a token.

Direct calls are about **150x cheaper** than HTTP per wrong try.

## 3. What fits in R5

Budget assumed: two or three added tests, the others cheap; spend at most about half of the
5 s on this machine (about 2.5 s), leaving a 2x margin for a slower runner. Setup for three
tests is about 0.3–0.4 s, which leaves about 2 s for tries.

- **Over HTTP:** 2 s at 1.3–2 ms a try is about **1,000–1,500 wrong tries**. 1,000 measured
  at 1.36 s of junit time for the whole test, so 1,000 fits with the margin, not much more.
  That reaches the 1,000 plant only just (a limit of 1,000 refuses the 1,001st try, so the
  test needs at least 1,000 wrong tries before the right one, or 1,000 tries in all for the
  every-try variant) and is about **1,000x short** of 1,000,000 (a million over HTTP is about
  21 minutes, roughly 250x the whole 5 s budget).
- **Direct to the handler:** 2 s at 8–9 µs a try is about **200,000–250,000 wrong tries**;
  100,000 measured at 0.92 s with setup. That clears 1,000 by about 200x but is **4–5x short**
  of 1,000,000: a million measured 8.44 s alone, 1.7x the whole budget with no margin.
- To count a million real tries in budget, the per-try cost would have to fall to about
  2.5 µs or less. Only the limiter call itself (0.4 µs) is that cheap; anything that goes
  through `api_keys.verify` (3.3 µs) is not, before any request building.

## 4. Full suite today (one run)

`UV_PYTHON=3.14 uv run pytest -p no:cacheprovider --junitxml=$LAB/base.xml` from the worktree:

- pytest summary: **439 passed, 173 subtests passed in 97.92 s**; outer wall time **99.9 s**.
- junit: root element is `<testsuites>` with one `<testsuite>`; its `tests="612"` (the 439
  tests plus 173 subtest reports) and `time="97.903"`. There are 439 `<testcase>` elements,
  no duplicate names; their times sum to 97.375 s.
- `tests/test_token_limits.py`: **16 tests, 2.745 s** summed; the dearest is
  `test_the_stop_holds_through_five_minutes_and_lifts_just_after` at 0.440 s, the HTTP tests
  sit at 0.15–0.25 s each, the three pure limiter tests at 0.00 s.
- For context, `tests/test_field_tools.py` is the largest file at 120 tests and 34.8 s.

## 5. junit `testcase time` in pytest 9.2

`_pytest/junitxml.py` accumulates every report's `duration` into the testcase when
`junit_duration_report` is `"total"` (the default) or matches `report.when`. The project's
`[tool.pytest.ini_options]` does not set it, so a testcase's `time` is **setup + call +
teardown**, fixture setup included, printed to three decimals. The probe confirms it:
`test_http_misses[1000]` had 0.12 s setup and 1.24 s call, and junit says 1.363 s. A gate that
sums the added tests' `testcase time` therefore counts their fixture setup too, which is the
honest reading of R5; it should match testcases by `classname` and `name`, not use the
`<testsuite>` `tests=` count, which includes subtest reports.
