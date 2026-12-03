# Review: mcp-limit-literal-coverage

The foreman upholds the plan's choice to skip the adversarial design review (PLAN §4); it is not
a finding.

## Cycle 1 — blind, at 0b5c959 (2026-12-02)

One fresh reviewer, from GOAL, the rubric (without Verdict & loop) and the spec-excluded diff.

**Verdict: approved after a LOW-only spot fix (cycle 2).**

| ID | Grade | Reach | Where | Finding |
|---|---|---|---|---|
| F1 | LOW, CONFIRMED | maintainers | `tests/test_form_limits.py:7-9` | The module docstring still said `/mcp`'s numbers were not yet pinned; this diff pins them. A same-commit obligation (§ Conventions). |

**Requirements.** R1–R5 met, each by a test that ran:
- R1: `test_twenty_wrong_keys_at_mcp_stop_that_address_only` — twenty 401s with the body, then
  429 even with the right key at that address, 200 from a second real address.
- R2: `test_right_keys_at_mcp_cost_nothing` — twenty-five right keys and twenty-five right
  exchanges cost nothing; the address stops after exactly twenty misses.
- R3: `test_mcp_stop_holds_through_five_minutes_and_lifts_just_after` — stopped at 300 s,
  heard at 300.001 s.
- R4: `WRONG_TRIES = 20`, `WINDOW = 300`. No test reads `limits.MCP` or calls `reset()`.
- R5: no `src/` change. The reviewer's two plants (key-id keying, a 600 s window) are red. The
  builder's eight plants are all red.

**The two questions.**
- No coverage was lost. Every assertion of the removed `test_mcp.py` tests has the same or a
  stronger counterpart, and the burst test moved almost verbatim.
- The literals match `docs/mcp.md` 22–25 word for word ("twenty", "within five minutes",
  "per address", "only wrong keys count", "the right key … waits too") and `limits.py:79`.

**Gates.** ruff and the format check are clean. pytest: `tests="4965" failures="0"
errors="0" skipped="1"`; the skip is `systemd-analyze`, which runs on CI's Linux runner.

## Cycle 2 — foreman ruling and spot fix (2026-12-02)

F1 took code-review Step 6's LOW-only spot-fix route. R1 rewords the docstring: both limits are
pinned in `test_token_limits.py`. The file's tests pass. Verdict: approved.
