# Review: smoke-serve-teardown

## Cycle 1: foreman-scoped, at a013f36 (2026-12-03)

This change touches only tests: `tests/browser/` and one new suite module, with 0 lines under
`src/`. Its plan carried an adversarial pass (PLAN § 4) and its build ran a fail-once check on
every gate: 4 of 4 mutants of `serve` and 6 of 6 of the focus gate were killed. The foreman
reviewed the diff and re-ran the checks directly, instead of running a blind pass.

**Re-run by the foreman.**
- `tests/test_smoke_serve.py`: 4 passed.
- `verify/focus_reads.py`: ok. It found 8 waiting checks (palette.py 4, step10.py 3,
  redraw.py 1).
- `git grep activeElement -- tests/browser` leaves only the reads that Q1 and Q2 keep:
  - `palette.py:163` `focused()`, now used only behind `assert not`;
  - the `blur()` action at `:347`;
  - `redraw.py`'s before/after pair at `:363` and `:369`.

**Read of the diff.**
- **`step10.serve`:** it still terminates first. It kills only after the grace, and its cleanup
  no longer raises, so the block's own result stands.
- **The kill note:** it goes to stderr after the step's flushed stdout, with the end of
  `serve.log`.
- **The focus checks:** each wait names the same element as the read it replaces. Step 10's menu
  check uses the step's own `menu` locator, the page's only `.topbar__menu`.

**Requirements.** R1–R4 are shown by the stand-in server tests. R5 and R6 are shown by the static
gate and the late-focus drives, which on base fail with CI's own message. R7 holds: the full
smoke passed 21 steps on the build's final tree.

**Deviation accepted.** The suite test takes an OS-assigned port, so a committed test never
holds one of the fixed ports.

**Verdict: approved.**
