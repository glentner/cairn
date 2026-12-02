# REVIEW — Search everything: the index, `/api/v1` and the MCP

> Adversarial QA by `code-review`, run in an isolated, clean context (a subagent), graded against
> [`GOAL.md`](GOAL.md) and `AGENTS.md` § Invariants only. Every finding cites an executed command.

- **Reviewed commit:** 1334ea3  ·  **Base:** main (05c8bf1)  ·  **Date:** 2026-12-02
- **Verdict:** approved, with the maintainer's human-gate sign-off
- **Cycle:** 7, a scoped quick check of the fit to main (cycles 6, 5, 4, 3, 2 and 1 below)

## Review cycle 7 (a scoped quick check of the fit to main) — approved (2026-12-02)

After the rebase onto main (05c8bf1), the publish gate found two clashes, fixed in 1334ea3:
search's results struct shared the name `schemas.Group` with group-by's lane (renamed
`KindResults`), and group-by's tests move team ids, which the index's update triggers didn't
follow (the triggers now fire on any update and re-index when a searched column or the id
changes). Scoped to `git diff 64d2e32..1334ea3`; independent of the builder. The evidence is in
the worktree's gitignored `.local/review7/`.

- **Triggers:** each `WHEN` matches the columns its index holds. On a database built by the app's
  migrations, 69 of 69 probes pass: no re-index when nothing searched changed (the index's data
  hash unchanged, `SET id = id` included), a re-index for each searched column, the index follows
  an id or rowid move both ways, and inserts and deletes are unaffected. A negative control with
  the old team trigger reproduces the corruption.
- **Mutants:** four on the `WHEN` clauses, all killed; one shows an UPDATE that spells `rowid`
  doesn't fire an `UPDATE OF id` trigger.
- **The rename:** over HTTP and the MCP on a throwaway, lanes still carry `group: {key, id, name}`
  and search's groups are exactly `{results, more}`; the MCP answers equal the API's (11 of 11).
- **Editing 009 in place is safe:** main holds migrations 001–008 only, no remote branch or tag
  carries 009, and the version is 0.1.0.
- **Cost:** a save that changes no searched column now evaluates the trigger's condition: about
  6.1 µs against 5.1 µs per update.
- **Gate:** ruff passes; the search, upkeep, group-view and API tests pass (153). The builder's
  full gate on this head: 756 tests with 4,096 subtests, the bench's worst 126.7 ms, the smoke 15
  of 15.
- **Findings:** none.

### Human gate

`src/cairn/db/migrations/` is on the high-blast-radius list. **Signed off by the maintainer,
2026-12-02:** the trigger change in `009_search.sql` and its per-save cost.

## Review cycle 6 (a scoped quick check) — approved by ruling (2026-12-02)

Scoped to remediation 5 (9848adf..082882f): the J2 pins, GOAL Q14, and the
`issues/search-time-budget.md` seed. The evidence is in the worktree's gitignored `.local/review6/`.

- **Gate:** ruff and the format check pass; `tests/test_search.py` passes 72; the full suite runs
  866 tests with no failures (100.8 s). The browser smoke wasn't needed: nothing touched the UI.
- **J2 is fixed as named:** both of its mutants (substring, boundary ignored) now fail the chain
  test, and both survive the tests at 9848adf, so the new asserts are what kill them.
- **Q14 and the seed:** the ruling and the seed agree; R9's text is unchanged; the seed's shape,
  timing and SQLite claims check out by running them.
- **Mutants:** 25 hand-planted on `_prefix`, `every` and `some`. 20 killed; M19 and M20 equivalent
  on every string (a brute-force check over 1,863,225 pairs found no difference); M14, M22 and M23
  survive (K1).

### [LOW/CONFIRMED] K1: the pins cover J2's two instances, not every token-boundary shape

- **Where:** `tests/test_search.py`, `test_a_chain_of_prefixes_is_searched_by_its_ends`, guarding
  `src/cairn/db/search.py` → `_prefix`. The code at 082882f is correct.
- **Scenario:** under a mutant that lets a non-final token be a prefix (M14, M22), or that ignores the
  token boundary with the guard on the stripped readings (M23), `v1.2 v10.20` or `v1.2 v120` returns a
  task that doesn't match `v1.2`, twice. The suite passes either mutant.
- **Graded:** the reviewer graded it MEDIUM as a partial remediation of a named finding, and allowed
  LOW since the code is correct and the gap is R2 test coverage. The foreman grades it LOW.
- **Resolved by a LOW-only spot fix** (code-review Step 6), under the maintainer's prior authorization
  for this cycle: the reviewer's own pin (four asserts on `v1.2 v10.20` and `v1.2 v120`), which the
  reviewer showed passes at 082882f and kills M14, M22, M23 and every other non-equivalent mutant
  (`.local/review6/mutants/proposed-*.log`). Applied verbatim; ruff, the format check and
  `tests/test_search.py` pass on it.

## Review cycle 5 (a scoped quick check)

Chosen by the foreman under the maintainer's prior authorization, after remediation 4 (955c92e,
the I1 fix). The evidence is in the worktree's gitignored `.local/review5/`.

- **Gate:** green. ruff passes; pytest runs 866 tests with no failures; the smoke passes all 14
  steps; the bench's worst max is 125.3 ms.
- **I1 passes:** the prefix chains fell from 209 to 215 ms to 116 to 125 ms. The match sets and
  R5's order are the same as on 9fb68f4 in 61,272 fuzzed checks and 4,326 bench checks, with 0
  differences.
- **Mutants:** 131, with 127 killed. Cycle 4's two survivors stand
  (`trg-team-description-unwatched`, equivalent; `scrub-whole-query`, I2, not routed), and J2's
  two are new.

### Requirement → evidence

| Requirement | Evidence | Verdict |
|---|---|---|
| R2, R5 (I1's fix keeps matches and order) | `compare.log`: 61,272 fuzzed checks and 4,326 bench checks against 9fb68f4, 0 differences; each wrong reduction planted against it differs | pass |
| R9 (I1's prefix chains) | `bench.log`: the three chains at 116 to 125 ms max, worst row 125.3 ms | pass |
| R9 (other shapes of common words) | `shapes-full.log`: J1's phrase family at 201.6 to 209.1 ms max, grouped, the searcher who sees nothing | fail (J1) |
| R2, R8 (the prefix rule's edges) | `mutants.log`, `survivors.log`: two wrong `_prefix` rules survive the whole selection | gap (J2) |

### [HIGH/CONFIRMED] J1: four phrases of the commonest words pass R9's 200 ms

- **Where:** `src/cairn/db/search.py:148-185` (`every`, `some` and the tier clauses) and
  `_TIERS["task"]`: the task kind runs six tier statements, each a scan of the index for a
  searcher who sees nothing.
- **Failure scenario:** `wéjo.w wéjo.f wéjo.l fegefa.w`, four two-token phrases of the bench's
  commonest words, each ending in a common one-letter token: eight tokens, no word a prefix of
  another. On the bench's harness, 20 runs, all three searchers, every kind paged, the searcher
  who sees nothing takes 209.1 ms max grouped (p50 206.7). Its siblings (the same phrases in
  other orders and letters, in upper case) take 201.6 to 205.6 ms. It isn't caused by I1's fix:
  the same shape takes 204 to 209 ms on 9fb68f4. It is the class of cycle 4's `4 c.letter`
  (148 ms then), with the commonest first letters.
- **Evidence:** `.local/review5/evidence/shapes-screen2.log`, `shapes-full.log`,
  `shapes-on-9fb68f4.log`.
- **Routing:** to the maintainer. Ruled (2026-12-02, GOAL Q14): ship search and don't chase this
  shape in this cycle. It is recorded as a known slow shape, and its fix is seeded as
  `issues/search-time-budget.md`: a per-search time budget, past which a search stops its
  remaining work and answers what it has, marked incomplete, so R9 holds for every query by
  construction.

### [MEDIUM/CONFIRMED] J2: two wrong prefix rules survive the whole selection

- **Where:** `src/cairn/db/search.py:145`, `return ka != kb and kb.startswith(ka)`.
- **Failure scenario:** two mutants of it survive every test.
  - `prefix-substring` (`ka in kb`): `bee ee` then treats `ee` as a prefix of `bee` and finds
    "Bee hive", which holds no word starting `ee`, against R2.
  - `prefix-across-tokens` (spaces ignored): `ab a.b` then treats each word as the other's
    prefix, writes `()` and raises `OperationalError: fts5: syntax error`, against R8.
- No test has a word inside another without starting it, or two words that differ only at a
  token boundary.
- **Evidence:** `.local/review5/evidence/mutants.log`, `survivors.log`.
- **Routing:** fix now. Add two asserts to `test_a_chain_of_prefixes_is_searched_by_its_ends`:
  that `every` and `some` of `["bee", "ee"]` write both words, and that `index.words("ab a.b")`
  writes both.

## Review cycle 4 (a scoped quick check)

Chosen by the foreman under the maintainer's prior authorization, after remediation 3 (08c7ad1).
The evidence is in the worktree's gitignored `.local/review4/`.

- **Gate:** green. ruff passes; pytest runs 865 tests with no failures; the smoke passes all 14
  steps; the bench's worst max is 122.9 ms.
- **H1 passes:** a 600 KB MCP query takes 6.2 ms (was 780 ms); every other size-driven path is
  under 10 ms.
- **H3 passes:** "Revenue forecast" ranks first for `rev review`, through the route and the MCP,
  tasks and teams. Keeping a word another starts changes no match set in 1,500 fuzzed queries
  across five kinds, and every changed ranking matches `docs/api.md`'s rule.
- **H5 and Q13 pass.** A cut word's phrase matches Q12's text in 4,000 random queries; plain
  queries match Q10 in 4,000.
- **Mutants:** 113, with 111 killed: one equivalent (as before) and I2.

### [HIGH/CONFIRMED] I1: a chain of prefixes passes R9's 200 ms

- **Where:** `src/cairn/db/search.py`. Q12 keeps every word another starts, and each kept word
  enters every tier statement up to three times.
- **Failure scenario:** `w wéj wéjo f feg fege fegef fegefa`, the prefixes of the bench's two
  commonest words, eight tokens, takes up to 215 ms for the searcher who sees nothing, grouped.
  Dropping the words another starts gives the same matches in about 120 ms. The bench has no
  such row, so the gate passed.
- **Routing:** match by the words no other starts, which finds the same rows, and keep every word
  only where R5's order needs it, the title tier. Add prefix-chain rows to the bench.

### [LOW] I2: scrubbing before the cut would go unseen

- The mutant that scrubs the whole query before the 1,024-character cut gives the same output for
  every input and costs 89 ms per 16 MB, below what the timing test sees. The code scrubs after
  the cut. Not routed.

## Review cycle 3

Scoped to cycle 2's findings, the foreman's fix for G3 and G4 (1bd7d4b) and the remediation
(654a7cb). The evidence is in the worktree's gitignored `.local/review3/`.

- **Gate:** green. ruff passes; pytest runs 862 tests with no failures; the smoke passes all 14
  steps; the bench's worst max is 123.8 ms.
- **Fixed in the class:** G1 (the first eight distinct words, through the route and the MCP), G2's
  correctness (words read by the index's own tokenizer: no wrong drop in 5,998 fuzzed queries;
  the ASCII path equals the tokenizer on 50,000 random strings), G3, G4, G5, and accent level 2
  in all five kinds. Excerpts run only on rows already found, so their fold can't change what
  matches or for whom.
- **Mutants:** 101, with 93 killed. All of cycle 2's kills hold.

### Findings

#### [MEDIUM/CONFIRMED] H1: a very long MCP query is slow again

- **Where:** `src/cairn/db/search.py`, `words()`. Each new non-ASCII word is read through the
  tokenizer (about 24 µs), and a query whose words all read alike is read to its end.
- **Failure scenario:** a 600 KB MCP query of case variants of one word takes 0.8 s, against R9's
  200 ms. The route is unaffected: the request line is capped at about 16 KB.
- **Routing:** bound what is read. Ruled as GOAL **Q12**: only the first 1,024 characters.

#### [MEDIUM/CONFIRMED] H2: eight words of many tokens are slow

- **Where:** `search.py`, the cap counts words, but a word of 64 characters can be a phrase of 8–13
  tokens. Predates the remediation.
- **Failure scenario:** eight words like `wéjo.fegefa.wéjo…` take 1.3 s on the bench database.
- **Routing:** ruled as GOAL **Q12**: the cap counts tokens, eight in all.

#### [MEDIUM/CONFIRMED] H3: dropping a word another starts changes R5's order

- **Where:** `search.py`, the implied-word rule. It changes no match, but it changes which tier a
  row ranks in.
- **Failure scenario:** `rev review` ranks "Quarterly numbers" (notes "revenue review") above
  "Revenue forecast", though only the second has every word in its title. The tests pinned the
  rule, not R5.
- **Routing:** keep such words (Q12). Pin R5 with that pair.

#### [MEDIUM/CONFIRMED, ruled] H4: only Latin accents are ignored

- `σισ` doesn't find "Σίσυφος". The index has always folded this way. Ruled as GOAL **Q13**: R2's
  accents are the ones unicode61 folds; the rest is seeded for the maintainer.

#### [LOW/CONFIRMED] H5: three reachable behaviours are unpinned

- A word's tokens keep their order and repeats (`café.bar bar.café` is two words).
- A page token is refused for a query that reads differently (`ada.pem` against `ada pem`, R10).
- Reading words is safe under concurrent requests (the tokenizer's lock).
- **Routing:** pin all three.

### Noted, not routed

- `cut-before-implied` survives; with implied words kept (Q12), it no longer has a meaning.
- `trg-team-description-unwatched` stays equivalent.

## Human-gate triggers (cycle 3)

This is the last cycle. Under the maintainer's prior authorization, the foreman ruled Q12 and Q13,
and routes H1–H3 and H5 to a third remediation and a scoped check. Anything the maintainer would
change becomes a follow-up issue.

## Review cycle 2

Scoped to cycle 1's findings, the remediation (bcafcf2) and the rebase fit onto main (4401028,
ece0de7). The evidence is in the worktree's gitignored `.local/review2/`.

- **Gate:** green. ruff passes; pytest runs 859 tests with no failures. The smoke was not re-run,
  because no mutant touches the browser path; it passed on this head in the foreman's gate.
- **Fixed in the class:** F3 (no non-admin answer carries an email, whichever field matched, on the
  route and the MCP), F4 ("cafe" finds "Café" in all five kinds), F5 (no real person in the diff),
  and both lows (`_snapshot`, an empty `kind=`).
- **The rebase fit's data path:** a populated version-8 database takes a `pre-v9` backup, applies
  009 alone and keeps every earlier object and row. `pending()` and the `_search.sql` lookup still
  find it with a made-up 010 present. All four upgrade tests (006–009) pin their own version.
- **Mutants:** cycle 1's 67 all apply on this head, and all are killed but one equivalent
  (`trg-team-description-unwatched`: `teams.update` always sets `name` too). Of 17 new mutants, two
  survive: findings G1 and G5.

### Requirement → evidence

| Item | Status |
|------|--------|
| F1 (Q10's cap is exact) | ✅ for plain words; ❌ in the class: G1, G5 |
| R2 (every word, every kind) | ❌ G2, on an edge path (predates the remediation) |
| F3, F4, F5, the two lows | ✅ |
| Rebase fit | ✅ data; ❌ G3, G4 in the files |

### Findings

#### [MEDIUM/CONFIRMED] G1: a 9th distinct word is searched when it extends one of the first eight

- **Where:** `src/cairn/db/search.py:64-73`, `words()`. Words another word starts ("implied") are
  dropped across the whole query before the cap, so a later word moves into the first eight.
- **Failure scenario:** `b c d e f g h i budge` searches `c d e f g h i budge`, where Q10 says
  `b`…`i`. On a real server, through `/api/v1` and the MCP, it finds only the task holding "Budge".
  The mutant `implied = set()` survives, and its output is Q10's reading. `docs/api.md:174-175`
  describes the code's rule.
- **Routing (the class):** the first eight distinct words are chosen before anything else is
  dropped; an implied word is dropped only among those eight. Pin the 9th-word-extends case.

#### [MEDIUM/CONFIRMED] G2: a word can be dropped where Python's fold and the index's disagree

- **Where:** `src/cairn/db/search.py:65-71`. Repeats and implied words are decided by `fold()`
  (NFKD plus casefold); the index folds with unicode61, which keeps `ß` and non-Latin accents.
- **Failure scenario:** `strass` finds nothing, yet `strass straße` finds "Straße repaving"; `σισ
  σίσυφος` finds "Σίσυφος boulder" though `σισ` alone finds nothing. `words("ss ß")` is `['ss']`.
- **Routing (the class):** two words are the same, or one implies the other, only if the index
  would read them so. Pin `ß` and a Greek accent.

#### [MEDIUM/CONFIRMED] G3: the architecture map still calls 008 the search index

- **Where:** `docs/architecture.md:17-18`. The rebase fit fixed line 72 and missed this one.
- **Routing:** say 009. Grep the diff for any other stale 008.

#### [CRITICAL by § Invariants 3, no practical effect] G4: the diff edits main's shipped 008

- **Where:** `src/cairn/db/migrations/008_view_settings.sql:1`. The rebase fit changed its header
  comment from "version 7" to "version 8". A shipped migration is never edited. The schema it builds
  is identical, and no checksum is kept.
- **Routing:** drop the hunk. The wrong comment on main is not this cycle's to fix.

#### [LOW/CONFIRMED] G5: the repeat pin doesn't see a case-sensitive repeat

- **Where:** `tests/test_search.py:273`. The pin writes `venue VENUE`, whose first spelling is
  already lower-case, so a mutant keying repeats on the raw word survives.
- **Routing:** write the repeat as `VENUE venue`.

### Noted, routed with this round

- **Accent level 1 survives for all five kinds.** "pho" finds "Phở" and "lu" finds "Lǚ" only at
  `remove_diacritics 2`. Pin one per kind; it is F4's class one layer down.

### Noted, not routed

- `cut-before-implied` differs only when two query words share their first 64 characters.
- F2 (timing) is unchanged: the remediation changed no runtime code. Q11 rules it out of scope.

## Human-gate triggers (cycle 2)

G4 touches a shipped migration. Its routing removes the edit, so nothing is left for the maintainer
to sign off. The maintainer's prior authorization covers the rest.

## Review cycle 1

- **Reviewed commit:** ad63102  ·  **Base:** main (c19c1ce)  ·  **Date:** 2026-12-02
- **Verdict:** changes-requested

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
