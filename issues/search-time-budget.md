---
status: unshaped
kind: feature
appetite: small
lane: public
---

# A time budget for every search

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

Search is held to 200 ms on a database of 25,000 tasks with notes and 100,000 comments
(`spec/search/` R9), and some queries of common words still take longer. Review 5 found four
two-token phrases of the bench's commonest words, each ending in a common one-letter token:

    wéjo.w wéjo.f wéjo.l fegefa.w

That is eight tokens, and no word is a prefix of another. On the bench's harness, 20 runs, the
searcher who sees nothing (every project private) takes 209.1 ms max grouped (p50 206.7), and
164.8 ms for one page of tasks. The same phrases in other orders, with other common letters or in
upper case, take 201.6 to 205.6 ms. The time goes to the task kind: it runs six tier statements
(R5's order), and for a searcher who sees nothing each one scans every row its words match.

Each review has found a new slowest shape. Review 3 found a long MCP query (0.8 s) and eight
words of many tokens (1.3 s), fixed by a token cap. Review 4 found chains of prefixes (215 ms),
fixed by writing each tier's clause from only the words it needs. Review 5 found this one, which
neither fix reaches; it took 204 to 209 ms before review 4's fix too. Shape by shape, the bound
holds only for the shapes someone has thought to time.

## Why it was deferred

The maintainer ruled on 2026-12-02 to ship search without chasing this shape (`spec/search/`
GOAL Q14 (b)). Every bench row and every other shape reviews 1 to 5 timed is under 200 ms; this
phrase family tops out at about 209 ms. A budget makes the bound hold for every query, where one
more fix would cover one more shape.

## Outcome / vision

A search has a time budget below R9's bound. A search that runs past it stops its remaining work
and answers with what it has found, marked incomplete, so no search takes longer than the bound,
whatever its words. A searcher who gets an incomplete answer is told so and can narrow the query.

## Sketch of the acceptance criteria

- WITH the bench's database, a search of any shape answers in under 200 ms, the phrases above
  included.
- WHEN a search runs past its budget, THEN it stops, answers the results it has in R5's order,
  and says the answer is incomplete; it never errors and never answers a result out of order.
- An incomplete answer is marked through `GET /api/v1/search`, grouped and for one kind, and
  through the MCP tool, and `docs/api.md` and `docs/mcp.md` say how.
- A search that finishes inside its budget answers exactly as it does today.

## Notes

- Found by: `search` review cycle 5 (`spec/search/REVIEW.md`, J1); ruled as GOAL Q14 (b). Its
  evidence is in that worktree's gitignored `.local/review5/evidence/` (`shapes-screen2.log`,
  `shapes-full.log`, `shapes-on-9fb68f4.log`).
- **Stopping a statement.** SQLite can stop a running statement two ways: a progress handler
  (`Connection.set_progress_handler`, called every N virtual-machine steps, which aborts the
  statement when it returns true) checking a deadline, or `Connection.interrupt()` from a timer
  thread. Either raises `sqlite3.OperationalError: interrupted`, which the search catches and
  turns into a cut-short answer. The handler is per connection: set it for the search and clear
  it after, since the pool's connections serve other reads. A search reads one snapshot;
  stopping early must leave the read transaction closed cleanly.
- **Per tier.** `cairn.db.search.find` runs a kind's tiers in order. The cut-off lands between
  or inside a tier: the rows found so far are kept, and the tiers not reached are skipped. A
  deadline for the whole search (all five kinds, grouped) rather than per kind keeps the bound
  simple; giving each kind a share is an option for the plan.
- **Marking a cut-short answer.** Grouped (R5), each kind's group gains a flag (say
  `incomplete: true`) beside `more`; the cut kind's `more` can't be trusted and the kinds not
  reached answer empty and incomplete. Paged by kind (R10), a page that stops early still carries
  a cursor from its last row, so the next page resumes where it stopped; the page says it is
  incomplete. The MCP tool returns the same fields, and its description says what they mean
  (R11).
- **The bench.** `tests/bench/search.py` gains J1's shape as a row the budget must hold. It
  isn't added with search: until the budget exists that row is over 200 ms by design, and it
  would fail the gate. The bench should also report which rows were cut short, so a budget
  that cuts every common query is visible.
- Related: `issues/search-timing.md` (time that grows with hidden matches) is a different
  question; a budget caps that time too, but doesn't make it independent of hidden matches.
