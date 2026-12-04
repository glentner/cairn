# The Cairn API

JSON over HTTPS under `/api/v1`, for programs rather than browsers. Every answer is JSON;
every refusal is `{"error": "…"}`. For a model (Claude and other MCP clients), the same
rights and rules are served as MCP tools at `/mcp`: see `docs/mcp.md`.

## Keys and tokens

1. In **Settings → API keys**, make a key with a label. Cairn shows its id (`ck_…`) and its
   secret **once**; it keeps only the secret's hash. Revoke a key there when you're done with it.
2. Trade the pair for a bearer token, good for an hour:

```sh
curl -s https://cairn.example.org/api/v1/auth/token \
  -H 'Content-Type: application/json' \
  -d '{"key_id": "ck_Zm9vYmFyYmF6cXV4", "secret": "dG9wLXNlY3JldC1leGFtcGxlLW9ubHktbm90LXJlYWwtMDA"}'
# {"access_token": "eyJ…", "expires_in": 3600, "token_type": "bearer"}
```

3. Send it on every other call: `Authorization: Bearer eyJ…`. When it expires (401), trade the
   key again.

A wrong, unknown or revoked key, or a disabled account, gets the same 401. Twenty wrong tries
from one address within five minutes get that address a 429, whatever key it sends, until the
oldest of them are five minutes old. Only wrong tries count: a right exchange costs nothing,
and wrong tries from elsewhere never hold up a right key, so nothing anyone sends can lock a key
out. Wrong tries sent all at once meet the same limit as tries sent one at a time. Revoking a
key ends its tokens at once, and a new password ends every token. A browser's session cookie
doesn't work here, and a token doesn't work on the web pages.

## What you can see

The same as on the web: every public project and your own private ones. A project or task you
can't see answers 404, exactly like one that doesn't exist. A number too large for SQLite to
store (2^63 or more), in a path, a query or a body, names nothing: it answers 404 `not found`,
before the field's own check. Ids Cairn reads as text keep their own answers: `assignee_id`,
`team_id` and custom-field values say who or what isn't here. A number too long to read at all
is refused first by the body's decoder (400). A task's `homes` and `fields` show only projects
you can see.

## What you can change

Exactly what you could change on the web: an API key carries its owner's rights. Seeing a
public project is not editing it.

- **A project and its structure** (name, colour, icon, archiving, sections, its columns,
  creating tasks in it, adding a task to it or taking one out, moving tasks in it): its
  *project editors*, who are its owner, the people and teams listed in its settings under
  Editors, and admins. Public or private is the owner's alone.
- **A task's content** (title, notes, dates, custom-field values, completing, what it waits
  on, whether it is a milestone, comments aside): its assignee, the members of its owning team, the project editors of any
  of its projects, and admins. A subtask counts its parent's assignee and team too.
- **A task's assignments** (assignee, team, the projects it lives in): project editors and
  admins only. An assignee can't hand a task off.
- **Comments:** anyone who can see the task comments; a comment's author (and admins) edits or
  deletes it.

A change you may not make answers **403** with the rule in words, the same sentence the web
page shows, and changes nothing:

```json
{"error": "Only this project's editors can change its sections."}
{"error": "Only the project's editors can change who this task is assigned to."}
{"error": "Only the assignee, the owning team and the project's editors can change this task."}
{"error": "Only the project's owner can make it public or private."}
```

A PATCH that touches several parts needs the right for each; a refusal of any part refuses the
whole request. Every change you make is logged in the task's (or project's) history, marked
as made through the API.

## Routes

| Method and path | What |
| --- | --- |
| `GET /me` | You. |
| `GET /users` | Active people: id, username, display name (emails for admins only). |
| `GET /teams` | Teams, with their members' ids. |
| `GET /projects` | Your projects (public, then your private ones), each with its sections. |
| `GET /projects/{id}` | One project, with its sections. |
| `GET /projects/{id}/tasks` | Its top-level tasks in list order; `?completed=true` adds done ones, `?sort=` orders them and `?group=` puts them in lanes (below). |
| `PATCH /projects/{id}` | Rename, restyle, archive it, or make it public or private (403 unless allowed). |
| `POST /projects/{id}/sections` | Add a section: `{name, after_id?}`, at the end, or right after the section `after_id` names (`null`: first); answers with the section (201; project editors). |
| `PATCH /sections/{id}` | Rename a section, move it, or both: `{name?, after_id?}`; answers with the section (project editors). |
| `DELETE /sections/{id}` | Delete a section; its tasks move to the end of the project's tasks in no section; answers with the project (project editors). |
| `POST /projects/{id}/tasks` | Add a task (201; project editors). |
| `POST /tasks/{id}/subtasks` | Add a subtask under it, living in its projects and sections: `POST /projects/{id}/tasks`'s body, without `section_id` (201; who may change the task; an assignee or team needs one of its projects' editors). |
| `GET /fields` | Your field library, by name: the fields you made and those a project you can see shows. |
| `POST /fields` | Make a field on a project, as its last column (201; project editors; 409 for a name already in your library). |
| `GET /projects/{id}/fields` | A project's fields, in column order. |
| `POST /projects/{id}/fields` | Show a field from your library as its last column: `{field_id}`; answers with its fields (201; project editors). |
| `GET /tasks/{id}` | One task, with subtasks, people, comments, and what it waits on and what waits on it. |
| `PATCH /tasks/{id}` | Change a task (403 for a part you may not change). |
| `POST /tasks/{id}/homes` | Add it to another project: `{project_id, section_id?}` (201; project editors). |
| `DELETE /tasks/{id}/homes/{project_id}` | Take it out of a project; its last one stays (project editors). |
| `POST /tasks/{id}/blocked-by` | Say what it waits on: `{blocked_by}`, a task's id; answers with the task (201; who may change the task). One it already waits on changes nothing; 400 if it would wait on itself, at any distance. |
| `DELETE /tasks/{id}/blocked-by/{blocker_id}` | It no longer waits on that task; answers with the task (who may change the task). One it doesn't wait on changes nothing. |
| `POST /tasks/{id}/comments` | Comment: `{body}` (201; anyone who can see it). |
| `PATCH /comments/{id}` | Change a comment's words: `{body}` (its author, or an admin). |
| `DELETE /comments/{id}` | Delete a comment; answers with its task (its author, or an admin). |
| `GET /my-tasks` | Assigned to you or your teams; `?completed=true` adds done ones. |
| `GET /search` | Tasks, projects, people, teams and comments you can see, by the words they start with: `?q=` (see Search). |
| `GET /tasks/{id}/attachments` | A task's attachments, oldest first (trashed ones left out). |
| `GET /projects/{id}/attachments` | A project's attachments. |
| `POST /tasks/{id}/attachments` | Upload a file: multipart, `file` and an optional `name` (201; who may change the task). |
| `POST /projects/{id}/attachments` | Upload a file to a project (201; project editors). |
| `POST /tasks/{id}/links` | Attach a link: `{url, name?}` (201; who may change the task). |
| `POST /projects/{id}/links` | Attach a link to a project (201; project editors). |
| `GET /attachments/{id}` | One attachment. |
| `GET /attachments/{id}/file` | A stored file's bytes, to save. |
| `PATCH /attachments/{id}` | Rename it (`name`), or trash it or bring it back (`trashed`). |
| `DELETE /attachments/{id}` | Move it to the trash (soft; `PATCH {"trashed": false}` restores it). |

A task carries `id`, `title`, `notes` (Markdown), `parent_id`, `assignee` and `team` (each
`{id, name}` or null), `start_date`, `due_date`, `due_time`, `completed`, `completed_at`,
`milestone` (`true` for a task that marks the end of a stretch of work), `homes` (`{project_id, project, section_id, section}`), and its custom fields as
`fields: {key: value}` with `field_ids: {key: id}`. In a project's list, `section_id` and
`section` are its place there, and `fields` are that project's columns; elsewhere they are the
columns of every home you can see. A select's value is `{id, label}` (a list for multi
select), a person's or a team's `{id, name}`, a date `YYYY-MM-DD`; unset is null (or `[]`). A
team field's value is a team by reference, not the task's owning `team`, so a renamed team reads
with its new name.

A field's key is its name, unless that doesn't pick it out among the task's fields you can
see: another of them has the same name, the name is digits that are another one's id, or the
name is the `Name #<id>` key shown for another one. Then the key is `Name #<id>`, for every
field of that name. A field has the same key on every read of the task (the task, any home's
list, My Tasks), and a write takes it back as it reads. Earlier versions keyed the first of two fields that share a name by the bare name;
none is now.

`GET /tasks/{id}` (and every write that answers with a task in full) also carries
`blocked_by`, the tasks it waits on, and `blocking`, the tasks waiting on it, each
`[{id, title, completed}]`. They hold only tasks you can see, never one in the trash; a
dependency comes back when its task is restored. A task you can't see, at either end of
`blocked-by`, is a 404, as a missing one is. A list's tasks don't carry them. A milestone's work
is what it is blocked by, so its progress is how many of `blocked_by` are `completed`.

A field carries `id`, `name`, `type` (`text`, `number`, `date`, `datetime`, `single_select`,
`multi_select`, `person` or `team`), `precision` and `unit` (a number's decimal places and unit, null
when it has no unit; null for every other type), and `options`: a select's live options in
order, each `{id, label, colour}`, and `[]` for every other type. A project's fields are its
columns, shared from one library: adding a field to a project is for its editors, and only a
field in your library (`GET /fields`) can be added. A project you can't see, or a field outside
your library, is a 404; adding a field the project already shows changes nothing.

`POST /fields` takes `project_id`, `name` and `type`, and optionally a number's `precision` (0
to 6) and `unit` (8 characters at most), or a select's `options` in order. Each option is a
label or `{"label", "colour"}`; a colour is one of `sky`, `lilac`, `rose`, `peach`, `butter`,
`mint`, `sage`, `teal`, `lavender`, `coral`, `sand` and `slate`, and an option without one, or
with `null`, takes the next round the wheel, as the web's dialog does. It answers 201 with the new field:

```sh
curl -s https://cairn.example.org/api/v1/fields \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"project_id": 3, "name": "Stage", "type": "single_select",
       "options": ["Draft", {"label": "Final", "colour": "mint"}]}'
```

A blank or over-long name, an unknown type or colour, options on a type without them, places or
a unit on a type that isn't a number, a blank or repeated label, or more than 100 options is a
400 with the reason (`options[1]: "draft" is already an option.`), where the web's dialog drops
blanks and repeats. A name a field in your library already has, ignoring case and extra
spaces, is a **409** naming that field, so you can add it instead:
`{"error": "There's already a field named \"Stage\" in your library (id 12): add that one to
the project instead.", "field_id": 12}`. Nothing is made unless all of it can be.

A project's tasks come in your own view of its list: the tasks in no section, then each
section's in turn, each section's tasks in your sort if you've picked one, else the project's
default view, else the manual order (the order people dragged them into). `?sort=` asks for one
order for this answer only, and saves nothing: `manual`, or a key with an optional direction,
`due`, `due:asc` or `due:desc`. The keys are `due` (by date; on one date, timed tasks by time
before untimed ones), `title`, `assignee`, `team`, `start`, `created`, `completed`, and
`field:<id>` for one of the project's custom-field columns (ids from a task's `field_ids`).
Names sort ignoring case, and selects in their options' order. Tasks with no value for the sort
come last both ways, and tasks with equal values keep the manual order, except that a
milestone comes after the tasks it ties with (before them in `:desc`). Any other value is a
400 that names it: `sort: "field:99" isn't one of this list's sorts.`

Inside each section the list may be grouped into lanes, and the answer follows it: your own
grouping if you've picked one, else the project's default, else none. `?group=` asks for one
grouping for this answer only, and saves nothing: `none`, `team` (the owning team),
`assignee`, or `field:<id>` for one of the project's single-select, person or team columns.
Grouped, each section's tasks run lane by lane, each lane in the sort's order: a single select's
lanes in its options' order, the rest by name ignoring case, and "No value" last. Each task then
carries `group`, its lane: `{key, id, name}` (the option's, team's or person's id and name), or
null for "No value". An ungrouped answer has no `group` member at all. Any other value is a 400
that names it: `group: "field:99" isn't one of this list's groupings.` A grouping you saved on a
column the project no longer shows falls back to the project's default, and then to none.

## Search

`GET /search?q=bud rev` finds what you can see, of five kinds, by the words it starts with:

- **tasks** by their title or notes (subtasks too);
- **projects** by their name;
- **people** by their display name or username (an admin also by their email);
- **teams** by their name or description;
- **comments** by their words.

Every word of `q` has to start a word of the result, in any case and with or without accents:
`bud rev` finds "Budget review", `resume` finds "Résumé notes", and `port` doesn't find
"report". Words are split where the text has anything but letters and digits, so `pembry`
starts a word of `ada.pembry`, and a word you type with such a mark in it is those words in
that order, the last one a start: `ada.pem` finds `ada.pembry`, but `ad.pem` doesn't. The
accents ignored are the ones the index folds, the diacritics of Latin script (`é`, `ö`, `ở`);
other scripts' marks are kept, so `σισ` doesn't find "Σίσυφος", whose Greek accent counts.
`ß` is not `ss`, and a run of Chinese or Japanese is one word, found only by its start. Every
character is text: quotes, `*`, `-`, `:`, `^`, brackets and the words `AND`, `OR`, `NOT` and
`NEAR` are searched for as they are, never as operators. A blank `q`, or one with no letter
or digit in it, finds nothing.

A long `q` is searched by its start, and never refused for its length. Only its first 1,024
characters are read. Of those, it is searched by its first eight tokens, the words as the
index reads them, so `ada.pem` is two: its words are taken in order, each cut to 64
characters, until eight tokens are taken. A word that would pass the eighth is cut to the
tokens that fit, still those tokens in that order, and nothing after it is searched. A repeat
isn't counted: a word the index reads as an earlier one, in another case or with other Latin
accents (`BUD` after `bud`, `cafe` after `café`, but not `ss` after `ß`). So a query of plain
words is searched by its first eight different words. A word that another starts is kept
(`b` in `b bud`): it finds nothing more, but it counts toward the order below, so a result
with `b` in its title ranks above one with both words only in its notes.

Search finds only what you could find by clicking around: a task when you can see one of its
projects, a project you can see, a comment when you can see its task, and never anything in
the trash, a deleted comment or a disabled person. Completed tasks and archived projects are
found, and marked. A search whose matches you can't see answers exactly as one that matches
nothing; it may take a little longer.

The answer has five groups, always all five and in this order, each with up to five results
and whether more match:

```json
{"tasks": {"results": [{"kind": "task", "id": 41, "title": "Budget review",
                        "excerpt": "Budget review", "url": "/t/41",
                        "homes": [{"project_id": 3, "project": "Conference",
                                   "section_id": 7, "section": "Program"}],
                        "completed": false, "parent": null}],
           "more": false},
 "projects": {"results": [], "more": false},
 "people": {"results": [], "more": false},
 "teams": {"results": [], "more": false},
 "comments": {"results": [], "more": false}}
```

Every result carries `kind` (`task`, `project`, `person`, `team` or `comment`), `id`, `title`,
`excerpt` and `url`. `title` is a task's title, a project's or a team's name, a person's
display name, or a comment's task's title. `excerpt` is plain text around the first word
that matched (Markdown's marks left out, `…` where it was cut), or the title itself when the
match is there. `url` is the result's page, from the site's root: `/t/41`, `/p/3`,
`/teams/2`, `/people/5`, `/t/41#comment-9`. Besides those:

- a **task**: `homes` (the projects you can see it in, as a task's `homes`), `completed`, and
  `parent` (`{id, title}`, or null for a top-level task, and for a parent you can't see or in
  the trash);
- a **project**: `archived`, and `visibility` (`public` or `private`);
- a **person**: `username`, and `email` for an admin only (as `GET /users`);
- a **comment**: `task` (`{id, title}`) and `author` (`{id, name}`);
- a **team**: nothing more.

Within a group, results come in this order:

- **tasks**: every word in the title, then some of them in the title, then none (the rest in
  the notes); within each, open before completed. A completed task that matches in its title
  comes before an open one that matches only in its notes;
- **projects**: live, then archived;
- **people**: every word in their names (for an admin, then some, then those found only by
  their email);
- **teams**: every word in the name, then some, then those found only by their description;
- **comments**: one group;

and ties newest first (the higher `id` first).

### One kind, page by page

`?kind=` (`task`, `project`, `person`, `team` or `comment`) answers that kind alone, a page
at a time, in the same order: `{"results": […], "next": "…"}`. `next` is a page token: send it
back as `cursor`, with the same `q` and `kind`, for the page after; it is null on the last.
`limit` is how many results: of each kind without `kind`, the page's size with it; 5 unless
given, from 1 to 50. A page answers what you can see when you ask for it, and keeps its place
while things are added; a row that has gone out of your sight since the last page only means
the next one starts below it.

```sh
curl -s -G https://cairn.example.org/api/v1/search -H "Authorization: Bearer $TOKEN" \
  --data-urlencode 'q=bud rev' -d kind=task -d limit=20
# {"results": [{"kind": "task", "id": 41, …}, …], "next": "WzEsInRhc2siLCI…"}
curl -s -G https://cairn.example.org/api/v1/search -H "Authorization: Bearer $TOKEN" \
  --data-urlencode 'q=bud rev' -d kind=task -d limit=20 -d cursor=WzEsInRhc2siLCI…
```

An empty `kind=` or `cursor=` is the same as none, and a blank `q` answers the empty shape
(`{"results": [], "next": null}` with `kind`). Anything else wrong is a **400** naming the
parameter, and nothing is searched:

```json
{"error": "kind: Pick one of task, project, person, team or comment."}
{"error": "limit: Give a number from 1 to 50."}
{"error": "limit: Expected `int | null`, got `str`"}
{"error": "cursor: This page token doesn't fit this search; search again without it."}
```

A page token doesn't fit when it is not one Cairn made, or was made for another `q` or
`kind`, for another person's search (an admin's, past the people found by name), or is sent
without `kind`.

## Writing

```sh
TOKEN=eyJ…   # from /auth/token

curl -s https://cairn.example.org/api/v1/projects/3/tasks \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"title": "Draft the call", "section_id": 7, "team_id": 2, "due_date": "2026-12-15"}'

curl -s -X PATCH https://cairn.example.org/api/v1/tasks/41 \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"completed": true, "due_date": null}'
```

`POST` takes `title` (required), `notes`, `section_id`, `assignee_id`, `team_id`, `start_date`,
`due_date` and `milestone` (`true` or `false`, default `false`). `PATCH` takes the same, all
optional, plus `completed` and `fields`; a key left out is left alone and `null` clears it,
except `completed` and `milestone`, which are `true` or `false` and refuse `null`. `fields` sets custom-field values, each keyed by a
field's id or its name exactly as a read of the task shows it in `field_ids` (`GET /tasks/{id}`,
a project's list, My Tasks, or this PATCH's answer; keys are above). A key is read in this
order: digits that are one of the task's fields' ids name that field; a key `field_ids` shows
names the field it is shown for; a field's own name names it, and a bare name two of the task's
fields share is a 400 naming the key of each; only text that is no field's name is read as
`Name #<id>`, a field of that name and id. **A key a read shows always writes the field it was shown for; past that, a literal name beats a parsed `#<id>`.** Keys can change when a task gains or loses a home, so read before you write. A field in a project you can't see is none
of the task's fields, by name or by id. Values
are typed as a task reads them: text, a number, `YYYY-MM-DD`, a person's id (or the `{id, name}`
object a task reads back), an option's id or its label (case and extra spaces aside; or the
`{id, label}` object), a list of them for a multi select (which replaces the set), or a
team's id, its `{id, name}` object, or its name (case and extra spaces aside; digits that are
a team's id are that team, as an option's are). An id given as text is ASCII digits; other
digits, such as `²`, are no id:
`{"fields": {"Venue": "Hall B", "13": 7, "Stage": "Review", "Tags": ["Catering", 31]}}`. `null`
clears any value, and `""` clears a text, number, date, date-and-time or person value, as it
always has; a team's only `null` clears. A key
that names none of the task's fields, a label that names none of the field's live options
(a blank one included) or more than one, an archived option, or a value of the wrong type (an
object without its `id` or with other keys, a list for a field that holds one value, a number
or `true` for text or a date) is a 400 naming the key (`fields: Stage: no option is labelled
"Bloom".`), and nothing in the request is changed. So is a team name no team has
(`fields: Reviewed by: No team is called "Ops".`), a name two or more teams share (give the id
then), an id no team has (`That team isn't here.`), and for a team field `""`, `true`, `1.5`
or a list.
`PATCH /projects/{id}` takes `name`, `icon`, `colour`, `visibility` and `archived`.
A section's `name` has its spaces folded; a blank one, or one over 120 characters, is a 400. Its
`after_id` names the section it goes right after, one of the same project's; `null` puts it first,
and left out a new section goes at the end and a changed one stays where it is. Any other
`after_id`, the section's own id included, is a 400 ("That section isn't in this project.").
A name or a place it already has changes nothing.
`section_id` moves the task to the end of that section (in one of
the task's projects); `"section_id": null` with `"project_id"` takes it out of its section
there. `after_id` puts it right after another task, and `before_id` right before one, in that
task's section (which can move it there); `"after_id": null` puts it first and
`"before_id": null` last, in its own section or in `section_id`'s. Give one of the two. A task
in several projects has an order in each: a neighbour fixes the project, otherwise
`project_id` names it (several homes and none named is a 400). A neighbour that isn't a live
top-level task in that section, or is the task itself, is a 400 ("That task isn't in that
section."), whether it is missing or hidden; placing a subtask is a 400 ("A subtask lives where
its parent does."). The order counts completed tasks. A place it already has changes nothing.
Placing is for the project's editors, as dragging is. Unknown keys, wrong types, dates not `YYYY-MM-DD`, and people, teams or sections that
aren't there get a 400 with the reason, and nothing is changed.

## Attachments

A task or a project carries **files** Cairn stores and **links** to things kept elsewhere (a
Google Drive folder, a Sheet), in one list. Anyone who can see the task or project sees its
attachments and downloads its files; adding, renaming and trashing follow the rules above: a
task's by whoever may change its content, a project's by its editors. Every add, rename,
trash and restore is in the history, marked as made through the API.

```sh
curl -s https://cairn.example.org/api/v1/tasks/41/attachments \
  -H "Authorization: Bearer $TOKEN" \
  -F 'file=@programme.pdf' -F 'name=Draft programme'

curl -s https://cairn.example.org/api/v1/tasks/41/links \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"url": "https://drive.google.com/drive/folders/1Xmpl", "name": "Shared folder"}'

curl -s -OJ https://cairn.example.org/api/v1/attachments/7/file -H "Authorization: Bearer $TOKEN"
```

An attachment carries `id`, `kind` (`file` or `link`), `name`, `type` (`pdf`, `table`,
`markdown`, `text`, `image`, `slides`, `archive`, `generic`, or `web` for a link to a page),
`task_id` or `project_id`, `added_by` (`{id, name}`), `added_at` and `trashed`. A file adds
`bytes`, `mime` (the type Cairn detected from its contents, never the one sent with it),
`sha256` and `download` (its bytes' path). A link adds `url` and `provider`
(`{slug, label}`, such as `{"slug": "googlesheets", "label": "Google Sheets"}`, or null),
read from the URL alone: **Cairn never fetches a link**.

- **Uploads** are `multipart/form-data` with the file in `file` (one per request) and an
  optional `name` (the file's own name otherwise). Past the size cap (25 MB unless the
  server sets `CAIRN_MAX_UPLOAD`) the upload is refused with **413** as soon as it passes the
  cap; nothing of it is kept. The same content uploaded twice is stored once. The MCP's
  `upload_file` takes a file whole in one call instead (up to about 3 MB, `docs/mcp.md`)
  and makes the same attachment from the same bytes and name.
- **Links** take `http://` or `https://` URLs only, up to 2,000 characters.
- **Downloads** answer the bytes as an attachment (`Content-Disposition: attachment`), with
  the detected type and `X-Content-Type-Options: nosniff`. HTML, SVG and anything Cairn
  doesn't recognise go out as `application/octet-stream`.
- A trashed attachment drops out of the lists but keeps its id: `GET` and `PATCH` still reach
  it, and `PATCH {"trashed": false}` brings it back. A task in the trash hides its
  attachments (404), as it hides itself.
