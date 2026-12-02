# Research 03: the person page (R11, R12) and a person's search `url` (R15)

Read-only survey of the code a person page at `/people/<id>` is modelled on, and every place that
states a person result's `url` is null. Paths are repo-relative.

## A. The team page, as the model

**Route** (`src/cairn/web/routes/teams.py:29-47`). `team_page` reads `teams.get` and raises
`NotFoundException` when it is None (`:33-35`; the app maps it to 404). It reads
`tasks.for_team(conn, request.user.id, team_id)` (`:36`), then calls
`settle(request, tasks=[row["id"] for row in rows])` (`:37`) before rendering, then
`page(request, "teams/team.html", team=…, members=teams.members(…), rows=…,
homes_of=visibility.visible_homes_of(conn, me, ids), here=f"/teams/{id}", mine=True)`
(`:38-47`). It is registered in the module's `ROUTES` (`:137`), gathered by
`src/cairn/web/routes/__init__.py:19-31`; a new `people.ROUTES` joins that list.

**Signed-in by default.** Auth excludes only `PUBLIC_PATHS` (`src/cairn/auth/sessions.py:37-45`,
passed at `:81`); every other path needs a session, and a signed-out page request is redirected
to `/login?next=…` (`src/cairn/web/__init__.py:133-141`). `team_page` has no guard of its own;
`GUARDS` (`admins_only`) is only on `/admin/teams`. The person page needs no guard either, and
touches neither `auth/` nor `web/__init__.py`.

**`page()` vs htmx** (`src/cairn/web/http.py:84-94`): `page()` picks `layouts/fragment.html` on an
htmx request (`is_htmx`, `:78-81`), else the app shell plus `nav`. The template only
`{% extends layout %}` and fills `main`, with an empty `pane` block (`teams/team.html:5-48`).

**`mine=True`** makes `components/task_row.html` draw My Tasks' rows (`:3-4, 14-15, 19, 39-49`): no
grip, the parent's title, project chips from `row_homes`, and the pane at `/t/<id>?mine=1` (pushed
to history, `hx-vals` `mine: "1"`). In `routes/tasks.py:202-224` `?mine=1` means "on a direct
load, render My Tasks with this pane open", and edits from that pane redraw rows in the My Tasks
shape (`:337, 359, 580, 621`). The person page passes `mine=True` like the team page. **Known
quirk, inherited:** reloading `/t/<id>?mine=1` opened from a team page shows My Tasks, not the
team page. The person page has the same quirk. Closing the pane returns to the page through
`data-list-url` (`teams/team.html:9`, `cairn.js:303-309`). The sidebar highlight uses
`data-nav-here` (`cairn.js:279-280`). A person page has no sidebar entry, so nothing lights up.

**Template rule that binds the email.** `tests/test_row_rights.py:322-340`
(`test_only_the_rule_decides_who_may_edit`) fails if any template tag tests `me.is_admin`,
`me.id`, `request.user` and similar, except the sidebar's one allowed line (`:327`). So R11's
"email to an admin only" must be decided in the handler, as `people_for` does
(`src/cairn/web/api/read.py:49-59`: `**({"email": u.email} if me.is_admin else {})`). Pass
`email=person.email if request.user.is_admin else None`, and have the template show it only when
it is set.

## B. The read: `for_assignee`

`TEAM_TASKS` (`src/cairn/db/tasks.py:104-119`) selects `_ROW_COLUMNS` plus `pt.title AS
parent_title`, `LEFT JOIN` user, team and parent task. Its filter is
`WHERE t.team_id = :team AND t.deleted_at IS NULL AND t.completed_at IS NULL AND {TASK_VISIBLE}`,
ordered by `t.due_date IS NULL, t.due_date, t.due_time IS NULL, t.due_time, t.id`: undated
last, then timed after untimed within a date, ties by id. Subtasks are included (no `parent_id`
filter). `TASK_VISIBLE` (`src/cairn/db/visibility.py:28-31`) binds `:me`. The person read is the
same statement with one predicate swapped:

```sql
WHERE t.assignee_id = :person AND t.deleted_at IS NULL AND t.completed_at IS NULL
  AND {TASK_VISIBLE}           -- :me is the viewer
ORDER BY t.due_date IS NULL, t.due_date, t.due_time IS NULL, t.due_time, t.id
```

That WHERE matches the partial index `task_assignee_open (assignee_id, due_date) WHERE
completed_at IS NULL AND deleted_at IS NULL` (`db/migrations/001_initial.sql:134-135`), as
`TEAM_TASKS` matches `task_team_open`. No migration is needed. Model the EXPLAIN test on
`tests/test_polish.py:85-97` (no `SCAN t`; `SEARCH t USING … INDEX task_assignee`).

**Statements stay constant (§ 2).** Handler: `users.get`, `teams.of_user(person)`,
`for_assignee`, `settle` (`editing.can_edit_many`, a fixed few), and `visible_homes_of` (one
`json_each` statement, `visibility.py:72-78`). A full load adds `navigation` (`http.py:97-105`).
None of these scale with rows. Enforce it by adding `"person": (viewer, url)` to `PAGES` in
`tests/test_row_rights.py:216-220`, which `test_a_list_spends_the_same_statements_for_2_rows_and_40`
(`:224-248`) runs. Its `more_rows` helper (`:149-195`) makes rows only for `project` and the
team/mine store, so a person branch (rows assigned to one person) has to be added.

## C. People and teams in `cairn.db`

`users.get(conn, id)` → `User | None` (`src/cairn/db/users.py:44-46`). The row includes
`disabled`, stored as an integer column and read as `bool` (`:20, 33`); `set_disabled`
(`:129-134`) flips it. R12: `if person is None or person.disabled: raise NotFoundException()`,
which the admin hits too. This matches `add_member`'s check (`routes/teams.py:120-121`) and the
search's `u.disabled = 0` (`db/search.py:195`). A person's teams: `teams.of_user(conn, user_id)`
(`src/cairn/db/teams.py:95-101`, by name; the sidebar's read), linked as `/teams/<id>`.

## D. Tests a new list page joins

- **Goldens** (`tests/test_row_html.py:478-485`): each list page has `htmx_get` cases for ada
  (admin), tom (member) and oz (view-only), plus one `*-full.tom` case. A person page would add
  `person.{ada,tom,oz}` and `person-full.tom`. A case without its golden fails unless
  `CAIRN_GOLDEN=write`, and so does a golden that no case reads (`:618-621`). `CASES` also feed
  `test_a_row_reads_answers_settled_before_rendering` (`test_row_rights.py:281-298`), so the new
  cases get the settle-before-render check for free. § 9 wants rewrites in a commit of their own.
  New files change no existing golden, so the plan has to choose: add the cases and their new
  goldens together (no red commit in between), or put the goldens alone in a follow-up commit.
  Also add `/people/<id>` URLs to `test_every_answer_a_list_page_uses_is_the_rules`
  (`test_row_html.py:327-344`); its `opened ==` count needs adjusting.
- **Palette warning:** the four `*-full` goldens hold the whole app shell
  (`team-full.tom.html` includes the sidebar). Any palette markup in `layouts/app.html` or
  `components/sidebar.html` changes all four, and that rewrite also needs its own commit.
- **`tests/test_editing.py:831-836`** walks only unsafe methods (it skips GET, HEAD and
  OPTIONS). A GET-only person page doesn't join it.
- No test walks every GET route or every template for "loads by itself". Each page proves it
  in its own test. Model `tests/test_people.py` on `tests/test_polish.py:30-82`: it shows the
  name, members and visible open tasks, and leaves out completed, trashed, private and
  unrelated tasks. It covers full load vs HX fragment (no `class="sidebar"`), any signed-in
  viewer, 404 for a missing id, and the signed-out redirect. Use the `people` fixture
  (`test_polish.py:21-24` → `test_teams.people`: Ada the admin, Bo, Cy, all `example.org`).
  Add a disabled-person 404 asked by the admin, and a check that the email shows to the admin
  only. Timings: the three team-page tests take about 0.1-0.2 s setup each plus 0.06-0.07 s per
  call, and the team golden and rights cases take about 0.1-0.2 s each.

## E. `docs/architecture.md`

The tree (`:28-34`) describes `routes/` and `templates/` generically ("one module per area"). It
names no route module or view folder, so `routes/people.py` and `templates/people/` fit the
existing lines. The convention ("a module added … updates the map in the same commit") is met by
a short mention in the `routes/` line, or by noting in the commit body that the line already
covers it. The plan should pick one.

## F. R15: every place that says a person's `url` is null

| Where | Line | Now | R15 change |
|---|---|---|---|
| `src/cairn/web/api/search.py` `_person` | 237 | `url=None` | `url=f"/people/{row['id']}"` |
| `src/cairn/web/api/schemas.py` `Hit.url` | 275 | `str \| None  # … None for a person, who has no page yet` | comment; the type can narrow to `str` (every kind has a url) |
| `src/cairn/web/api/schemas.py` comment | 261-263 | "its page's `url`" | already true |
| `src/cairn/web/mcp.py` `search` docstring | 454-455 | "url (the page's path; null for a person, who has no page yet)" | **must change**: it is the tool's description |
| `docs/api.md` § Search | 205-206 | "a person has no page yet, so theirs is null" | name `/people/5` among the examples |
| `docs/mcp.md` | 74-82 | points to `docs/api.md` → Search; says nothing about url | none |
| `tests/test_search.py` | 743-750 | person hit `"url": None` | `f"/people/{w.bo}"` |

Nothing else in `tests/` asserts a person's url. `test_the_tool_answers_as_the_route_does`
(`test_search.py:1008-1028`) compares the tool's JSON with the route's, so it follows `_person`
with no edit. The one-kind answer uses the same `_person`, so R15 covers both shapes in one line.
`spec/search/GOAL.md:38` and `PLAN.md:413-415` record the old answer. They are history and stay
as they are.

**`src/cairn/web/mcp.py` (high-blast-radius):** R15 needs a docstring-only edit at
`:454-455`, with no code change, because the tool passes `finding.search_for` through
(`:462-467`). It is still a touch on a human-gate path, so the plan runs research and flags it
at review. § 7 holds (the tool stays thin), and `docs/mcp.md` needs no edit.
