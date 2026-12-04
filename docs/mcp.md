# Cairn over MCP

Cairn serves its tasks to models (Claude, or any client of the Model Context Protocol) at
`/mcp`, in the same server as the web pages and `/api/v1`. It speaks MCP's streamable HTTP,
statelessly, with JSON answers. A model connected with your key can do what you can do in
the browser, and nothing more.

## Connecting

1. In **Settings → API keys**, make a key with a label ("Claude", say). Cairn shows its id
   (`ck_…`) and its secret **once**. Revoke it there when you're done with it.
2. Point your client at `https://<your server>/mcp` with the key, the id and the secret joined
   by a dot, as a bearer header on every request:

```
Authorization: Bearer ck_<id>.<secret>
```

There is no token to trade and nothing to refresh: the key itself is checked on every request,
so revoking it takes effect on the next one (and walking a password-reset door revokes all of
a person's keys). A missing, wrong or revoked key, or a disabled account, gets a `401`
before any MCP is spoken; twenty wrong keys from one address within five minutes get that
address a `429` for a few minutes. Only wrong keys count, per address: the right key costs
nothing (though from an address at its limit it waits too), and nothing anyone sends can lock a
key out. Wrong keys sent all at once meet the same limit as keys sent one at a time.

A client's configuration, in the usual JSON shape (the key here is made up):

```json
{
  "mcpServers": {
    "cairn": {
      "type": "http",
      "url": "https://cairn.example.org/mcp",
      "headers": {
        "Authorization": "Bearer ck_Zm9vYmFyYmF6cXV4.dG9wLXNlY3JldC1leGFtcGxlLW9ubHktbm90LXJlYWwtMDA"
      }
    }
  }
}
```

Or, in Claude Code:

```sh
claude mcp add --transport http cairn https://cairn.example.org/mcp \
  --header "Authorization: Bearer ck_Zm9vYmFyYmF6cXV4.dG9wLXNlY3JldC1leGFtcGxlLW9ubHktbm90LXJlYWwtMDA"
```

Keep the key out of anything you share or commit: it is your password for this purpose.

## Tools

Ids are integers from these tools; dates are `YYYY-MM-DD`. Tasks come back in the API's shape
(`docs/api.md` → Routes), as plain JSON.

| Tool | What |
| --- | --- |
| `my_tasks(include_completed=False)` | Tasks assigned to you or your teams, soonest due first. |
| `list_projects()` | Your projects (public, then your private ones), each with its sections. |
| `list_tasks(project_id, include_completed=False, sort?, group?)` | A project's top-level tasks in list order; `sort` and `group` as `GET /api/v1/projects/{id}/tasks` takes them, and each task's `group` as it gives it (`docs/api.md` → Routes). |
| `get_task(task_id)` | One task with subtasks, people, fields, comments, attachments, its visible homes, and what it waits on (`blocked_by`) and what waits on it (`blocking`). |
| `list_teams()` | Teams, with their members' ids. |
| `list_people()` | Active people; your own entry carries `"you": true`. |
| `create_task(project_id or parent_id, title, notes?, section_id?, assignee_id?, team_id?, due_date?, start_date?, milestone?)` | Add a task to a project; `milestone=true` makes it a milestone. With `parent_id` instead, a subtask of that task, living in its projects and sections (so no `project_id` or `section_id`); whoever may change the parent may add one. |
| `update_task(task_id, title?, notes?, section_id?, project_id?, after_id?, before_id?, assignee_id?, team_id?, due_date?, start_date?, completed?, milestone?, clear?, fields?)` | Change what you give; `milestone` marks it a milestone or unmarks it; `clear` names fields to empty (`section_id`, `assignee_id`, `team_id`, `due_date`, `start_date`); `after_id` or `before_id` puts it in its place (below); `fields` sets custom-field values. |
| `complete_task(task_id, completed=True)` | Complete a task, or reopen it with `completed=false`. |
| `add_comment(task_id, body)` | Comment on a task. |
| `list_attachments(task_id or project_id)` | A task's or a project's files and links. |
| `add_link(url, task_id or project_id, title?)` | Attach a link. **Cairn never fetches it.** |
| `upload_file(name, task_id or project_id, content_base64 or text)` | Upload a file, its bytes in base64 or its content as text (kept as UTF-8); `name` is a file name, a path cut to its last part: the same attachment, rights and refusals as the multipart upload (below). Returns it as `list_attachments` gives it. |
| `add_dependency(task_id, blocked_by)` | Say a task waits on another; one it already waits on changes nothing, and one that would make it wait on itself, at any distance, is refused. Returns the task as `get_task` does. |
| `remove_dependency(task_id, blocked_by)` | A task no longer waits on another; one it doesn't wait on changes nothing. Returns the task as `get_task` does. |
| `list_fields(project_id?)` | Your field library by name; with `project_id`, that project's fields in column order. Each has its id, name, type, a number's `precision` and `unit`, and a select's live `options` (`{id, label, colour}`). |
| `add_field_to_project(project_id, field_id)` | Show a field from your library as the project's last column; one it already shows changes nothing. Returns the project's fields. |
| `create_field(project_id, name, type, options?, precision?, unit?)` | Make a field on a project, as its last column. Returns the field as `list_fields` gives it. |
| `create_section(project_id, name, after_id?)` | Add a section at the end, or right after the section `after_id` names (`null`: first). Returns the section. |
| `update_section(section_id, name?, after_id?)` | Rename a section, move it (`after_id` as above; left out, it stays where it is), or both. Returns the section. |
| `delete_section(section_id)` | Delete a section; its tasks move to the end of the project's tasks in no section. Returns the project as `list_projects` gives one. |
| `search(query, kind?, limit?, cursor?)` | Find the tasks, projects, people, teams and comments you can see by the words they start with; grouped by kind, or one `kind` a page at a time. |

**Search.** `search` answers exactly what `GET /api/v1/search` answers for you, in the same
shape and order (`docs/api.md` → Search): without `kind`, five groups (`tasks`, `projects`,
`people`, `teams`, `comments`), up to `limit` results each with `more`; with `kind` (`task`,
`project`, `person`, `team` or `comment`), one page and its `next`, which goes back as
`cursor` with the same `query` and `kind`. `kind`, `limit` and `cursor` are taken as the
route's query string takes them, and a bad one is refused in the route's words, the
parameter first (`limit: Give a number from 1 to 50.`). Search first, then `get_task` for a
task in full.

**Uploads.** `upload_file` carries the file inside the call, so it can't stream as the multipart
upload does: the MCP transport reads a call whole and refuses one past 4 MiB (413) before
Cairn sees it, which leaves room for about 3 MB of file once it is base64. Within that, the
file is checked against the server's cap (`CAIRN_MAX_UPLOAD`) before any of it is written,
and the rule is asked before its bytes are decoded. Send a bigger file as multipart to
`POST /api/v1/tasks/{id}/attachments` or `/api/v1/projects/{id}/attachments` (`docs/api.md`).

**Custom fields.** A project shows fields from one shared library as its columns. Find them
with `list_fields`; make one on a project with `create_field`, or show a field from your
library on another project with `add_field_to_project`. Both are for the project's editors.
`create_field` takes a `type` of `text`, `number`, `date`, `datetime`, `single_select`,
`multi_select`, `person` or `team`; a number's `precision` (0 to 6) and `unit`; and a select's
`options` in order, each a label or `{"label", "colour"}`, the colour one of `sky`, `lilac`,
`rose`, `peach`, `butter`, `mint`, `sage`, `teal`, `lavender`, `coral`, `sand` or `slate`
(`null`, or none, takes the next round the wheel). A name already in your library, ignoring
case, is refused with that field's id, so you add that one instead; a blank or repeated label is
refused too.

**A task's place.** `update_task` puts a task where it belongs in its section's order, as a
drag in the list does: `after_id` names the task it goes right after and `before_id` the one it
goes right before, in that task's section (so it can move there too); `after_id: null` puts it
first and `before_id: null` last, in its own section or in `section_id`'s. Give one of the two.
`section_id` alone still moves it to the end of that section. A task in several projects has
an order in each: a neighbour fixes the project, and otherwise `project_id` says which (a task
with several homes and none named is refused). A neighbour that isn't a task in that section,
the task itself, or a subtask is refused, and so is placing a subtask, which lives where its
parent does. The order counts completed tasks, which keep their place whether shown or not. It
is for the project's editors, and a place the task already has changes nothing.

`update_task`'s `fields` is a map of custom-field values: each key is a field's id or its name
exactly as `get_task`'s `field_ids` shows it (`list_tasks` and `my_tasks` show the same keys:
its name, or `Name #<id>` when the name doesn't pick it out alone; `docs/api.md` → Routes), and
each value is typed as a task reads it, with a select's option given by an option's id or its
label (a list of them for a multi select, which replaces the set), a team by a team's id, its
`{id, name}` object or its name (one team has, ignoring case; digits that are a team's id are
that team), `null` to clear any value, and `""` a text, number, date, date-and-time or person
value (only `null` clears a team):
`{"Venue": "Hall B", "Stage": "Review", "Reviewed by": "Program committee"}`. A key of digits
that is one of the task's fields' ids is that field; a key `field_ids` shows is the field it is
shown for; a bare name two of the task's fields share is refused, unless `field_ids` shows it,
naming the key of each. Keys can change when a task gains or loses a home, so read before you write. A
blank label, or a value of a
shape its field doesn't take, is refused too, and changes nothing. It takes what
`PATCH /api/v1/tasks/{id}` takes (`docs/api.md` → Writing).

`list_fields`, `add_field_to_project`, `create_field`, `add_dependency`, `remove_dependency`,
`update_task`'s `fields`, `after_id` and `before_id`, and `search`'s `kind`, `limit` and
`cursor` take their arguments exactly as their routes do, and refuse the rest in the routes'
words: a body's values are converted as the API converts its body (digits are a number, `true` is not, `null`
is null, an unknown argument is refused), and a project's id as its route's path takes it
(a number or its digits; anything else is `not found`). A number too large for SQLite to
store (2^63 or more), as a number or its digits, names nothing: the tool answers `not found`,
before the argument's own check. Ids Cairn reads as text keep their own answers: `assignee_id`,
`team_id` and custom-field values say who or what isn't here. Digits too long to read as a
number at all may be refused first by the tool's argument check, which names the argument.

## Rights

A key carries exactly its owner's rights (B19): every tool goes through the same functions as
`/api/v1`, and so through the same visibility rule and `can_edit`.

- **Seeing:** every public project and your own private ones; a task when one of its projects
  is visible. Anything else is the tool error `not found`, exactly like a task that doesn't
  exist.
- **Changing:** a project's structure (its sections, its columns, creating tasks in it) is for
  its editors and admins; a task's content (title, notes, dates, custom-field values,
  completing, what it waits on, whether it is a milestone) for its assignee, its owning
  team's members, its projects' editors and admins;
  its assignee and team for its projects' editors and admins; comments for anyone who sees
  the task. A refusal is a tool error with the rule's sentence,
  the same one the web page shows ("Only the project's editors can change who this task is
  assigned to."), and changes nothing. If any part of an `update_task` is refused, none of it
  is made.
- **Validation:** a change that can't be stored is a tool error with the reason, in the API's
  words ("due_date: Dates are YYYY-MM-DD.", "That section isn't in this project."); a refused
  custom-field value names its key (`fields: Stage: no option is labelled "Bloom".`).
- **History:** every change is in the task's (or project's) history under your name, marked
  **via API**.
