# PLAN — A search palette, and a page for each person

> **Status:** Draft for review · **Last updated:** 2026-12-02
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Backing detail is in
> [`research/`](research/). Every design element traces to a GOAL R-ID.

## 1. Summary

The palette is a `<dialog>` in the app shell, driven by a new `static/js/palette.js`. It reads the
search through one new signed-in GET, `/palette`, which calls the same `search_for` as
`/api/v1/search` and the MCP and answers an HTML fragment: the results with their words marked by
the index's own tokenizer, which only the server has. The client fetches that fragment as the
person types, drops any answer for earlier text, and opens a result with `htmx.ajax`, so history
works as every other link's. A person result goes to a new page, `/people/<id>`, which is a
team's page with one predicate changed, and the search answers it as the person's `url`. A comment
result lands on its comment through the anchor htmx already scrolls to, with a mark `cairn.js`
keeps. Six phases: the person page and its `url` first (the one wire change), then the route,
opening and closing, typing and going there, the comment, and the rest of a kind.

## 2. Design

### What changes for people

- **Everyone signed in** gets a search control: in the sidebar on wide screens, in the top bar
  below ~1100 px, and in a task sheet's bar on the phone, where the sheet covers the top bar.
  Cmd+K (Apple platforms) or Ctrl+K (elsewhere) opens the same palette from anywhere, a text field
  included.
- **A person result** opens `/people/<id>`: their name, username, teams, and the open tasks
  assigned to them that the viewer can see; their email to an admin.
- **A program or model** gets `url: "/people/<id>"` for a person from `/api/v1/search` and the MCP
  `search` tool, where it was null.
- `docs/api.md` says so; the MCP tool's description says so; `docs/architecture.md` maps
  `routes/people.py`, `routes/palette.py` and `static/js/palette.js`; `README.md` names the
  palette and the person page; `AGENTS.md` gains the palette module's command and port, and one
  line in § Invariants § 8 (the palette's one door).

### The person page (R11, R12)

- **Route:** `src/cairn/web/routes/people.py`, `GET /people/{person_id:int}`, registered in
  `routes/__init__.py` beside `teams.ROUTES`. Signed-in by default (not in `PUBLIC_PATHS`); no
  guard of its own ([research/03](research/03-person-page.md) § A).
- **Reads:** `users.get`; `None` or `disabled` raises `NotFoundException` for everyone, admins
  included (R12). Then `teams.of_user(conn, person.id)`, a new `tasks.for_assignee(conn, me,
  person_id)`, `settle(request, tasks=ids)` and `visibility.visible_homes_of`, as `team_page`
  does. A fixed number of statements whatever the row count (§ Invariants § 2).
- **`tasks.for_assignee`** in `src/cairn/db/tasks.py`: `TEAM_TASKS` with `t.assignee_id = :person`
  in place of `t.team_id = :team`; the same columns, `deleted_at IS NULL`, `completed_at IS NULL`,
  `TASK_VISIBLE` bound to the viewer, and the same order (undated last, then time, then id). The
  partial index `task_assignee_open` serves it; no migration.
- **Template:** `templates/people/person.html`, modelled on `teams/team.html`: `{% extends layout %}`,
  the name as the heading, the username, the teams as chips linking `/teams/<id>`, then the rows
  drawn with `mine=True` (they open the pane at `/t/<id>?mine=1`, and offer only the edits the
  viewer may make). `data-list-url` is `/people/<id>`, so closing the pane comes back here.
  An empty list uses `components/empty.html`.
- **The email** is passed by the handler as `email=person.email if request.user.is_admin else
  None`; the template shows it only when set. A template can't test `me.is_admin`
  (`tests/test_row_rights.py`, `test_only_the_rule_decides_who_may_edit`).
- **Loads by itself and as a swap:** `page()` does both (§ Invariants § 8).

### A person's `url` (R15)

`cairn.web.api.search._person` answers `url=f"/people/{row['id']}"`; the one-kind answer uses the
same function, so both shapes change in one line. `schemas.PersonHit`'s `url` comment loses "no
page yet" (the type may narrow to `str`); `docs/api.md` § Search names `/people/5` among the
examples and drops "a person has no page yet, so theirs is null"; the MCP `search` tool's
docstring in `src/cairn/web/mcp.py` drops "null for a person, who has no page yet". That
docstring is the tool's description, so it must change; it is the only edit to `mcp.py`, a
high-blast-radius path (§ 5). `docs/mcp.md` points to `docs/api.md` and needs nothing
([research/03](research/03-person-page.md) § F).

### The palette's route: `GET /palette` (Q19; R3, R4, R5, R6)

`src/cairn/web/routes/palette.py`, a fragment-only GET ([research/04](research/04-route-and-marking.md)
§ 1), registered with the other routes:

```
GET /palette?q=<text>                  → the grouped answer, up to 5 of each kind
GET /palette?q=<text>&kind=<k>         → the first page of one kind, 20 a page
GET /palette?q=<text>&kind=<k>&cursor=<c>   → the next page
```

- It calls `cairn.web.api.search.search_for(db.read, request.user, q, kind=kind, limit=…,
  cursor=cursor)`: the default 5 when grouped, `PAGE = 20` with a kind (Q16: within 50). The
  client never sends a limit. The results are the search's by construction (§ Invariants § 7's
  one function, now with three doors).
- **Refusals:** `search_for` raises `Invalid` for a bad kind or a stale cursor. A web route has no
  handler for it (only `/api/v1` maps it), so the route catches it and answers a bare 400 with no
  body; the client stops paging quietly and never shows it (R6).
- **Signed out:** the app's `not_signed_in` already answers an `HX-Request` with 401 (and an
  `HX-Redirect` the client ignores); the client always sends that header.
- **Headers:** `Cache-Control: no-store`. The service worker already leaves it alone (§ 8).
- **Answer:** `fragment(request, "palette/results.html", …)`, an HTML fragment (below).

**The words the search searched.** `cairn.web.api.search` gains

```python
def searched(q: str | None) -> list[str]:
    """The words a query is searched by, as the search reads them; none for a blank one."""
```

and `search_for` takes its words from it instead of calling `index.words(q)` itself. The palette
marks with `searched(q)`. Today it is `index.words(q)`; search's Q12 remediation, in flight, may
put the 1,024-character cut in `words()` or in `search_for`: either way it goes behind
`searched`, and the palette follows by construction ([research/04](research/04-route-and-marking.md)
§ 2; § 5's first question).

**Marking (R4).** `routes/palette.py` has `mark(texts, found) -> list[Markup]`:

- A private in-memory FTS5 table, `fts5(text, tokenize = '<cairn.db.search.TOKENIZER>')`, made
  once and shared under a lock, as `cairn.db.search._tokenizer` does.
- For a batch of texts: scrub `\x00`, `\x01` and `\x02` to spaces (unicode61 reads all three as
  separators, so no token changes), insert them, and select
  `highlight(t, 0, char(1), char(2)) … WHERE t MATCH :match`, where `:match` is
  `cairn.db.search.some(found)`: the same quoted prefix phrases the search ran, joined by `OR`.
  A text that matches no word comes back unmarked.
- Escape, then mark, on a plain string:
  `Markup(str(escape(text)).replace("\x01", "<mark>").replace("\x02", "</mark>"))`. Not
  `escape(text).replace(…)`: `Markup.replace` escapes its replacement, which would show
  `&lt;mark&gt;` as text (the adversarial review ran it, § 4.1). HTML and Markdown in a title
  show as their characters (R4's IF clause), because the text is escaped before any mark is
  added.
- On `sqlite3.Error`, the text escaped and unmarked (the same MATCH already ran in the search, so
  this shouldn't happen).
- Only a result's title and excerpt are marked; nothing else (R4: "mark nothing else").
- `highlight()` marks whole tokens: `bud` marks `<mark>Budget</mark>`, the word it starts, which
  is R4's "the words a searched word starts". The words are `searched(q)`'s, whatever they are:
  today `b bud` searches `bud` alone (an implied word is dropped), so "big" isn't marked; once
  search's remediation keeps implied words (its Q12), `b` is searched and "big" is marked. The
  tests pin "exactly the matches of `searched(q)`", not either list.
- Probed: `bud rev` marks "Budget review"; `resume` marks "Résumé"; `σισ` marks nothing in
  "Σίσυφος"; `a.b` marks the phrase "a.b", "a b", "a-b" and not "ab"; `strasse` doesn't mark
  "Straße". About 36 µs a text, 2 ms for a grouped answer
  ([research/04](research/04-route-and-marking.md) § 2).

**The fragment** (`templates/palette/results.html`), the contract between the route, `palette.js`
and the smoke:

```html
<div data-palette data-q="{{ q }}" data-kind="{{ kind or '' }}" {% if next %}data-next="{{ next }}"{% endif %}{% if none %} data-none{% endif %}>
  <div class="palette__group" role="group" aria-labelledby="palette-g-task">
    <div class="palette__heading" id="palette-g-task" role="presentation">Tasks</div>
    <a class="palette__item" role="option" id="palette-task-41" href="/t/41"
       data-kind="task" aria-selected="false">
      <span class="palette__title">…<mark>Budget</mark>…</span>
      <span class="palette__excerpt">…</span>            {# only when it differs from the title #}
      <span class="palette__meta">Spring Workshop · Reading Group · <span class="palette__done">Done</span></span>
    </a>
    …up to 5…
    <div class="palette__item palette__item--more" role="option" id="palette-more-task"
         data-more="task" aria-selected="false">More tasks</div>   {# only when "more" #}
  </div>
  …projects, people, teams, comments: a group only when it has results…
</div>
```

- Groups in the search's order (tasks, projects, people, teams, comments), results in its order,
  a group left out when empty (R3). `data-q` is exactly the `q` the route read; the client
  compares it with the text it sent (R5).
- **Per kind (R3):** a task its visible homes' project names and a "Done" mark when completed; a
  comment its task's title (the result's title) and "by <author>"; a person their username, and
  their email when the answer carries one (it does only for an admin); a project "Archived" and
  "Private" marks when so; a team its title and excerpt.
- **The excerpt** shows only when it differs from the title, as text: R3 compares the strings.
- **Nothing found:** `data-none`, no groups; the client writes the line (below).
- **One kind:** one group, its options, `data-next` when the search gave a cursor; no "more" item.
  A first page with nothing is `data-none` with no group, so no heading shows (R3).
- Ids are `palette-<kind>-<id>`, unique in a list; a page that repeats one (a keyset page after a
  row changed tier) is skipped by the client.

### The palette in the shell (R1, R2, R8, R13)

`templates/layouts/app.html` gains, beside `#dialog` and `#confirm`:

```html
<dialog class="palette" id="palette" aria-label="Search">
  <div class="palette__bar">
    <input class="palette__box" id="palette-box" type="text" role="combobox"
           aria-controls="palette-results" aria-expanded="false" aria-autocomplete="list"
           autocomplete="off" autocapitalize="off" spellcheck="false" enterkeyhint="go"
           aria-label="Search">
    <button class="icon-btn palette__close" type="button" data-close-palette aria-label="Close search">…</button>
  </div>
  <button class="btn btn--quiet palette__all" type="button" data-palette-all hidden>All results</button>
  <p class="palette__status" id="palette-status" role="status" aria-live="polite"></p>
  <div class="palette__results" id="palette-results" role="listbox" aria-label="Results"></div>
</dialog>
```

- The box is `type="text"`, not `search`: Chromium's Esc in a search field clears it, which would
  fight R1's Esc. It is 16 px or larger (§ 8, iOS zoom).
- **The status line** is one persistent polite live region (R8): the hint (R13), the
  nothing-found line (R3) and the failure line (R14) are all written into it, one at a time, by
  the client. It is written after `showModal()`, and each write first empties it and sets the
  text on the next frame, so a screen reader announces the hint on opening and a second
  `Nothing found.` in a row. Literal texts:
  - hint: `Search tasks, projects, people, teams and comments · ⌘K` on Apple platforms,
    `… · Ctrl+K` elsewhere;
  - nothing found: `Nothing found.`;
  - failure: `Search isn't available right now.`
- **The controls** are `<button type="button" data-open-palette aria-label="Search">` with an icon
  (and, in the sidebar, the word "Search" and the shortcut): in `components/sidebar.html`'s top
  (visible on wide, where the sidebar is; `position: sticky; top: 0` inside the sidebar's scroll,
  so many projects can't scroll it out of sight), in `layouts/app.html`'s `.topbar` (below ~1100 px,
  placed left of the loading tile's 64 px reserve), and in `components/task_detail.html`'s
  `.detail__bar`, shown only where the pane is a full-screen sheet (the phone), since there it
  covers the top bar ([research/02](research/02-client-shell.md) § 4). Each is 44 px where touch
  is (§ 8).
- **Which pages:** every page drawn in `layouts/app.html`, which is every signed-in page Cairn
  has. The bare 404 and 403 pages and `/offline` are not app pages (§ 5's second question).

**Layout (cairn.css, a "Palette" section):** on wide, a card near the top (`margin-top` ~12vh),
`width: min(40rem, 100% - 2rem)`, results `max-height: 60vh`. Below 720 px, the whole viewport:
`inset: 0`, `width: 100%`, `height: 100dvh`, no radius, safe-area padding at every edge; the box
row at the top, then the status line, then the results filling the rest, `overflow-y: auto;
overscroll-behavior: contain`. The results start right under the box, so the first result's top
edge is in the upper half (R2) and above an on-screen keyboard. Items 44 px or taller; nothing
wider than the viewport. `.dialog`'s phone bottom-sheet rules don't apply (its own class).

### `static/js/palette.js` (R1, R2, R5–R9, R13, R14)

A classic `defer` script after `cairn.js`, added to `assets.py` (`PALETTE`) and `SHELL`, and to
`base.html`'s scripts. It does nothing when there is no `#palette` (the bare pages). `VERSION`
moves by itself (a digest of `static/`).

- **The chord (R1).** One `keydown` listener on `document` in the capture phase, ahead of
  `cairn.js`'s handlers: `k` with `metaKey` on an Apple platform
  (`/Mac|iPhone|iPad|iPod/.test(navigator.platform)`), with `ctrlKey` elsewhere; no Alt, no
  Shift; the key read as `event.key` `k`/`K` or `event.code` `KeyK` (other keyboard layouts); a
  held key's repeats ignored. It calls `preventDefault()` and:
  - opens the palette when it is closed and no other `dialog[open]` exists;
  - closes it when it is open;
  - does nothing more when another dialog is open (`#dialog`, `#confirm`): the browser's own
    action is still prevented, so nothing at all happens (§ 3, deviation 2).
  Ctrl+K on a Mac stays the text field's own (delete to the end of the line). `navigator.platform`
  is what Playwright's `ControlOrMeta` follows too ([research/01](research/01-smoke-harness.md)
  § 7).
- **Opening:** close the drawer first if it is open (its Tab trap would hold focus,
  [research/02](research/02-client-shell.md) § 1), through `cairn.js`'s own close (exposed as
  `window.cairn.closeDrawer`, or a click on its scrim); remember `document.activeElement` (after
  the drawer's close, which moves focus to the top bar's mark: that is where focus returns when
  the chord came from inside the drawer), then blur it, so the dialog's native close has nothing
  of its own to restore; empty the box, the results and the mode; `showModal()`; focus the box;
  write the hint. It opens empty each time (Q17).
  A field that saves when it loses focus (a task's title, a field value) saves on that blur, as it
  does on any click elsewhere (§ 3, deviation 5; § 5's sixth question).
- **Closing:** Esc (the dialog's native cancel; `cairn.js`'s Esc chain blurs the box first and
  doesn't prevent it), the chord, the close button, or a click on the backdrop. On `close`, focus
  goes back to the remembered element with `preventScroll` (R1), only when the palette closed
  without opening a result (on the phone, refocusing a field would raise the keyboard just before
  the swap).
  Nothing is written and the URL doesn't change. While it is open, `cairn.js`'s `KEYS` stand down
  by themselves (`dialog[open]` and a focused field), so `j k x n Enter` can't reach the list
  behind it.
- **Typing (R5, R13, R14).** On `input`, 80 ms after the last change: a blank box (only
  whitespace) aborts any request, clears the results, and writes the hint. Otherwise cut the text
  to its first 1,024 code points (`Array.from(text.toWellFormed()).slice(0, 1024).join("")`;
  the search reads only those, Q12, and the request head stays under uvicorn's 16 KiB,
  [research/04](research/04-route-and-marking.md) § 3), abort the previous request, and
  `fetch("/palette?" + params, {headers: {"HX-Request": "true"}, redirect: "manual", signal})`.
  Accept the answer only when the status is 200, the parsed root is `[data-palette]`, its `data-q`
  equals the text sent, and the box's text (cut the same way) still equals it; then render it.
  An aborted request is ignored. Anything else (a rejection, 0, 4xx, 5xx, no root) writes the
  failure line, keeps the box's text, and clears the results; the next change tries again.
- **While an answer is pending** (from the change until the current text's answer renders), the
  shown results are the previous text's: the listbox gets `aria-busy="true"` and a dimmed style,
  and they are inert: a click or tap on one opens nothing, and Enter is held (below). They are
  replaced, never reinstated, when the answer lands (§ 5's fifth question: whether R5's "show only
  results for its current text" allows them to stay visible, inert, for that moment, or requires
  clearing the list on every change).
- **Rendering:** the fragment's groups replace the listbox's children (one kind: options are
  appended to the open group, duplicates by id skipped). `aria-expanded` follows whether any
  option shows. With results, the status line is emptied; with `data-none`, it says
  `Nothing found.`
- **The highlight (R7, R8).** The first option is highlighted when results show. Down and Up move
  it one option at a time across groups, in document order, "more" items included, stopping at the
  last and the first. The highlighted option alone has `aria-selected="true"`; the box's
  `aria-activedescendant` names it; it is scrolled into view with `block: "nearest"`. Up and Down
  `preventDefault()` so the caret doesn't move.
- **Enter (R5, R7).** When the shown results' `data-q` equals the box's current (cut) text and
  nothing is pending, Enter acts on the highlighted option. While the current text's answer is
  pending, Enter is held with that text: when the answer for exactly that text renders, its
  highlighted (first) option opens; a change to the text drops it. So `budget⏎` typed fast opens
  the first result for "budget", and never one for "budg". Enter while `event.isComposing` (an
  IME) is the IME's.
- **Opening a result (R7, R9).** Enter, a plain click or a tap on an option link: `preventDefault`,
  close the palette (no focus return), then
  `htmx.ajax("GET", href, {target, swap, push: href})`, with `target: "#pane", swap: "innerHTML"`
  for a task or a comment, and `target: "#view", swap: "innerHTML show:#view:top"` for a project,
  a person or a team, as the rows and the sidebar do ([research/02](research/02-client-shell.md)
  § 2). The URL is pushed, so Back is a full load of the page the palette was opened on
  (`historyCacheSize: 0`). A click with a modifier, a middle click or a long press is left to the
  browser: each option is a real `<a href>` (R7). `pointerdown` on an option or a "more" item is
  `preventDefault`ed (for a primary, unmodified press), so the box keeps focus: on a real phone a
  tap would otherwise blur the box, drop the keyboard and move the list under the finger.
- **The rest of a kind (R6, Q16).** Choosing a "more" item (Enter, click, tap) sets the mode to
  that kind and fetches `/palette?q=…&kind=…`: one group, highlighted from its first option, and
  the "All results" button shown. The next page is fetched with `cursor=<data-next>` (and the same
  `q` and `kind`) when the highlight reaches the last option, or when the listbox is scrolled to
  within one item of its end, or at once when a page leaves the list short of filling it (no
  scroll event would come); until an answer has no `data-next`.
  - The paging state (the cursor, "ended", the request in flight) belongs to the shown answer's
    `q` and `kind`, and every first page resets it. A cursor is only ever sent with the `q` it
    came from. A page answer that arrives for another `q`, or is aborted, is dropped and doesn't
    end paging.
  - A 400 (a stale cursor) ends paging quietly; its text is never shown (R6). Any other failure
    (offline, a 5xx, a lapsed session) writes the failure line (R14), keeps the results, and tries
    again the next time the end is reached or the text changes. Only "All results" leaves the kind:
  it returns to the grouped answer for the same text. A text change in kind mode fetches that
  kind's first page for the new text, with no cursor; a blank box shows the hint and keeps the
  kind for the next text.

### The comment anchor (R10)

- htmx 2.0.11 already keeps `#comment-<id>` in the pushed URL and scrolls the comment to the top
  of the pane after settling; a direct load scrolls natively
  ([research/02](research/02-client-shell.md) § 3, probed at both widths).
- `cairn.css`: `.comment { scroll-margin-top: … }` where the pane is a sheet with a sticky
  `.detail__bar` (the phone), its height plus the top safe-area inset, so the comment's top isn't
  under the bar. Elsewhere 0.
- `cairn.js`: one function, run from `htmx.onLoad` (the first page too) and on
  `htmx:afterSettle`, reads `location.pathname` (`/t/<id>`) and `location.hash`
  (`#comment-<n>`). While `#pane [data-task-id]` is that task, the comment `#comment-<n>` inside
  the pane carries `comment--target` (a visible mark: a tinted background and a left rule, in both
  schemes), and no other comment does. When the pane shows another task, or none, the remembered
  pair is forgotten and the class removed. Redrawing the comments block (an add or edit) reapplies
  it. `:target` isn't used: `pushState` doesn't update it.
- A comment deleted since: there is no `#comment-<n>` in the pane; htmx skips the scroll silently,
  nothing is marked, nothing errs.

### The smoke's palette step

`tests/browser/palette.py`, a delegated step like `sorting.py`, on 127.0.0.1:**8797** (8791–8796
are taken by `main`'s and in-flight steps), with `seed(data)`, `palette(browser, base, world,
shots=None)` printing `  ok  <label>: <what>` per check, and `main()` with `--port`, `--shots`,
`--headed`. `Smoke.step<N>` runs it as `step14` runs sorting; `N` is the next free step when it
lands (15 on this branch; `main` already has grouping as 15, and subtask-rows adds 16), so gates
and docs name it by module, never by number.

- **Seed:** `step10.seed` (Ada the admin, Bo on the Program committee, two public projects, seven
  tasks) plus, in one write: a private project of Ada's with a matching task Bo can't see; more
  than 5 and more than 20 tasks sharing one word (for "more" and a second page); a title holding
  `<b>…</b>` and `**…**`; a title and an email of 200 unbroken characters (sideways scroll); a
  completed task; an archived project; enough public projects that the sidebar scrolls; a third
  person and a disabled one; comments by Ada and Bo, enough on one task that the target needs scrolling, and one
  deleted. All invented, at `example.org`.
- **Ground truth** for "what the search answers": `search_for` called in-process on a read-only
  connection to the step's database, for the same person and text.
- **Contexts:** wide is 1280 × 800 (`sorting.desk(viewport=WIDE)`); phone is `step10.phone` (393 ×
  852, touch, iPhone UA). One sign-in per person per width, reused through `storage_state` (sign-in
  is rate limited). `ControlOrMeta+k` for the chord. Page errors collected and asserted empty.
- **What it checks:** the labels in [`verify/palette_checks.py`](verify/palette_checks.py), each
  phase's set listed with its assertion in `TECH.md`. Budget: about 2 minutes.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1   | `palette.js` chord (capture phase, platform's modifier, `preventDefault`, dialog check), open/close, focus return; `KEYS` stand down for `dialog[open]` |
| R2   | Controls in the sidebar, the top bar and the phone sheet's bar; the full-viewport palette below 720 px; 44 px items; results scroll inside |
| R3   | `/palette` → `search_for`; `palette/results.html`'s groups, order, per-kind details, excerpt rule; `Nothing found.` |
| R4   | `routes/palette.py` `mark()` with FTS5 `highlight()` and `searched(q)`; escape before marking |
| R5   | Cut to 1,024 code points; abort; accept only `data-q` = text sent = box's text; earlier results inert and busy while pending; Enter held with its text |
| R6   | "More" options; kind mode with `PAGE = 20`, cursor paging on highlight, scroll or a short page, state reset per first page; "All results"; only the 400 swallowed |
| R7   | Highlight first; Down/Up stop at the ends; scrolled into view; options are `<a href>`; Enter, click, tap open |
| R8   | `role=combobox` box with `aria-controls`; `role=listbox`; `role=group` named by its heading; `role=option`; `aria-activedescendant`; one `aria-selected`; `#palette-status` polite |
| R9   | `htmx.ajax` with `push`; `#pane` for tasks and comments, `#view` for the rest; Back is a full load |
| R10  | htmx's anchor scroll; the phone's `scroll-margin-top`; `cairn.js`'s `comment--target` from the hash and the pane's task |
| R11  | `routes/people.py`, `tasks.for_assignee`, `people/person.html`, settled rights, admin-only email, `page()` |
| R12  | `users.get` → 404 for none or disabled, whoever asks |
| R13  | The hint in `#palette-status` for a blank box, with `⌘K` or `Ctrl+K` from `navigator.platform` |
| R14  | `fetch` with `HX-Request` and `redirect: "manual"`; anything but a 200 fragment → the failure line; retry on change |
| R15  | `_person`'s `url`; `docs/api.md`; the MCP tool's docstring; `schemas.py`'s comment |

## 3. Invariant gate (AGENTS.md constitution check)

Checked against `AGENTS.md` § Invariants before research and again after this design was drafted.
Touched: § 1, § 2, § 7, § 8, § 9, § Conventions; on the high-blast-radius list, only
`src/cairn/web/mcp.py`, by its docstring.

- **§ 1 Visibility.** The palette shows only `search_for`'s answer, which applies the rule in
  every statement; the route adds nothing of its own. The person page's tasks go through
  `TASK_VISIBLE` in the same statement as the filter; their chips through `visible_homes_of`.
  People are visible to everyone signed in (as today); a disabled one is 404, like a missing one.
- **§ 2 Editing.** No unsafe route is added (both new routes are GETs; the walk in
  `tests/test_editing.py` is unchanged). The person page is a list page: it settles rights with
  `settle(…)` before rendering, in a fixed number of statements, and joins the statement-count
  test (`PAGES` in `tests/test_row_rights.py`) and the goldens' settle check.
- **§ 3 The database.** No migration and no write. The search index isn't touched.
- **§ 4 Auth.** Untouched: `/palette` and `/people/<id>` are signed-in by default; `/api/v1` keeps
  refusing session cookies (a test pins it). No CSRF exemption (GETs need none).
- **§ 7 The MCP.** The tool stays thin: R15 changes `_person`, which the tool already passes
  through; `mcp.py` changes only in its docstring. The palette is the search's third door through
  the same `search_for`.
- **§ 8 The interface.** `/people/<id>` loads by itself and as a swap through `page()`; `/palette`
  is a component returned alone with `fragment()`. Every width: the full-viewport palette and the
  phone sheet's control; 44 px targets; a 16 px box; safe-area insets; nothing reachable only by
  a key (the controls) or only by hover. `palette.js` joins `assets.SHELL`, `VERSION` moves with
  it; the service worker never caches `/palette` (it caches exactly `SHELL`), and the route sends
  `no-store`. Nothing from a CDN.
- **§ 9 Tests.** Made-up people at `example.org`; the step binds 127.0.0.1:8797; the goldens are
  added and rewritten in commits of their own (deviation 1).
- **§ Conventions.** The docs named in § 2 change in the same commit as the code; no spec ids in
  `src/` or `tests/`; `docs/architecture.md`'s map gains the new modules.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| 1. P1 and P3 each land two commits: the phase (code, tests, `TECH.md` state), then the goldens alone | § 9: a golden change goes in a commit of its own. P1 adds the person page's four goldens; P3's shell changes rewrite the four `*-full` goldens. list-sort and section-groups did the same | One atomic commit breaks § 9; goldens first would be a commit whose suite fails on its own code. The phase's `verify:` runs on the tree with both commits |
| 2. The chord with another dialog open is prevented, then ignored (R1's "the chord SHALL do nothing") | Not preventing it lets Chromium and Firefox move focus to their own search box, out of the half-filled form R1 protects (Q17's reason) | Doing literally nothing in Cairn's code leaves the browser's action, which is something happening |
| 3. `api/search.py` gains `searched(q)`, and `search_for` reads its words through it | R4 must mark only what the search read, and search's Q12 cut may land in `search_for`, not `words()` | Calling `index.words(q)` from the palette would mark words past the cut if it lands in `search_for` |
| 4. The frozen gate runs the palette module once more before the smoke (about 2 min a gate) | The smoke prints one PASS line with a count for a delegated step, so its own run can't show which checks ran | No frozen gate: a phase could omit a criterion's check and stay green (§ 4.1) |
| 5. Opening the palette blurs the focused element, so a field that saves on losing focus (a task's title, a field value) saves its edit then (R1's "change no data") | The box must take focus (R1), and every other click or tap away from such a field saves it the same way; holding the edit back would lose it or save it later behind the person's back | Keeping the field focused is impossible with the box focused; suppressing its `change` silently drops typed text. § 5's sixth question asks the foreman to confirm the reading |

## 4. Rabbit holes (resolved)

- **How to mark words "as the search does"** → FTS5's own `highlight()` with the index's tokenizer
  and the search's MATCH; regex and client-side marking both fail probed cases
  ([research/04](research/04-route-and-marking.md) § 2).
- **JSON or a fragment** → a fragment: marking needs the server, and `fetch` of HTML avoids
  htmx's transitions, toasts and `HX-Redirect` ([research/04](research/04-route-and-marking.md)
  § 3–4, [research/02](research/02-client-shell.md) § Risks).
- **Telling a lapsed session from an answer** → `HX-Request` makes it a 401;
  `redirect: "manual"` guards; only a 200 with `[data-palette]` counts
  ([research/04](research/04-route-and-marking.md) § 4).
- **A long query** → the client cuts to 1,024 code points; GET stays under h11's 16 KiB head
  ([research/04](research/04-route-and-marking.md) § 3).
- **The comment anchor** → htmx already scrolls; the phone needs a scroll margin; the mark is
  kept by `cairn.js` ([research/02](research/02-client-shell.md) § 3, probed).
- **The phone's task sheet hides the top bar** → a control in its bar
  ([research/02](research/02-client-shell.md) § 4).
- **The chord on CI's Linux and on a Mac** → the palette and Playwright both follow
  `navigator.platform` ([research/01](research/01-smoke-harness.md) § 7).
- **The person page's reads and tests** → `for_assignee` on an existing partial index; the
  goldens, the statement count and the settle check
  ([research/03](research/03-person-page.md) § B, D).

### 4.1 Adversarial review

One fresh reviewer had the GOAL, this design and the drafted gate (`verify/palette_checks.py`),
and no research. It reported 15 findings (two confirmed by running code); every one is folded:

- **HIGH, R4:** `escape(t).replace("\x01", "<mark>")` escapes the replacement, so marks would
  show as text (ran it). Marking now builds on a plain string (§ 2, "Marking"); P2 tests that
  `<mark>` is an element and `&lt;mark` never appears.
- **HIGH, R5:** Enter pressed before the answer landed was lost. It is now held with its text and
  acts when that text's answer renders (§ 2, "Enter").
- **HIGH, gate:** "late answer dropped" and "enter waits" could pass with no late answer ever
  happening (Playwright types inside the debounce). TECH now holds each response with
  `page.route`, and asserts both requests went out.
- **MEDIUM, R6:** paging could stall after a text change, or never start when a page didn't fill
  the list; paging state now belongs to the answer's `q` and `kind`, and a short list fetches on.
  A paging failure other than a 400 now shows R14's line.
- **MEDIUM, R5:** results for earlier text stayed visible and clickable while the next answer was
  pending: now inert and marked busy, and § 5's fifth question asks whether that reading stands.
- **MEDIUM, R1:** a field that saves on blur saves when the palette opens: deviation 5, § 5's
  sixth question.
- **MEDIUM, gates:** the long-text check couldn't tell a cut from no cut (its text's words all sat
  inside the first 1,024 characters): TECH's check now uses a text the boundary decides. The
  smoke check passed on a bare import: the gate now reads `smoke.py` with `ast` and requires the
  import and a `palette.palette(…)` call (self-tested on wrapped, commented, renamed and string
  imports). The sidebar's control could scroll away with many projects: it is sticky, and the
  seed scrolls the sidebar.
- **LOW–MEDIUM:** a tap blurring the box on a real phone (`pointerdown` now kept off the box), an
  empty first page in kind mode (`data-none`), the live region's timing, `highlight()` marking
  whole tokens (the fragment's sample was wrong), focus restore when a result opens, `event.code`,
  repeats and IME composition.
- **Labels added** for clauses no label covered: `confirm blocks chord`, `control after sidebar
  scroll`, `stale results inert`, `open by click`, `unavailable server error`, `mark kept on
  redraw`, `paging ends`, `paging failure shown`, `nothing found in one kind`.

The gate's green direction is a stub's ([`research/prototype.patch`](research/prototype.patch)):
the module that prints the labels doesn't exist yet, so the review above is the only check that
each label's assertion, as TECH words it, can tell a working palette from a broken one.

## 5. Risks & open questions

**Questions for the foreman** (each design-carried with the recommendation; the plan proceeds on
it):

1. **Where "what the search reads" lives (R4, R5 against search's Q12 remediation).**
   - **(a) Recommended.** `searched(q)` in `cairn.web.api.search`; `search_for` and the palette
     both read through it, and the remediation's cut goes there (or into `words()`, which it
     calls). P2's tests pin that a word past the cut is never marked.
   - (b) Require the remediation to put both cuts in `index.words()`, and the palette calls it.
   - (c) `search_for` returns its words beside its answer: a change to the door's return type.
2. **"Any signed-in page" (R1, R2).**
   - **(a) Recommended.** Every page drawn in the app shell (`layouts/app.html`), which is every
     page Cairn shows a signed-in person. The 404 and 403 pages (`layouts/bare.html`, the same for
     everyone) and `/offline` aren't app pages and carry no palette.
   - (b) Also the 404 and 403 pages when the viewer is signed in: the bare layout gains the
     palette and a control for them.
3. **The chord while another dialog is open (R1).**
   - **(a) Recommended.** Prevent the browser's action and do nothing else (deviation 2).
   - (b) Let the browser act; Cairn does nothing.
4. **`src/cairn/web/mcp.py` is touched (R15).** Its docstring only: the tool's description would
   otherwise tell a model a person's `url` is null. A CONFIRMED finding there needs the human gate
   at review. **(a) Recommended:** edit it in P1, as R15 requires. (b) Leave it, contradicting
   R15's MCP clause.

5. **Results for earlier text while the next answer is pending (R5: "the palette SHALL show only
   results for its current text").** A reading of the R-ID's wording, so the foreman rules it.
   - **(a) Recommended.** They stay visible for that moment, marked busy (`aria-busy`, dimmed) and
     inert: no click, tap or Enter acts on them, and they are replaced, never reinstated. The list
     doesn't blink on every keystroke (the GOAL's "never flicker"), and nothing for earlier text
     can be opened. A clarification in `GOAL.md` records it.
   - (b) The list is emptied on every change and refilled when the answer lands: literal, at the
     cost of a blink per keystroke.
6. **A field that saves on blur, when the palette opens (R1: "change no data").**
   - **(a) Recommended.** The save is the field's own, on losing focus, as on any click elsewhere;
     opening and closing the palette writes nothing of its own (deviation 5).
   - (b) Hold the field's edit unsaved while the palette is open: it would be lost if a result is
     opened, or saved later, out of the person's sight.

**Ruled by the foreman (2026-12-02),** under the maintainer's prior authorization: all six as
recommended, (a). On the first: search's remediation 3 (08c7ad1) put the 1,024-character bound
and the eight-token cap in `index.words()`, so `searched(q)` is a thin door over it. The fifth is
recorded as GOAL Q20. The fourth's docstring edit in `mcp.py` is covered by the prior
authorization at review's human gate.

**Risks:**

- **The stack.** `feature/search` is in remediation; its `words()` and `search_for` may change, and
  this branch rebases on it and then on `main`. P2's marking tests are written against
  `searched()` and against the rule (a ninth word is never marked; a word past the 1,024th
  character is never marked), not `words()`'s internals. The rebase onto `main` brings grouping's
  step 15 and possibly subtask-rows' 16: the palette step is named by module everywhere.
- **The cap isn't built yet.** On this tree nothing cuts a query at 1,024 characters; the palette's
  client cut makes R5's long text behave as Q12 says regardless.
- **View transitions.** `palette.js` swaps results by DOM, not htmx, so no transition runs per
  keystroke; opening a result is one ordinary htmx swap.
- **A full load on Back** loses nothing the GOAL keeps (the palette opens empty each time, Q17).
- **The phone sheet's control** sits in `task_detail.html`, a fragment the row goldens don't hold;
  if a golden changes, it is rewritten in its own commit.
- **The palette step's time.** Sorting took 53 s; the palette step is budgeted at about 2 minutes, and
  P6 reports its measured time and the whole suite's against `main`.
- **`navigator.platform` is deprecated** but present in every engine Cairn supports; a missing
  value falls back to `Ctrl+K`.

## 6. Verification strategy

- **Every phase's `verify:`** is lint and format; the spec-id check
  (`! git grep -nIP '\b[RPQ][0-9]+\b' -- src tests`, which reads tracked files only, so new files
  are staged first); the whole suite; the phase's named tests; doc greps; for P3–P6 the frozen
  gate `spec/search-palette/verify/palette_checks.py <phase>`; and **the smoke last**, alone, so
  the shared smoke lock can hold it.
- **Server, by pytest:** `tests/test_people.py` (R11, R12: rows, order, visibility, settled
  rights, email to an admin only, full load and swap, 404s), the person page's goldens and its
  statement count, `tests/test_search.py` (R15 on both doors), and `tests/test_palette.py` (R3,
  R4, R6's paging, R14's 401, Q19's door): the fragment against `search_for` for the same person,
  marks against the index's reading, escaping, the 400, `no-store`.
- **Browser, by the smoke's palette step** at wide and phone, its checks listed by label in
  `TECH.md` and required by the frozen gate. The gate proves each check ran; the review reads
  what each asserts.
- **What no gate can see** (a human checks it, in P6's body):
  - the palette's look on a real phone: the on-screen keyboard over the results (headless
    Chromium has none), the safe-area insets on a notched screen, the soft feel R1–R2's outcome
    asks for;
  - Cmd+K on a real Mac in Safari and Firefox (the browsers' own actions can't be seen headless);
  - a screen reader announcing the hint, the nothing-found line and the highlighted option;
  - the comment mark's colour in both schemes;
  - a tap on a result with the on-screen keyboard up, on a real phone.

---

*Backing research: [`research/00-digest.md`](research/00-digest.md).*
</content>
</invoke>
