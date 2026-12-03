# GOAL — A test that starts the app or runs `cairn` leaves no trace on the tests after it

> **Origin spec.** The *what* and *why* — the locked contract `code-review` grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md) (written by `code-plan`).
> Keep this at the right altitude: solved and bounded, but not over-specified — leave design
> freedom for the plan. Edit requirements here; do **not** silently drift them during build.

- **slug:** test-app-logging-capsys
- **kind:** test
- **appetite:** small

## Problem

A Cairn process sets up two pieces of process-wide state as it starts, once: its logging, and
cmdkit's map from an error to a one-line message. The suite starts the app and runs `cairn`
in-process many times in one process, under streams pytest opens and closes per test, so that
state carries from one test into the next. Pre-existing; found while building `object-storage`
(#24), whose tests carry local workarounds for it. Reproduced on base `bf6a7e8`
(`.local/test-app-logging-capsys/test_leak.py`, gitignored; run line in its docstring):

1. **The root logger writes into a closed stream.** `create_app` (`src/cairn/web/__init__.py:109`)
   passes no `logging_config`, so Litestar applies its default (`LoggingConfig()`, Litestar 2.25),
   whose `dictConfig` replaces the root logger's handlers with a `QueueHandler` feeding a
   `StreamHandler` on whatever `sys.stderr` is at that moment, and sets the root level to INFO.
   Under `capsys` that stream is pytest's per-test `CaptureIO`, closed when the test ends. In every
   later test, a record from a `cairn.*` logger at INFO or above (`cairn.backup`, `cairn.db.migrate`)
   goes to the closed stream: `--- Logging error --- … ValueError: I/O operation on closed file`
   on stderr, from the listener thread. The root level stays INFO, and the foreign handler stays,
   for the rest of the session. This is the framework's default, which Cairn accepts by passing
   nothing.
2. **`caplog` misses records in the test that builds the app.** The same `dictConfig` removes
   pytest's capture handlers from the root, so a test that builds the app in its body and then
   logs sees an empty `caplog.text`. Later tests are unaffected (pytest re-attaches its handlers
   at each phase), and so is a test whose app comes from a fixture.
3. **`cairn` in-process changes cmdkit's error map for good.** `cairn.cli.main`
   (`src/cairn/cli/__init__.py:76`) adds four entries to the class attribute
   `cmdkit.app.Application.exceptions`, which every cmdkit command shares. After one test runs
   `cairn` in-process, every later test that runs any cmdkit command gets `ConfigError`,
   `DoorError`, `FixtureError` and `BucketError` turned into a one-line message and an exit status
   rather than raised. This one is Cairn's own doing.

The seed's fourth item, `logging.basicConfig` in `cli.main` (line 73) leaving a root handler
behind, does not reproduce in this suite: pytest's logging plugin keeps a handler on the root in
every test phase, so `basicConfig` without `force` adds nothing (repro, `test_3_control_…`). It
would only bite with `-p no:logging`, which the suite doesn't use.

The workarounds this leaves in `tests/test_bucket.py`: the `cairn()` helper stubs
`logging.basicConfig` and copies `Application.exceptions` (lines 609–610); one test avoids
`capsys` for this reason alone (comment at 693–694); `test_secret_appears_nowhere_after_failed_copies`
re-attaches `caplog`'s handler to the `cairn` logger by hand (845–846, 858). Each new test that
starts the app or runs `cairn` has to know about them, and the failure shows only in the full
suite, depending on order. With them in place the leak is latent: a full `pytest -s` run on base
prints no `Logging error`.

## Outcome / vision

One place in the test set-up owns this, and a test author never has to know it exists: a test can
start the app, run `cairn`, use `capsys` and `caplog` in any combination, and the tests after it
start from the same state as the first. A running Cairn logs exactly as it does today: this is a
change to the tests, not to how the product logs.

## Acceptance criteria (the contract)

"Before the suite" below means the state when the first test starts, pytest's own per-phase
capture handlers on the root logger aside.

- **R1** — WHEN a test has built the app while `capsys` was active, the tests after it SHALL find
  the root logger with the level and handlers it had before the suite, and a record they log
  through a `cairn.*` logger SHALL produce no `Logging error` on stderr.
- **R2** — WHEN a test builds the app in its own body and then logs through a `cairn.*` logger,
  `caplog` SHALL capture that record, with no handler attached by the test itself.
- **R3** — WHEN a test has run `cairn` in-process (`cairn.cli.main`), the tests after it SHALL find
  `cmdkit.app.Application.exceptions` as it was before the suite.
- **R4** — Regression tests in `tests/` SHALL show R1, R2 and R3: each fails on base `bf6a7e8` and
  passes on the branch, its "after" half running after the test that leaks in the suite's own
  order.
- **R5** — `tests/test_bucket.py`'s workarounds SHALL go: the `cairn()` helper's `basicConfig`
  stub and `Application.exceptions` copy, the hand-attached `caplog` handler in
  `test_secret_appears_nowhere_after_failed_copies`, and the comment that explains a test's
  avoiding `capsys`. No test outside the one shared place SHALL save, restore or re-attach logging
  handlers or `Application.exceptions` itself. Those tests keep asserting what they assert today.
- **R6** — A Cairn process SHALL log as it does on base: after `cairn serve`'s app is built
  outside pytest, the root and `litestar` loggers' levels, handlers and formats SHALL match base's,
  and `cairn backup` and the other commands SHALL write the same log lines to stderr in the same
  format.
- **R7** — The suite SHALL pass with `uv run pytest`. (Q2: no "any order"; R4's ordered tests
  carry it. Q3: no wall-time criterion.)
- **R8** — `AGENTS.md`'s Commands block SHALL state the suite's time as it is now, about 3½
  minutes locally, in place of "~30 s".

## Non-goals (no-gos)

- Changing how Cairn logs in production: format, levels, destinations, Litestar's logging config,
  uvicorn's. Per Q1, no file under `src/` changes.
- Structured logging, log files, or any new logging feature.
- Other process-wide state tests may share (settings caches, rate limiters, the search index):
  each has its own fixture or none, and is out of scope unless the plan finds it in the same leak.
- `-p no:logging` runs, and `basicConfig` under them (see Problem).
- Parallel test runs (`xdist`) and a test-order randomiser as a standing CI job (see Q2).
- The browser smoke and the benches, which start Cairn as a separate process.

## Clarifications

- **Q1:** Where does the fix live?
  - **(a) One autouse fixture in `tests/conftest.py`, test-only. Recommended.** For each test it
    gives the app a Litestar logging config that leaves the root logger to pytest (Litestar's own
    default with `configure_root_logger=False`; the `litestar` logger is configured as today), and
    gives `Application.exceptions` a per-test copy through `monkeypatch`. Fixes all three leaks,
    the in-test `caplog` loss included, with `src/` untouched, so R6 holds by construction.
    Prototyped as a pytest plugin (`.local/test-app-logging-capsys/proto_plugin.py`): every
    repro test passes. Cost: it reaches one name inside Litestar (`litestar.app.LoggingConfig`,
    which `Litestar.__init__` instantiates when given no config); a Litestar upgrade that moves it
    fails R4's regression tests loudly rather than silently. Side effect, tests only: the root
    keeps pytest's level (WARNING), so `pytest -s` no longer echoes every INFO line from the app.
  - (b) One autouse fixture that only puts things back after each test (root handlers and level,
    `Application.exceptions`), public `logging` API only. Fixes R1 and R3, not R2: R2 drops, the hand-attached
    `caplog` handler in the bucket test stays, and R5 narrows to match.
  - (c) Production: Cairn's own logging set-up becomes scoped and idempotent (e.g. `create_app`
    takes the logging config, `cairn serve` applies it once; `cli.main` registers its error map
    on Cairn's own commands rather than cmdkit's base class). Touches `src/cairn/web/__init__.py`,
    `src/cairn/cli/`, and cmdkit dispatch, which is more than the appetite, and R6 then needs
    proving rather than holding by construction. Fixes the root cause rather than its symptom in
    tests.
- **Q2:** The seed asks that "the suite pass in any order". pytest has no shuffle built in.
  - **(a) Drop "any order" from R7; R4's ordered regression tests carry the guarantee. Recommended.**
    No new dependency, and the leak is closed by construction rather than sampled for.
  - (b) Add `pytest-randomly` as a dev dependency and require a pass under N fixed seeds in this
    cycle (not CI). Likely surfaces unrelated order bugs outside the appetite.
  - (c) As (a), plus one reversed-order run (`pytest-reverse` or a local hook) as a review check,
    not an R-ID.
- **Q3:** How is suite time held? Measured at shaping, on the
  development machine with another cycle running (load ≈ 4): the full suite (1,102 tests) took
  224.5 s and 227.7 s on base and 229.1 s and 236.8 s with the option (a) prototype, a spread that
  is load noise; the prototype's own cost on 1,000 empty tests is about 0.04 s per 1,000 tests
  (0.26–0.30 s against 0.31–0.32 s), about 0.05 s on this suite, or 0.02 %. (`AGENTS.md`'s
  "~30 s" for the suite is stale.)
  - **(a) No wall-time R-ID: review reports the fixture's per-test cost on 1,000 empty tests and a
    pre/post median of three full runs, and the maintainer judges. Recommended.** A percentage bound on
    a 225 s suite sits inside the noise a concurrent cycle makes.
  - (b) The fixture SHALL add no more than 1 ms per test, measured on 1,000 empty tests.
  - (c) The suite's median of three full runs SHALL grow by no more than 2 % over base.

- **Rulings, 2026-12-03** (foreman):
  - **Q1 → (a).** One autouse fixture in `tests/conftest.py`, test-only; `src/` untouched.
    Conditions: (1) the one Litestar-internal name it reaches is named in the fixture's docstring
    with why, and a regression test (R4) fails loudly, not silently passes, if a Litestar upgrade
    moves it; (2) the fixture is short and reads at a glance; (3) the `tests/test_bucket.py`
    workarounds go, per R5. (resolved 2026-12-03)
    - *Sub-note, plan, 2026-12-03:* the readings agree, with one code fact the ruling didn't
      foresee. Module-scoped apps (`tests/test_search.py`, `tests/test_palette.py`) are built
      before any function-scoped fixture, so the Litestar patch is a session-scoped fixture, and
      the error map, which `cairn` changes within a test, a function-scoped one: two short autouse
      fixtures side by side in `tests/conftest.py`, the one place. PLAN § 3 records it.
  - **Q2 → (a).** "Any order" is dropped; the ordered regression tests (R4) carry the guarantee. No
    new dependency. (resolved 2026-12-03)
  - **Q3 → (a).** No wall-time R-ID. The build's hand-back reports the fixture's per-test cost and
    a median-of-three pre/post of the full suite; timing is the maintainer's call. (resolved
    2026-12-03)
  - **Also in scope:** correct `AGENTS.md`'s "~30 s" for the suite to about 3½ minutes locally,
    one line (R8). (resolved 2026-12-03)

## Related materials

- Seed: [`issues/test-app-logging-capsys.md`](../../issues/test-app-logging-capsys.md)
- Found in: `spec/object-storage/` (#24), 2026-12-02
- Repro (gitignored, base `bf6a7e8`): `.local/test-app-logging-capsys/test_leak.py`; option (a)
  prototype: `.local/test-app-logging-capsys/proto_plugin.py`
- Source: `src/cairn/web/__init__.py:109` (`Litestar(...)`, no `logging_config`);
  `src/cairn/cli/__init__.py:72–83` (`main`); `tests/conftest.py`; `tests/test_bucket.py:600–614,
  693–694, 841–862`
- Framework: Litestar 2.25 `litestar/logging/config.py` (`LoggingConfig`, `configure_root_logger`,
  default `root` and `litestar` loggers), `litestar/app.py:331–332, 501–502`; cmdkit 2.8
  `cmdkit.app.Application.exceptions`; pytest 9.2's logging plugin (`catching_logs` per phase)
