---
status: unshaped
kind: spike
appetite: small
lane: public
---

# Investigate making the list redraw cheaper, without giving back its simplicity

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

Since `list-region-refresh` (#25), every change to a task answers with the whole list and the
open pane, merged in by a morph. That deleted the out-of-band routing and its class of bugs, at a
cost that grows with the rows drawn: about 2.3 KB of HTML and 0.1 ms of server time per row,
gzipped to about 100 bytes, plus the browser's morph over every row
(`spec/list-region-refresh/MEASURED.md`). A page load pays the same, so nothing is broken; a large
project is where it would show first.

## Why it was deferred

The maintainer took the redraw's cost with gzip at that cycle's plan gate
(`spec/list-region-refresh/GOAL.md`, Q5), and asked on 2026-12-02 for this look at cutting it
later. Nothing is slow today.

## Outcome / vision

A short written finding, with numbers, on which cuts buy the most for the least added concept:
- not drawing rows inside folded sections and lanes (today they're sent and hidden by CSS), at
  the cost of a round trip to unfold;
- trimming the markup repeated on every row (controls, attributes, whitespace), which helps
  loads too;
- anything else the measurements point at.

Each cut is judged against the rule that cycle set: it must not bring back a server that guesses
what the page shows.

## Notes

- A spike: measure and recommend; seeds follow for whatever is worth building.
- `tests/bench/redraw.py` measures a tick at 300 rows, raw and gzipped; start from it.
- Not scheduled before the first multi-site deployment.
