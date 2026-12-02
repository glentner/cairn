# Research digest — search

Four briefs, run in parallel against the GOAL at `788ac6f`, each read-only with probes in a
throwaway lab. This page is the set of decisions `PLAN.md` builds on; where two briefs
disagreed, the resolution is stated once here.

| Brief | Topic |
|---|---|
| [01](01-fts5-index.md) | The FTS5 index: tokenizer, query building, prefix indexes, content option, triggers, backfill, backups, availability, excerpts |
| [02](02-write-paths.md) | Every write that changes searched words or a query-time filter; triggers against them; the cost to a task save; the R6/R7 tests |
| [03](03-visibility-query-speed.md) | Visibility at query time with no hint; ranking that keysets; the 200 ms bound measured on the R9 database |
| [04](04-api-mcp-shape.md) | `GET /api/v1/search` and the MCP `search` tool: shape, paging, the 400s, docs, tests |

## Decisions

1. **Index.** One external-content FTS5 table per kind, rowid = the entity's id:
   `task_fts(title, notes)`, `project_fts(name)`, `user_fts(display_name, username, email)`,
   `team_fts(name, description)`, `comment_fts(body)`. Tokenizer
   `unicode61 remove_diacritics 2`, no extra token characters (the default separators already
   make `lovelace` a word start of `ada.lovelace` and `example` of `ada@example.org`) (01 § 1).
2. **Prefix index `'1 2'`.** 01 recommended `'1'`, 03 `'1 2'`. 03 measured the whole design
   (streaming tiers, visibility, hydration) and found `'1 2'` the smallest index that makes a
   one- and two-letter query free; 01 measured sorted queries, where the difference is smaller.
   Take `'1 2'`: a palette's first keystrokes are one and two letters. Cost: about 31 MB of index
   at R9 size (+17 MB over none), and a text save between 01's no-prefix and `'1 2 3'` figures.
3. **Kept current by triggers** in the migration: `AFTER INSERT`, `AFTER DELETE`, and
   `AFTER UPDATE OF <searched columns> … WHEN old.x IS NOT new.x OR …` doing `'delete'` with
   `old.*` then an insert of `new.*`. Every write of a searched column goes through `cairn.db.*`
   and a plain row statement; nothing REPLACEs or rebuilds these tables, and nothing hard-deletes
   them (02 § 1). The `WHEN` keeps `projects.update` and `teams.update`, which always re-SET
   their text, from touching the index (02 § 3). `migrate._statements` splits trigger bodies
   correctly (01 § 5, 02 § 3).
4. **Backfill** with `INSERT INTO x(x) VALUES ('rebuild')` per table, in the migration, after
   `migrate.py`'s automatic backup: about 1 s at R9 size (01 § 6).
5. **Everything else is a filter at query time** on base-table columns: `task.deleted_at`,
   `comment.deleted_at`, `user.disabled`, `project.archived_at`, `task.completed_at`, the homes
   and the projects' visibility. A subtask has its own homes (copied and kept in step) and its own
   `deleted_at`, so `TASK_VISIBLE` and `t.deleted_at IS NULL` apply to it directly (02 § 2).
6. **Query building.** Split on whitespace; scrub NUL and lone surrogates; drop words with no
   letter or digit; each word `"…"*` with `"` doubled; nothing left → the blank answer, no SQL.
   Fuzzed: no input errors (01 § 2).
7. **Visibility inside the statement that applies the LIMIT,** so results, `more` and `next`
   count only what the searcher can see; a hidden-only query answers byte-for-byte like a
   no-match (03 § 1). Comments: `TASK_VISIBLE` over the joined task, plus both `deleted_at`
   filters; no new fragment. People: a non-admin's MATCH is wrapped
   `{display_name username} : (…)`; no `bm25` anywhere (its score leaks the email's length,
   03 § 1).
8. **Ranking:** tiers, then newest first (`id DESC`), each tier its own statement that streams
   FTS rowids in descending order and stops at LIMIT + 1 (03 § 2). A tier's "title match" is
   *any* query word in the title (a stricter "every word" would leave a mixed title-and-notes
   match behind a notes-only one under one reading of R5; see PLAN § 2).
9. **Excerpts in Python,** from the base-table text the streaming statement already fetched,
   over the returned page only. 01 found `snippet()` in a sorted query costs 278 ms and returns
   raw Markdown that needs cleaning anyway; 03 found it free inside the streaming statement. Both
   agree a second excerpt query is a trap (330–840 ms). Python wins on one count: it has to strip
   Markdown and keep a non-admin's excerpt off the email regardless.
10. **`TASK_VISIBLE` is not rewritten.** 03 measured the `IN (VISIBLE_PROJECT_IDS)` form halving
    the worst case (103 → 52 ms, a searcher who can see nothing on an all-private database) and
    recommended it. It is a human-gate file, today's fragment already meets R9 on this host, and
    the common case is about 1 ms. Kept as a measured lever in PLAN § 5, not applied.
11. **The API.** `src/cairn/web/api/search.py` (`search_for`, `ROUTES`), msgspec Structs tagged
    by `kind` (tag first), group keys `tasks`, `projects`, `people`, `teams`, `comments` always
    present; single kind `{results, next}`. Bad `kind`, `limit` and `cursor` raise `Invalid`
    with the parameter first, so both doors say the same sentence. `q` missing = blank (04).
12. **The cursor:** unpadded base64url of JSON `[1, kind, qkey, tier, id]`, `qkey` a short hash
    of the folded words; unsigned (a forged one only moves the start, and every page is filtered
    again). Stale = malformed, another kind, another query, a tier out of range for this
    searcher, or sent without `kind` → 400 naming `cursor` (03 § 2, 04 § 4).
13. **The MCP tool** returns `msgspec.to_builtins` of the same Struct the route returns; FastMCP
    passes a dict through as `structuredContent` unchanged, so the two doors are equal by
    construction and a test compares them (04 § 5).
14. **R9 runs as a bench,** `uv run python -m tests.bench.search`, outside pytest (a 2–3 s build
    and wall-clock asserts don't belong in every test run), run by the last phase's gate.
    pytest keeps cheap plan-shape checks (no temp B-tree in the streaming statements) (03 § 4).

## Tripwires the briefs found

- `PRAGMA quick_check` and `integrity_check` both pass an FTS index out of step with its
  content; only `INSERT INTO x(x, rank) VALUES ('integrity-check', 1)` catches it (01 § 4,
  02 § 5). The suite runs it after every test that made a database.
- `tests/test_foundation.py::test_pragmas_and_schema` asserts every table is STRICT; FTS5's
  virtual and shadow tables are not (01 § 5, 02 § 5).
- `tests/test_field_activity.py`'s upgrade test migrates to the latest version and expects only
  `006`; it must pin itself to the migrations through `006`.
- The container's SQLite (Debian's 3.46) is built with FTS5 per its packaging, unproven here; CI's
  *Container image* job runs every migration on an empty volume and is the first proof (01 § 8).
- Keep to FTS5 features in 3.46 (no `locale=`, no `tokendata`): tests run on 3.53.

## Questions raised

- **A person's `url`.** R10 says every result carries "its web link"; a person has no page until
  `search-palette` lands. No option meets R10's letter (04 § 3). Carried in PLAN § 5 as a question
  with a recommendation (`null`, documented), not as a deviation row.
