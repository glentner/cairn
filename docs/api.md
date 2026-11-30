# The Cairn API

JSON over HTTPS under `/api/v1`, for programs rather than browsers. Every answer is JSON;
every refusal is `{"error": "…"}`.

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

A wrong, unknown or revoked key, or a disabled account, gets the same 401. Tries are limited
per address and per key id (429 when exceeded). Revoking a key ends its tokens at once, and
a new password ends every token. A browser's session cookie doesn't work here, and a token
doesn't work on the web pages.

## What you can see

The same as on the web: every public project and your own private ones. A project or task you
can't see answers 404, exactly like one that doesn't exist. A task's `homes` and `fields` show
only projects you can see.

## What you can change

Exactly what you could change on the web: an API key carries its owner's rights. Seeing a
public project is not editing it.

- **A project and its structure** (name, colour, icon, archiving, sections, creating tasks in
  it, adding a task to it or taking one out, moving tasks in it): its *project editors*, who are
  its owner, the people and teams listed in its settings under Editors, and admins. Public or
  private is the owner's alone.
- **A task's content** (title, notes, dates, custom-field values, completing, comments aside):
  its assignee, the members of its owning team, the project editors of any of its projects, and
  admins. A subtask counts its parent's assignee and team too.
- **A task's assignments** (assignee, team, the projects it lives in): project editors and
  admins only. An assignee can't hand a task off.
- **Comments:** anyone who can see the task.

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
| `GET /projects/{id}/tasks` | Its top-level tasks in list order; `?completed=true` adds done ones. |
| `PATCH /projects/{id}` | Rename, restyle, archive it, or make it public or private (403 unless allowed). |
| `POST /projects/{id}/sections` | Add a section at the end (201; project editors). |
| `POST /projects/{id}/tasks` | Add a task (201; project editors). |
| `GET /tasks/{id}` | One task, with subtasks, people and comments. |
| `PATCH /tasks/{id}` | Change a task (403 for a part you may not change). |
| `POST /tasks/{id}/homes` | Add it to another project: `{project_id, section_id?}` (201; project editors). |
| `DELETE /tasks/{id}/homes/{project_id}` | Take it out of a project; its last one stays (project editors). |
| `POST /tasks/{id}/comments` | Comment: `{body}` (201; anyone who can see it). |
| `GET /my-tasks` | Assigned to you or your teams; `?completed=true` adds done ones. |

A task carries `id`, `title`, `notes` (Markdown), `parent_id`, `assignee` and `team` (each
`{id, name}` or null), `start_date`, `due_date`, `due_time`, `completed`, `completed_at`,
`homes` (`{project_id, project, section_id, section}`), and its custom fields as
`fields: {name: value}` with `field_ids: {name: id}`. In a project's list, `section_id` and
`section` are its place there, and `fields` are that project's columns; elsewhere they are the
columns of every home you can see. A select's value is `{id, label}` (a list for multi
select), a person's `{id, name}`, a date `YYYY-MM-DD`; unset is null (or `[]`).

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

`POST` takes `title` (required), `notes`, `section_id`, `assignee_id`, `team_id`, `start_date`
and `due_date`. `PATCH` takes the same, all optional, plus `completed` and `fields`; a key left
out is left alone and `null` clears it. `fields` sets custom-field values by field id (see a
task's `field_ids`), typed as a task reads them: text, a number, `YYYY-MM-DD`, an option's or a
person's id (or the `{id, …}` object), a list of option ids for a multi select, `null` to
clear: `{"fields": {"12": "Hall B", "13": 7}}`. `PATCH /projects/{id}` takes `name`, `icon`,
`colour`, `visibility` and `archived`. `section_id` moves the task to the end of that section (in one of
the task's projects); `"section_id": null` with `"project_id"` takes it out of its section
there. Unknown keys, wrong types, dates not `YYYY-MM-DD`, and people, teams or sections that
aren't there get a 400 with the reason, and nothing is changed.
