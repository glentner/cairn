---
status: adopted:test-app-logging-capsys
kind: test
appetite: small
lane: public
---

# An app built under capsys leaves later tests logging into a closed stream

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

Each `create_app` call makes Litestar re-run its logging config, which binds the root handler to
whatever stderr it finds. An app started under pytest's `capsys` leaves the root handler pointing
at a closed stream for every later test, and the same config drops `caplog`'s handler. Calling
`cairn.cli.main` in-process does the same through its `logging.basicConfig`, and also leaves
cmdkit's `Application.exceptions` changed. Only the full suite shows it, depending on test order.

## Why it was deferred

Found while building `object-storage` (#24), 2026-12-02. Its tests work around it locally
(`tests/test_bucket.py`: `cairn` stubs `basicConfig` and copies `Application.exceptions`; the
tests that start the app avoid `capsys` or re-attach `caplog`'s handler). A shared fixture is
outside that cycle's GOAL.

## Outcome / vision

A shared fixture restores logging and cmdkit's globals after any test that builds the app or runs
the CLI in-process, so no test needs its own workaround.

## Sketch of the acceptance criteria

- **R1** — After any test that builds the app or runs the CLI in-process, the root logger's
  handlers and `Application.exceptions` SHALL be as they were before it.
- **R2** — `tests/test_bucket.py`'s local workarounds SHALL go, and the suite SHALL pass in any
  order.
