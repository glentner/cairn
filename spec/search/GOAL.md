# GOAL — Search everything, in the web, `/api/v1` and the MCP

> **Origin spec.** The *what* and *why*, the locked contract review grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md), written at the plan step.

- **slug:** search
- **kind:** feature
- **appetite:** big · *a new capability across the whole stack: a schema change on a
  high-blast-radius path (`src/cairn/db/migrations/`), every write that changes searchable words,
  the visibility rule, the coupled `/api/v1`–MCP–docs core, and a new piece of the shell at every
  width. Over the size breaker: Q1 recommends two cycles.*

## Problem

Cairn has no search. Finding a task means knowing which project it lives in and scrolling;
finding the comment where something was decided means opening tasks one by one. A model working
over the MCP is worse off: it can list a project's tasks, but it can't ask "where did we talk
about the budget?" without reading everything it can see, one call at a time. The frozen design
planned full-text search over task titles and notes "if the spike reaches search" (design §3,
SQLite); it didn't.

The maintainer widened the seed on 2026-12-01: one "search everything" box, opened with Cmd+K
(Ctrl+K) from anywhere, that finds projects, people, tasks and comments and goes to them; and the
same search through `/api/v1` and an MCP tool that answer alike.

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

Anyone signed in presses Cmd+K, or taps the search control on the phone, types a few letters of
whatever they remember, and is one Enter or tap away from the task, project, person, team or
comment they meant. It feels like the rest of Cairn: soft, quick, forgiving of case and accents,
and never surprising. It can only show what the person could already find by clicking around,
so it never becomes a way to learn that something private exists.

A model with a key asks the same question through the MCP and gets the same answer the person
would see, so "find the task about X and comment on it" takes two calls. A program gets the same
through `/api/v1`, with paging for when five of a kind isn't enough.

Search keeps up with every change as it is made, through any door, and costs saving a task
nothing anyone would notice.

## Acceptance criteria (the contract)

"A search" is a query from a signed-in person through the palette, `/api/v1` or the MCP, and
every criterion in Part A holds for all three. "The searcher" is that person, or the key's owner.
"Can see" is § Invariants § 1. R1–R11 (Part A) and R12–R18 (Part B) are numbered so that Q1's
split moves Part B out without renumbering.

### Part A — Search itself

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

### Part B — The palette (Q1: a follow-up cycle)

- **R12** — WHEN a signed-in person presses Cmd+K on macOS, or Ctrl+K elsewhere, on any page,
  even while typing in a field, Cairn SHALL open the search palette with its box focused. WHEN
  they press Esc or the chord again, it SHALL close, change nothing, and give focus back where it
  was. WHILE it is open, the list's keys SHALL NOT act on the list behind it.
- **R13** — Every signed-in page SHALL show a search control, at every width and without opening
  the drawer, that opens the palette by click or tap. At a phone viewport (393 × 852, touch on)
  the palette SHALL fill the screen, and the on-screen keyboard SHALL NOT cover the results.
- **R14** — WHILE the person types, the palette SHALL show the results `/api/v1` gives that person
  for the box's text (up to five of a kind), in the same order, under a heading per kind. Each
  result SHALL show its title or name with the matching words marked, and its context: a task's
  visible homes and completed state, a comment's task and author, a person's username, a
  project's archived or private mark. A group with more SHALL offer the rest of its kind, and a
  query that finds nothing SHALL get a friendly line.
- **R15** — The first result SHALL be highlighted. Up and Down SHALL move the highlight through
  every group in order, and Enter, a click or a tap SHALL open the highlighted result. A screen
  reader SHALL announce the box as a combobox and each result as the highlight reaches it.
- **R16** — Opening a result SHALL go where its link goes and push the URL: a task as `/t/<id>`
  opens it; a comment as its task, scrolled to that comment and marked; a project at
  `/p/<id>`; a team at `/teams/<id>`; a person at their page (R17).
- **R17** — A person's page SHALL show their display name, username and teams, and the open tasks
  assigned to them that the viewer can see, each opening in the pane as on a team's page; their
  email only to an admin. A disabled or unknown person's page SHALL answer 404. (Q8)
- **R18** — WHILE the box is empty, the palette SHALL show a short line saying what it searches
  and the shortcut, and no results. (Q9)

## Non-goals (no-gos)

- **Custom field values** in search, text fields included (Q2).
- **Project descriptions.** Projects have none; adding one is its own change.
- **Attachments**, by name or by content, and links' titles.
- **Search syntax:** filters (by assignee, due date, project, kind in the box), operators,
  quoted phrases, saved searches. Every character is text (R8).
- **Typo tolerance, stemming and mid-word matches** (`port` does not find "report") (Q4).
- **Recent items and quick actions** in the empty palette (Q9).
- **Narrowing a list** (filter-as-you-type on a project's list or My Tasks). The palette goes to
  things; it doesn't filter the page behind it.
- **Searching history:** the activity log and the field library's log.
- **Offline search.** The service worker never caches an API answer (§ Invariants § 8).
- **Other keys:** `/` to open search, a key list on `?`, and anything else of
  `issues/keyboard-shortcuts.md`.
- **Who sees whom.** People stay visible to everyone signed in, as today; search follows that
  rule and doesn't change it.

## Clarifications

Open questions for the human gate. Each carries its options and a **Recommended** one; none is
resolved until the gate rules.

- **Q1 (2026-12-01):** One cycle, or two? Eighteen criteria and two deliverables (the search
  with its route and tool; the palette with a new person page) are well over the size breaker.
  [NEEDS CLARIFICATION: split?]
  - **(a) Recommended. Two cycles.** This cycle, `search`, keeps Part A (R1–R11): the search,
    kept current, through `/api/v1` and the MCP. Part B (R12–R18) moves to a new seed,
    `issues/search-palette.md`, filed by the foreman at the ruling with these criteria and Q8 and
    Q9's rulings as its draft, and shaped next. The slug still fits, so nothing is renamed. The
    API and the MCP are useful at once, and the palette then builds on a route that review has
    already graded, with R14's "same results as `/api/v1`" checkable from day one.
  - **(b) One cycle,** all eighteen criteria. One review covers it all, but a schema change, the
    coupled core and a new shell piece at every width land in one PR, and a problem in any one
    holds up the rest.
  - **(c) Palette first,** over a simple search in the web only; the API and the MCP later. The
    maintainer's model is the reverse, and the palette would then be built before the result
    shape it shows is settled.
- **Q2 (2026-12-01):** What each kind matches on? [NEEDS CLARIFICATION: matched text]
  - **(a) Recommended.** Tasks: title and notes. Projects: name (there is no description).
    People: display name and username, and email for an admin only. Teams: name and
    description. Comments: body. Teams join the maintainer's four kinds because every signed-in
    person sees every team and each has a page, so they cost one more kind and nothing new to
    show. Custom field text values stay out: a value belongs to the task, but the field may be
    shown only by a home the searcher can't see, so matching on it risks revealing words from a
    private project; that needs its own ruling.
  - **(b)** As (a), and custom fields of type text, but only those shown by a home the searcher
    can see. Useful for fields like "Reference"; the extra visibility condition is new ground for
    § 1 and a review risk.
  - **(c)** As (a), without teams: the maintainer's four kinds exactly.
- **Q3 (2026-12-01):** What is left out, and what is only marked? [NEEDS CLARIFICATION: hidden
  vs marked]
  - **(a) Recommended.** Left out: trashed tasks and every comment on one, deleted comments,
    disabled people (as the pickers and `/api/v1/users` leave them out). Found but marked:
    completed tasks and archived projects, both still reachable by their links today. A
    task in an archived project stays findable through it as long as the task is visible.
  - **(b)** As (a), and completed tasks left out too, unless the query asks (a toggle or a
    `completed` parameter). Fewer stale hits, but "that thing we finished last month" is a
    common search.
- **Q4 (2026-12-01):** How loosely words match? [NEEDS CLARIFICATION: matching]
  - **(a) Recommended. Word starts,** every word required, case and accents folded (R2). What
    people expect of a palette: `bud` finds "budget". No typo tolerance, no stemming, no
    mid-word matches.
  - **(b) Anywhere in a word,** from three letters: `port` finds "report". Catches more, ranks
    worse, makes the stored index several times larger, and one- and two-letter queries then
    find nothing.
- **Q5 (2026-12-01):** Grouping, order and how many? [NEEDS CLARIFICATION: ranking]
  - **(a) Recommended. Grouped by kind** in the order tasks, projects, people, teams, comments,
    ranked within a kind as R5 says, five of each by default. Grouping makes a mixed list easy to
    scan and keeps a flood of comment hits from burying the one project. Tasks lead because they
    are what people look for most.
  - **(b) One ranked list** of every kind together. Best match first regardless of kind, but
    ranking a person against a comment is arbitrary, and the palette loses its headings.
  - **(c) Grouped,** with projects, people and teams first: the short, navigational kinds on top,
    then tasks and comments.
- **Q6 (2026-12-01):** How search stays fast, and the bound? [NEEDS CLARIFICATION: index and
  budget]
  - **(a) Recommended. A full-text index** (SQLite FTS5, as the frozen design planned), added by
    a new, additive migration that also fills it from the existing data (R7), and kept current in
    the same transaction as every write R6 names. Visibility is applied when searching, not
    stored, so a project going private or a task changing homes needs no reindex. Word starts,
    accent folding and ranking (R2, R5) come with the index. The bound is R9's 200 ms on that
    generated database. The plan measures what keeping the index costs a task save, before and
    after, and reports it at the gate for the maintainer to judge; there is no budget for it in
    the profile today.
  - **(b) `LIKE` over the tables,** no migration. Nothing new on the high-blast-radius list, but
    accents can't fold without extra work, ranking is by hand, and a scan of 100,000 comments
    grows with the data. R9 would likely fail at that size.
  - **(c)** (a), with a smaller R9 database (5,000 tasks, 20,000 comments) or a looser bound.
- **Q7 (2026-12-01):** Names, paging and shape? [NEEDS CLARIFICATION: route and tool]
  - **(a) Recommended.** `GET /api/v1/search?q=…&kind=…&limit=…&cursor=…` and the MCP tool
    `search(query, kind?, limit?, cursor?)`, `kind` one of `task`, `project`, `person`, `team`,
    `comment`. Without `kind`: `{"tasks": {"results": […], "more": bool}, "projects": …}`, up to
    `limit` each. With `kind`: `{"results": […], "next": <cursor or null>}`. A result is
    `{kind, id, title, excerpt, url, …}` with R10's extras per kind; `excerpt` is plain text with
    no markup, so a client never renders HTML from the API, and the palette marks the matching
    words itself. One function answers both doors; the tool is thin over it (§ Invariants § 7).
  - **(b)** One route per kind (`/api/v1/search/tasks`, …) and one tool per kind. Simpler pages,
    but five tools for one question, and the grouped answer the palette needs is five calls.
- **Q8 (2026-12-01, Part B):** What a person result opens, when no person page exists?
  [NEEDS CLARIFICATION: person page]
  - **(a) Recommended. A new person page** (R17), modelled on a team's page, which already shows
    "who is on it, and its open tasks that the viewer can see": a person's name, username and
    teams, and the open tasks assigned to them that the viewer can see. A list page, so it
    settles editing rights as the others do (§ Invariants § 2).
  - **(b) Narrow the palette** to that person: choosing them lists, in the palette, the tasks
    assigned to them that the searcher can see. No new page, but nothing to link to or come back
    to.
  - **(c) People only through the API and the MCP** until a person page exists, filed as its own
    seed; the palette shows no people.
- **Q9 (2026-12-01, Part B):** The empty palette? [NEEDS CLARIFICATION: empty state]
  - **(a) Recommended. A hint line only** (R18); recent items and quick actions deferred to their
    own seed. Recents need a per-person record of what was opened, new state with its own
    privacy questions.
  - **(b) Recently opened items,** kept in the browser (local storage), so nothing new is stored
    on the server; per device, and lost on a new phone.
  - **(c) Quick actions** ("New task", "New project", "Go to My Tasks") in the empty box.

## Related materials

- Seed: `issues/search.md` (Problem and Outcome rewritten to the maintainer's scope in this
  commit).
- Source: the maintainer's scope of 2026-12-01 (a Cmd+K palette over projects, people, tasks and
  comments; the same search through `/api/v1` and the MCP).
- Frozen design: `spec/spike-0.1.0/DESIGN.md` §3 → SQLite ("FTS5 over task titles and notes, if
  the spike reaches search"), → Interface ("Keys, a stretch"), → Responsive and installable
  (B18: nothing reachable only by a key; the on-screen keyboard never covers the field). It says
  nothing of a palette or of a person's page.
- **`issues/keyboard-shortcuts.md`** overlaps only at the keyboard. Its anchor is stale: `j`,
  `k`, `x`, `n` and Enter are on `main` (`cairn.js`, `KEYS`), so the foreman should re-triage
  that seed: retire it, or narrow it to what is left (say a key list on `?`). Search does not
  absorb it. Cmd/Ctrl+K is a chord, which the list's handler already ignores, so the two never
  compete for a key; R12 adds only that the list's keys stand down while the palette is open.
- In flight on other branches: `list-sort`, `section-groups`, `team-field`, subtask rows. This
  cycle adds a migration (numbering: whichever lands second renumbers) and a tool to
  `src/cairn/web/mcp.py` (not `list_tasks`). Part B's person page (R17) is a new list page
  beside theirs, and subtask rows may change how R10 and R14 show a task's parent. `team-field`
  adds a field type, which matters here only if Q2 (b) is ruled.
- Invariants: `AGENTS.md` § Invariants § 1 (visibility, one rule; invisible answers like
  missing), § 2 (a list page settles rights; the person page), § 3 (additive migrations, one
  writer: the index kept in the write's own transaction), § 7 (the tool is thin over
  `/api/v1`), § 8 (every width, touch first, `SHELL` and `VERSION` for new static files). High-blast-radius
  paths: `src/cairn/db/migrations/`, `src/cairn/db/migrate.py`, `src/cairn/web/mcp.py`, and
  `src/cairn/db/visibility.py` if the rule gains a fragment for comments.
- Source paths: `src/cairn/db/visibility.py`, `src/cairn/db/tasks.py`, `comments.py`,
  `projects.py`, `users.py`, `teams.py`, `src/cairn/db/migrations/`, `src/cairn/web/api/`
  (`read.py`, `schemas.py`), `src/cairn/web/mcp.py`, `src/cairn/web/routes/teams.py` (the model
  for R17), `src/cairn/web/templates/base.html`, `src/cairn/web/static/js/cairn.js`,
  `docs/api.md`, `docs/mcp.md`, `docs/architecture.md`.
