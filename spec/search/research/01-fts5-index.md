# Research 01 — the FTS5 index and its migration

Probes ran on CPython 3.14.6 with SQLite 3.53.1 (uv's build, which CI's test jobs also use), on a
laptop, against a generated R9 database: 25,000 tasks (notes ~0.9 KB of Markdown each), 100,000
comments (~0.3 KB), 300 projects, 200 people, 50 teams; 61 MiB before the index. Timings are
medians; a server may be 2–3x slower.

## Decisions

| # | Decision | Evidence |
|---|---|---|
| D1 | `tokenize = 'unicode61 remove_diacritics 2'`, no `tokenchars`/`separators` | §1 |
| D2 | Query = whitespace-split words, each `"…"*` with `"` doubled, joined by spaces; NUL and lone surrogates scrubbed; words with no letter or digit dropped; nothing left → blank answer, no SQL | §2 |
| D3 | `prefix = '1'` | §3 |
| D4 | External content (`content = '<table>', content_rowid = 'id'`), one FTS table per kind: `task_fts(title, notes)`, `comment_fts(body)`, `user_fts(display_name, username, email)`, `project_fts(name)`, `team_fts(name, description)`; rowid = the entity's id | §4 |
| D5 | SQL triggers in the migration (insert, `UPDATE OF` the searched columns with a `WHEN … IS NOT …` guard, delete), not Python maintenance | §5 |
| D6 | Backfill with `INSERT INTO x(x) VALUES ('rebuild')` per table, in the migration | §6 |
| D7 | Excerpts computed in Python for the returned page only; never `snippet()` in a sorted query | §9 |

## 1. Tokenizer (probed with `fts5vocab`)

- `Résumé`→`resume`, `ÉCOLE`/`école`→`ecole`, `naïve façade`→`naive facade`, `İstanbul`→`istanbul`,
  `ǘ`→`u`. Query `resume`, `RÉSU`, `ecole` and decomposed (NFD) input all match. R2 holds.
- Separators: everything but letters, digits (and some marks/private-use). `don't`→`don t`,
  `co-op`→`co op`, `snake_case`→`snake case`, `ada.lovelace`→`ada lovelace`,
  `ada@example.org`→`ada example org`, `v2.1`→`v2 1`, `2026-12-01`→`2026 12 01`, emoji dropped,
  `c++`/`c#`→`c`. So `lovelace`, `example`, `org` and `12` are word starts — the default
  separators already give R2 for usernames and emails; adding tokenchars (`.`, `@`, `_`) would
  *break* `lovelace` finding `ada.lovelace`. Keep the default.
- Known limits (acceptable, note in `docs/api.md`): diacritics are folded for Latin only — Greek
  `σίσυφος` keeps its accent so `σισ` misses; `ß` doesn't fold to `ss`; CJK runs aren't segmented
  (`東京タワー` is one token: `東京` finds it, `タワー` doesn't). Markdown syntax is separators, so
  `**bold**` indexes as `bold`, but link URLs are indexed (`example.org` in a link is findable).

## 2. Turning input into a MATCH (R2, R8)

```python
def match(text: str) -> str | None:
    text = text.replace("\x00", " ").encode("utf-8", "replace").decode()
    words = [w for w in text.split() if any(ch.isalnum() for ch in w)]
    return " ".join('"' + w.replace('"', '""') + '"*' for w in words) or None
```

- Fuzzed 200k random strings over `"*-:^()[]{}+.,@#…`, `AND/OR/NOT/NEAR`, `NEAR(`, tabs, NBSP:
  zero errors. `NOT`, `and or near`, `col:value`, `{title}:bud`, `^start`, `"hi"`, `(c)` are all
  searched as text (`"NOT"*` finds "notes").
- Two inputs *do* fail without the scrub: a NUL (`unterminated string` from FTS5) and a lone
  surrogate (`UnicodeEncodeError` in the driver; reachable through JSON `"\ud800"` on the MCP).
  With the scrub, 100k random full-Unicode strings: zero errors.
- An empty MATCH string is a syntax error, so a blank or punctuation-only query must return
  before SQL. A punctuation-only word becomes an empty phrase, which FTS5 ignores inside an AND
  (`budget @` = `budget`) and which alone matches nothing — dropping it is tidiness, not safety.
  `isalnum` and unicode61 disagree on ~53k code points (mostly unassigned, private-use, symbols,
  combining marks); harmless for the same reason.
- Quoting a word lets SQLite tokenize it with the index's own tokenizer, so query and index can't
  drift. A word holding a separator becomes a phrase whose last token is a prefix: `ada.lov` finds
  "ada.lovelace", `co-op` finds "co-op" (not "coop"), `ada@ex` finds the email. Edge: `a.lov`
  misses "ada.lovelace" (only the last token is a prefix). Accept; it reads as "these words in
  this order".
- Splitting on whitespace uses `str.split()`, which splits NBSP and U+3000 too (probed).

## 3. Prefix indexes

Index size (task_fts + comment_fts), backfill time, and FTS-only time for the worst queries:

| `prefix` | index MiB | DB MiB | backfill | `b` comments | `b r` comments | `b r` tasks |
|---|---|---|---|---|---|---|
| none | 26.8 | 87.5 | 0.9 s | 50 ms | 63 ms | 40 ms |
| `'1'` | 38.7 | 99.4 | 1.2 s | 24 ms | 22 ms | — |
| `'1 2'` | 55.5 | 116.2 | 1.7 s | 25 ms | 23 ms | — |
| `'1 2 3'` | 78.4 | 139.2 | 2.5 s | 25 ms | 22 ms | 7 ms |

Three-letter and longer prefixes are already ~1 ms (`bud`: 3.5k tasks, 1.1 ms). One-letter
prefixes over 100k comments are the only expensive case and `'1'` takes most of the gain; `'2'`
buys a few ms (`ma ba` 18→9 ms) for +17 MiB. Joined to `comment`/`task` with a deleted filter,
ORDER BY and LIMIT 6, a one-letter query is ~40–50 ms for comments and ~5 ms for tasks with
`'1'` (≤ 84 ms / 42 ms with none) — inside R9 either way here, so `'1'` is margin for slower
hardware and the visibility joins, at +12 MiB per R9-sized DB (backups grow with it). The option
can't be altered later: changing it is a new migration that drops and rebuilds the index (~1–2 s).

## 4. Content option, and one table per kind

- **External content (recommended).** No second copy of the text; `rebuild` backfills and repairs;
  `integrity-check` with `rank = 1` compares the index against the content table (§7);
  `snippet()`/`highlight()` work. Pitfall: a `'delete'` must pass the values that were indexed. In
  an AFTER UPDATE/DELETE trigger `old.*` is exactly that, so the pitfall bites only if a write
  reaches the table without the trigger. Probed: a `'delete'` with wrong old values leaves the
  task still found by its stale words, and `PRAGMA quick_check` *and* `PRAGMA integrity_check`
  both still say `ok`; only `INSERT INTO task_fts(task_fts, rank) VALUES ('integrity-check', 1)`
  reports `database disk image is malformed`. `rebuild` repairs it.
- **Contentless** (`content = ''`, `contentless_delete = 1`): no old-values pitfall, but no
  `rebuild` ("may not be used with a contentless fts5 table"), no content check, `snippet()` and
  columns read NULL. **Regular**: a full second copy of every note and comment (~55 MB at R9).
- **Email:** index it in `user_fts`; a non-admin's MATCH is wrapped
  `{display_name username} : (<match>)` (probed: `ada` then finds only the person whose name or
  username starts so, not `ada@engine.org`; all words still required across the two columns). An
  admin's is unfiltered. Never take a person's excerpt from `snippet(user_fts, -1, …)`: unfiltered
  it picked the email column.
- **Per kind, not shared:** external content needs one content table per FTS table; columns
  differ per kind; rowid is the entity id with no mapping; column filters and per-kind LIMITs
  stay simple. A shared table would need synthetic rowids, a `kind` column and contentless storage.
- A title-or-name match (R5) is `{title} : (<match>)` against the same table (query side's call).

## 5. Triggers, the migration splitter, schema conventions

- `migrate._statements` (verbatim copy) split a 5-table, 8-trigger, 5-rebuild migration into
  exactly 18 statements, with `;` inside trigger bodies, a `-- … ; 'a;b'` comment and a
  multi-statement `BEGIN … END;` — `sqlite3.complete_statement` treats a trigger as one statement.
- Triggers per kind: `AFTER INSERT`; `AFTER UPDATE OF <searched cols> … WHEN old.c IS NOT new.c
  OR …` doing `'delete'` with `old.*` then insert of `new.*`; `AFTER DELETE` doing `'delete'`.
  Nothing hard-deletes a searched row today (grep), but the delete triggers are cheap insurance.
  `UPDATE OF` keeps unrelated writes free: completing a task costs the same with or without the
  index (0.009 vs 0.010 ms).
- Write cost (BEGIN IMMEDIATE…COMMIT, WAL, synchronous NORMAL), 400 tasks: title or notes change
  +0.06 ms median / 0.34 ms p95 with no prefix index, +0.12 / 0.77 ms with `'1 2 3'` (`'1'` lies
  between); comment insert +0.03 ms. `integrity-check` with `rank = 1` passed after every batch.
- Never `INSERT OR REPLACE` a searched table: REPLACE's implicit delete fires delete triggers only
  under `recursive_triggers`, which uv's SQLite compiles on and Debian's doesn't.
- **Deviation row:** virtual tables can't be `STRICT` or declare `INTEGER PRIMARY KEY`
  (`001_initial.sql` header says every table is). Their shadow tables (`*_data`, `*_idx`,
  `*_docsize`, `*_config`) appear in `sqlite_schema` as plain tables. `tests/test_foundation.py`
  `test_pragmas_and_schema` asserts every `type = 'table'` row is STRICT and will fail: filter on
  `pragma_table_list.type = 'table'` (FTS shows as `virtual`/`shadow`). The iterdump-based
  migration tests in `tests/test_attachments.py` and `tests/test_field_activity.py` filter dump
  lines through `_new`; FTS adds `PRAGMA writable_schema` and shadow-table lines — check them.

## 6. Backfill (R7)

All five `rebuild`s plus DDL in one `db.write()` transaction: 0.9 s (no prefix) / 1.2 s (`'1'`)
on the R9 database, after `migrate.py`'s automatic pre-migration backup. The WAL grows by about the
index size for that transaction; `journal_size_limit` trims it after.

## 7. Backups and restore (R7)

`VACUUM INTO` copies the virtual table, its four shadow tables and the triggers; `quick_check` on
the copy is `ok`; 25 searches across all five tables answered identically from the copy; the
copy's `integrity-check` (rank 1) passed. `quick_check` does not detect an index that disagrees
with its content (§4), so `backup.check` needn't change, but a test should run
`INSERT INTO x(x, rank) VALUES ('integrity-check', 1)` on every FTS table after exercising each
write door (web, `/api/v1`, MCP, history put-back, trash/restore) — the tripwire for a trigger gap.

## 8. Availability

- Dev/CI tests: SQLite 3.53.1, `ENABLE_FTS5` in `compile_options`.
- Container: `Dockerfile` uses `python:3.14-slim` (Debian 13); its `_sqlite3` links Debian's
  libsqlite3 3.46.1, whose `debian/rules` configures `--enable-fts5`. Not run here (no container
  runtime). CI's **Container image** job starts the image on an empty volume, which runs every
  migration, so a missing FTS5 fails `/healthz` there first. Keep to features ≤ 3.46 (all of the
  above are; avoid 3.47+ `locale=`/`tokendata`), since tests run on 3.53, not on the image's SQLite.
- Optional: a guard in `migrate.py` before the pre-migration backup that tries
  `CREATE VIRTUAL TABLE temp.x USING fts5(a)` and raises a plain "this SQLite lacks FTS5" error.

## 9. Excerpts (R10)

- `snippet(t, col, '', '', '…', n)` on external content returns the raw stored text: Markdown
  syntax and newlines intact (`## Plan\n\nWe met on **Monday** and agreed the [budget](https://ex…`),
  cut mid-construct; it has to be cleaned in Python anyway. With column -1 and a title-only match
  it returns the start of the notes.
- **Trap:** `snippet()` in a query with ORDER BY … LIMIT is computed for every match before the
  sort: one-letter query over comments 278 ms vs 15 ms without; 27 ms if snippet runs only on the
  six ids chosen in a subquery.
- Recommend one Python helper over the returned page only: Markdown → plain text (drop
  `#`/list/emphasis/code marks, keep link text, collapse whitespace), find the first query word at
  a word start using the same fold (NFKD, drop combining marks, casefold), cut a window at word
  boundaries with `…`; fall back to the text's start. Its fold can only move the window, never
  change which results match. Titles and names are their own excerpt.
