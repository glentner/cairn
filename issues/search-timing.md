---
status: unshaped
kind: feature
appetite: big
lane: public
---

# Search time that doesn't grow with hidden matches

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

Search applies visibility as it reads the index (`spec/search/` Q6 (a)), so a word that matches
many rows the searcher can't see takes longer to answer. Review 1 measured, in process:

| Hidden matches of the word | Time |
|---|---|
| none | 1.05 ms |
| 1 to 100 | about 1.2 ms (indistinguishable) |
| 1,000 | 2.8 ms |
| 5,000 | 8.9 ms |
| a common word, for a searcher who sees nothing | up to 129 ms |

A patient searcher could tell whether a word appears thousands of times in places they can't
see. They can't learn which places, what the rows say, or how many exactly. The search cycle
ruled that R3's "hint" covers what an answer holds, not how long it takes (its Q11), and that
`docs/api.md` says so.

## Outcome / vision

The maintainer decides whether this matters for Cairn's teams. If it does, search time no longer
depends on how much hidden text matches. Two ways to get there:

- **An index kept per visibility scope.** The design changes, and every privacy change means a
  reindex.
- **A floor or padding on every answer's time.** Cheap, but a blunt instrument.

## Notes

- Found by: `search` review cycle 1 (`spec/search/REVIEW.md`, finding 2; `.local/review1/`
  `probe_timing.py` reproduces it).
- Related: `spec/search/` Q6 and Q11. A lab lever in PLAN § 5 (`TASK_VISIBLE` as
  `IN (VISIBLE_PROJECT_IDS)`) cut the worst case by about 15% but doesn't remove the slope.
