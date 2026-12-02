# GOAL — A search palette, and a page for each person

> **Origin spec.** The *what* and *why*, the locked contract review grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md), written at the plan step.

- **slug:** search-palette
- **kind:** feature
- **appetite:** big · *the second half of `search` (its Q1): a new dialog on every signed-in
  page at every width, a new page, and a change to what the coupled `/api/v1`–MCP–docs core
  answers for a person. Over the size breaker, accepted as one cycle (Q14).*

## Problem

The `search` cycle gives Cairn a search over tasks, projects, people, teams and comments, but
only through `/api/v1` and the MCP. A person in the browser still finds a task by knowing its
project and scrolling, and finds the comment where something was decided by opening tasks one
by one. The maintainer's scope of 2026-12-01 asks for one "search everything" box, opened with
Cmd+K (Ctrl+K) from anywhere and from a visible control on the phone, that goes to what it
finds. It was split from `spec/search/` at that cycle's gate (its Q1) so the palette builds on a
route review has already graded.

Confirmation reads on `feature/search` (fd32d67), which this branch is stacked on:

- **The route the palette shows is not open to a browser.** `/api/v1` takes bearer tokens only;
  browser session cookies don't work there (`cairn.web.api`, module docstring).
- **A person result goes nowhere.** Cairn has no page for a person: people appear in pickers, on
  team pages and in `/admin/people` (admins only). The search answers a person's `url` as null
  ("a person has no page yet", `docs/api.md` § Search; `cairn.web.api.search._person`).
- **A team's page is the model for a person's.** `/teams/<id>` shows the team's members and its
  open tasks the viewer can see, soonest due first, as My Tasks' rows that open the pane at
  `/t/<id>?mine=1` (`cairn.web.routes.teams.team_page`, `teams/team.html`). It settles editing
  rights before rendering (§ Invariants § 2). A task has one assignee (`task.assignee_id`) and at
  most one owning team (`task.team_id`).
- **A comment has an anchor nobody uses.** Each comment in the pane is `#comment-<id>`
  (`components/comment.html`), and the search's comment `url` is `/t/<task>#comment-<id>`, but
  nothing in `static/js/cairn.js` reads a URL's fragment: no comment is scrolled to or marked.
- **The list's keys already stand aside.** `j`, `k`, `x`, `n` and Enter (`cairn.js`, `KEYS`)
  ignore any chord with Cmd, Ctrl or Alt held, and stand down while a `dialog[open]` or popover
  is showing. Esc leaves a field first, then lets an open dialog close itself, then closes the
  pane.
- **Below ~1100 px** a top bar names the view and its mark opens the sidebar as a drawer
  (`layouts/app.html`); above it there is no top bar. The smoke already drives a phone context
  at 393 × 852 with touch on (`tests/browser/step10.py`).
- **The search's reading of a query** is fixed by `spec/search/` Q10, Q12 and Q13: only the
  first 1,024 characters are read; words are taken until eight tokens; case and Latin accents
  are ignored, other scripts' marks are not. A page token is tied to its `q` and `kind`, and one
  that doesn't fit answers 400 (R10).

## Outcome / vision

Anyone signed in presses Cmd+K, or taps the search control on the phone, types a few letters of
whatever they remember, and is one Enter or tap away from the task, project, person, team or
comment they meant. It feels like the rest of Cairn: soft, quick, never surprising, and as good
with a thumb as with a keyboard. The results keep up with typing and never flicker back to an
answer for older text. On the phone, the results sit where the keyboard can't hide them.

The palette shows exactly what the search answers for that person, so it can never show more
than they could already find. A person result finally has somewhere to go: a page that says who
they are, which teams they're on, and what is on their plate that the viewer can see. A comment
result lands on the comment itself, not just its task.

## Acceptance criteria (the contract)

"The palette" is the search dialog this cycle adds. "The search" is `GET /api/v1/search` as
`spec/search/` R10 and `docs/api.md` § Search define it, for the same signed-in person and the
same text. "Phone" is a 393 × 852 viewport with touch on, as the smoke drives it; "wide" is
1280 × 800. Browser criteria are checked by driving the app, so each names what a driver sees.

- **R1** — WHEN a signed-in person presses Cmd+K on macOS, or Ctrl+K elsewhere, on any signed-in
  page, including while focus is in a text field, the palette SHALL open with its box focused
  and empty, and Cairn SHALL prevent the browser's own action for the chord. WHEN they press Esc, or
  the chord again, it SHALL close, change no data and no URL, and return focus to the element
  that had it. WHILE it is open, `j`, `k`, `x`, `n` and Enter SHALL NOT act on the list or pane
  behind it. WHILE another dialog is open (a form in `#dialog`, the confirm), the chord SHALL do
  nothing. (Q17)
- **R2** — Every signed-in page SHALL show a search control, visible without opening the drawer,
  at phone and at wide, that opens the palette (as R1) by click or tap. At phone, the palette
  SHALL cover the whole viewport, with its box at the top and the first result's top edge in the
  upper half of the viewport; its results SHALL scroll within it while the page behind does not;
  each result and control SHALL be at least 44 px tall; and nothing SHALL scroll sideways.
- **R3** — WHILE the box holds text, the palette SHALL show the results the search gives for that
  text, up to five of a kind, in the search's order, under a heading per kind in the order
  tasks, projects, people, teams, comments, leaving out the heading of a kind with none. Each
  result SHALL show its title or name and, where it differs from the title, its excerpt, and:
  a task its visible homes' project names and a completed mark when completed; a comment its
  task's title and its author's name; a person their username, and their email to an admin; a
  project an archived mark and a private mark when so. A text that finds nothing SHALL show a
  line saying so, with no headings.
- **R4** — In each title and excerpt, the palette SHALL mark (`<mark>`) the words a searched
  word starts, ignoring case and Latin accents as the search does, and mark nothing else; a word
  past what the search reads (Q12's first 1,024 characters and eight tokens) SHALL NOT be
  marked. IF a title, name or excerpt holds HTML or Markdown, THEN the palette SHALL show it as
  the literal characters, never as markup.
- **R5** — WHEN the box's text changes, the palette SHALL show only results for its current
  text: an answer for earlier text that arrives later SHALL NOT replace it, and Enter SHALL
  never open a result shown for earlier text. IF the box holds more than 1,024 characters, THEN
  the palette SHALL show what the search answers for that text, with no error and nothing
  refused. (Q18)
- **R6** — A kind's group whose answer says more exist SHALL end with an item offering the rest
  of that kind. WHEN it is chosen, the palette SHALL show that kind alone, in the search's order,
  a page at a time from the search's one-kind answer (R10's paging), loading the next page when
  the highlight or the scroll reaches the end, until the search says there is none; with a
  control that returns to all kinds for the same text. WHEN the text changes while one kind is
  shown, the palette SHALL show that kind's first page for the new text, and never show the
  search's page-token error. (Q16)
- **R7** — WHEN results show, the first SHALL be highlighted. Down and Up SHALL move the
  highlight one item at a time through every group, the "rest of a kind" items included, in the
  order shown, stopping at the last and the first, and keep the highlighted item in view. Enter,
  a click or a tap SHALL open the highlighted or touched item. Each result SHALL be a link to its
  `url`, so a modified click or a long press offers it as a link does elsewhere. (Q17)
- **R8** — The box SHALL be a `combobox` that controls a `listbox`; each result and "rest of a
  kind" item SHALL be an `option` in a group named by its heading; the box's
  `aria-activedescendant` SHALL name the highlighted option, which alone is `aria-selected`.
  The hint (R13), the nothing-found line (R3) and the failure line (R14) SHALL be in a polite
  live region.
- **R9** — WHEN a result is opened, the palette SHALL close and the browser SHALL be at the
  result's `url`, pushed onto history, so Back returns to the page the palette was opened on: a
  task at `/t/<id>` with its pane open; a project at `/p/<id>`; a team at `/teams/<id>`; a person
  at their page (R11); a comment as R10.
- **R10** — WHEN `/t/<task>#comment-<id>` is shown, by a comment result or by loading the URL
  directly, the pane SHALL show the task scrolled so the comment's top is in the pane's view,
  and that comment SHALL carry a visible mark the other comments don't, kept until the pane shows
  another task. IF that comment is no longer on the task (deleted since), THEN the task SHALL
  open as usual, with no mark and no error.
- **R11** — A person's page at `/people/<id>` SHALL show their display name and username; the
  teams they're on, each a link to its page; and the open tasks assigned to them (as assignee)
  that the viewer can see, soonest due first, as rows that open in the pane and offer only the
  edits the viewer may make, as on a team's page. It SHALL show their email to an admin only.
  It SHALL load by itself and as an htmx swap, like every page. (Q15)
- **R12** — IF `/people/<id>` names no person, or a disabled one, THEN Cairn SHALL answer 404,
  to an admin as to anyone.
- **R13** — WHILE the box is empty or blank, the palette SHALL show one short line saying what it
  searches (tasks, projects, people, teams and comments) and the shortcut for this platform, and
  no results. (Q9)
- **R14** — IF the search can't answer (offline, a server error, the session ended), THEN the
  palette SHALL show one line saying search isn't available right now, keep the box's text, and
  try again on the next change to it.
- **R15** — `GET /api/v1/search` and the MCP `search` tool SHALL give a person result's `url` as
  `/people/<id>`, in the grouped answer and the one-kind answer alike, and `docs/api.md` SHALL
  say so (`docs/mcp.md` points to it). Every other field and the order stay as `spec/search/`
  defines them. (Q15)

## Non-goals (no-gos)

- **Recent items and quick actions** in the empty palette (Q9 (b), (c)). The empty box shows the
  hint only, and the palette opens empty each time: the last text isn't kept (Q17).
- **Changing what the search finds or how it ranks:** matching, the kinds, visibility, order,
  the cap on a query (`spec/search/` R1–R10, Q10, Q12, Q13). The palette shows the search's
  answer and nothing of its own. Its open seeds stay their own: `issues/search-timing.md` and
  `issues/search-excerpt-fold.md` (the excerpt's window, which the palette shows as given).
- **Opening `/api/v1` to browser sessions.** Auth (§ Invariants § 4) is untouched (Q19).
- **A search results page** with its own URL, search syntax, filters and saved searches. The
  rest of a kind is shown inside the palette (Q16).
- **Other keys:** a shortcuts sheet, keys to jump to a project, or anything in
  `issues/keyboard-shortcuts.md`. Cmd/Ctrl+K is the only key added.
- **What the person page leaves out:** their completed tasks; tasks their teams own but that
  aren't assigned to them (those are on the team's page); tasks they created, follow or
  commented on; their comments or activity; a picture, title or any profile field Cairn doesn't
  already keep; editing anything about them there (admins still use `/admin/people`); a page for
  a disabled person.
- **A directory of people** (`/people`), and a link to a person's page from anywhere but the
  palette and the search's `url`: person chips on tasks, team pages and pickers stay as they are.
- **The palette when signed out** (the sign-in pages and the doors).
- **Searching offline.** The service worker still never caches a search answer (§ Invariants
  § 8).

## Clarifications

Carried from `spec/search/`'s human gate (2026-12-01), as ruled there:

- **Q8 (2026-12-01, resolved: a):** What a person result opens, when no person page exists?
  **Ruled (a), at the human gate of `search`.**
  - **(a) Ruled. A new person page,** modelled on a team's page: a person's name, username and
    teams, and the open tasks assigned to them that the viewer can see. (R11, R12.)
  - **(b)** Narrow the palette to that person's tasks; no new page.
  - **(c)** People only through the API and the MCP until a person page exists.
- **Q9 (2026-12-01, resolved: a):** The empty palette? **Ruled (a), at the human gate of
  `search`.**
  - **(a) Ruled. A hint line only;** recent items and quick actions deferred to their own seed.
    (R13.)
  - **(b)** Recently opened items, kept in the browser.
  - **(c)** Quick actions in the empty box.

Ruled at shaping. New questions continue `spec/search/`'s numbering, so Q10–Q13 always mean
that cycle's rulings. Each is **ruled by the foreman under the maintainer's prior
authorization** of this cycle's goal (2026-12-01); the foreman reviews the GOAL and may overturn
one, and anything the maintainer wants changed becomes a follow-up issue.

- **Q14 (2026-12-02, resolved: a):** The size breaker: fifteen criteria and two deliverables (the
  palette; the person page with the search's person `url`), over its eight to ten. **Ruled by
  the foreman under the maintainer's prior authorization.**
  - **(a) Ruled. One cycle, as seeded.** The seed's seven criteria were already cut out of a
    larger cycle (search's Q1), and the maintainer authorized this goal as seeded, person page
    included. The count grew by splitting the seed's lines into one testable thing each, not by
    adding scope. The person page exists only so a person result has somewhere to go, and it is
    small (R11, R12, R15), so the plan can give it a phase of its own.
  - **(b)** Split the person page and R15 into their own cycle; until it lands, the palette
    shows people but a person result opens nothing.
  - **(c)** As (b), and the palette leaves people out until the page lands.
- **Q15 (2026-12-02, resolved: a):** Where a person's page lives, and what the search answers as
  its `url`? **Ruled by the foreman under the maintainer's prior authorization.**
  - **(a) Ruled. `/people/<id>`,** beside `/teams/<id>` and `/p/<id>`; the search and the MCP
    answer it as a person's `url` (R15). This changes `spec/search/`'s answer for a person from
    null to the page, which is what its R10 ("its web link") meant once a page exists.
  - **(b)** `/u/<username>`: readable, but every other page is by id, and an id never needs
    escaping.
  - **(c)** Keep the search's `url` null and let the palette build the link itself.
- **Q16 (2026-12-02, resolved: a):** How "the rest of its kind" shows? **Ruled by the foreman
  under the maintainer's prior authorization.**
  - **(a) Ruled. Inside the palette.** A group with more ends with a "more of this kind" item;
    choosing it shows that kind alone, a page at a time from the search's one-kind answer, the
    next page loading as the end is reached, with a control back to all kinds (R6). The search
    gives no counts (its R3), so neither does the item. Esc still closes the palette (R1). The
    page size is the plan's, within the search's limit of 50.
  - **(b)** A full search results page at its own URL, paged.
  - **(c)** The group grows in place by the next page.
- **Q17 (2026-12-02, resolved: a):** The palette's small conduct? **Ruled by the foreman under
  the maintainer's prior authorization.**
  - **(a) Ruled.** The chord does nothing while another dialog is open, so a half-filled form is
    never stacked under it or lost; the highlight stops at the first and last items rather than
    wrapping; the palette opens empty each time (R1, R7).
  - **(b)** The chord closes the other dialog and opens the palette; the highlight wraps; the
    palette reopens with its last text.
- **Q18 (2026-12-02, resolved: a):** A query longer than the search reads, in the box? **Ruled by
  the foreman under the maintainer's prior authorization.**
  - **(a) Ruled. Quietly, as the search does.** The palette answers what the search answers for
    the text (its first 1,024 characters, until eight tokens; search's Q12), with no error and no
    note, and marks only words that were searched (R4, R5). `docs/api.md` already says what is
    searched. A query that long is pasted, not typed.
  - **(b)** As (a), and a quiet note when words past the cap were left out.
  - **(c)** Stop the box at 1,024 characters.
- **Q19 (2026-12-02, resolved: a):** How the palette reads the search, since `/api/v1` refuses
  browser sessions? **Ruled by the foreman under the maintainer's prior authorization.**
  - **(a) Ruled. Through Cairn's own signed-in pages,** answered by the same search function as
    `/api/v1` (§ Invariants § 7's one function, now with three doors), so the results are the
    same by construction (R3). The route, and whether it answers JSON or a fragment, are the
    plan's. `/api/v1` keeps refusing session cookies.
  - **(b)** Open `/api/v1/search` to session cookies: a change to auth (§ Invariants § 4, a human
    gate) and to CSRF's reach, for one route.
- **Q20 (2026-12-02, resolved: a; plan):** While the answer for new text is pending, what does R5's
  "only results for its current text" allow? **Ruled by the foreman under the maintainer's prior
  authorization.**
  - **(a) Ruled.** The results for the earlier text may stay in view for that moment, marked busy
    (`aria-busy`, dimmed) and inert: no click, tap or Enter acts on them, and once replaced they
    are never shown again. Nothing for earlier text can be opened, and the list doesn't blink on
    every keystroke.
  - **(b)** Empty the list on every change and refill it when the answer lands.

## Related materials

- Seed: `issues/search-palette.md` (split from `spec/search/` at its gate, 2026-12-01).
- Builds on `spec/search/`: R10 (the grouped answer, the one-kind answer and its page tokens),
  Q10, Q12 and Q13 (how a query is read), and `docs/api.md` § Search. **Stacked:** this branch
  starts from `feature/search` at fd32d67, which isn't on `main` yet; `search` lands first, and
  this cycle rebases onto `main` after it.
- Earlier contracts this GOAL changes: `spec/search/` R10 and `docs/api.md` § Search give a
  person's `url` as null; R15 makes it the person page (Q15). The MCP answers alike (search's
  R11).
- Invariants: § 1 (visibility: the person page's tasks, a team's page's rule), § 2 (the person
  page is a list page and settles editing before rendering), § 7 (one search function behind
  every door), § 8 (every URL loads by itself; every width; 44 px targets; new static files join
  `assets.SHELL` and move `assets.VERSION`). High-blast-radius: `src/cairn/web/mcp.py`, if R15
  touches it.
- Source paths: `src/cairn/web/static/js/cairn.js` (the key handlers, `KEYS`, the dialogs, the
  drawer), `src/cairn/web/static/css/cairn.css` ("Layout by width"),
  `src/cairn/web/templates/layouts/app.html`, `base.html`, `components/sidebar.html`,
  `components/comment.html`, `components/task_comments.html`, `teams/team.html`,
  `src/cairn/web/routes/teams.py` (the model for the person page), `src/cairn/web/routes/tasks.py`
  (the pane at `/t/<id>`), `src/cairn/db/tasks.py` (`for_team`), `src/cairn/db/users.py`,
  `src/cairn/db/teams.py`, `src/cairn/web/api/search.py`, `src/cairn/web/assets.py`,
  `tests/browser/` (the smoke and its phone context), `docs/api.md`, `docs/mcp.md`,
  `docs/architecture.md`.
- Related seeds, not absorbed: `issues/keyboard-shortcuts.md` (stale, as `spec/search/` notes),
  `issues/search-timing.md`, `issues/search-excerpt-fold.md`.
