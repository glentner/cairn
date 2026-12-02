# Research 03 — query-time visibility (R3), ranking (R5), the 200 ms bound (R9)

Measured 2026-12-01 on a fast laptop, Python 3.14.6, SQLite 3.53.1 (FTS5 built in), one
process. Lab: the six migrations applied to a fresh file, then 25,000 tasks (15% subtasks
copying their parent's homes, 10% completed, 2% trashed, 8% in someone's Inbox, 1–2 homes),
100,000 comments (2% deleted), 300 projects (55% public, 10% archived) plus 200 Inboxes,
200 people (5 disabled), 50 teams; Zipf-distributed words, a few accented. FTS5 tables as the
leading design, external content, `unicode61 remove_diacritics 2`. Searcher: a non-admin who
owns 3 private projects. "Priv" is the same DB with every other project made private and a
searcher who sees nothing at all: the worst case for query-time visibility.

## 1. R3 — visibility with no hint

Every per-kind statement filters visibility **inside the same statement that applies LIMIT**,
so `more` (`LIMIT n+1`), the page and `next` are computed over visible rows only. A query whose
only matches are hidden then yields `{results: [], more: false}` / `next: null`, byte-identical
to a no-match (verified: a word placed only in hidden tasks, comments and projects answered
exactly like `qqqzzz` in all five groups). Timing differs (0.3 vs 0.2 ms; up to ~50 ms in the
worst case below), which the goal does not require to match.

- **Tasks:** `t.deleted_at IS NULL AND {TASK_VISIBLE}`.
- **Comments:** `c.deleted_at IS NULL AND t.deleted_at IS NULL AND {TASK_VISIBLE}` with
  `JOIN task t ON t.id = c.task_id`. The excerpt is `snippet(comment_fts, 0, …)`, column 0 =
  body only, computed in that same filtered statement, so it can't come from a hidden task's
  comment, and nothing from a task's notes reaches a comment result.
- **Projects:** `{project_visible('p')}`; the Inbox is private, so only the searcher's own is found.
- **People:** `u.disabled = 0`. Non-admin MATCH is `{display_name username} : (<q>)`. Checked:
  `example` (in every email, no name) finds 0 people for a non-admin, 200 for an admin. No email
  leak paths: (a) match: the column filter keeps email out of row selection; (b) excerpt: take it
  from display name/username explicitly (`snippet(user_fts, 0, …)` or Python), never
  `snippet(…, -1, …)`; (c) ranking: **no `bm25`**. Measured: two rows with identical name and
  username but different email lengths score differently under the column filter
  (−1.18e-6 vs −8.69e-7), so bm25 order leaks email length. The id order recommended below has
  no such channel. The `email` key appears only for an admin (as `people_for`).
- **Teams:** no filter.
- **Homes:** `visibility.visible_homes_of(conn, me, ids)`, one query for the page (≈0.1 ms).
- **Parent.** A subtask's homes are copied from its parent and kept in step (`tasks.create`,
  `add_home`/`remove_home` cascade; both doors refuse home edits on a subtask), so a visible
  subtask's parent is visible in practice. But a subtask trashed with its parent can be restored
  alone (`POST /t/<sub>/restore` doesn't check the parent), leaving a live subtask under a
  trashed parent. Recommend `parent: {id, title}` only when the parent is visible **and** not
  trashed, else `null`, in one join:
  `LEFT JOIN task pt ON pt.id = t.parent_id AND pt.deleted_at IS NULL AND <TASK_VISIBLE on pt>`.
  `null` reads like a top-level task, so it hints nothing. (Today's list queries join
  `parent_title` with no check; harmless while homes mirror, but out of step with this.)
- **Fragment:** add no `COMMENT_VISIBLE`. A comment is visible exactly when its task is, so it
  is `TASK_VISIBLE` over the joined task, and the liveness filters aren't visibility. See § 3
  for the one change worth making to `visibility.py`.

## 2. R5 — ranking that keysets

Tiers, then **`id DESC` (newest first)** as the one stated tie order:

| kind | tiers (ascending) |
|---|---|
| task | 0 title & open · 1 title & completed · 2 notes-only & open · 3 notes-only & completed |
| project | 0 live · 1 archived |
| person | 0 for a non-admin; admin: 0 name/username · 1 email-only |
| team | 0 name · 1 description-only |
| comment | 0 |

"Title match" = every word matches the title: `{title} : (<q>)`. Notes-only =
`(<q>) NOT ({title} : (<q>))`. Run each tier as its own statement that **streams FTS rowids in
descending order** and stops at the LIMIT, filling the rest from the next tier:

```sql
SELECT f.rowid AS id, snippet(task_fts, -1, '', '', '…', 12) AS excerpt
  FROM task_fts f JOIN task t ON t.id = f.rowid
 WHERE task_fts MATCH :tier_q AND f.rowid < :after
   AND t.deleted_at IS NULL AND (t.completed_at IS NOT NULL) = :done AND {TASK_VISIBLE}
 ORDER BY f.rowid DESC LIMIT :remaining
```

Plan: `SCAN f VIRTUAL TABLE … M2<`, PK lookups, **no temp B-tree**. Order by `f.rowid`, not
`t.id`. Small kinds (projects, teams, people) can sort in one statement (tier via
`id IN (SELECT rowid … MATCH :name_q)`, ≤500 rows).

**Cursor:** opaque base64url JSON `{k: kind, h: hash(normalised q), t: tier, id: last id}`.
The next page resumes tier `t` at `rowid < id`, then the later tiers from the top. It holds
only an id the searcher was already shown. 400 `cursor` when it is malformed, `k` ≠ kind,
`h` ≠ this query, or `t` is outside the kind's tiers for this searcher. Keyset pages survive
writes between calls.

**Against `bm25`/`rank`:** `ORDER BY rank LIMIT 6` must score every match: 63–93 ms for `a`
over comments alone, versus 0.0 ms streaming. A float score can't be a stable keyset across
writes, and it leaks email length (§ 1). Recommend tiers + `id DESC`.

**Two traps measured.** (1) Computing excerpts in a second query
`WHERE … MATCH :q AND rowid IN (json_each(:ids))` re-expands the prefix per row:
**330 ms (tasks) / 840 ms (comments) for `a`**. Compute `snippet()` in the streaming statement
itself: it runs only for the rows emitted, 0 ms extra. (2) Writing the visible-task set as
`f.rowid IN (…)` pushes it into FTS (`=M2`) and adds a sort. Keep it on the joined table
(`+t.id IN …`).

## 3. R9 — measurements

Generation (seeded, single process): **2.1–2.8 s** total = schema 0.01 s + rows 1.65 s + FTS
`rebuild` 0.4–1.2 s (depends on `prefix`). DB 51–78 MB.

Prefix-index choice (single-letter queries are the palette's first keystroke, so the most
common query). FTS bytes and `"a"*` over comments, `ORDER BY rowid DESC LIMIT 6`:

| prefix | FTS size | rebuild | `a` comments | grouped `a`, priv worst |
|---|---|---|---|---|
| none | 14.0 MB | 0.42 s | 22 ms (+1.1 s with the excerpt trap) | — |
| `'2 3'` | 32.5 MB | 1.07 s | 16.5 ms | 87 ms |
| `'1 2'` | 31.0 MB | 0.91 s | 0.0 ms | 52 ms |
| `'1 2 3'` | 39.9 MB | 1.22 s | 0.0 ms | 52 ms |

`rev` (3 letters) is as fast on `'1 2'` as on `'1 2 3'` (0.9 vs 0.7 ms grouped). **Recommend
`prefix='1 2'`** to the index owner: the smallest index that makes one letter free.

Full search, recommended design (`'1 2'`, streaming tiers, inline snippets, homes + parent +
comment task/author hydration), p50/max of 15 runs, ms:

| query | grouped (5 kinds, 5+1 each) | task page (50) | comment page (50) | grouped, priv worst |
|---|---|---|---|---|
| `a` | 1.2 / 1.9 | 1.0 / 1.1 | 1.8 / 2.0 | 51.6 / 56.2 |
| `s` | 0.5 / 0.7 | 0.9 / 0.9 | 1.2 / 1.3 | 43.1 / 44.6 |
| `re` | 0.5 / 0.6 | 1.3 / 1.4 | 1.3 / 1.5 | 23.3 / 24.0 |
| `review` | 0.7 / 0.8 | 1.4 / 1.4 | 1.3 / 1.4 | 4.3 / 4.8 |
| `budget review` | 1.1 / 1.3 | 1.7 / 1.9 | 1.4 / 1.7 | 1.7 / 1.8 |
| rare (3 tasks) | 0.3 / 0.5 | 0.2 / 0.2 | 0.0 / 0.0 | 0.3 / 0.3 |
| hidden-only | 0.3 / 0.4 | 0.2 / 0.2 | 0.1 / 0.1 | 0.3 / 0.4 |
| no match | 0.2 / 0.3 | 0.1 / 0.1 | 0.0 / 0.0 | 0.2 / 0.2 |

Page 2 via the cursor: ≤1.5 ms (≤5.5 ms on priv). Streaming makes the common case ≈1 ms. The
cost is in the **worst case**: matches that are all hidden are filtered one by one, 0.3–0.8 µs
per row. Where that time goes, `a` over comments on priv: FTS 1.8 ms, +comment 6.9, +task 27.7,
+`TASK_VISIBLE` 72 ms, while `TASK_VISIBLE` rewritten with `VISIBLE_PROJECT_IDS` takes 27 ms:

```sql
EXISTS (SELECT 1 FROM task_home vh WHERE vh.task_id = t.id AND vh.project_id IN (VISIBLE_PROJECT_IDS))
```

It means the same thing (homes in a visible project), and SQLite builds the IN list once per
statement (`LIST SUBQUERY`); it needs no `MATERIALIZED`. Grouped worst case: today's
`TASK_VISIBLE` 103 ms (`'1 2 3'`) / 142 ms (`'2 3'`); the IN form 52 / 87 ms. Building the
whole visible-live-task set up front (`c.task_id IN (…)`) costs a fixed ~8 ms per statement,
which is worse for normal searchers: rejected. **Recommend rewriting `TASK_VISIBLE` itself in
`visibility.py` to the IN form**: one rule in one place, every caller gains. It is a
human-gate path: keep `tests/test_teams.py`'s plan check green and add an equivalence test
(old vs new fragment, same ids, over a mixed fixture). If the gate declines, the search still
meets R9 on this host with today's fragment (103 ms), with less margin on CI.

**Threshold:** assert the contract itself, **max < 200 ms** over 5 runs per query, for both
searchers (normal and priv-worst) and both shapes (grouped, single-kind page). Worst here is
56 ms, a ~3.5× margin for a slower runner (shared CI runners run 2–3× slower on SQLite-bound
work). Also print p50s so drift shows before it trips.

## 4. Where the benchmark runs

Recommend a **separate module, `uv run python -m tests.bench.search`**, on the precedent of
`tests.browser.smoke`, run by the gate and as its own CI step (≈2.5 s to build + ≈2 s to run
the matrix). Not in pytest: a session fixture adds ~2.5 s (~8%) to every `pytest` run, and
wall-clock asserts flake when the suite shares a busy runner. Keep in pytest the cheap
**shape** checks that guard the speed: on a tiny DB, `EXPLAIN QUERY PLAN` of each streaming
statement shows the FTS scan in rowid order and no `TEMP B-TREE FOR ORDER BY` (as
`test_teams.py` does for the team page). Build the generator's vocabulary in code from seeded
syllables, not `/usr/share/dict/words` (absent on CI's Ubuntu image), and build the FTS tables
with the real migration so the bench measures the shipped index.
