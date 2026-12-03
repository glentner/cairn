# PLAN — A test that starts the app or runs `cairn` leaves no trace on the tests after it

> **Status:** Draft for review · **Last updated:** 2026-12-03
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Lean plan (appetite small, research
> skipped); the prototype's diff is [`research/prototype.patch`](research/prototype.patch).

## 1. Summary

Two short autouse fixtures in `tests/conftest.py` own the two pieces of process-wide state. A
session-scoped one makes every app the suite builds take Litestar's default logging config with
two changes: the root logger stays pytest's, and the `litestar` logger hands its records up to it
rather than to a handler of its own. So no logger writes to a closed `capsys` stream, `caplog`
keeps its handler and sees Litestar's records too, and no level changes on the root. A
function-scoped one gives each test its own copy of cmdkit's `Application.exceptions`. A new `tests/test_isolation.py` shows each leak red on base and green
here; the `tests/test_bucket.py` workarounds go; `AGENTS.md`'s suite time is corrected. Nothing
under `src/` changes.

## 2. Design

**`tests/conftest.py`.**
- `LogsThroughPytest`: a short `@dataclass` subclass of Litestar's `LoggingConfig` with two
  changed defaults: `configure_root_logger = False`, and `loggers` giving `litestar` level INFO,
  no handlers and `propagate: True`. Litestar's `dictConfig` then leaves the root out, and the
  `litestar` logger's records reach pytest's handlers through the root.
- `_app_logs_through_pytest` (session, autouse): `pytest.MonkeyPatch.context()` sets
  `litestar.app.LoggingConfig` to `LogsThroughPytest` for the session. `Litestar.__init__`
  builds its default from that module-level name (`logging_config = LoggingConfig()` when given
  none, `litestar/app.py:331–332`), and `create_app` passes none. The docstring names this
  Litestar internal and what guards it (ruling Q1, condition 1). Session scope because
  module-scoped apps (`tests/test_search.py:178`, `tests/test_palette.py:31`) are built before any
  function-scoped fixture runs; a function-scoped patch would miss them.
- `_cmdkit_error_map_per_test` (function, autouse): `monkeypatch.setattr(Application,
  "exceptions", dict(Application.exceptions))`, so `cli.main`'s additions die with the test.
- The module docstring gains two sentences saying why the fixtures exist.

**`tests/test_isolation.py`** (new), in file order, each "after" check following its leak and
refusing to pass if its leaking test didn't run first (a module-level `RAN` set, so `--lf` or
`-k` on a check alone fails rather than passes):
1. a module-scoped app (`TestClient` over `create_app`), then logging checked as the suite found
   it;
2. an app started and logged through under `capsys`;
3. the next test: logging as found (no root or `litestar` handler on a closed stream, no foreign
   root handler, pytest's own present, root level unchanged, the `litestar` logger with the
   handlers it was found with and propagating), a record logged through `cairn.*` reaches
   `caplog`, and so does the `litestar` logger's record of a 404 from the module's app;
4. an app built in the test body, then a `cairn.*` record reaches `caplog`; the app's
   `logging_config.configure_root_logger` is `False` (the direct guard that Litestar still builds
   its default from the patched name);
5. `cairn --help` through `cli.main()` in-process (returns 0; `ConfigError` is in the map);
6. the next test: `Application.exceptions` equals the map collection found.
"As the suite found it" is read at module import, during collection, before any test starts an
app; none of the suite's modules builds an app at import. pytest's per-phase capture handlers are told apart by their module (`_pytest.*`).

**`tests/test_bucket.py`.** The `cairn()` helper loses its `basicConfig` stub, its
`Application.exceptions` copy and their comment; the `Application` import goes. The "No capsys
here" comment goes. `test_secret_appears_nowhere_after_failed_copies` loses the hand-attached
`caplog` handler, its removal and their comment; its assertions stay.

**`AGENTS.md`.** The Commands line reads `# the suite (~3½ min)`.

### Design fit

- **Seam:** `tests/conftest.py`'s autouse fixtures, beside `_no_bucket_from_the_environment` and
  `_fresh_rate_limits`.
- **Adds:** "the suite's apps leave the root logger to pytest, and each test has its own cmdkit
  error map".
- **Cost:** 0 production lines. Tests: about +40 in `conftest.py`, about +115 in the new file,
  −10 in `test_bucket.py`.
- **Case analyses:** none grown.
- **Deleted:** the three `test_bucket.py` workarounds.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1 | `_app_logs_through_pytest`; shown by isolation tests 1–3 |
| R2 | `_app_logs_through_pytest` (the root's handlers, `caplog`'s among them, are never cleared); shown by isolation test 4, and by `test_secret_appears_nowhere_after_failed_copies` without its re-attach |
| R3 | `_cmdkit_error_map_per_test`; shown by isolation tests 5–6 |
| R4 | `tests/test_isolation.py`: tests 1, 3, 4 and 6 fail on base (`.local/…/red-on-base.log`), pass here |
| R5 | `test_bucket.py` edits; gate `p2` greps `tests/` (tracked and untracked) outside `conftest.py` and `test_isolation.py` for the objects a workaround reaches |
| R6 | no file under `src/` changes; gate checks `git diff <base> -- src/` is empty and no untracked file is there |
| R7 | gate `p2`'s full `uv run pytest`, junit failures and errors 0 |
| R8 | `AGENTS.md` line; gate `p2` checks it and that "~30 s" is gone |

## 3. Invariant gate (AGENTS.md constitution check)

Walked before and after the design. The change touches tests and one `AGENTS.md` line; no path on
the high-blast-radius list.

- § 9 Tests — tests still make their own data directories through `make_settings`; the new module
  binds nothing (`TestClient` is in-process) and names no people.
- § Conventions — `from __future__ import annotations`, ruff at 100; docstrings say why; no spec
  ids in `tests/`; signed commits without trailers; no dependency added (Q2).
- § 4 Auth names `src/cairn/web/__init__.py` (high blast); it is read, not changed.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| Two autouse fixtures, where ruling Q1 says "one autouse fixture" | The Litestar patch must be session-scoped to reach module-scoped apps, which are built before any function-scoped fixture; the error map must be per test, since `cli.main` changes it within a test. One fixture can't have both scopes. | One function-scoped fixture misses the module-scoped apps (they leak as on base); one session-scoped fixture lets one test's error map reach the next. Both sit together in `conftest.py`, so the "one place" the ruling asks for holds. Recorded as a sub-note under the Q1 ruling. |

## 4. Rabbit holes (resolved)

- **Does Litestar still build its default from `litestar.app.LoggingConfig`?** Yes, on 2.25
  (`app.py:331–332`), and `app.py:595`'s `isinstance` check accepts the subclass. Two mutants on
  the prototype: patching a name Litestar doesn't build from turns isolation tests 1, 3 and 4 red;
  patching a name that doesn't exist errors every test at set-up.
- **`basicConfig` in `cli.main`.** A no-op under pytest's logging plugin (GOAL, Problem); with the
  stub gone the bucket listing tests pass unchanged.
- **Are the workarounds load-bearing?** With base's `conftest.py` under the prototype's tests,
  `test_secret_appears_nowhere_after_failed_copies` fails (`caplog.text` empty) along with
  isolation tests 1, 3, 4 and 6; with the fixtures, all pass.
- **Adversarial design review** (trigger 3: the deliverable is test infrastructure). One fresh
  reviewer, one pass, on GOAL, PLAN, the gate and the prototype in its own worktree. Five
  findings, all folded:
  - *MEDIUM: the `litestar` logger kept Litestar's own handler on the stream of the moment*, so a
    module-scoped app hit under `capsys` logged to a closed stream (development mode logs every
    uncaught exception, a 404 included). Fixed by construction: `LogsThroughPytest` gives that
    logger no handler and lets it propagate; isolation test 3 now checks it and its 404 record.
  - *MEDIUM: the R5 grep matched only the deleted shapes* (0 of 8 plausible variants) and skipped
    untracked files. Now it matches the objects (`Application.exceptions`, `.handlers`,
    `dictConfig`, `basicConfig`, `LoggingConfig`, `caplog.handler`, `add/removeHandler`) with
    `--untracked`, exempting the fixtures' file and their tests: 8 of 8, no false hit.
  - *LOW: an "after" check run alone passed.* Now each asserts its leaking test ran.
  - *LOW: one QueueListener thread per app build, never stopped.* Pre-existing and unchanged
    (Litestar's `__post_init__` always defines that handler); see § 5.
  - *LOW: gate edges.* The gate now fails when the merge-base is HEAD (on `main` after landing)
    or missing, and checks the patch line in `conftest.py` as well as its docstring.
  Withstood: the module-import snapshot (not vacuous; it holds pytest's session handlers),
  function-scoped and fixture-removed mutants, `create_app` gaining a config, pytest's
  `log_level`, `--log-cli-level` and `--log-file` options, fixture order against module-scoped
  apps, and the absence of any reordering hook.

## 5. Risks & open questions

- A Litestar upgrade that changes how the default is built: caught loudly, as above.
- `dictConfig` (the `litestar` logger's set-up, still run) closes every existing handler as it
  starts, pytest's `--log-file` handler among them, which then drops records. Pre-existing on
  base and unchanged here; this repo never passes `--log-file`, so nothing is affected.
- `pytest -s` no longer echoes the app's INFO lines, since the root keeps pytest's level. Tests
  only.
- Each app build still starts one Litestar queue-listener thread that is never stopped (the
  `queue_listener` handler is defined though nothing uses it). Pre-existing on base, unchanged
  here, harmless at the suite's size; stopping them would reach a second Litestar internal.

## 6. Verification strategy

`spec/test-app-logging-capsys/verify/gate.sh`, two modes, base from `GATE_BASE` or
`merge-base HEAD origin/main`:
- `p1`: ruff; `src/` untouched; `conftest.py` names and patches `litestar.app.LoggingConfig`;
  `tests/test_bucket.py` then `tests/test_isolation.py`, junit failures and errors 0.
- `p2`: ruff, `src/`, the name; no workaround object in `tests/` outside `conftest.py` and
  `test_isolation.py`; the `AGENTS.md` line; the full suite, junit failures and errors 0 (junit's
  `tests=` counts subtests too, so it reads above pytest's 1,108 collected).

Dry-run: `p1` on base fails at the name check, the isolation tests run there fail 4 of 6, and
the R5 grep finds base's five workaround lines; `p1` passes on the P1-only tree and `p2` on the
prototype. Mutants: no `loggers` field, a name Litestar doesn't build from, a missing name, and
base's `conftest.py` each turn the isolation tests red. The browser smoke starts Cairn as its own process and loads
no `conftest.py`; P2 runs it once under the foreman's smoke lock, as the profile's `verify` asks.

No gate sees: whether the fixtures read at a glance (ruling Q1, condition 2). P1's body asks the
reviewer to read them.
