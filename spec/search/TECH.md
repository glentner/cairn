---
slug: search
title: Search everything — the index, /api/v1 and the MCP
kind: feature
appetite: big
status: in_review
branch: feature/search
base: main
current_phase: done
last_updated: '2026-12-02'
phases:
- id: P1
  name: The index and the grouped search through /api/v1
  status: done
  satisfies:
  - R1
  - R2
  - R3
  - R4
  - R5
  - R8
  - R10
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && ! git grep -nIP '\b[RPQ][0-9]+\b' -- src tests && ls src/cairn/db/migrations | grep -q '_search.sql$' && uv run pytest && uv run pytest -p no:cacheprovider tests/test_search.py::test_each_kind_is_found_by_its_words tests/test_search.py::test_words_match_word_starts_in_any_case_and_accent tests/test_search.py::test_accents_fold_in_every_kind tests/test_search.py::test_nothing_hidden_is_found_or_hinted tests/test_search.py::test_hidden_matches_change_nothing tests/test_search.py::test_a_query_is_searched_by_its_first_eight_distinct_words tests/test_search.py::test_each_word_is_searched_by_its_first_64_characters tests/test_search.py::test_a_word_another_starts_is_kept tests/test_search.py::test_a_chain_of_prefixes_is_searched_by_its_ends tests/test_search.py::test_a_query_is_read_to_its_first_1024_characters tests/test_search.py::test_a_query_is_searched_by_its_first_eight_tokens tests/test_search.py::test_words_are_read_alike_under_concurrent_requests tests/test_search.py::test_words_are_the_same_only_when_the_index_reads_them_so tests/test_search.py::test_query_words_are_read_by_the_index_tokenizer tests/test_search.py::test_trashed_deleted_and_disabled_are_left_out tests/test_search.py::test_completed_and_archived_are_found_and_marked tests/test_search.py::test_email_matches_and_shows_for_admins_only tests/test_search.py::test_an_email_never_reaches_who_isnt_an_admin tests/test_search.py::test_results_come_grouped_and_ranked tests/test_search.py::test_one_search_reads_one_snapshot tests/test_search.py::test_operators_and_punctuation_are_plain_text tests/test_search.py::test_a_blank_query_finds_nothing tests/test_search.py::test_each_result_carries_its_fields tests/test_foundation.py tests/test_field_activity.py && grep -qF 'GET /search' docs/api.md && grep -qF 'search.py' docs/architecture.md && grep -qF 'INSERT OR REPLACE' AGENTS.md && grep -qF 'first 1,024' docs/api.md && grep -qF 'search-non-latin-accents' ROADMAP.md && grep -qF 'search-time-budget' ROADMAP.md && uv run pytest -p no:cacheprovider tests/test_search.py::test_search_streams_without_sorting && grep -qF 'tests.bench.search' AGENTS.md && uv run python -m tests.bench.search && uv run python -m tests.browser.smoke
- id: P2
  name: Keeping the index current, upgrades and restores
  status: done
  satisfies:
  - R6
  - R7
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && ! git grep -nIP '\b[RPQ][0-9]+\b' -- src tests && ls src/cairn/db/migrations | grep -q '_search.sql$' && uv run pytest && uv run pytest -p no:cacheprovider tests/test_search_upkeep.py tests/test_search.py && grep -qF 'integrity-check' tests/conftest.py
- id: P3
  name: One kind with paging, and the MCP tool
  status: done
  satisfies:
  - R3
  - R8
  - R10
  - R11
  depends_on:
  - P2
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && ! git grep -nIP '\b[RPQ][0-9]+\b' -- src tests && ls src/cairn/db/migrations | grep -q '_search.sql$' && uv run pytest && uv run pytest -p no:cacheprovider tests/test_search.py::test_hidden_matches_change_no_page tests/test_search.py::test_a_blank_query_keeps_its_shape tests/test_search.py::test_one_kind_pages_with_a_cursor tests/test_search.py::test_an_empty_kind_or_cursor_is_none tests/test_search.py::test_bad_arguments_name_the_parameter tests/test_search.py::test_the_tool_answers_as_the_route_does tests/test_search.py::test_search_describes_itself tests/test_mcp.py && grep -qF 'search(query, kind?, limit?, cursor?)' docs/mcp.md && grep -qF 'page token' docs/api.md && grep -qF '== 16' tests/browser/smoke.py && uv run pytest -p no:cacheprovider tests/test_search.py::test_search_streams_without_sorting && grep -qF 'tests.bench.search' AGENTS.md && uv run python -m tests.bench.search && uv run python -m tests.browser.smoke
- id: P4
  name: The 200 ms bench, the save cost, and the full verify
  status: done
  satisfies:
  - R9
  depends_on:
  - P3
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && ! git grep -nIP '\b[RPQ][0-9]+\b' -- src tests && ls src/cairn/db/migrations | grep -q '_search.sql$' && uv run pytest && uv run pytest -p no:cacheprovider tests/test_search.py::test_search_streams_without_sorting && grep -qF 'tests.bench.search' AGENTS.md && uv run python -m tests.bench.search && uv run python -m tests.browser.smoke
review:
  last_reviewed_commit: 1334ea3
  verdict: approved
  blocked_reason: ''
  cycle: 7
---

# TECH.md — Search everything: the index, `/api/v1` and the MCP

The **context engine and finite-state machine** for building this feature. The YAML frontmatter
above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/search/TECH.md`);
the per-phase checklists below are the work. `code-build` executes the next actionable phase,
runs its `verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one atomic
code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract; every
  Clarification (Q1–Q13) was ruled (a).
- **Authoritative design:** [`PLAN.md`](PLAN.md), § 2 above all: the migration, the tier table,
  the no-hint rules, the answer's shape, the refusals, and § 6's test table.
- **Backing research:** [`research/00-digest.md`](research/00-digest.md) + briefs 01–04.

## Frontmatter field reference

- `status` (top): `planned | in_progress | blocked | in_review | done` (`done` is stamped by
  `code-publish` after confirmation, just before landing — the terminal state of the retained record)
- `appetite`: `small | big` — caps phase count and build-iteration budget (circuit breaker).
- `branch`, `base`: the cycle's branch (prefix per GOAL `kind`, from the profile's `branches`) and the
  profile's `base`.
- phase `status`: `pending | in_progress | done | blocked`
- `satisfies`: GOAL R-IDs this phase delivers (traceability anchor for `code-review`).
- `depends_on`: phase ids that must be `done` first (a phase is actionable only when met).
- `parallel`: `true` only for genuinely independent, non-coupled work. Any phase touching the
  profile's `coupled core` is always `false`.
- `hammerable`: `false` marks a correctness/security phase that scope-hammering must **never** cut.
- `hill`: `uphill` → `crest` → `downhill`. A phase stuck `uphill` across builds is a raised hand.
- `attempts`: durable failed-verify counter (absent = 0), bumped by `set_phase.py --phase P<n>
  --record-attempt` on every red verify gate; `next_phase.py` warns at ≥3.
- `verify`: the exact command that proves the phase. A gate carrying `$( )` or quoting the calling
  shell would mangle is set with `set_phase.py --verify-file PATH`, not `--verify`.
- `review.cycle`: completed review passes, auto-incremented by every `set_phase.py --verdict …`.

## Conventions (apply to every phase)

- Commit conventions, code style, and load-bearing invariants come from the repo's `AGENTS.md` — it
  is the constitution. Walk the sections of its § Invariants that this change touches; that is the
  curated footgun checklist.
- One phase per `code-build` invocation by default; one atomic commit containing **both** the code and
  the `TECH.md` state change. The branch commit subject is code-build's (`$KB/skill/code-build.md` →
  Step 6), not restated here; branch commits are squashed away at `code-publish` per the profile's
  `landing`. Trailers follow the profile's `branch commits`. Staging follows code-build Step 6 (by
  path).
- The last phase carries the standing last-phase items: the deferral ledger (`code-plan` Step 6.8),
  and the suite-time report the previous cycle's last phase carried.
- A PR body (when the profile's `landing` opens one) ends with an attribution naming the actual
  harness, model, and variant.
- A CLI/feature change obeys the profile's `same-commit rules` (§ Conventions in `AGENTS.md`): the
  docs it names change **in the same commit**.
- **Cycle rules.** Every gate runs `! git grep -nIP '\b[RPQ][0-9]+\b' -- src tests`: no spec ids
  in source or tests; tests are named by behaviour. The migration is found by its suffix,
  `_search.sql`, in tests and gates, never by its number: `team-field` and `list-sort` also add a
  `007`, and whichever lands second renumbers at rebase. No list HTML changes, so the goldens
  (`tests/golden/rows/`) are not rewritten; a golden diff in this cycle is a bug.

---

## Phase P1 — The index and the grouped search through `/api/v1`
**Satisfies:** R1, R2, R3, R4, R5, R8, R10 (the result's fields) · **Depends on:** —
**Goal:** the migration, its triggers and backfill; `cairn.db.search`; `GET /api/v1/search`
without `kind` (five groups, five each, `more`), with every result's fields. A program can
search everything it can see, and nothing else.

Tests first, red on `main` (no route there: 404):
- [x] `tests/test_search.py`, PLAN § 6's P1 rows: a module-scoped `found` world built through
  the real writers (`cairn.db.*` in `db.write()`, so the triggers fill the index), with Ada
  (admin), Bo and Di at `example.org`; a public and a private project, an Inbox, an archived
  project, a task homed in a private and a public project, a subtask, a trashed task with a
  subtask and comments, a deleted comment, a disabled person, a completed task, "Budget review",
  "Résumé notes", "report", teams with a name match and a description match, a user named
  `ada.pembry`. Tests drive `GET /api/v1/search` through the test client with a bearer token
  (`test_editing.api_for`). `test_nothing_hidden_is_found_or_hinted` compares the whole JSON of
  a hidden-only query with a no-match query; `test_hidden_matches_change_nothing` is the
  differential (PLAN § 6: record Bo's answers, add more than six newer hidden matches of every
  kind as Ada, compare byte for byte), on its own world, not the module one. Setting up a
  subtask under a hidden or trashed parent may use SQL (PLAN § 2 → No hint).
- [x] Adjust: `tests/test_foundation.py::test_pragmas_and_schema` checks STRICT for
  `pragma_table_list.type = 'table'` only; `tests/test_field_activity.py`'s upgrade test pins
  its second migrate to `available()[:6]` (today's `main` already does, from `team-field`; after
  the rebase there is nothing to do); `tests/test_field_tools.py` line 35's comment loses the
  GOAL's ids (the spec-id check is red on `main` because of it).

The change:
- [x] `src/cairn/db/migrations/007_search.sql`: PLAN § 2 → What changes in the database: five
  tables, fifteen triggers (insert; `UPDATE OF` the searched columns with the `WHEN … IS NOT …`
  guard; delete), five `'rebuild'`s; a header in the house style saying it is additive and that
  FTS5 tables can't be STRICT. Only FTS5 features SQLite 3.46 has (the container's).
- [x] `src/cairn/db/search.py`: `words` (scrub, split, drop wordless, drop repeats and implied
  prefixes, `WORDS_MAX = 8`, 64 characters a word), the MATCH builders (`all`, `any`, column
  sets), the per-kind tier statements of PLAN § 2's tier table (six for tasks, three for teams
  and an admin's people; ordered by `f.rowid DESC`; every filter in the limiting statement;
  `visibility.TASK_VISIBLE` and `project_visible` spliced as written, never rewritten), the
  batched parent query on alias `t`, `excerpt` (locate in one folded pass, clean the window
  only, no backtracking regular expression). A module docstring saying what it is for and why
  the index lives in triggers.
- [x] `src/cairn/web/api/schemas.py`: the hit Structs tagged by `kind`, `TaskRef`, `Group`,
  `Found` (`Page` and `SearchArgs` may wait for P3).
- [x] `src/cairn/web/api/search.py`: `search_for(conn, me, q)` for the grouped shape (P3 adds
  `kind`, `limit`, `cursor`), every statement in one read transaction (PLAN § 2 → One
  snapshot), `visible_homes_of` for the page's homes, the urls (a person's `null`);
  `GET /search` over `db.read`; `ROUTES`. `src/cairn/web/api/__init__.py` joins it and
  names it in its docstring.
- [x] Docs in this commit: `docs/api.md` a `GET /search` row and a Search section (the five
  groups, each kind's fields, the order with its title-before-open precedence and newest-first
  tie, word starts and the folding's limits from research 01 § 1 (and `ad.pem` not finding
  `ada.pembry`), the eight-word limit, timing as a known limit, the person's `url`); `docs/architecture.md`'s map (`db/search.py`,
  `api/search.py`; the index in the migrations line) and a short **Search** paragraph under
  Conventions; `AGENTS.md` § Invariants 3 gains the index's rules: kept by triggers in the
  write's transaction; never `INSERT OR REPLACE` into `task`, `project`, `user`, `team` or
  `comment`; a migration that rebuilds one recreates its triggers and `'rebuild'`s its index; a
  searched column or content table is never renamed without recreating its index.

Remediation, review cycle 1 (`REVIEW.md` F1, F3, F4, F5 and the low `_snapshot` item; reopened
2026-12-02). No change in `src/` beyond F5's comment: every pin is green on the reviewed code
and red on its mutant (`.local/remediation1/`).
- [x] F1 (Q10's cap, exactly): `test_long_queries_keep_to_their_first_words` becomes
  `test_a_query_is_searched_by_its_first_eight_distinct_words` (the eighth distinct word
  filters, the ninth doesn't, a repeat isn't counted), and
  `test_each_word_is_searched_by_its_first_64_characters` (a word's 64th character counts, its
  65th doesn't) is added. Kills `WORDS_MAX` 7 and 9, `WORD_MAX` 63 and 65, and a cap taken
  before repeats are dropped.
- [x] F3: `test_an_email_never_reaches_who_isnt_an_admin`: a display name holding U+19B0 (a
  letter to Python, a separator to unicode61), through both doors, grouped and by kind; no
  email as a field or an excerpt for a non-admin, whichever field matched. Kills
  `email-excerpt-to-all` and `email-to-all`.
- [x] F4: `test_accents_fold_in_every_kind`: `cafe`, `CAFE` and `café` find "Café" in each of
  the five kinds. Kills each kind's `remove_diacritics 0`.
- [x] F5: a real person's name, used as a username, becomes the invented `ada.pembry` in `tests/test_search.py`,
  `docs/api.md` and `008_search.sql`'s header comment, so it is gone from `src`, `tests`, `docs` and `AGENTS.md`. The diff against `c19c1ce` holds no other real
  person's name. The `spec/search/` records keep the old name as written: they are the plan's
  and the build's record, and the invariant covers fixtures, tests and docs.
- [x] Low: `test_one_search_reads_one_snapshot`: a task completed between its open tier's read
  and its completed tier's (a write injected through `cairn.db.search.tiers`) is listed once,
  as open, grouped and by kind. Kills `no-snapshot`.
Remediation, review cycle 2 (`REVIEW.md` G1, G2, G5 and the routed accent item; reopened
2026-12-02; G3 and G4 were fixed by the foreman in `1bd7d4b`). Evidence in
`.local/remediation2/`.
- [x] G1 (Q10's order): `words()` takes the first eight distinct words, cuts each to 64
  characters, and only then drops a word another of those eight starts.
  `b c d e f g h i budge` searches `b` to `i`.
  `test_the_first_eight_distinct_words_are_chosen_before_any_is_dropped` pins it through the
  route (the tasks with and without "Budge" are both found) and through the function.
  `docs/api.md` states Q10's rule. Kills the reviewer's `implied-off` (by the function's
  `b bud`) and `implied-before-cap`, the old order (by the route).
- [x] G2 (the index's reading): a repeat or an implied word is decided by `reading()`, the
  word's tokens from the index's own tokenizer. That is unicode61 on a private in-memory FTS5
  table, `TOKENIZER`, which a test holds to the migration's. ASCII is read in Python, and the
  test holds it equal to the tokenizer for every ASCII character. The cursor's query key uses
  `reading()` too, so `fuss` and `fuß` are two searches. Pinned by
  `test_words_are_the_same_only_when_the_index_reads_them_so` (`strass straße` answers as
  `strass`; the Greek stem with and without its accent answers as the stem; the page token) and
  `test_query_words_are_read_by_the_index_tokenizer`. `AGENTS.md` § Invariants 3 names the
  constant. Excerpts keep Python's fold (amendment below; seed `issues/search-excerpt-fold.md`).
- [x] G5: the repeat is written `VENUE venue`; kills `repeat-by-case`.
- [x] Accent level 2 in every kind: `test_accents_fold_in_every_kind` adds "Phở" (two accents
  on one letter) in a task, a comment, a project, a person and a team, found by `pho`, `PHO`
  and `phở`. Kills each kind's `*-diacritics-1`.
Remediation, review cycle 3 (`REVIEW.md` H1, H2, H3, H5; GOAL Q12 and Q13; reopened
2026-12-02 with P4). Evidence in `.local/remediation3/`.
- [x] H1 (Q12's bound): `words()` reads only a query's first 1,024 characters (`QUERY_MAX`).
  `test_a_query_is_read_to_its_first_1024_characters`: the 1,024th character is read and the
  1,025th isn't (`" " * 1021 + "budzzz"` searches `bud`), a word past the bound isn't searched,
  and about 600 KB of case variants of one accented word, each new to the reading cache, sent
  to the MCP answers in under 200 ms (best of three; 0.84 s on the reviewed commit) with at
  most 61 words read by the tokenizer.
- [x] H2 (Q12's token cap): the cap counts the index's tokens, eight in all (`TOKENS_MAX`).
  Words are taken in order, each cut to 64 characters, skipping one whose reading repeats an
  earlier one's or is empty, until eight tokens are taken; a word that would pass eight is
  cut to the tokens that fit, a phrase of the index's own tokens in their order.
  `test_a_query_is_searched_by_its_first_eight_tokens` pins the cut and the phrase through the
  route (`b c d e f g harbor.light.zzz` finds "… harbor light" and not "… light harbor"), and
  the reviewer's shapes through the function (eight 11-token words are one phrase of eight
  tokens; eight words of eight tokens are the first word). Q10's pins
  (`test_a_query_is_searched_by_its_first_eight_distinct_words`,
  `test_each_word_is_searched_by_its_first_64_characters`) are kept and green: a plain query of
  single-token words is searched as Q10 says.
- [x] H3 (Q12, implied words kept): the implied-word rule is gone.
  `test_the_first_eight_distinct_words_are_chosen_before_any_is_dropped` becomes
  `test_a_word_another_starts_is_kept`: `words("b bud") == ["b", "bud"]` replaces the pin of
  the old rule, and the reviewer's pair (X "Revenue forecast", notes "Needs a review"; Y,
  newer, "Quarterly numbers", notes "revenue review") ranks X first for `rev review` with
  `kind=task` through the route and the MCP; teams the same way.
- [x] H5: `words("café.bar bar.café")` keeps both, in order, and `reading("café.café.bar")`
  keeps the repeat; a page token made for `ada.pem` is a 400 for `ada pem` (and still fits
  `ada.pem`); `test_words_are_read_alike_under_concurrent_requests` reads 16 × 300 new
  non-ASCII words on 16 threads at once and gets one thread's readings.
- [x] A word the index reads as nothing (U+19B0) is skipped, as the old implied rule happened
  to do: `words("ᦰ bud") == ["bud"]`, and `ᦰ bud rev` finds "Budget review".
- [x] Q13: `docs/api.md` says the accents ignored are the ones the index folds, Latin script's
  diacritics, and that other scripts' marks are kept (`σισ` and "Σίσυφος"); the MCP tool's
  description says "case and Latin accents". Seed `issues/search-non-latin-accents.md` with its
  `ROADMAP.md` entry beside `search-excerpt-fold`'s. The `σισ` pin in
  `test_words_are_the_same_only_when_the_index_reads_them_so` stays as Q13's pin.
- [x] Docs: `docs/api.md` → Search states Q12: the 1,024-character bound, the eight-token cap
  with the cut, repeats, and that a word another starts is kept, with why.
Remediation, review cycle 4 (`REVIEW.md` I1 is R9's, in P1's statements; reopened 2026-12-02
with P4):
- [x] I1: each tier statement is written from the words it needs, by how the index reads them
  (`reading`). A word that is a prefix of another is implied by it in any column, since a
  phrase lies within one column, so "every word" (anywhere, or within the title or name) is
  written from the words that are no other's prefix; "some word in the title (or name)" is
  written from the words with no other as their prefix, since the longer one implies its
  prefix. Every tier of every kind finds the same rows in the same order: R5's order and Q12's
  words are unchanged, and a chain of prefixes costs what its two ends do.
  `test_a_chain_of_prefixes_is_searched_by_its_ends` pins that every tier writes the same
  statement for `w wéj wéjo f feg fege fegef fegefa`, and for its variant in other cases and
  accents (`w WEJ wéjo f Feg FEGE fégef fegefa`), as for `w wéjo f fegefa`, and for a phrase's
  start (`ada` of `ada.pem`); red on the reviewed head. `docs/api.md` needs no change:
  what matches and how it ranks are as it says.
Remediation, review cycle 5 (`REVIEW.md` J2 is R2's and R8's, in P1's prefix rule; J1 is
ruled, not fixed; reopened 2026-12-02 alone):
- [x] J2: `test_a_chain_of_prefixes_is_searched_by_its_ends` pins the prefix rule's two edges:
  a word inside another that doesn't start it (`bee ee`: `every` and `some` write both words),
  and a word that differs from another only where the index splits it (`ab a.b`: both
  written). Each wrong rule the review planted (`ka in kb`; spaces ignored) survives the test
  as it was and is killed by the new asserts. No change in `src/`: the rule is right.
- [x] J1, ruled by the maintainer as GOAL Q14 (b): the phrase family stays, a known slow shape,
  seeded as `issues/search-time-budget.md` with its `ROADMAP.md` entry under Part I. The bench
  doesn't gain the shape now: it would fail the gate by design until the budget exists.
- [x] Deferral ledger, on this remediation's amendment and commit body.
- **Verify:** the frontmatter's `verify:` (lint, the spec-id check, the migration by suffix,
  the whole suite, P1's tests by path with the two adjusted files, and
  `GET /search`, `search.py`, `INSERT OR REPLACE` in the docs), then, retuned at remediation 1,
  what P4's gate adds: the plan-shape test, the bench line in `AGENTS.md`, the bench and the
  smoke. Retuned at remediation 3: the renamed test's node id is replaced by the four new
  tests' (`test_a_word_another_starts_is_kept` and the three above), and the gate adds `first
  1,024` in `docs/api.md` and the new seed's `ROADMAP.md` entry. Retuned at remediation 4: it
  adds `test_a_chain_of_prefixes_is_searched_by_its_ends`. Retuned at remediation 5: it adds
  `search-time-budget`'s `ROADMAP.md` entry.
- **Touches:** `src/cairn/db/migrations/007_search.sql`, `src/cairn/db/search.py`,
  `src/cairn/web/api/{search,schemas,__init__}.py`, `docs/api.md`, `docs/architecture.md`,
  `AGENTS.md`, `tests/test_search.py`, `tests/test_foundation.py`, `tests/test_field_activity.py`,
  `tests/test_field_tools.py`.

## Phase P2 — Keeping the index current, upgrades and restores
**Satisfies:** R6, R7 · **Depends on:** P1
**Goal:** prove that every change search matches on shows in the next search, through the door
that makes it, and that an upgraded or restored database answers without any further step.

Tests first (red on `main`: no route):
- [x] `tests/test_search_upkeep.py::test_search_follows_every_change[case]`: one case per row of
  research 02 § 5's table, each on its own small world, each `(act, query, before, after)`:
  title and notes edits through the web, the API and the MCP's `update_task`; a task and a
  subtask created (API, MCP, web); a title put back from history (web); a project renamed (web,
  API), made private (Bo loses its task, project and comment hits), archived (found, marked); a
  person disabled and re-enabled (web admin); a team renamed and its description changed (web
  admin); a comment added (API, MCP, web), edited (API, web), deleted (API, web); a task trashed
  (it, its subtasks and every comment on them vanish) and restored (web); a home added to a
  private project and removed (API), seen by the owner and by Bo; a private project made public
  (Bo now finds it, its tasks and their comments); a task completed (MCP: found, marked). Searches go through `GET /api/v1/search` (the MCP's parity is P3's).
- [x] `test_a_renamed_person_is_found_by_the_new_name`: names changed by SQL in `db.write()`
  (no door renames a person; the trigger is what's proved), and a person who joins is found.
- [x] `test_upgrading_indexes_what_is_there` and `test_a_restored_backup_answers_alike`: PLAN
  § 6. The upgrade test finds the search migration by suffix and migrates first to the ones
  before it; it compares `iterdump()` with the index's lines filtered (`*_fts` tables, their
  shadow tables, `writable_schema` lines), as `test_field_activity.py`'s `_new` does.
- [x] `tests/conftest.py`: `assert_index_in_step(conn)` and the tripwire on the `db` and
  `client` fixtures' teardown (PLAN § 6): `integrity-check` with `rank = 1` on each `*_fts`
  table, and all five required once `user_version` has reached the search migration (found by
  suffix). `test_search.py`'s module world and the R7 tests call it too.

The change: none expected in `src/`. A red case here is a trigger or filter gap: fix it in P1's
files, in this phase's commit, and say so in the commit body.
- **Verify:** the frontmatter's `verify:` (the whole suite with the tripwire, both search test
  files by path, the tripwire present in `conftest.py`).
- **Touches:** `tests/test_search_upkeep.py`, `tests/conftest.py`; P1's files only for a gap.

## Phase P3 — One kind with paging, and the MCP tool
**Satisfies:** R3 (pages), R8 (with `kind`), R10, R11 · **Depends on:** P2
**Goal:** `kind`, `limit` and `cursor` on the route; the `search` tool answering exactly what
the route does; both described well enough to use without the docs.

Tests first, red on `main`:
- [x] `tests/test_search.py`, PLAN § 6's P3 rows (`test_hidden_matches_change_no_page`: the
  differential for each kind at `limit` 1, 2 and 5 and full cursor walks), with `test_field_tools.py`'s `surface`, `Api`
  and `Mcp` each gaining `search(**args)` (the API sends `q`, the MCP `query`).
  `test_the_tool_answers_as_the_route_does` compares the route's JSON with the tool's
  `structured_content` for Ada, Bo and Di, grouped, each kind, and a cursor walk to `next: null`.
  `test_bad_arguments_name_the_parameter` checks the API's 400 and that both doors' sentence
  starts with the parameter and is the same. `test_the_tool_answers_as_the_route_does` compares
  `json.dumps` of both, unsorted, so key order counts.
- [x] `tests/test_mcp.py`: `TOOLS` gains `search` (16).

The change:
- [x] `src/cairn/web/api/search.py`: `kind`, `limit` (5 unless given, 1 to 50), `cursor`
  (PLAN § 2 → Arguments, paging and refusals: the format, its version, `qkey`, the five stale
  cases, one sentence), checked before the blank answer; one kind runs its tiers from the
  cursor's. `src/cairn/web/api/schemas.py`: `Page`, `SearchArgs`.
- [x] `src/cairn/web/mcp.py`: the `search` tool (PLAN § 2 → The MCP tool): `read_only`,
  `kind`/`limit`/`cursor` as sent through `SearchArgs`, `kind`'s schema `enum`, each argument
  described, the docstring's contents as PLAN lists them; `INSTRUCTIONS` gains search; the
  module docstring names `api.search`.
- [x] `tests/browser/smoke.py` step 13: the tool count becomes 16, and `work` calls
  `search(query=<the badges task's first word>)` and checks the task it made comes back in
  `tasks`; the step's summary line says so. Its screenshot keeps its `13-mcp…` name.
- [x] Docs in this commit: `docs/api.md` (`kind`, `limit`, `cursor`, `next`, the three 400s and
  their sentences, a `curl` example); `docs/mcp.md` (a row `search(query, kind?, limit?,
  cursor?)` and a paragraph pointing to `docs/api.md` → Search for the shape);
  `docs/architecture.md`'s MCP paragraph names `api.search`.
- [x] For a person (no gate sees these): read `list_tools()`'s `search` entry and
  `INSTRUCTIONS` as a model would, and the new docs paragraphs in the docs' register.

Remediation, review cycle 1 (`REVIEW.md`'s low items; reopened 2026-12-02):
- [x] `test_an_empty_kind_or_cursor_is_none`: `kind=`, `cursor=` and both answer as if absent,
  grouped and with `kind=task`, as `docs/api.md` says. Kills `empty-kind-refused` and an
  empty cursor refused as stale.
- **Verify:** the frontmatter's `verify:`: the whole suite, P3's tests and `tests/test_mcp.py` by
  path, the tool's signature in `docs/mcp.md`, the cursor's refusal (`page token`) in `docs/api.md`,
  the smoke's count (`== 16`), then, retuned at remediation 1, P4's plan-shape test, bench line
  and bench, and the smoke. The
  smoke binds 127.0.0.1:8791–8793; if another cycle holds a port or the sandbox refuses the
  bind, say so and run it alone, never work around it.
- **Touches:** `src/cairn/web/api/{search,schemas}.py`, `src/cairn/web/mcp.py`, `docs/api.md`,
  `docs/mcp.md`, `docs/architecture.md`, `tests/test_search.py`, `tests/test_field_tools.py`,
  `tests/test_mcp.py`, `tests/browser/smoke.py`.

## Phase P4 — The 200 ms bench, the save cost, and the full verify
**Satisfies:** R9 · **Depends on:** P3
**Goal:** R9 measured on its own dataset by a bench the gate runs, with the cost of a task save
reported for the maintainer (Q6); the plan shape that keeps search fast held by pytest.

Tests first, red on `main`:
- [x] `tests/test_search.py::test_search_streams_without_sorting`: `EXPLAIN QUERY PLAN` of each
  kind's tier statements (the same SQL `cairn.db.search` runs, taken from it, not copied) shows
  the FTS table scanned and no `TEMP B-TREE`.
- [x] `tests/bench/__init__.py`, `tests/bench/search.py`: PLAN § 6 → The bench. Seeded
  generator, syllable vocabulary (no system dictionary), long and Markdown-heavy notes among
  them, the real migrations, a temporary directory; `GET /api/v1/search` through the app
  in-process with a bearer token, and the MCP tool once per shape; three searchers; the query
  and shape matrix, the eight-word and repeated-letter rows included; p50 and max of twenty
  runs printed; `WARN` at 100 ms; exit 1 when any max reaches 200 ms; the save-cost table with
  and without the triggers. Its header states the footprint (one process, ~100 MB on disk,
  under a minute). pytest doesn't collect it (no `test_` name).

The change:
- [x] Only what the bench shows is needed. If a max is over 100 ms on this host, report it
  with PLAN § 5's measured lever (`TASK_VISIBLE` in the `IN (VISIBLE_PROJECT_IDS)` form) and
  its numbers, for the maintainer to decide; don't edit `visibility.py` in this cycle without
  that ruling.
- [x] `AGENTS.md` Commands and `docs/architecture.md` → Working on it: the bench line.
- [x] Record in this file, under P4, the bench's table from the gate's run (p50 and max per
  query and shape) and the save cost (title, notes, completion: median and p95 µs, with and
  without the triggers), naming the run that measured them.
- [x] Suite time: `uv run pytest --junitxml` on `main` and on this tree, back to back on one
  host; report `tests=` and `time=` for both against PLAN § 6's estimate (+8 to +11 s, 12–16 %).
- [x] Deferral ledger: walk P1–P4's bodies and commit bodies for "do not fix here", "known
  limitation", "left as a follow-up" and the like; each needs an `issues/{slug}.md` and a
  `ROADMAP.md` entry. This plan files none.
- [x] For a person: the bench's numbers on the maintainer's server, which is not this host
  (handed over: `uv run python -m tests.bench.search`, in `AGENTS.md` → Commands).
Remediation, review cycle 3 (`REVIEW.md` H1 and H2 are R9's; reopened 2026-12-02 with P1):
- [x] The bench's query list gains "eight 11-token words" (the two commonest tokens
  alternating, eleven to a word, eight words): the reviewer's slowest shape, now one phrase of
  eight tokens, held to 200 ms with every other row. The reviewer's token probes, re-run on
  this tree: `.local/remediation3/probe-bench-tokens*.log`.
- [x] Deferral ledger, on this remediation's amendment and commit body.
Remediation, review cycle 4 (`REVIEW.md` I1, R9's; reopened 2026-12-02 with P1):
- [x] The bench's query list gains three chains of prefixes of its two commonest words, eight
  tokens each, built from the bench's own words: four prefixes of each ("prefix chain, 4+4"),
  the reviewer's failing shape of three and five ("prefix chain, 3+5": the first letter, the
  first three, the word; the first letter, three, four, five, the word), and the same from two
  letters ("prefix chain, long"). "prefix chain, 3+5" is also paged, every kind, pages 1 and 2.
  Red on the reviewed head's search (worst max 216.9 ms, exit 1), green after.
- [x] Deferral ledger, on this remediation's amendment and commit body.
- **Verify:** the frontmatter's `verify:`: the profile's full verify (lint, format, the suite,
  the smoke last) with the spec-id check, the migration by suffix, the plan-shape test, the
  bench command in `AGENTS.md`, and the bench itself.
- **Touches:** `tests/bench/`, `tests/test_search.py`, `AGENTS.md`, `docs/architecture.md`,
  `spec/search/TECH.md`.

### P4 record

**The bench**, from P4's gate run on 2026-12-02 (`tests.bench.search`, run by the frontmatter's
`verify:` on the committed tree; a laptop with sibling cycles' suites running, load average 6
to 7 on 10 cores). Every max is under 200 ms; the rows marked WARN, all for a searcher who can
see nothing at all, are over 100 ms, so P4's first item reports the measured lever below.

```
built in 4.2 s; the search migration took 1.34 s; 112 MB

searcher             shape                  query                    p50 ms   max ms
sees public          grouped                one letter                  2.1      5.6
sees public          grouped                two letters                 3.3      4.7
sees public          grouped                a common word               5.0     12.0
sees public          grouped                two words                   7.8     11.9
sees public          grouped                a rare word                 1.4      2.8
sees public          grouped                hidden only                 3.1      5.3
sees public          grouped                no match                    2.1      2.9
sees public          grouped                eight short words          32.5     35.5
sees public          grouped                200 of one letter           2.3      3.5
sees public          grouped                100 one-letter words        2.4      4.2
sees public          task, page 1           one letter                  3.0      4.1
sees public          task, page 2           one letter                  2.8      4.0
sees public          project, page 1        one letter                  1.6      3.2
sees public          person, page 1         one letter                  1.1      2.1
sees public          team, page 1           one letter                  2.0      2.9
sees public          comment, page 1        one letter                  3.8      7.1
sees public          comment, page 2        one letter                  4.2      6.1
sees public          task, page 1           two letters                 1.6      2.4
sees public          task, page 2           two letters                 2.7      4.4
sees public          project, page 1        two letters                 1.7      3.4
sees public          person, page 1         two letters                 0.9      1.9
sees public          team, page 1           two letters                 0.9      2.0
sees public          comment, page 1        two letters                 5.1      6.4
sees public          comment, page 2        two letters                 3.6      5.0
sees public          task, page 1           a common word               3.5      4.9
sees public          task, page 2           a common word               3.8      7.0
sees public          project, page 1        a common word               0.9      1.2
sees public          person, page 1         a common word               1.1      2.2
sees public          team, page 1           a common word               2.3      7.3
sees public          comment, page 1        a common word               6.1     12.1
sees public          comment, page 2        a common word               6.6      8.8
sees public          task, page 1           two words                   3.0      3.7
sees public          task, page 2           two words                   4.1      7.7
sees public          project, page 1        two words                   0.9      1.4
sees public          person, page 1         two words                   0.7      1.3
sees public          team, page 1           two words                   0.9      1.4
sees public          comment, page 1        two words                   9.4     17.9
sees public          comment, page 2        two words                   8.0     11.0
sees public          task, page 1           hidden only                 1.8      2.8
sees public          project, page 1        hidden only                 1.7      3.8
sees public          person, page 1         hidden only                 1.4      3.0
sees public          team, page 1           hidden only                 0.9      2.3
sees public          comment, page 1        hidden only                 1.0      1.4
admin                grouped                one letter                  1.5      1.9
admin                grouped                two letters                 2.7      4.2
admin                grouped                a common word               4.8      7.7
admin                grouped                two words                   8.4     12.4
admin                grouped                a rare word                 1.6      7.2
admin                grouped                hidden only                 3.5      6.0
admin                grouped                no match                    1.4      1.6
admin                grouped                eight short words          32.5     36.9
admin                grouped                200 of one letter           2.2      3.2
admin                grouped                100 one-letter words        1.7      2.1
admin                task, page 1           one letter                  2.7      3.5
admin                task, page 2           one letter                  2.7      4.6
admin                project, page 1        one letter                  0.8      1.5
admin                person, page 1         one letter                  1.9      3.2
admin                team, page 1           one letter                  1.5      5.8
admin                comment, page 1        one letter                  4.0      4.9
admin                comment, page 2        one letter                  3.8      4.5
admin                task, page 1           two letters                 2.5      3.4
admin                task, page 2           two letters                 1.9      3.6
admin                project, page 1        two letters                 0.7      1.2
admin                person, page 1         two letters                 0.8      1.5
admin                team, page 1           two letters                 0.9      1.8
admin                comment, page 1        two letters                 5.3      8.7
admin                comment, page 2        two letters                 3.4      4.7
admin                task, page 1           a common word               3.3      5.2
admin                task, page 2           a common word               3.3      5.9
admin                project, page 1        a common word               2.1      2.5
admin                person, page 1         a common word               1.3      3.8
admin                team, page 1           a common word               1.7      2.7
admin                comment, page 1        a common word               6.5      8.8
admin                comment, page 2        a common word               6.6     10.3
admin                task, page 1           two words                   3.2      6.8
admin                task, page 2           two words                   3.0      4.7
admin                project, page 1        two words                   1.9      3.2
admin                person, page 1         two words                   1.7      2.1
admin                team, page 1           two words                   1.0      1.5
admin                comment, page 1        two words                   7.9      9.1
admin                comment, page 2        two words                   8.6     11.2
admin                task, page 1           hidden only                 1.9      2.2
admin                project, page 1        hidden only                 0.8      1.4
admin                person, page 1         hidden only                 0.7      0.9
admin                team, page 1           hidden only                 0.8      3.4
admin                comment, page 1        hidden only                 1.9      3.9
sees nothing         grouped                one letter                 93.3    103.6  WARN
sees nothing         grouped                two letters                44.3     54.5
sees nothing         grouped                a common word             129.1    155.5  WARN
sees nothing         grouped                two words                 128.8    144.9  WARN
sees nothing         grouped                a rare word                 1.4      1.9
sees nothing         grouped                hidden only                 1.5      1.9
sees nothing         grouped                no match                    2.2      3.6
sees nothing         grouped                eight short words         106.6    126.0  WARN
sees nothing         grouped                200 of one letter           2.2      3.0
sees nothing         grouped                100 one-letter words       92.1    100.0  WARN
sees nothing         task, page 1           one letter                 29.0     35.1
sees nothing         project, page 1        one letter                  0.9      1.3
sees nothing         person, page 1         one letter                  1.0      1.4
sees nothing         team, page 1           one letter                  1.1      2.5
sees nothing         comment, page 1        one letter                 63.7     82.3
sees nothing         task, page 1           two letters                19.5     28.5
sees nothing         project, page 1        two letters                 0.9      1.9
sees nothing         person, page 1         two letters                 1.6      1.9
sees nothing         team, page 1           two letters                 0.9      1.1
sees nothing         comment, page 1        two letters                27.1     31.3
sees nothing         task, page 1           a common word              33.9     46.4
sees nothing         project, page 1        a common word               2.2      4.9
sees nothing         person, page 1         a common word               2.3      2.7
sees nothing         team, page 1           a common word               2.0      2.8
sees nothing         comment, page 1        a common word              96.0    114.9  WARN
sees nothing         task, page 1           two words                  46.7     57.3
sees nothing         project, page 1        two words                   2.3     60.7
sees nothing         person, page 1         two words                   1.7      2.6
sees nothing         team, page 1           two words                   1.5      3.7
sees nothing         comment, page 1        two words                  81.7    104.1  WARN
sees nothing         task, page 1           hidden only                 1.3      1.7
sees nothing         project, page 1        hidden only                 0.8      1.3
sees nothing         person, page 1         hidden only                 0.6      0.8
sees nothing         team, page 1           hidden only                 0.8      1.7
sees nothing         comment, page 1        hidden only                 1.6      2.2

The MCP's search tool, once per shape (ms, the client's round trip in process):
  grouped                    34.7
  task, page 1               26.5
  comment, page 1            25.7

A task save, through cairn.db.tasks in one write (µs):
                       with the index                without
  title           median 155, p95 715      median 22, p95 72
  notes           median 112, p95 543      median 19, p95 25
  completion        median 25, p95 71     median 26, p95 104

worst max 155.5 ms against 200 ms
```

**The lever** (PLAN § 5: `TASK_VISIBLE` as `EXISTS (… vh.project_id IN (VISIBLE_PROJECT_IDS))`),
measured in a lab run that swapped the fragment in memory, back to back with a run of the
bench as committed, same host and load; `visibility.py` is not changed:

| Searcher sees nothing, grouped | As committed: p50 / max ms | With the lever: p50 / max ms |
|---|---|---|
| one letter | 88.6 / 95.2 | 73.5 / 79.9 |
| two letters | 43.5 / 46.9 | 37.5 / 43.2 |
| a common word | 127.1 / 135.2 | 108.6 / 114.9 |
| two words | 126.0 / 133.0 | 108.2 / 112.4 |
| eight short words | 104.8 / 108.6 | 102.1 / 104.5 |
| worst max of the whole run | 135.2 | 114.9 |

It takes about 15 % off the worst case here, less than research 03's halving (measured on
SQLite alone, without the comment joins and the app). Whether to apply it in `visibility.py` is
the maintainer's ruling, as the plan says.

**The save cost** (Q6), from the same gate run: 400 saves each, through `cairn.db.tasks` in one
write, with the index's triggers and, on a copy, without them. A title or notes save costs
about 0.1 ms more at the median and 0.5 to 0.7 ms more at p95; completion is unchanged
(`UPDATE OF` skips it).

| Save | With the index: median / p95 µs | Without: median / p95 µs |
|---|---|---|
| title | 155 / 715 | 22 / 72 |
| notes | 112 / 543 | 19 / 25 |
| completion | 25 / 71 | 26 / 104 |

**Suite time.** `uv run pytest --junitxml` on `main` (`c19c1ce`) and on this tree, back to back
on one host, twice, the second pair in the other order (load average 6 to 7.6 throughout):

| Pair | `main`: tests / s | This tree: tests / s | Change |
|---|---|---|---|
| 1 (main first) | 702 / 91.3 | 792 / 109.9 | +18.6 s, +20 % |
| 2 (tree first) | 702 / 99.6 | 792 / 107.7 | +8.1 s, +8 % |
| mean | 95.5 | 108.8 | +13.3 s, +14 % |

(`tests=` counts subtests too.) The two new modules take about 10 s (`test_search` 4.8 s,
`test_search_upkeep` 5.2 s in pair 1); the rest of each difference moves with the load. The
mean is inside PLAN § 6's estimate (+8 to +11 s, 12 to 16 %), and over the brief's 10 % flag,
as the plan said it would be.

**Deferral ledger.** P1 to P4's bodies and this cycle's commit bodies after the plan hold no
deferral, so no `issues/` seed or `ROADMAP.md` entry is filed. A person's `url` stays null
until a person page exists; that page is `issues/search-palette.md`'s, filed at the GOAL's
ruling.

## Build amendments

Judgment calls inside the plan's bounds, made at build (the cycle's gates were pre-authorized).

| Phase | Deviation | Why |
|---|---|---|
| P1 | The migration is `008_search.sql`, not `007_search.sql` | The base moved to `c19c1ce`, where `007_team_field.sql` has landed; tests and gates find it by suffix, as planned |
| P1 | `tests/test_team_field.py::test_upgrading_to_7_keeps_every_row` pins its second migrate to `available()[:7]` (it migrated to the latest) | `team-field` landed after the plan; its upgrade test would otherwise apply `008` too. Same fix as `test_field_activity.py`'s, which `main` already carries |
| P1 | `tests/test_field_tools.py`'s comment needs no change | `main` at `c19c1ce` already has no spec ids under `src/` or `tests/` |
| P1 | The `found` world's people are `Ada Ash`, `Bo Birch`, `Di Dale`, `Augusta Wren` (`ada.pembry`) and a disabled `Zed Gone` | Display names must not hold `example`, or `example` (in every email) would match a name and the email test would prove nothing |
| P2 | No change in `src/`: every case of the matrix was green on P1's triggers | The tripwire found no write that slips past them in the whole suite either |
| P2 | On `main`, the R7 tests are red for want of the search migration (`StopIteration` finding it by suffix) and of `cairn.web.api.search` (imported inside the tests, so the module still collects and the R6 cases are red with the route's 404) | The plan said "red: no route"; these two have no route to call |
| P2 | The tripwire asks for all five tables only when the database has reached a search migration that exists, so it is green on `main` too | As planned ("a guard rather than a red-first test") |
| P3 | The smoke's `== 16` pin stands as planned | It counts the MCP's tools, not the smoke's steps: `main` at `c19c1ce` lists 15, and this cycle adds `search`. No sibling's tool or step is assumed |
| P3 | `test_a_page_goes_on_when_its_last_row_is_hidden` holds PLAN § 6's "a cursor whose row was since trashed, or whose project was made private, answers 200 and continues", apart from `test_one_kind_pages_with_a_cursor` | The case changes data, and the paging test reads the module's shared world; both doors run in it |
| P3 | The tool takes only `kind`, `limit` and `cursor` as sent, beside `query`; its schema already refuses any other argument (`additionalProperties: false`) | The route ignores unknown query parameters; the tool has no way to receive one |
| P3 | A cursor whose row id is past SQLite's largest rowid is refused as stale | A forged one would otherwise overflow the bound parameter: a 500, not the planned 400 |
| P4 | The bench's third searcher sees nothing at all (every project private; a person who owns only an empty Inbox), not "almost nothing" | The strict worst case for the visibility rule; with a few visible projects the scan stops early and the case reads milder than it is |
| P4 | The bench builds every migration before the search one, writes the rows, then runs the search migration, and prints how long that took (1.3 s at full size) | The index is built as an upgrade builds it, from the real migration, and the upgrade's cost is measured on the way |
| P4 | The MCP tool's timings are the client's whole round trip in process (session set-up included), printed, not held to the bound | R9's bound is the search's; FastMCP's session handshake per call dominates that figure |
| Review 1 | Review cycle 1 reopens P1 (F1, F3, F4, F5, `_snapshot`) and P3 (the empty `kind=`); P2 and P4 stay done | The findings' R-IDs (R2, R4) and the code each low item names are P1's and P3's |
| Review 1 | P1's and P3's `verify:` are retuned: each keeps its own steps and adds what P4's gate adds (the plan-shape test, the bench line, the bench, the smoke); P1's also asserts `pembry` is absent and names the renamed and new tests; P3's names the empty-`kind=` test | A reopened phase earlier than the last done one gates as the last one does. The renamed F1 test replaces its old node id, which would otherwise not collect |
| Review 1 | One combined run stands in for all three gates: lint, format, the spec-id and suffix checks, the whole suite and the plan-shape test once; P1's and P3's named tests each once; the bench once, outside the smoke lock; the smoke once, last, under it | Each distinct step runs once on the final tree; P4's gate is the union's tail |
| Review 1 | One commit for P1 and P3 | Both phases' fixes are in `tests/test_search.py` |
| Review 1 | The `spec/search/` records keep the old username (superseded below: scrubbed at the rebase onto main) | They are the plan's and the build's record; the made-up-people invariant covers fixtures, tests and docs, and its gate step greps those |
| Rebase onto main (foreman, 2026-12-02) | List-sort landed `008_view_settings.sql`, so search's migration is `009_search.sql` (version 9), found by its `_search.sql` suffix as planned; references in `AGENTS.md`, `docs/architecture.md` and `db/search.py` follow. The real person's name is scrubbed from `spec/search/` too (§ Conventions: no real people in the repo's files), and P1's gate drops the grep that named it. list-sort's upgrade test now stops at version 8, so 009 doesn't apply inside it | The spec folder is part of the public tree |
| Review cycle 2, G3 and G4 (foreman, 2026-12-02) | The rebase fit's edit to main's `008_view_settings.sql` header comment is dropped (a shipped migration is never edited; its wrong "version 7" stays main's), and the architecture map's migrations line now names 009 for the search index | The rebase fit's own misses, fixed by the foreman before remediation 2 |
| Review 2 | Review cycle 2 reopens P1 alone: G1, G2, G5 and the accent item are R2's and P1's code. P1's `verify:` adds the three new tests by name. One run of P1's gate stands in for P4's, which it holds step for step in the same order; the smoke runs last, alone, under the shared lock | A reopened phase gates as the last done one does; each distinct step runs once |
| Review 2 | Query words are read by SQLite's own unicode61, through a private in-memory FTS5 table and `fts5vocab` (`cairn.db.search.tokenize`), not by a Python copy of its folding | A copy would have to follow unicode61's case table and its Latin-only accent table by hand; asking the tokenizer is exact by construction. A new non-ASCII word costs about 27 µs once (cached); ASCII is read in Python, held equal by a test |
| Review 2 | The cursor's query key hashes the words' readings, not Python's fold | Two queries are the same search when the index reads their words alike; with the old key a token made for `fuss` was taken by `fuß` |
| Review 2 | Excerpts, and the choice of which text a result's excerpt comes from (`holds`), keep Python's fold. Seed: `issues/search-excerpt-fold.md` | They choose which window of text is shown, never what matches or for whom. Where the folds differ (`ß`, Greek accents) the window can centre on a word the index didn't match. Making them faithful means a per-character reading of long notes, its own change |
| Review 2 | The reviewer's `repeats-counted` mutant no longer applies (its line is gone); `repeats-counted-2` is its port on the new code. `no-ascii-shortcut` survives as an equivalent: the ASCII path is held equal to the tokenizer | `.local/remediation2/mutants2.log` |
| Review 2 | The gate, on this tree with every change staged: P1's `verify:` up to the smoke in one run (lint, format, the spec-id and suffix checks, the suite: 689 passed with 173 subtests; P1's named tests: 68 with 53 subtests; the plan-shape test; the bench, worst max 126.3 ms against 200 ms, three WARN rows for the searcher who sees nothing), then the smoke alone under the shared lock: 14 steps passed. Suite time against `main` (`e2b054b`), back to back on one host, load about 5: 764 tests in 104.0 s on `main`, 862 in 109.2 s here (+5 %). The reviewer's sweep, re-run: 81 killed; `trg-team-description-unwatched` and `cut-before-implied` survive as before, both noted by the review | `.local/remediation2/gate.log`, `smoke.log`, `suite-*.xml`, `review2-mutants.log` |
| Review 3 | Review cycle 3 reopens P1 (H3 and H5 are R2's, R5's and R10's, in P1's code) and P4 (H1 and H2 are R9's; the bench gains a row). One run of P1's gate stands in for P4's, which it holds step for step in the same order; the smoke runs last, alone, under the shared lock. P1's `verify:` replaces the renamed test's node id (`test_the_first_eight_distinct_words_are_chosen_before_any_is_dropped`, now `test_a_word_another_starts_is_kept`) with the four tests this remediation adds, and adds two greps (`first 1,024` in `docs/api.md`, the new seed in `ROADMAP.md`) | A reopened phase gates as the last done one does; a renamed test's old node id would not collect |
| Review 3 | A word cut to the tokens that fit is searched as those tokens as the index read them, joined by spaces (`wejo fegefa …`), not as a cut of the typed text | The tokenizer reports a token's position, not its characters; a phrase of its own folded tokens matches exactly what the typed word's first tokens would, since the query is folded again |
| Review 3 | Q12's order, as written: a word is cut to 64 characters before it is read, so two words alike in their first 64 are one (the old code read them whole, counted both, then dropped one). A word read as nothing (U+19B0) is skipped, as the implied rule used to do by accident. A word cut to the tokens that fit that reads as an earlier word ends the taking, adding nothing | The cap's unit is the index's token; a repeated phrase or an empty one changes no match but would change the page token's key, or empty the search |
| Review 3 | `WORDS_MAX` becomes `TOKENS_MAX` (8), beside a new `QUERY_MAX` (1,024); the MCP tool's description says "case and Latin accents" (Q13), a docstring change on a high-blast-radius path | The constant counts tokens now; R11's description must not claim more than R2 does |
| Review 3 | The gate, on this tree with every change staged: P1's `verify:` up to the smoke in one run (lint, format, the spec-id and suffix checks, the suite: 692 passed with 173 subtests; P1's named tests: 71 with 53 subtests; the plan-shape test; the bench, worst max 134.4 ms against 200 ms, five WARN rows: the new "eight 11-token words" row at 99.4 to 106.2 ms max for each searcher, and three for the searcher who sees nothing), then the smoke alone under the shared lock: 14 steps passed. The reviewer's token probes on this tree: worst max 131.0 and 130.3 ms (were 786.2 and 1,276.4); the slowest many-token shape is now eight of the commonest token as one phrase, 113 to 127 ms max. Suite time against `main` (`e2b054b`), back to back on one host, load 2.7 to 4: 764 tests in 100.0 s on `main`, 865 in 107.6 s here (+8 %) | `.local/remediation3/gate.log`, `smoke.log`, `suite-*.xml`, `probe-bench-tokens*.log` |
| Review 3 | The reviewer's sweep, re-run once (its own list, logs under `.local/remediation3/review3-run/`): 90 killed. All of review 3's kills hold but seven whose text this remediation rewrote (`words-max-7`, `words-max-9`, `repeats-counted-2`, `cap-dropped`, `cut-alike-kept`, `implied-off`, `implied-over-every-word`: BAD-MUTANT, the line is gone); `cut-before-implied` is gone too. `implied-off`, `implied-over-every-word` and `cut-before-implied` lose their meaning: there is no implied rule. The other five are ported in `.local/remediation3/mutants3.py` (`tokens-max-7`, `tokens-max-9`, `repeats-counted-3`, `token-cap-dropped`, `distinct-before-the-cut`; also `cap-before-dedupe-3`, since the old one now dies of a NameError), with eight of the new code's own (the bound at 1,023, 1,025 and none; words counted, not tokens; no cut; the last tokens kept; a cut repeat kept; a wordless word kept): all 14 killed. Review 3's four H5 survivors are killed, each by its own pin alone (`h5-scoped.log`), and so is `qkey-raw-words`, by a pin added after the sweep (a page token for `fuss` fits `FUSS`). Survivors: `trg-team-description-unwatched` (equivalent, as before) and `distinct-after-the-cut` (now equivalent: the word is cut before it is read) | `.local/remediation3/review3-mutants.log`, `mutants3.log`, `h5-scoped.log` |
| Review 3 | Deferral ledger, on this amendment and the commit body: the one deferral is Q13's other scripts' accents, seeded as `issues/search-non-latin-accents.md` with its `ROADMAP.md` entry | Q13 (a) |
| Review 4 | Review cycle 4 reopens P1 (I1's cause is the tier statements, P1's code, and R5's order must hold) and P4 (I1 is R9's; the bench gains rows). P1's `verify:` adds `test_a_chain_of_prefixes_is_searched_by_its_ends`. One run of P1's gate stands in for P4's, which it holds step for step in the same order; the smoke runs last, alone, under the shared lock | A reopened phase gates as the last done one does; each distinct step runs once |
| Review 4 | Each tier statement is written from the words its clause needs, not from every word: an "every word" clause (anywhere, or within the title or name) from the words that are no other's prefix, a "some word in the title (or name)" clause from the words with no other as their prefix, prefixes judged on the index's readings. The routing said to keep every word in the title tier; that tier's clause is an "every word" clause, which a word's prefixes add nothing to (a phrase lies within one column), and the clause that needs the prefixes is "some word in the title", for R5's some-but-not-all tier. Writing it from the shortest words, not from every word, finds the same rows with fewer terms: 112.8 ms p50 against 129.0 for the routing read literally, on the 3+5 chain for the searcher who sees nothing | Exact by construction, and held by fuzz: 3,000 random queries × 5 kinds × 2 searchers against the reviewed head's `find`, 0 differences in (tier, id) lists (10,632 non-empty); the same fuzz with `some` from the longest words finds 14 in 300 queries. The reviewer's W4, re-run: 0 set differences, 0 order differences from `docs/api.md` |
| Review 4 | The gate, on this tree with every change staged: P1's `verify:` up to the smoke in one run (lint, format, the spec-id and suffix checks, the suite: 693 passed with 173 subtests in 111.6 s; P1's named tests: 72 with 53 subtests; the plan-shape test; the bench, worst max 125.0 ms against 200 ms, six WARN rows, all for the searcher who sees nothing, the three chains at 119.7 to 123.6 ms), then the smoke alone under the shared lock: 14 steps passed. The bench on the reviewed head's search with the new rows: exit 1, worst max 216.9 ms (the 3+5 chain, grouped, the searcher who sees nothing; 4+4 208.1, long 207.8). Suite time against `main` (`e2b054b`), back to back on one host, load 3.5 to 4.9: 764 tests in 103.6 s on `main`, 866 in 111.2 s here (+7 %) | `.local/remediation4/gate.log`, `smoke.log`, `bench-red.log`, `bench-green.log`, `bench-some-full.log`, `fuzz.log`, `suite-*.xml` |
| Review 4 | The reviewer's sweep, re-run once with its output redirected, plus seven of this remediation's own: 120 mutants, 118 killed. Every one of review 4's 111 kills holds. The survivors are review 4's: `trg-team-description-unwatched` (equivalent) and `scrub-whole-query` (I2, not routed). The seven new ones are all killed. `every-by-every-word` writes every word again, the reviewed head's statement; `test_a_chain_of_prefixes_is_searched_by_its_ends` kills it, and the bench's red run on the reviewed head is its timing. `some-by-every-word` is the routing read literally, and the same pin kills it. `some-by-longest` and `every-by-shortest` change ranks or matches, and the rank pins and match pins kill them. `prefix-of-itself`, `prefix-of-raw-text` (the case and accent chain kills it) and `prefix-reversed` are killed too | `.local/remediation4/mutants.log`, `evidence/mutants/` |
| Review 4 | Deferral ledger, on this amendment and the commit body: none deferred, no seed filed | |
| Review 5 | Review cycle 5 reopens P1 alone: J2 is R2's and R8's, in P1's prefix rule, and its fix is two asserts in a test P1's `verify:` already names. P1's `verify:` adds `grep -qF 'search-time-budget' ROADMAP.md`. One run of P1's gate stands in for P4's, which it holds step for step in the same order; the smoke runs last, alone, under the shared lock | A reopened phase gates as the last done one does; each distinct step runs once |
| Review 5 | J2's fix is test-only: `_prefix` is right, and the two asserts pin its edges (a word inside another that doesn't start it; two words that differ only at a token boundary). Each of the review's two survivors (`prefix-substring`, `prefix-across-tokens`) passes the test as it was and fails it with the asserts; the restored tree is byte-identical and green | `.local/remediation5/j2_mutants.py`, `j2-mutants.log` |
| Review 5 | J1 is not fixed here, by the maintainer's ruling (GOAL Q14 (b), 2026-12-02): `wéjo.w wéjo.f wéjo.l fegefa.w` and its siblings, up to about 209 ms for the searcher who sees nothing, grouped, stay a known slow shape. R9 holds on every bench row and on every other shape reviews 1 to 5 timed; R9's text is unchanged. The fix that makes R9 hold for every query, a per-search time budget, is seeded as `issues/search-time-budget.md` with its `ROADMAP.md` entry under Part I. The bench doesn't gain J1's shape in this cycle: it would fail the gate by design until the budget exists | The maintainer's ruling; reviews 3, 4 and 5 each found a new slowest shape |
| Review 5 | The gate, on this tree with every change in place: P1's `verify:` up to the smoke in one run (lint, format, the spec-id and suffix checks, the suite: 693 passed with 173 subtests in 110.3 s; P1's named tests: 72 with 53 subtests; the seeds' greps; the plan-shape test; the bench, worst max 129.2 ms against 200 ms, seven WARN rows, all for the searcher who sees nothing, grouped), then the smoke alone under the shared lock: 14 steps passed. No test is added (four asserts in one), so the suite's time is unchanged against review 4's measure | `.local/remediation5/gate.log`, `smoke.log` |
| Review 5 | Deferral ledger, on this amendment and the commit body: J1, deferred by the maintainer's ruling, seeded as `issues/search-time-budget.md` with its `ROADMAP.md` entry | GOAL Q14 (b) |
| Fit to main (2026-12-02) | Group-by (`main` #13) added `schemas.Group`, a task's lane, beside search's own `schemas.Group`, one kind's results; Python let the later class win without a word. Search's is now `KindResults` (`schemas.py`, `api/search.py`). Nothing else named it: no doc, test or MCP schema carries the class name. PLAN's file table and P1's checklist keep `Group` as their record | Two cycles each named a struct `Group` in one module |
| Fit to main (2026-12-02) | The update triggers in `009_search.sql` follow a row whose id changes: each names no columns after `UPDATE`, and its `WHEN` adds `old.id IS NOT new.id`. Root cause: group-by's `tests/test_group_view.py::more_rows` moves each new team to id 100,000 + k with `UPDATE team SET id = …`, so its lanes' ids name no task; the triggers watched only the searched columns, so `team_fts` kept the old rowid and the conftest tripwire (FTS5's `integrity-check`) raised "database disk image is malformed" at teardown. No app write changes an id (no `SET id` or `SET rowid` under `src/`); only that fixture reaches it. Fixed in the triggers, not the fixture: the migration says they keep the index in step "whatever door the write came through", and an id move is a plain `UPDATE` that § Invariants 3 doesn't forbid, so the gap was the index's. Naming `id` in `UPDATE OF` isn't enough: an UPDATE that spells the id `rowid` fires no `UPDATE OF id` trigger (SQLite 3.53 and 3.54). `test_the_index_follows_a_row_to_its_new_id`, for both spellings over all five kinds, was red on the triggers as they were (both cases, at `assert_index_in_step`) and is green now; with `team_fts_au` as `UPDATE OF id, name, description`, its `[id]` case passes and `[rowid]` is red. The review's equivalent survivor `trg-team-description-unwatched` no longer has its line | `.local/fit/` |
| Fit to main (2026-12-02) | The gate, on this tree: every phase's `verify:` as one run of its 21 distinct steps, in order, the smoke held out (lint, format, the spec-id and suffix checks, the suite: 756 passed with 4,096 subtests in 137.5 s; P1's named tests: 72 with 53 subtests; the doc and seed greps; the plan-shape test; the bench, worst max 126.7 ms against 200 ms, six WARN rows; P2's two files: 104 passed; P3's named tests: 32), then the smoke alone under the shared lock: 15 steps passed. A task save with the index, median µs, before and after the trigger change (load 3.2, then 4.6): title 135 → 144, notes 96 → 99, completion 24 → 27; without the triggers the same runs read 19 → 20, 17 → 18, 23 → 25, so the completion save, the one an unfiltered trigger now checks, moved within the runs' noise | `.local/fit/gate-a.log`, `gate-b.log`, `bench-pre.log`, `smoke.log` |
| Fit to main (2026-12-02) | Deferral ledger, on this amendment and the commit body: none deferred, no seed filed | |

---

## How `code-build` drives this

1. `next_phase.py` prints the next actionable phase (statuses are authoritative; the
   `current_phase` pointer is reconciled against them).
2. Pre-flight: the cycle worktree is clean, on `branch`, and `base` is reachable.
3. Execute every `[ ]` in the phase (consult `PLAN.md` / `research/` for detail).
4. Run the phase's `verify:` command — never advance on a checkbox alone.
5. Amend this file freely if reality diverges (regenerate frontmatter with `set_phase.py`; note the
   amendment in the commit body). STOP and escalate only on a **`GOAL.md` contradiction**.
6. Mark the phase `done`, advance `current_phase`, `--touch`; one `[{category}]` commit; stop and report.
