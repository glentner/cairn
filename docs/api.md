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

## Routes

| Method and path | What |
| --- | --- |
| `GET /me` | You. |
| `GET /users` | Active people: id, username, display name (emails for admins only). |
| `GET /teams` | Teams, with their members' ids. |
| `GET /projects` | Your projects (public, then your private ones), each with its sections. |
| `GET /projects/{id}` | One project, with its sections. |
| `GET /projects/{id}/tasks` | Its top-level tasks in list order; `?completed=true` adds done ones. |
| `POST /projects/{id}/tasks` | Add a task (201). |
| `GET /tasks/{id}` | One task, with subtasks, people and comments. |
| `PATCH /tasks/{id}` | Change a task. |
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
and `due_date`. `PATCH` takes the same, all optional, plus `completed`; a key left out is left
alone and `null` clears it. `section_id` moves the task to the end of that section (in one of
the task's projects); `"section_id": null` with `"project_id"` takes it out of its section
there. Unknown keys, wrong types, dates not `YYYY-MM-DD`, and people, teams or sections that
aren't there get a 400 with the reason, and nothing is changed.
