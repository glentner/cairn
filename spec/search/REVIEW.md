# REVIEW — Search everything: the index, `/api/v1` and the MCP

> Adversarial QA by `code-review`, run in an isolated, clean context (a subagent), graded against
> [`GOAL.md`](GOAL.md) and `AGENTS.md` § Invariants only. Every finding cites an executed command.

- **Reviewed commit:** ad63102  ·  **Base:** main (c19c1ce)  ·  **Date:** 2026-12-02
- **Verdict:** changes-requested
- **Cycle:** 1 of ≤3

## Verification run

The evidence is in the worktree's gitignored `.local/review1/`.

- **Gate:** green. ruff passes, and pytest runs 792 tests with no failures in 120.6 s. The smoke
  passes all 13 steps.
- **Leakage drive:** a real server on its own port, five invented people with different rights,
  `/api/v1` and the MCP over HTTP. **362 pass, 0 fail.** Hidden words, every kind paged at limit 1,
  foreign cursors and admin cursors all answer byte for byte like a missing match.
- **Index upkeep:** every write path holds the index in step, and the FTS5 integrity check passes on
  all five indexes. A populated version-7 database is searchable as soon as it's upgraded.
  `cairn restore` and the automatic backup answer alike.
- **Hostile input:** 31 raw queries, and none is a 5xx.
- **R9:** the bench's worst max is 147.8 ms, under 200 ms.
- **Mutants:** 68, with 59 killed. The survivors are F1, F3, F4 and the two low items.

## Requirement → evidence

| R-ID | Status |
|------|--------|
| R1, R5–R8, R10, R11 | ✅ |
| R2 | ❌ F1 (resolved by Q10, boundary unpinned), F4 |
| R3 | ✅ for what an answer holds; timing ruled in Q11 |
| R4 | ✅, one guard untested: F3 |
| R9 | ✅ on this machine; no CI gate (ruled at plan) |

## Findings

### [MEDIUM/CONFIRMED] F1: a long query drops words past the eighth, against R2 as written

- **Where:** `src/cairn/db/search.py:39-40,73`, and `tests/test_search.py:245`.
- **Failure scenario:** a 9-word query whose 9th word matches nothing still returns results. So
  does a word longer than 64 characters.
- **Ruling:** the foreman ruled the cap in as GOAL **Q10**, under the maintainer's prior
  authorization.
- **What is still open:** the boundary isn't pinned. The mutant `WORDS_MAX = 7` survives.
- **Routing (the class):** the cap Q10 states is exact.
  - Pin that the eighth word still filters and the ninth doesn't.
  - Pin that a word's 64th character still counts and its 65th doesn't.
  - Name the test after Q10's behaviour, not after "keeps to its first words" alone.

### [MEDIUM/CONFIRMED] F2: time grows with hidden matches

- **Where:** `src/cairn/db/search.py:124-165`. Visibility is applied per matched row.
- **Ruling:** GOAL **Q11** puts timing outside R3's "hint", because it is inherent to Q6 (a).
- **Follow-up:** `issues/search-timing.md` leaves the decision with the maintainer. No change in
  this cycle.

### [MEDIUM/CONFIRMED] F3: the guard that keeps an email out of a non-admin's excerpt is untested

- **Where:** `src/cairn/web/api/search.py:231`.
- **Failure scenario:** the mutant `email-excerpt-to-all` survives. It is reachable: 21 code points
  that Python counts as alphanumeric are separators to SQLite's unicode61 (U+19B0, for example).
  So a display name like "Boᦰrch" matches `rch`, and the mutant then shows that person's email to
  a non-admin.
- **Routing (the class):** a non-admin's results never carry an email, whichever field matched.
  Pin it with such a name, using the reviewer's `probe_email_excerpt.py`.

### [MEDIUM/CONFIRMED] F4: accent folding is pinned for tasks only

- **Where:** the tokenizers in `src/cairn/db/migrations/008_search.sql`. The code is right.
- **Failure scenario:** with `remove_diacritics 0`, the comment, project, user and team mutants
  survive.
- **Routing (the class):** every kind folds accents (R2). Pin "cafe" finding "Café" for each of the
  five kinds.

### [CRITICAL/CONFIRMED by the rubric] F5: a real person's name in tests, docs and a migration comment

- **Where:** a real person's name, used as a username:
  - `tests/test_search.py:49,57,218,234,547-548`;
  - `docs/api.md:156-158`;
  - the `008_search.sql:14` comment.
- **Why it matters:** § Invariants 9 says "made-up people only". The risk is nil, but the rubric
  grades it critical.
- **Routing:** rename it to an invented person everywhere. The class is any real person's name in
  the diff, so grep the whole diff for others.

### Low, routed with this round

- **`_snapshot` is untested** (`api/search.py:134-144`). Inject a write between two tiers' reads, and
  pin that no task is listed twice.
- **An empty `kind=` reading as none is untested,** though `docs/api.md` states it. Pin it.

### Noted, not routed

- **Save cost of keeping the index,** reported for the maintainer (Q6):

  | Save | Median, µs | p95, µs |
  |---|---|---|
  | title | 20 → 144 | 24 → 517 |
  | notes | 19 → 103 | 23 → 443 |
  | completion | unchanged | |

- **High-blast-radius list:** consider adding `src/cairn/db/search.py`, since it applies
  visibility. That's a profile question for later.

## Human-gate triggers

This touches high-blast-radius paths (`migrate`, the migrations, restore, `web/mcp.py`). The
maintainer gave prior authorization for this cycle's gates on 2026-12-01, so the foreman judges
them, and anything the maintainer would change becomes a follow-up issue.
