# PLAN — Search everything: the index, `/api/v1` and the MCP

> **Status:** Draft for review · **Last updated:** 2026-12-01
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Backing detail is in
> [`research/`](research/). Every design element traces to a GOAL R-ID.

## 1. Summary

A new additive migration, `007_search.sql`, adds one SQLite FTS5 table per kind over the text
search reads, fills them from what is already stored, and keeps them current with triggers on
the base tables, so every write through any door updates the index in its own transaction.
Everything that decides *whether* a row may be shown (visibility, trash, deleted comments,
disabled people, completion, archiving) stays on the base tables and is applied when searching,
inside the same statement that applies the limit, so nothing hidden is ever counted. One
function, `api.search.search_for`, answers `GET /api/v1/search` and the MCP's `search` tool
with the same Structs. Four phases: the index and the grouped search; keeping it current and
upgrades; one kind with paging and the MCP tool; the R9 bench and the full verify.

## 2. Design

### What changes for people

- **A program** calls `GET /api/v1/search?q=bud rev` and gets five groups (tasks, projects,
  people, teams, comments), up to five results each, with whether more exist; or
  `…&kind=task&limit=20` and gets one list that pages with `cursor`.
- **A model** calls the MCP tool `search(query, kind?, limit?, cursor?)` and gets exactly the
  route's JSON.
- **In the browser,** nothing changes: no template, no static file (the palette is
  `issues/search-palette.md`).
- **On upgrade,** the migration fills the index once (about a second at R9 size), after the
  automatic backup `migrate.py` already takes.
- `docs/api.md` gains a Search section, `docs/mcp.md` the tool, `docs/architecture.md` the two
  modules and the index, `AGENTS.md` § Invariants 3 the index's two rules and Commands the bench.

### What changes in the database: `src/cairn/db/migrations/007_search.sql`

Numbered next-free on this base (`fe476d5`). Since this base was cut, `team-field` (PR #10)
landed on `main` as `007_team_field.sql` (`fdcb6e5`), and `list-sort` also adds a `007`; so this
file is `008` (or later) after the foreman's rebase, which only renames it. Tests and gates name
it by its suffix, `_search.sql`, never by number.

```sql
CREATE VIRTUAL TABLE task_fts USING fts5(
    title, notes, content = 'task', content_rowid = 'id',
    tokenize = 'unicode61 remove_diacritics 2', prefix = '1 2');
-- likewise project_fts(name), user_fts(display_name, username, email),
-- team_fts(name, description), comment_fts(body)
```

Per table, three triggers ([research/01](research/01-fts5-index.md) § 5,
[research/02](research/02-write-paths.md) § 3):

```sql
CREATE TRIGGER task_fts_ai AFTER INSERT ON task BEGIN
    INSERT INTO task_fts (rowid, title, notes) VALUES (new.id, new.title, new.notes);
END;
CREATE TRIGGER task_fts_au AFTER UPDATE OF title, notes ON task
    WHEN old.title IS NOT new.title OR old.notes IS NOT new.notes BEGIN
    INSERT INTO task_fts (task_fts, rowid, title, notes)
        VALUES ('delete', old.id, old.title, old.notes);
    INSERT INTO task_fts (rowid, title, notes) VALUES (new.id, new.title, new.notes);
END;
CREATE TRIGGER task_fts_ad AFTER DELETE ON task BEGIN
    INSERT INTO task_fts (task_fts, rowid, title, notes)
        VALUES ('delete', old.id, old.title, old.notes);
END;
```

then `INSERT INTO task_fts (task_fts) VALUES ('rebuild');` for each table (R7). The header
says what the file is, that it is additive (five virtual tables, their shadow tables, fifteen
triggers; no stored row changes), and that FTS5 tables can't be `STRICT` (§ 3's deviation row).

Why triggers ([research/02](research/02-write-paths.md) § 1): every write of a searched column
is a plain row statement in `cairn.db.tasks`, `projects`, `users`, `teams` and `comments`,
reached from the web, `/api/v1`, the MCP, `cairn fixtures` and the history put-back alike. A
trigger runs inside that statement's transaction, so § Invariants 3's one writer holds and no
door can forget. `UPDATE OF` keeps completion, dates, assignment and moves free; the `WHEN`
keeps the re-SET-unchanged writes (`projects.update`, `teams.update`, an unchanged title from the
web form) free too.

Nothing writes the index from Python. The ways to bypass a trigger become rules in
`AGENTS.md` § Invariants 3, written in P1: never `INSERT OR REPLACE` into `task`, `project`,
`user`, `team` or `comment` (`recursive_triggers` is off, so REPLACE's delete fires no trigger);
a migration that rebuilds one of those tables recreates its triggers and `'rebuild'`s its
index; and a searched column or content table is never renamed without a migration that
recreates its index (FTS5's `content=` maps by name).

### What changes in the code

| File | Change |
|---|---|
| `src/cairn/db/migrations/007_search.sql` | new: the index, its triggers and its backfill |
| `src/cairn/db/search.py` | new: words from a query, the MATCH strings, one streaming statement per kind and tier with visibility applied, the excerpt |
| `src/cairn/web/api/search.py` | new: `search_for(conn, me, q, *, kind=None, limit=None, cursor=None)`, the cursor, the shaping, and `ROUTES = [search]` (`GET /search`) |
| `src/cairn/web/api/schemas.py` | `TaskHit`, `ProjectHit`, `PersonHit`, `TeamHit`, `CommentHit` (tagged by `kind`), `TaskRef`, `Group`, `Found`, `Page`, `SearchArgs` |
| `src/cairn/web/api/__init__.py` | joins `search.ROUTES`; its docstring names `search` |
| `src/cairn/web/mcp.py` | the `search` tool; `INSTRUCTIONS` gains search; the docstring names `api.search` |
| `docs/api.md`, `docs/mcp.md`, `docs/architecture.md`, `AGENTS.md` | the route, the tool, the map and the index, the invariant's rules, the bench command |
| `tests/…` | § 6; `tests/bench/search.py` new |

`cairn.db.visibility` is not changed (research digest, decision 10).

### Turning a query into words and a MATCH (R2, R8)

`search.words(q) -> list[str]`: NUL and lone surrogates replaced by spaces, split on whitespace
(`str.split()`), words with no letter or digit dropped. No words → the blank answer before any
SQL (R8). Then, so that a long query can't cost more than R9 allows (the adversarial review
measured one notes tier at 236 ms for a 200-character query of one repeated letter, § 4.1):

- repeated words (compared folded) are kept once, and a word that is the folded prefix of
  another is dropped (`b bud` is `bud`). Under AND these change nothing that matches;
- the first `WORDS_MAX = 8` remaining words are searched, each cut to 64 characters. A query
  longer than that is searched by its first eight words, silently, never refused (R8). This
  narrows R2's "every word" for queries of nine or more words: § 5, question 2.

Each word becomes `"<word with " doubled>"*`; the words joined by spaces are the
query (FTS5's implicit AND: every word required). Quoting hands each word to the index's own
tokenizer, so case, accents and separators are folded exactly as the stored text was, and
FTS5's syntax (`*`, `-`, `:`, `^`, brackets, `AND`, `OR`, `NOT`, `NEAR`, column filters) is
never parsed from input ([research/01](research/01-fts5-index.md) § 2: 300k fuzzed inputs, no
error). A word holding a separator becomes a phrase whose last part is a prefix: `ada.lov` finds
`ada.lovelace`. Tier and column-filtered strings are built from the same quoted words:

- `all = ("w1"* "w2"*)`; `any = ("w1"* OR "w2"*)`;
- in a column set: `{title} : any`, `{display_name username} : all`;
- every operand parenthesised when combined with `AND` and `NOT`, so FTS5's operator precedence
  never decides a tier.

### One statement per kind and tier (R1, R3, R4, R5)

Each tier is one statement that streams FTS rowids newest first and stops at the limit, with
every filter in the same statement ([research/03](research/03-visibility-query-speed.md) § 2):

```sql
SELECT t.id, t.title, t.notes, t.completed_at, t.parent_id
  FROM task_fts f JOIN task t ON t.id = f.rowid
 WHERE task_fts MATCH :tier_match AND f.rowid < :after
   AND t.deleted_at IS NULL AND (t.completed_at IS NOT NULL) = :done
   AND {visibility.TASK_VISIBLE}
 ORDER BY f.rowid DESC LIMIT :n
```

`:after` is the cursor's id within its tier, or one past the largest id. A kind's search runs
its tiers in order until it has `limit + 1` rows; the extra row sets `more` or `next` and is
dropped. Ordering by `f.rowid` (not `t.id`) keeps the plan a rowid scan of the FTS table with
no temporary B-tree; a pytest check holds that (§ 6).

| Kind | Rows | Tiers, in order (R5) | Filters (R3, R4) |
|---|---|---|---|
| task | `task_fts` → `task` | by where the words are, then open before completed: 0 every word in the title, open · 1 every word in the title, completed · 2 some in the title, open · 3 some in the title, completed · 4 none in the title, open · 5 none in the title, completed. Matches: `{title} : all`; `all AND {title} : any NOT {title} : all`; `all NOT {title} : any` | `t.deleted_at IS NULL`, `TASK_VISIBLE` |
| project | `project_fts` → `project` | 0 live · 1 archived | `project_visible('p')` |
| person | `user_fts` → `user` | admin: 0 every word in the name or username · 1 some there · 2 email only. Otherwise one tier, matching `{display_name username} : all` and nothing else | `u.disabled = 0` |
| team | `team_fts` → `team` | 0 every word in the name · 1 some in the name · 2 description only | none: every signed-in person sees every team |
| comment | `comment_fts` → `comment` → `task` | one tier | `c.deleted_at IS NULL`, `t.deleted_at IS NULL`, `TASK_VISIBLE` over the comment's task |

The tie order inside a tier is newest first (`id DESC`), stated in `docs/api.md` (R5). It is
deterministic, it lets a tier stop at its limit without scoring every match, and it carries no
signal from hidden columns. Relevance (`bm25`) is not used: it would sort every match (63–93 ms
for one letter over 100k comments), can't be a stable cursor, and its score changes with the
length of the email column a non-admin may not match on
([research/03](research/03-visibility-query-speed.md) § 1).

"A match in a title" (R5) covers a task whose title holds some of the words and its notes the
rest: it ranks after one whose title holds them all and before one whose title holds none, so
it is never behind a match only in notes, under either reading of a mixed match. Where R5's two
rules meet (a completed title match against an open notes-only match), the title rule comes
first, as R5 lists it; `docs/api.md` states it and the R5 test pins it (§ 5, question 4).

**No hint (R3).** Every filter sits in the statement that applies the limit, so the extra row
that sets `more` or `next` is a visible row, and a query whose matches are all hidden returns
the same empty groups, `more: false` and `next: null` as one that matches nothing. Within a
result:

- a task's `homes` come from `visibility.visible_homes_of(conn, me, ids)`, one query for the
  page;
- a task's `parent` is `{id, title}` only when the parent is visible to the searcher and not
  trashed, else `null`, which reads exactly like a top-level task. It is asked in one batched
  query for the page's parent ids, `SELECT t.id, t.title FROM task t WHERE t.id IN (SELECT
  value FROM json_each(:ids)) AND t.deleted_at IS NULL AND {TASK_VISIBLE}`, so the fragment is
  spliced as written (it is bound to the alias `t`); a join on another alias would mean
  rewriting the rule. Homes mirror their parent's today, but a subtask restored alone can sit
  under a trashed parent;
- a comment's excerpt comes only from its own body, and its `task` and `title` are its (visible)
  task's;
- a person's email is matched only through an admin's MATCH, appears only in an admin's
  results, and never feeds a non-admin's excerpt (below);
- the cursor carries only an id the searcher was already shown, and a forged one only moves
  the start: every page is filtered again. A cursor whose row has since gone out of sight
  (trashed, its project made private) is not stale: the next page continues below its id.
  Checking the row would itself answer whether it is still visible.

**One snapshot.** The read connections are in autocommit, so each statement would read its own
snapshot: a title edit between two tiers could list a task twice, and a project made private
between the tier and `visible_homes_of` could show a task with no homes. `search_for` runs every
statement of one search inside one read transaction (`BEGIN` … `COMMIT` on the `query_only`
connection, in `try`/`finally`).

**Timing is not hidden.** A query whose matches are all hidden takes longer than one with no
match (52–103 ms against about 1 ms in the worst case measured), so a patient searcher could
time a word. The answers are identical; their time is not. Recorded as outside R3's "hint",
which reads as the answer's content: § 5, question 3.

### Excerpts (R10)

`search.excerpt(text, words, markdown=…)`, over the returned rows only. It first finds the
first word of the raw text that starts with a query word, comparing folded (NFKD, combining
marks dropped, casefold) in one linear pass; then takes a window of about 160 characters
around it, cut at word boundaries, and only then cleans the window: Markdown marks dropped for
notes and comment bodies (headings, list and quote marks, emphasis, code fences; a link keeps
its text) by linear string passes, no backtracking regular expression, and whitespace
collapsed; `…` at each cut end. The text's start when no word is found. So a note of any length
costs one pass, and the fold can only move the window, never change what matches. Which text:

- task: the title when a word starts there, else the notes;
- project: the name; team: the name, else the description;
- comment: the body;
- person: the display name, else the username; for an admin only, else the email.

`snippet()` is not used: in a sorted query it is computed for every match (278 ms), it returns
raw Markdown, and with column `-1` it can pick a non-admin's unmatched email column
([research/01](research/01-fts5-index.md) § 9).

### The answer (R5, R10)

msgspec Structs in `api/schemas.py`. Each result is a `Struct` tagged by `kind`, so `kind` is
written first:

| Kind | Fields |
|---|---|
| all | `kind`, `id`, `title`, `excerpt`, `url` |
| `task` | `homes` (the API's `Home`: the visible homes), `completed: bool`, `parent: {id, title} \| null` |
| `project` | `archived: bool`, `visibility: "public" \| "private"` |
| `person` | `title` is the display name; `username`; `email` only for an admin, absent otherwise (as `GET /users`) |
| `team` | — |
| `comment` | `title` is its task's title; `task: {id, title}`; `author: {id, name}` |

`url` is root-relative: `/t/<id>`, `/p/<id>`, `/teams/<id>`, `/t/<task>#comment-<id>`; a
person's is `null` until a person page exists (§ 5, question 1).

- Without `kind`: `{"tasks": {"results": […], "more": bool}, "projects": …, "people": …,
  "teams": …, "comments": …}`, all five keys always present, in R5's order.
- With `kind`: `{"results": […], "next": "<cursor>" | null}`.

### Arguments, paging and refusals (R8, R10)

`GET /api/v1/search` takes `q`, `kind`, `limit` and `cursor` from the query string
(`FromQuery`). Litestar's own conversion refuses a non-integer `limit` with
`400 {"error": "limit: Expected …"}` through `api.refused`. `search_for` checks the rest first,
then answers a blank query, raising `tasks.Invalid` with the parameter first so the API's
existing 400 and the MCP's tool error carry the same sentence:

| Refusal | Sentence |
|---|---|
| `kind` not one of `task`, `project`, `person`, `team`, `comment` | `kind: Pick one of task, project, person, team or comment.` |
| `limit` below 1 or above 50 | `limit: Give a number from 1 to 50.` |
| `cursor` malformed, of another kind or query, a tier this searcher doesn't have, or sent without `kind` | `cursor: This page token doesn't fit this search; search again without it.` |

An empty `kind=` or `cursor=` is absent. A missing or blank `q` answers the empty shape (R8).
`limit` is 5 unless given, per kind when grouped, the page size with `kind`.

The cursor is unpadded base64url of the JSON `[1, kind, qkey, tier, id]`: a format version,
the kind, the first 16 hex digits of the SHA-256 of the folded words joined by spaces (so
`Bud  rev` and `bud rev` share it), and the last returned row's tier and id. The next page
resumes that tier below that id, then the later tiers from their tops. A page answers what is
visible when it is asked; ids keyset, so a page is stable while new rows are added.

### The MCP tool (R11)

```python
@tool(read_only=True, as_sent=("kind", "limit", "cursor"))
def search(query, kind=None, limit=None, cursor=None) -> dict[str, Any]
```

`kind`, `limit` and `cursor` go through `schemas.SearchArgs` with the same lax conversion the
route's query string gets, then `finding.search_for(c.db.read, c.user, query, …)` (the API
module imported as `finding`, since the tool is named `search`), returning
`msgspec.to_builtins` of the Struct the route serialises. FastMCP passes a dict through as
`structuredContent` unchanged, so the two doors answer the same JSON by construction
([research/04](research/04-api-mcp-shape.md) § 5); a test compares them, key order included
(`json.dumps` of both, unsorted). `query` is a required string, as Q7 writes it; a blank one
answers the empty shape, as the route's blank `q` does. The docstring says
what each kind matches; word starts, every word, case and accents ignored, every character
plain text; the grouped and single-kind shapes; `more` meaning "call again with `kind`";
`limit`; `next` passed back as `cursor` with the same `query` and `kind`; each kind's fields;
that a person has no `url` yet; and that it finds only what the caller can see. `INSTRUCTIONS`
gains a line: search first, then `get_task`.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1 | the five FTS tables and their columns; one statement per kind (`db/search.py`) |
| R2 | `unicode61 remove_diacritics 2`; quoted prefix words joined by implicit AND; repeats and implied prefixes dropped, at most eight words |
| R3 | every filter inside the limiting statement; `visible_homes_of`; `parent` only when visible and live; email only in an admin's MATCH and results; cursor holds only shown ids; one read snapshot per search |
| R4 | `deleted_at` on tasks and on comments' tasks and comments; `disabled = 0`; completion and archiving as tiers and `completed`/`archived` fields; the email rule as R3 |
| R5 | the tier table; `id DESC` within a tier, stated in `docs/api.md`; `Group.more` |
| R6 | the triggers, in each write's own transaction; every other change is a base-table filter read at query time |
| R7 | `'rebuild'` in the migration; `VACUUM INTO` copies the index, its shadow tables and triggers |
| R8 | `words()` and quoting; blank → empty shape before any SQL |
| R9 | prefix `'1 2'`; streaming tiers with no sort; excerpts over the page only, linear; at most eight words; `tests/bench/search.py` |
| R10 | `api/search.py`, the Structs, the cursor, the refusals |
| R11 | one `search_for` for both doors; the tool returns the route's Struct; the docstring; `docs/api.md`, `docs/mcp.md` |

## 3. Invariant gate (AGENTS.md constitution check)

Walked before research and again against this design. Sections touched: 1, 2, 3, 5, 7, 8, 9
and § Conventions. High-blast-radius paths changed: `src/cairn/db/migrations/` (a new file)
and `src/cairn/web/mcp.py` (a new tool). `src/cairn/db/visibility.py`, `migrate.py` and
`backup.py` are read, not changed.

- **§ 1 Visibility.** Search splices `visibility.TASK_VISIBLE` and `project_visible` into its
  own statements, the documented way to ask; it writes no rule of its own. Homes come from
  `visible_homes_of`. Search never answers 404 or 403 for a hidden row: it leaves it out of a
  result set, counts and cursors included, so a hidden row's existence never shows.
- **§ 2 Editing and activity.** Search only reads. It runs as the key's or token's owner on both
  doors; no `editing.require` is needed because nothing is written. Activity is unchanged: the
  triggers write only `*_fts` tables, never `activity`.
- **§ 3 The database.** The index is written by triggers inside the writer's own
  `BEGIN IMMEDIATE` transaction; reads use the `query_only` connections. The migration is a new
  numbered file and changes no stored row; `migrate.py` backs up a database with data before
  running it. The pragmas are unchanged. Schema conventions: see the deviation row. The section
  gains the two rules above (no REPLACE; a table rebuild recreates triggers and rebuilds).
- **§ 5 Backups.** `VACUUM INTO` copies the virtual tables, shadow tables and triggers; the copy
  answers identically ([research/01](research/01-fts5-index.md) § 7). `backup.py` is unchanged:
  `quick_check` can't see an index out of step, so the suite's `integrity-check` tripwire (§ 6)
  is what guards the triggers.
- **§ 7 The MCP.** The key is checked before any MCP handling, as today. The tool is thin over
  `api.search.search_for` and marked `readOnlyHint`.
- **§ 8 The interface.** No template or static file changes; the service worker never caches an
  API answer, and this adds none to `SHELL`.
- **§ 9 Tests.** Every test and the bench make their own data directories; made-up people at
  `example.org`; the bench binds nothing. No list HTML changes, so the goldens are not rewritten.
- **§ Conventions.** `docs/api.md` and `docs/mcp.md` change in the commits that change the route
  and the tool; `docs/architecture.md`'s map in the commit that adds each module; § Invariants 3
  in the commit that adds the triggers. No spec ids in source or tests.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| The five `*_fts` tables aren't `STRICT` and don't declare `INTEGER PRIMARY KEY` (`001_initial.sql`'s header says every table does) | SQLite can't make a virtual table STRICT; FTS5 keys on its rowid. `007`'s header says so, and `tests/test_foundation.py::test_pragmas_and_schema` checks STRICT only for `pragma_table_list.type = 'table'` (not `virtual` or `shadow`) | `LIKE` over the base tables (Q6 (b)) needs no virtual table, but was ruled out at the gate; a STRICT shadow table maintained by hand would be a second index to keep in step |
| The schema's first triggers | One place keeps the index current for every write, present and future, inside the write's transaction | Calling an index update from each `cairn.db` writer is five modules and a rule every future writer must remember; a missed call is silent (quick_check passes a stale index) |
| R9 is measured by a bench module the gate runs, not by pytest or CI | Building the R9 database takes 2–3 s, and a wall-clock assert in the shared suite flakes on a busy runner | A pytest session fixture costs every run ~2.5 s (~4–8 %) and adds a flaky bound; pytest keeps the plan-shape checks that guard the speed instead. Adding the bench to CI would change the profile's CI and the release gate that mirrors it, which this GOAL doesn't ask for (§ 5, question 5) |

Each row was read against R1–R11: none narrows what an R-ID requires. The first two change
how, not what; the third changes where R9 is measured, not its bound or dataset.

## 4. Rabbit holes (resolved)

- **Accents, case and word starts** → the default `unicode61 remove_diacritics 2` folds Latin
  accents and case, and its separators already split usernames and emails into word starts;
  limits (Greek accents, `ß`, CJK runs) go in `docs/api.md`
  ([research/01](research/01-fts5-index.md) § 1).
- **Arbitrary input as an FTS5 query** → quote each word; scrub NUL and lone surrogates; 300k
  fuzzed inputs, no error ([research/01](research/01-fts5-index.md) § 2).
- **External content's `'delete'` pitfall** → triggers pass `old.*`, which is exactly what was
  indexed; `integrity-check` with `rank = 1` is the only check that sees drift, so the suite runs
  it after every test (§ 6) ([research/01](research/01-fts5-index.md) § 4).
- **Triggers in the migration runner** → `sqlite3.complete_statement` keeps a trigger body whole
  (probed) ([research/02](research/02-write-paths.md) § 3).
- **A write the triggers miss** → none in `src/`: no REPLACE, no `executescript`, no hard
  delete, no table rebuild; the two future hazards become § Invariants 3 rules
  ([research/02](research/02-write-paths.md) § 1).
- **No hint through counts and pages** → filters in the limiting statement; probed byte-equal
  answers for hidden-only and no-match queries in all five groups; `bm25` dropped because it
  leaks email length ([research/03](research/03-visibility-query-speed.md) § 1).
- **The 200 ms bound** → streaming tiers make the common case about 1 ms; the worst case (one
  letter, a searcher who can see nothing) is 52–56 ms on this host with prefix `'1 2'`, and
  about 103 ms with today's `TASK_VISIBLE` measured on `'1 2 3'`. Two traps measured and
  avoided: a second excerpt query (330–840 ms) and `snippet()` in a sorted query (278 ms)
  ([research/03](research/03-visibility-query-speed.md) § 3).
- **The cost to a task save (Q6)** → SQL only, R9-sized: a title or notes save goes from about
  11 µs to 76–83 µs median with no prefix index and 163–183 µs with `'1 2 3'`; completion and
  other saves are unchanged ([research/02](research/02-write-paths.md) § 4). P4's bench measures
  the shipped `'1 2'` and reports it at the gate, with no budget, as Q6 rules.
- **The same JSON on both doors** → FastMCP returns a dict as `structuredContent` untouched;
  Litestar and `msgspec.to_builtins` encode one Struct identically, tag first, `UNSET` dropped
  ([research/04](research/04-api-mcp-shape.md) § 5).
- **Existing tests the migration breaks** → `test_pragmas_and_schema` (STRICT) and
  `test_field_activity.py`'s upgrade test (expects only `006`); both adjusted in P1. The smoke's
  step 13 counts 15 tools; P3 makes it 16 and searches.
- **The adversarial review** → see § 4.1.

### 4.1 Adversarial review

One fresh reviewer, given only `GOAL.md` and this design (not `research/`), attacked it with
R3's no-hint rule as the main target. It found no field that carries hidden content (excerpt,
homes, parent, comment task and author, cursor and tier refusals). What it found, and what
changed:

| Finding | Severity | Folded in as |
|---|---|---|
| `parent` by a join on another alias can't splice `TASK_VISIBLE` (bound to `t`) without writing the rule again | HIGH | a batched parent query on alias `t` (§ 2 → No hint) |
| The R3 tests stayed green if the LIMIT were applied before the visibility filter (hidden matches ≤ limit, or newer hidden matches dropping a visible one) | HIGH | `test_hidden_matches_change_nothing` (P1, grouped) and `test_hidden_matches_change_no_page` (P3, every kind at limits 1, 2, 5, full cursor walks equal to the visible set) |
| A 200-character query of one repeated letter took 236 ms on one notes tier (400 words: 1 s); no word cap | HIGH | repeats and implied prefixes dropped, eight words at most (§ 2; § 5, question 2); bench rows at the cap |
| Time differs between hidden-only and no-match answers | MEDIUM | stated, not mitigated (§ 2 → Timing; § 5, question 3) |
| Bo's `ada <word in Ada's email>` would match if the admin's tier pattern were reused for him | MEDIUM | the mixed query and an email-change differential in the R4 email test |
| One search read several snapshots (duplicate rows, empty homes) | MEDIUM | one read transaction per search (§ 2 → One snapshot) |
| "Any word in the title" tied a mixed match with an all-in-title match; the title-versus-open precedence unstated | MEDIUM | tiers split into every / some / none; precedence stated and pinned (§ 5, question 4) |
| The bench skipped the HTTP layers and had no margin or long-note, Markdown, many-word and see-nothing single-kind rows | MEDIUM | bench through the app in-process, 20 runs, the added rows, a WARN over 100 ms; excerpts located in one linear pass, cleaned on the window only |
| The equality test ignored key order; `query` handling | LOW | `json.dumps` comparison, unsorted; blank `query` answers empty |
| A cursor whose row has gone hidden must continue, never 400 | LOW | stated (§ 2) and pinned in the paging test |
| `main` already ships `007_team_field.sql`; renamed columns; tripwire coverage | LOW | § 2's numbering note; a third § Invariants 3 rule; the tripwire also on the module world, the upgrade tests, and asserting the tables exist from the search migration on |
| `ad.lov` doesn't find `ada.lovelace` (only a phrase's last token is a prefix) | LOW | documented in `docs/api.md` with the folding limits |
| Missing cases: Bo's `inbox`, a home in Ada's Inbox, a disabled author's comment, a subtask restored alone, private made public | LOW | added to the R3, R4 and R6 tests |

## 5. Risks & open questions

**Questions for the maintainer** (the plan proceeds on each recommendation; a different ruling
changes one place):

1. **A person's `url`.** R10: each result carries "its web link". A person has no page until
   `search-palette` adds one. Options: **(a, recommended)** `url: null` for a person, documented
   in `docs/api.md` and the tool's description as "no page yet", and set by the palette cycle
   when the page lands; (b) the future path (`/people/<id>`), a dead link on `main` (which
   deploys) until the palette ships, and a path that cycle hasn't chosen; (c) build a minimal
   person page here, which breaks the non-goal "This cycle changes no template". (a) reads R10
   as "its web link, where it has one", a narrowing, so it is asked rather than taken as a
   deviation. The test pins `null`, so (b) is a one-line change.
2. **Long queries (R2 against R9).** Without a cap, a query of many words costs one term each,
   and the reviewer measured 236 ms on one tier for 100 words. **Recommend (a):** drop repeats
   and words implied by a longer one (no change in what matches), then search the first eight
   words, each cut to 64 characters, silently. A query of nine or more words then matches on its
   first eight, which narrows R2's "every word". (b) No cap, and R9 holds only for queries of a
   bounded length. (c) Refuse long queries with a 400, which R8's "never with an error" reads
   against.
3. **Timing (R3).** A query whose matches are all hidden takes longer than one with none (up to
   about 50–100 ms against 1 ms in the worst case measured), so a patient searcher could learn a
   word is common in text they can't see. **Recommend (a):** read R3's "hint" as the answer's
   content (results, counts, `more`, `next`, errors), which are identical, and state timing as a
   limit in `docs/api.md`. (b) Pad every answer to a floor, which costs every search its worst
   case.
4. **R5's two rules where they meet.** A completed task matching in its title, against an open
   task matching only in its notes. **Recommend:** the title rule first, as R5 lists it;
   `docs/api.md` states it.
5. **R9 outside CI.** The bench runs in the last phase's gate, on the build host. pytest's
   plan-shape checks guard the shape that makes it fast on every CI run, but not the clock.
   **Recommend** leaving CI as is this cycle; adding the bench as a step of *Lint and tests* is a
   profile change (the release gate mirrors CI) for the maintainer to ask for.

**Risks:**

- **The container's SQLite.** Debian's 3.46 is built with FTS5 per its packaging; unproven on
  this host (no container runtime). CI's *Container image* job runs every migration on an empty
  volume and answers `/healthz`, so a missing FTS5 fails there first. The design uses no FTS5
  feature newer than 3.46.
- **R9's margin.** On this host the worst case is 52–103 ms against 200 ms. A slower server or
  CI runner could be 2–3× slower on that one pathological case (a searcher who sees almost
  nothing, typing one letter). The measured lever, not applied: rewrite `TASK_VISIBLE` as
  `EXISTS (… vh.project_id IN (VISIBLE_PROJECT_IDS))`, which means the same and halves that case
  ([research/03](research/03-visibility-query-speed.md) § 3). It is a human-gate file; P4 reports
  its numbers so the maintainer can judge.
- **Index size.** About +31 MB at R9 size with `'1 2'`; backups grow with it. The option can't be
  altered later without a migration that rebuilds the index (about a second).
- **Sibling migrations.** `team-field` landed as `007` after this base was cut, and `list-sort`
  adds one too. The renumbering at rebase touches only the file name; tests and gates find it by
  suffix. The foreman's rebase onto today's `main` comes before P1's build.
- **Subtask rows** (in flight) may change how a task's parent is shown; `parent` here is
  `{id, title} | null` and changes in one Struct.
- **Suite time** rises about 12–16 % (§ 6, estimate); over the brief's 10 % flag, reported.

## 6. Verification strategy

Tests drive both doors with the house's adapters: `tests/test_field_tools.py`'s `surface`,
`Api` and `Mcp` (the MCP one from P3), each gaining `search(**args)`. Read-only cases share
one module-scoped world (`found`), built once per module through the real writers so the
triggers fill the index, to keep the suite's cost down. Each R-ID has a test that is red on
`origin/main` (there is no route, tool or index there) unless marked a pin.

| R-ID | Test | Phase | On `main` |
|---|---|---|---|
| R1 | `test_search.py::test_each_kind_is_found_by_its_words`: a task by title and by notes, a subtask, a project, a person by display name and by username, a team by name and by description, a comment | P1 | red: 404 |
| R2 | `test_words_match_word_starts_in_any_case_and_accent`: `bud rev` finds "Budget review"; `resume`, `RÉSU` find "Résumé notes"; `port` doesn't find "report"; `bud zzz` finds nothing; `ada.lov` finds `ada.lovelace` | P1 | red |
| R2 | `test_long_queries_keep_to_their_first_words`: `b bud bud` answers as `bud`; nine words answer as their first eight; a 10,000-character word answers normally | P1 | red |
| R3 | `test_nothing_hidden_is_found_or_hinted`: for Bo, a word only in Ada's private project, its task, a comment on it, answers equal to a no-match (`==` on the whole JSON); a task homed in a private and a public project, and one in Ada's Inbox and a public project, show only the public home; `inbox` finds only Bo's own Inbox; a subtask under a hidden or trashed parent has `parent: null` | P1 | red |
| R3 | `test_hidden_matches_change_nothing` (a differential): Bo's grouped answers to a set of queries, recorded; Ada then adds more than six newer hidden matches of every kind (tasks, a project, comments, a comment on a trashed task); Bo's answers are byte-identical, and a visible match older than all of them is still found | P1 | red |
| R3 | `test_hidden_matches_change_no_page[api-mcp]`: the same differential for each kind at `limit` 1, 2 and 5 and full cursor walks; a walk returns exactly the visible matching set, in order | P3 | red |
| R4 | `test_trashed_deleted_and_disabled_are_left_out`: a trashed task, its subtask, comments on both, a deleted comment, a disabled person; a subtask restored alone under its trashed parent is found, and its comments, not the parent's | P1 | red |
| R4 | `test_completed_and_archived_are_found_and_marked`; a disabled author's comment is found, with its `author` | P1 | red |
| R4 | `test_email_matches_and_shows_for_admins_only`: `example` finds no one for Bo and everyone for Ada; `ada <a word only in Ada's email>` finds no one for Bo and Ada for an admin; Bo's people results are unchanged when Ada's email changes; Bo's results carry no `email` key, Ada's do; Bo's excerpt never holds an email | P1 | red |
| R5 | `test_results_come_grouped_and_ranked`: the five keys in order; every word in the title, then some, then none; open before completed within each, and a completed title match before an open notes-only one; live before archived; team name before description; ties newest first; `more` true at six, false at five | P1 | red |
| R6 | `test_search_upkeep.py::test_search_follows_every_change[case]`: each change in [research/02](research/02-write-paths.md) § 5's table through its door (web, API, MCP), then the next search | P2 | red |
| R6 | `test_a_renamed_person_is_found_by_the_new_name`: no door renames a person today, so the test writes the new names with SQL and the trigger is what it proves; a new person joining is found | P2 | red |
| R7 | `test_upgrading_indexes_what_is_there`: a database at the migration before `_search.sql` filled by `cairn fixtures` plus a trashed task, a deleted comment and a disabled person; migrate; the search migration alone applied, a backup taken, the old schema and rows unchanged, every kind found, the hidden ones not | P2 | red |
| R7 | `test_a_restored_backup_answers_alike`: searches before `backup.run`, after `cairn restore` into a fresh data directory: equal; and a backup from before the search migration, restored and started, answers the same | P2 | red |
| R8 | `test_operators_and_punctuation_are_plain_text[case]`: `"`, `*`, `-x`, `a:b`, `^x`, `(x)`, `[x]`, `{title}:x`, `AND`, `or`, `NOT`, `NEAR(a b)`, `\x00`, `\ud800`: 200, searched as text (`NOT` finds "notes") | P1 | red |
| R8 | `test_a_blank_query_finds_nothing`: `q` missing, empty, spaces, punctuation only: the empty grouped shape | P1 | red |
| R8 | `test_a_blank_query_keeps_its_shape[api-mcp]` with `kind` | P3 | red |
| R9 | `tests/bench/search.py`, run by P4's gate: max of twenty runs under 200 ms per query and shape, through the app in-process | P4 | red: no module |
| R9 | `test_search.py::test_search_streams_without_sorting`: `EXPLAIN QUERY PLAN` of each tier statement has no `TEMP B-TREE` | P4 | red |
| R10 | `test_each_result_carries_its_fields`: every field in § 2's table, per kind, for Ada and for Bo; `url` patterns; the person's `url` null | P1 | red |
| R10 | `test_one_kind_pages_with_a_cursor[api-mcp]`: `limit` default 5 and given; pages joined equal one `limit=50` page; `next` null at the end; a cursor whose row was since trashed, or whose project was made private, answers 200 and continues | P3 | red |
| R10 | `test_bad_arguments_name_the_parameter[case-surface]`: `kind` `bogus`, `tasks`, `PERSON`; `limit` `0`, `51`, `-1`, `abc`; `cursor` garbage, from another query, another kind, without `kind`, an admin's email tier for Bo: 400 (API) and the same sentence (MCP), starting with the parameter | P3 | red |
| R11 | `test_the_tool_answers_as_the_route_does`: for Ada, Bo and Di, grouped and each kind and a cursor walk, `json.dumps` of the route's JSON equals `json.dumps` of the tool's `structured_content` (unsorted, so key order counts) | P3 | red |
| R11 | `test_search_describes_itself`: `read_only_hint`; the description names the five kinds, `limit`, `cursor`, `next`, `more`; each argument described; `INSTRUCTIONS` mentions search; `docs/mcp.md` has `search(query, kind?, limit?, cursor?)`; `docs/api.md` has `GET /search`, the tie order and the 400s | P3 | red |
| R11 | `tests/test_mcp.py::TOOLS` gains `search`; the smoke's step 13 counts 16 tools and finds the task it made by `search` | P3 | red |

**The integrity tripwire (R6, R7).** A helper in `tests/conftest.py`,
`assert_index_in_step(conn)`, runs `INSERT INTO <t>(<t>, rank) VALUES ('integrity-check', 1)` on
each `*_fts` table, and asserts all five exist once `user_version` has reached the search
migration (so a missing index can't pass as "nothing to check"). The `db` and `client`
fixtures call it on teardown, and so do `test_search.py`'s module world and the R7 tests. Every
existing test that writes through any door then also proves the triggers kept the index in
step. It is green on `main` (no search migration yet), a guard rather than a red-first test.

**Existing tests adjusted in P1:** `test_foundation.py::test_pragmas_and_schema` checks STRICT
for real tables only; `test_field_activity.py::test_upgrading_keeps_every_row_and_the_task_history`
pins its second migrate to the migrations through `006` (already so on today's `main`, from
`team-field`); `test_field_tools.py`'s comment that
names the GOAL's ids is reworded (the gates' spec-id check fails on it at `main`).

**The bench (P4):** `uv run python -m tests.bench.search` builds the R9 database in a temporary
directory through the real migrations and SQL (seeded; a syllable vocabulary, no system
dictionary; a few notes of 100 KB and some Markdown-heavy ones among the 25,000). It times
`GET /api/v1/search` through the app in-process with a bearer token (server time without the
network, as R9 says: routing, the token, the search, the encoding), and the MCP tool once per
shape, for a non-admin who sees the public projects and their own, an admin, and a searcher who
can see almost nothing (the same database with most projects made private). Queries: one and two
letters, a word, two words, a rare word, a hidden-only word, no match, eight common two-letter
words, and 200 characters of one repeated letter; grouped and each kind (first and second page,
`limit` 50). It prints p50 and max of twenty runs per row, prints `WARN` for a max of 100 ms or
more, and exits 1 if any max reaches 200 ms. Then it prints the cost of a task save (title,
notes, completion; median and p95 µs, through `tasks.update` in `db.write()`) with the triggers
and with them dropped from a copy: Q6's figure, reported, not asserted. Footprint: one process,
a ~100 MB file in its temporary directory, under a minute.

**Suite time.** `main` on this host: 612 tests, 68.4 s (`--junitxml`; the host was loaded; the
profile says ~30 s). Estimate: +50 to +60 test cases. Read-only ones on the module world cost
~20–40 ms each (+1–2 s), the R6/R7 cases and the two differentials with their own world
~150–250 ms each (+6–8 s), the tripwire ~1–2 ms per test (+1 s): **about +8 to +11 s, 12–16 %**,
over the brief's 10 % flag.
P4 measures `main` and the tree back to back and reports.

**No gate can see** (P3's and P4's bodies carry these for a person): the tool's description and
`INSTRUCTIONS` read as a model would; the new `docs/api.md` and `docs/mcp.md` paragraphs in the
docs' register; the bench's numbers on the maintainer's server, which is not this host.

---

*Backing research: [`research/00-digest.md`](research/00-digest.md).*
