---
status: adopted:smoke-serve-teardown
kind: test
appetite: small
lane: public
---

# A smoke step's server that is slow to stop shouldn't hide the step's own result

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

`tests/browser/step10.py` → `serve` stops `cairn serve` with `terminate()` and then
`wait(timeout=10)` in a `finally`. If the server takes longer than 10 s to exit, `TimeoutExpired`
is raised from the `finally`. That replaces whatever the step itself raised, and turns a step
that passed into a failure. CI saw this once, on the `list-region-refresh` PR (#25): step 10 ran
its checks, then failed with "`cairn serve` … timed out after 10 seconds". The rerun passed, and
so did two local full smokes.

## Why it was deferred

Seen once in about ten CI runs, at the end of `list-region-refresh`; the helper is older than
that cycle, and its fix is outside the cycle's GOAL.

## Outcome / vision

- A server that doesn't stop in time is killed, and that is logged. It doesn't change the step's
  result.
- A step's own error is always the one reported.
- If slow shutdowns keep happening, the log shows what the server was still doing: open
  connections, or the MCP session manager.

## Notes

- That PR added gzip compression. It's not known whether the two are related; the server's log
  at shutdown would say.
- `serve` is the one helper that starts a server this way; the full smoke and every step module
  go through it.
