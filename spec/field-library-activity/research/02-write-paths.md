# Research 02 — the library's write paths, before and after

Read on the worktree at the GOAL's base. Line numbers are `src/cairn/web/routes/fields.py` (routes)
and `src/cairn/db/fields.py` (db). Helper name below is the working one, `activity.field(conn, who,
field_id, what, before, after, option_id=None)`, skipping when `before == after`.

## The pattern to copy (today's column and value rows)

- `who = actor(request)` (`web/http.py:170`) → `Actor(request.user.id, via_api=path.startswith("/api/"))`;
  always `False` on these routes, which live outside `/api/`.
- Order in every logged route: `*_or_404` (404) → `editing.require` (403, `PermissionDeniedException`)
  → validation → `with db.write() as conn:` → read before → db call → read after → `activity.*`.
- `move_column` (179–192) is the model for an order: `before = _columns(conn, …)`, move,
  `after = _columns(conn, …)`, `activity.project(…, "column_order", before, after)`; a move past
  either end logs nothing because the lists are equal. `set_value`/`_logged` (369–413) read the
  before inside the write transaction the same way.
- `tasks.Invalid` is answered by `_refuse` (`routes/tasks.py:377`): **400** text, htmx leaves the
  page alone. An `Invalid` raised inside `db.write()` rolls the whole transaction back, so a row
  written before the raise disappears with it.
- Convention elsewhere: archive is logged as a bool (`"archived"`, `False → True`; projects,
  `routes/projects.py:209`, `api/write.py:202`), creation as `"created"`, `None → name`
  (`routes/projects.py:155`).

## Path by path

**update_field** — `POST /f/{field_id}`, 232–245. 404 `field_or_404` (archived fields count as
missing), then 403 `require(…, Action.FIELD)`, both outside the write. The dialog's form posts
`name`, `precision`, `unit` together on any change (`fields/edit.html:14`), so most saves repeat
unchanged values. `clean_settings` runs before the transaction (bad places/unit → 400);
`fields.update` (db 202–207) runs `clean_name` inside it (blank or >60 → 400, rolled back) and
**returns nothing**. No no-op short-circuit anywhere: every save rewrites name and settings.
`fld` is read on `db.read`, outside the write.
*After:* inside `db.write()`, `old = fields.get(conn, id)`, update, `new = fields.get(conn, id)`;
then `field(…, "name", old.name, new.name)` and, for a number, `"precision"` (int) and `"unit"`
(`str`, `None`/`""` when absent — pick one) from `settings`. Comparing stored values matters:
`clean_name` collapses spaces, so " Stage " over "Stage" is a no-op.
*Pre-existing defect found:* `settings = {**fld.settings, **clean_settings(…)}` (240) can't clear a
unit — `clean_settings` omits an empty unit and the merge keeps the old one. So clearing a unit
saves nothing today and, with the after re-read, logs nothing (correct, but the plan should know).

**Field creation** — `POST /p/{project_id}/fields`, `add_column` 124–156, new-field branch
138–153. 404 project, 403 `require(…, Action.PROJECT, COLUMNS)` (project editing, not FIELD),
outside the write. `clean_settings` and `_labels` (dedup, blanks dropped) before the write;
`fields.create` (db 152–165) **returns the new id**, refuses bad type/name inside the write;
`fields.add_option` (db 235–246) **returns the option id**, refuses past 100. Refusals here
re-render the dialog with its error (200), not 400. Already logs
`activity.project(…, "column", None, {"field": field_id})`.
*After:* in the same transaction, field rows for `name` (None → name), `type` (None → type) and
settings (either one `"settings"` None → dict, or `"precision"`/`"unit"` with update's keys — plan's
call; with the per-key form a text field's empty settings write nothing, with `"settings"` a
`{}` row is written for every type); then per starting option, `option_id=` the returned id, one
row None → `{"label", "colour"}` (or `"label"`/`"colour"` rows; match `add_option`'s choice). Use the
cleaned values (re-read with `fields.get`/`fields.option`), not the form's. The library-pick
branch (131–137) changes no library row.

**add_option** — `POST /f/{field_id}/options`, 248–263. 404 field, 403 require, 404 if the field
isn't a select, all outside the write. Colour chosen inside the write from `option_count`
(archived ones included); `add_option` returns the id; blank/over-long label or 100 options →
400, rolled back. No no-op case (every success inserts).
*After:* `field(…, field_id, <what>, None, {"label": row["label"], "colour": row["colour"]},
option_id=new_id)` from a re-read `fields.option(conn, new_id)`. Position isn't worth logging (a
fractional REAL); the order is implied by "at the end".

**update_option** — `POST /o/{option_id}`, 281–295. `option_or_404` (266–272): 404 if missing or
its field archived, then 403 require — outside the write. Colour not in `COLOURS` → 400 before the
write. Each control posts alone (`option_row.html`: the colour select and the label input are
separate `hx-post`s outside any form), so a save carries `label` or `colour`, not both;
`fields.update_option` (db 249–258) updates whichever is not None, **returns nothing**, no no-op
check; blank label → 400, rolled back.
*After:* `old = fields.option(conn, id)` inside the write, update, `new = …`; rows `"label"` and
`"colour"` with `option_id=id`, `field_id=old["field_id"]`. Same label or colour → equal → none.

**archive_option** — `POST /o/{option_id}/archive`, 298–304, `restore=1` restores. 404/403 as
above, no validation. `fields.archive_option` (db 261–266) **returns nothing** and is not idempotent:
re-archiving rewrites `archived_at` with a new time.
*After:* `was = old["archived_at"] is not None` read inside the write; `now = restore != "1"`;
`field(…, "archived", was, now, option_id=id)`, matching the project convention. Archive of an
archived option or restore of an active one → equal → no row (the route may also skip the db
call so the timestamp isn't churned).

**move_option** — `POST /o/{option_id}/move`, 307–320, `to=up|down`; anything else is step 0 and
opens no transaction. 404/403 as above. `fields.move_option` (db 269–273) builds the order from
`options(…, archived=True)` and `_swap` (276–301) returns silently past either end; equal
positions get respread first. **Returns nothing.**
*After:* `before = [r["id"] for r in fields.options(conn, fid, archived=True)]` inside the write,
move, `after` likewise; `field(…, fid, "option_order", before, after)` with no `option_id` (it's the
field's order; naming the moved option is optional). **Archived ones included**: the dialog shows
them dimmed at their place (`fields/options.html`), the swap counts them, so an up/down over an
archived neighbour is a real move that a live-only list would log as no change. `position` holds
fractional REALs; the id list is the value, like `column_order`.

## Confirmations

- `/api/v1` (`src/cairn/web/api/`) touches fields only to read (`shape.py`) and set values
  (`write.py` `_set_values` → `fields.set_value`); `src/cairn/web/mcp.py` calls no `fields.*`
  writer. Nothing outside `db/fields.py` writes `field` or `field_option` (grep of `INSERT`/`UPDATE`/
  `DELETE` on both tables), and nothing sets `field.archived_at`. GOAL confirmed.
- `cairn fixtures` (`src/cairn/cli/fixtures.py:176–178`) calls `fields.create` and
  `fields.add_option` directly, so route-side logging writes no library entries for demo data.
  (Fixtures does call `activity.task` directly for its tasks, line 157 — a choice, not an absence.)
- Library changes not in the GOAL's list: none. The only extra is the `field.archived_at` column,
  already a non-goal.
