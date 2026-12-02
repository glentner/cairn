# GOAL — Search everything: the index, `/api/v1` and the MCP

> **Origin spec.** The *what* and *why*, the locked contract review grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md), written at the plan step.

- **slug:** search
- **kind:** feature
- **appetite:** big · *a new capability under the whole app: a schema change on a
  high-blast-radius path (`src/cairn/db/migrations/`), every write that changes searchable words,
  the visibility rule, and the coupled `/api/v1`–MCP–docs core. The palette that puts it on screen
  is the next cycle's (Q1).*

## Problem

Cairn has no search. Finding a task means knowing which project it lives in and scrolling;
finding the comment where something was decided means opening tasks one by one. A model working
over the MCP is worse off: it can list a project's tasks, but it can't ask "where did we talk
about the budget?" without reading everything it can see, one call at a time. The frozen design
planned full-text search over task titles and notes "if the spike reaches search" (design §3,
SQLite); it didn't.

The maintainer widened the seed on 2026-12-01: one "search everything" box, opened with Cmd+K
(Ctrl+K) from anywhere, that finds projects, people, tasks and comments and goes to them; and the
same search through `/api/v1` and an MCP tool that answer alike. At the gate the same day it was
split in two (Q1): this cycle builds the search and its two doors for programs and models; the
palette follows as `issues/search-palette.md`.

Confirmation reads on `main` (fe476d5):

- Nothing searches today: no route, fragment, API route or MCP tool (`src/cairn/`).
- A project has a name, an icon and a colour, but **no description**
  (`001_initial.sql`, `project`). A team has a name and a description.
- People: every signed-in person sees every active person, in the pickers and through
  `GET /api/v1/users` and `list_people`; a person's email only to an admin
  (`cairn.web.api.read.people_for`). Disabled people are left out of both. Every signed-in person
  sees every team, and each team has a page (`/teams/<id>`: its members and the open tasks the
  viewer can see).
- **There is no page for a person.** People appear in pickers, on team pages and in
  `/admin/people` (admins only).
- A trashed task and a deleted comment are kept with `deleted_at` set and hidden everywhere.
- `/t/<id>` loads by itself: the task's project (or My Tasks) with the pane open. A comment has
  an anchor in the pane (`comment-<id>`).
- The list's keys `j`, `k`, `x`, `n` and Enter are already built (`static/js/cairn.js`, `KEYS`,
  from the spike's polish commit); they ignore any chord with Cmd, Ctrl or Alt held, and stand
  down while a dialog is open. `issues/keyboard-shortcuts.md` says they were never built: that
  seed is stale (Related materials).
- The MCP has fifteen tools; none searches.

## Outcome / vision

Anyone signed in types a few letters of whatever they remember and is one step from the task,
project, person, team or comment they meant. It is forgiving of case and accents, and never
surprising. It can only show what the person could already find by clicking around, so it never
becomes a way to learn that something private exists.

This cycle delivers that search to programs and models. A model with a key asks through the MCP
and gets the answer the person would get, so "find the task about X and comment on it" takes two
calls. A program gets the same through `/api/v1`, with paging for when five of a kind isn't
enough. The palette (`issues/search-palette.md`) then shows the same answers to people, so what
this cycle returns is shaped for a box that fills as you type.

Search keeps up with every change as it is made, through any door, and costs saving a task
nothing anyone would notice.

## Acceptance criteria (the contract)

"A search" is a query from a signed-in person through `/api/v1` or the MCP, and every criterion
holds for both. "The searcher" is the key's owner. "Can see" is § Invariants § 1.

- **R1** — WHEN a person searches, Cairn SHALL find tasks by their title or notes, projects by
  their name, people by their display name or username, teams by their name or description, and
  comments by their body. A subtask is a task. (Q2)
- **R2** — The search SHALL ignore case and accents, match each word of the query against the
  start of a word in the text, and return only things that match every word: `bud rev` finds
  "Budget review", and `resume` finds "Résumé notes". (Q4)
- **R3** — The search SHALL never return, count or hint at anything the searcher can't see: a
  task only when it is visible to them, a project only when it is, a comment only when its task
  is, and in each result only the task's homes they can see. A query that matches only things
  they can't see SHALL answer exactly as one that matches nothing.
- **R4** — The search SHALL leave out trashed tasks, every comment on one, deleted comments and
  disabled people. It SHALL find completed tasks and archived projects, and mark them so. Any
  signed-in person SHALL find any active person; an email SHALL match, and show in a result, only
  for an admin. (Q2, Q3)
- **R5** — Results SHALL come grouped by kind, in the order tasks, projects, people, teams,
  comments. Within a kind, a match in a title or name SHALL come before a match only in notes, a
  description or a body; an open task before a completed one; a live project before an archived
  one; remaining ties in one order that `docs/api.md` states. Each group SHALL say whether more
  results exist than it returned. (Q5)
- **R6** — WHEN anything search matches on changes, through the web, `/api/v1` or the MCP, the
  next search SHALL reflect it: a task's title or notes (a value restored from its history
  included), a project's name, a person's names or disabled state, a team's name or description,
  a comment added, edited or deleted, a task trashed or restored, a task's homes, a project's
  visibility.
- **R7** — WHEN a database from the release before this one is upgraded, everything already in
  it SHALL be found without any further step; and a backup restored with `cairn restore` SHALL
  answer every search as the database it was taken from did.
- **R8** — IF the query holds quotes, `*`, `-`, `:`, `^`, brackets, or the words `AND`, `OR`,
  `NOT` or `NEAR`, THEN Cairn SHALL search for them as plain text and answer normally, never with
  an error. A blank query SHALL answer with no results.
- **R9** — WITH a database of 25,000 tasks with notes, 100,000 comments, 300 projects, 200
  people and 50 teams, a search SHALL answer in under 200 ms, not counting the network. (Q6)
- **R10** — `GET /api/v1/search` SHALL answer a search grouped by kind (R5), up to a limit per
  kind (5 unless given, at most 50); and, given one kind, as a single list of that kind that
  pages, each page carrying what to send for the next. Each result SHALL carry its kind, id,
  title or name, a short plain-text excerpt around the match, and its web link; a task also its
  visible homes, whether it is completed, and its parent; a comment its task's id and title and
  its author; a person their username (and email, for an admin); a project whether it is
  archived or private. An unknown kind, a bad limit or a stale page token SHALL answer 400
  naming the parameter. (Q7)
- **R11** — The MCP SHALL offer a read-only `search` tool that takes the route's arguments and,
  for the same person and query, answers with exactly the results `/api/v1` gives, in the same
  order and shape. Its description SHALL say enough to use it without the docs, and
  `docs/api.md` and `docs/mcp.md` SHALL describe the route and the tool. (Q7)

## Non-goals (no-gos)

- **Anything on screen: the palette and a person's page.** Cmd/Ctrl+K, the search control at
  every width, results as you type, the keys, where a result goes, a person's page and the empty
  box are `issues/search-palette.md`'s (Q1, Q8, Q9). This cycle changes no template and no static
  file.
- **Custom field values** in search, text fields included (Q2).
- **Project descriptions.** Projects have none; adding one is its own change.
- **Attachments**, by name or by content, and links' titles.
- **Search syntax:** filters (by assignee, due date, project), operators, quoted phrases, saved
  searches. Every character is text (R8).
- **Typo tolerance, stemming and mid-word matches** (`port` does not find "report") (Q4).
- **Searching history:** the activity log and the field library's log.
- **Who sees whom.** People stay visible to everyone signed in, as today; search follows that
  rule and doesn't change it.

## Clarifications

Ruled at the human gate on 2026-12-01: every question took its recommended answer, (a). The
options not taken are kept below for the record.

- **Q1 (2026-12-01, resolved: a):** One cycle, or two? Eighteen criteria and two deliverables (the
  search with its route and tool; the palette with a new person page) were well over the size
  breaker. **Ruled (a), at the human gate.**
  - **(a) Ruled. Two cycles.** This cycle, `search`, keeps the search itself (R1–R11): kept
    current, through `/api/v1` and the MCP. The palette's seven criteria, shaped here as R12–R18,
    moved to the new seed `issues/search-palette.md` (renumbered R1–R7 there), filed in this
    ruling's commit with Q8's and Q9's rulings, and shaped next. The slug still fits, so nothing
    is renamed. The API and the MCP are useful at once, and the palette then builds on a route
    review has already graded.
  - **(b)** One cycle, all eighteen criteria, in one PR.
  - **(c)** The palette first, over a web-only search; the API and the MCP later.
- **Q2 (2026-12-01, resolved: a):** What each kind matches on? **Ruled (a), at the human gate.**
  - **(a) Ruled.** Tasks: title and notes. Projects: name (there is no description). People:
    display name and username, and email for an admin only. Teams: name and description.
    Comments: body. Teams join the maintainer's four kinds because every signed-in person sees
    every team and each has a page. Custom field text values stay out: a value belongs to the
    task, but the field may be shown only by a home the searcher can't see, so matching on it
    risks revealing words from a private project; that needs its own ruling.
  - **(b)** As (a), and custom fields of type text, but only those shown by a home the searcher
    can see.
  - **(c)** As (a), without teams.
- **Q3 (2026-12-01, resolved: a):** What is left out, and what is only marked? **Ruled (a), at
  the human gate.**
  - **(a) Ruled.** Left out: trashed tasks and every comment on one, deleted comments, disabled
    people (as the pickers and `/api/v1/users` leave them out). Found but marked: completed
    tasks and archived projects, both still reachable by their links today. A task in an
    archived project stays findable as long as the task is visible.
  - **(b)** As (a), and completed tasks left out unless the query asks for them.
- **Q4 (2026-12-01, resolved: a):** How loosely words match? **Ruled (a), at the human gate.**
  - **(a) Ruled. Word starts,** every word required, case and accents folded (R2). No typo
    tolerance, no stemming, no mid-word matches.
  - **(b)** Anywhere in a word, from three letters: `port` finds "report".
- **Q5 (2026-12-01, resolved: a):** Grouping, order and how many? **Ruled (a), at the human
  gate.**
  - **(a) Ruled. Grouped by kind** in the order tasks, projects, people, teams, comments, ranked
    within a kind as R5 says, five of each by default. Tasks lead because they are what people
    look for most.
  - **(b)** One ranked list of every kind together.
  - **(c)** Grouped, with projects, people and teams first.
- **Q6 (2026-12-01, resolved: a):** How search stays fast, and the bound? **Ruled (a), at the
  human gate.**
  - **(a) Ruled. A full-text index** (SQLite FTS5, as the frozen design planned), added by a new,
    additive migration that also fills it from the existing data (R7), and kept current in the
    same transaction as every write R6 names. Visibility is applied when searching, not stored,
    so a project going private or a task changing homes needs no reindex. The bound is R9's
    200 ms on that generated database. The plan measures what keeping the index costs a task
    save, before and after, and reports it at the gate for the maintainer to judge; there is no
    budget for it in the profile today.
  - **(b)** `LIKE` over the tables, no migration.
  - **(c)** (a), with a smaller R9 database or a looser bound.
- **Q7 (2026-12-01, resolved: a):** Names, paging and shape? **Ruled (a), at the human gate.**
  - **(a) Ruled.** `GET /api/v1/search?q=…&kind=…&limit=…&cursor=…` and the MCP tool
    `search(query, kind?, limit?, cursor?)`, `kind` one of `task`, `project`, `person`, `team`,
    `comment`. Without `kind`: `{"tasks": {"results": […], "more": bool}, "projects": …}`, up to
    `limit` each. With `kind`: `{"results": […], "next": <cursor or null>}`. A result is
    `{kind, id, title, excerpt, url, …}` with R10's extras per kind; `excerpt` is plain text with
    no markup, so a client never renders HTML from the API, and the palette marks the matching
    words itself. One function answers both doors; the tool is thin over it (§ Invariants § 7).
  - **(b)** One route and one tool per kind.
- **Q8 (2026-12-01, resolved: a; the palette's):** What a person result opens, when no person
  page exists? **Ruled (a), at the human gate.** Carried into `issues/search-palette.md`.
  - **(a) Ruled. A new person page,** modelled on a team's page: a person's name, username and
    teams, and the open tasks assigned to them that the viewer can see.
  - **(b)** Narrow the palette to that person's tasks; no new page.
  - **(c)** People only through the API and the MCP until a person page exists.
- **Q9 (2026-12-01, resolved: a; the palette's):** The empty palette? **Ruled (a), at the human
  gate.** Carried into `issues/search-palette.md`.
  - **(a) Ruled. A hint line only;** recent items and quick actions deferred to their own seed.
  - **(b)** Recently opened items, kept in the browser.
  - **(c)** Quick actions in the empty box.

- **Q10 (2026-12-02, resolved: a; review cycle 1):** A long query, R2 against R9? **Ruled (a)
  by the foreman, under the maintainer's prior authorization of this cycle's gates.** The plan
  raised it (PLAN § 5, question 2) when a 400-word query took a second. If the maintainer wants
  it changed, it becomes a follow-up issue.
  - **(a) Ruled.** A query is searched by its first eight distinct words, each read to its first
    64 characters. Words past those aren't searched: never refused (R8), and said so in
    `docs/api.md`. R2's "every word" means every word searched.
  - **(b)** No cap, and R9 widened for long queries.
- **Q11 (2026-12-02, resolved: a; review cycle 1):** Is response time a "hint" under R3? **Ruled
  (a) by the foreman, under the maintainer's prior authorization;** seeded for the maintainer in
  `issues/search-timing.md`.
  - **(a) Ruled.** R3 covers what an answer holds: its results, counts, order, `more`, page tokens
    and errors. It doesn't cover how long the answer takes.
    - **Why:** applying visibility at search time (Q6 (a)) makes a word with thousands of hidden
      matches measurably slower (review 1: 1 ms with none, 9 ms with 5,000). Below about 100 it
      is indistinguishable.
    - **Docs:** `docs/api.md` says so.
  - **(b)** Make the time independent of hidden matches. That means a different index design, so
    it is its own cycle.
- **Q12 (2026-12-02, resolved: a; review cycle 3):** Q10's cap against R9, for long queries and
  words of many tokens? **Ruled (a) by the foreman, under the maintainer's prior authorization.**
  Review 3 found a 600 KB MCP query taking 0.8 s, and eight 11-token words taking 1.3 s.
  - **(a) Ruled.** Only a query's first 1,024 characters are read. The cap counts what the index
    searches: its tokens. A word is read as the index reads it, so `a.b` is the phrase of its two
    tokens. Words are taken in order, each cut to 64 characters, skipping one whose reading
    repeats an earlier one's, until eight tokens are taken. A word that would pass eight is cut
    to the tokens that fit. A word that another word starts is kept: dropping it changes no
    match, but it changes the order R5 gives. A plain query of single-token words is searched
    exactly as Q10 says. `docs/api.md` says so.
  - **(b)** Count words, not tokens, and widen R9 for words of many tokens.
- **Q13 (2026-12-02, resolved: a; review cycle 3):** Which accents does R2 ignore? **Ruled (a) by
  the foreman, under the maintainer's prior authorization;** seeded for the maintainer in
  `issues/search-non-latin-accents.md`.
  - **(a) Ruled.** The ones the index's tokenizer folds (unicode61, `remove_diacritics 2`): the
    diacritics of Latin script. Marks of other scripts, such as the Greek tonos, are kept, so
    `σισ` doesn't find "Σίσυφος". `docs/api.md` says so.
  - **(b)** Fold every script's marks. That means a different tokenizer, so it is its own cycle.
- **Q14 (2026-12-02, resolved: b; review cycle 5):** A shape of common words that passes R9's
  bound? **Ruled (b) by the maintainer;** seeded in `issues/search-time-budget.md`. Review 5
  found four two-token phrases of the bench's commonest words, each ending in a common
  one-letter token (`wéjo.w wéjo.f wéjo.l fegefa.w`), taking up to 209 ms for the searcher who
  sees nothing, grouped. Reviews 3, 4 and 5 each found a new slowest shape.
  - **(a)** Fix this shape now, in this cycle.
  - **(b) Ruled. Ship search, with the time budget seeded.** R9 holds on every bench row and on
    every shape reviews 1 to 5 timed, except this phrase family, which tops out at about 209 ms
    and is left to the seed. The seed adds a per-search time budget: a search that runs past it
    stops its remaining work and answers what it has, marked incomplete, so R9 holds for every
    query by construction. R9's text is unchanged.
  - **(c)** Build the time budget now, in this cycle.

## Related materials

- Seed: `issues/search.md` (Problem and Outcome rewritten to the maintainer's scope; retitled at
  the gate).
- Follow-up: `issues/search-palette.md`, the palette and a person's page, built on R10's route.
- Source: the maintainer's scope of 2026-12-01 (a Cmd+K palette over projects, people, tasks and
  comments; the same search through `/api/v1` and the MCP), and its ruling at the gate the same
  day.
- Frozen design: `spec/spike-0.1.0/DESIGN.md` §3 → SQLite ("FTS5 over task titles and notes, if
  the spike reaches search"). It says nothing of a palette or of a person's page.
- **`issues/keyboard-shortcuts.md`** is stale: `j`, `k`, `x`, `n` and Enter are on `main`
  (`cairn.js`, `KEYS`). Its re-triage is the foreman's. Neither search seed absorbs it; the
  palette's Cmd/Ctrl+K is a chord, which the list's handler already ignores.
- In flight on other branches: `list-sort`, `section-groups`, `team-field`, subtask rows. This
  cycle adds a migration (numbering: whichever lands second renumbers) and a tool to
  `src/cairn/web/mcp.py` (not `list_tasks`). Subtask rows may change how R10 shows a task's
  parent. `team-field` adds a field type, which doesn't matter here since field values aren't
  searched (Q2).
- Invariants: `AGENTS.md` § Invariants § 1 (visibility, one rule; invisible answers like
  missing), § 3 (additive migrations, one writer: the index kept in the write's own
  transaction), § 7 (the tool is thin over `/api/v1`). High-blast-radius paths:
  `src/cairn/db/migrations/`, `src/cairn/db/migrate.py`, `src/cairn/web/mcp.py`, and
  `src/cairn/db/visibility.py` if the rule gains a fragment for comments.
- Source paths: `src/cairn/db/visibility.py`, `src/cairn/db/tasks.py`, `comments.py`,
  `projects.py`, `users.py`, `teams.py`, `src/cairn/db/migrations/`, `src/cairn/backup.py` (R7),
  `src/cairn/web/api/` (`read.py`, `schemas.py`), `src/cairn/web/mcp.py`, `docs/api.md`,
  `docs/mcp.md`, `docs/architecture.md`.
