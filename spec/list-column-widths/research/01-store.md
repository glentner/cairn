# 01 — Widths in the view-settings store

Scope: where widths live, how they merge, how they are read within the list's budget, and how
the three existing view actions (set, reset, make default) and field removal treat them. Read:
`src/cairn/db/views.py`, `ordering.py`, `grouping.py`, `routes/views.py`, `routes/projects.py`
(`list_context`), `routes/fields.py` (`remove_column`, `move_column`), `db/activity.py`,
`tests/test_editing.py` (`ALLOWED`), `tests/test_redraw.py` (the 20/200 statement test).

## What the store already gives

- `view_default (project_id, key)` and `view_personal (project_id, user_id, key)`, JSON values;
  a key is lowercase letters and `_`, so `widths` needs no migration (`views` docstring).
- `VIEW_KEYS` are the keys with a project default; `reset` drops exactly those for the person.
  Adding `widths` to `VIEW_KEYS` makes Q1(a) (reset drops widths) one word.
- `effective()` is one statement: the person's rows, then the defaults they have not
  overridden. It answers per *key*: a person with a `widths` row of their own sees none of the
  project's `widths` default.

## Per-column, not per-key

R4 puts a column back to "the project's default for that column if there is one, else its
starting width", and leaves the person's other columns alone. R3: everyone "without widths of
their own" sees the default. So a person's map holds only the columns they set, and each column
resolves on its own: own → project default → starting width. Under per-key `effective()` the
default map is hidden as soon as the person has any width of their own, so R4 would fall back
to the starting width, not the default.

The list therefore needs both maps. Reading `views.default(conn, …, "widths")` as a second
statement breaks R10 ("no view-store read beyond the one it has"). Instead `_EFFECTIVE` returns
the person's rows and **all** of the project's default rows (`UNION ALL`, an `own` flag), still
one statement on the two primary keys. `View` gains `defaults: dict[str, Any]`; `values` keeps
its meaning (own over default), so every existing reader is unchanged. Since the query now
returns a key twice when both rows exist, `values` is built from the default rows first and the
person's after them (`ORDER BY own`), so the person's row wins (F11): one ordering rule in the
statement, not a branch in Python.

A by-product: `ordering.current` and `grouping.current` each fall back to a second store read,
`views.default(conn, …)`, when a person's own setting no longer resolves. With `view.defaults`
in hand that read goes, so a list draw is one store read in every case, not one-or-two.

## Identity and bounds

A column's identity is its sort key: `title` (the task column), `assignee`, `due`,
`field:<id>` (`ordering.KEYS`/`choices`). `column-order` (Q5) can key its own setting by the
same names. A field's identity is its id, so Move left/right (R7) changes nothing stored.

The stored value is the column's whole width in px: for the task column, grip to `task-end`
(grip, chevron lead, checkbox and title), the width a person drags.

Bounds (R1, "the plan sets"; revised after the adversarial review, F1, F5, F9): the task
column 288–1200 px, every other column 80–480 px.

- 288 = the chevrons' task chrome (16 + 20 + 28 + 3·8 = 88) + the deepest subtask indent (112,
  `--indent-cap`) + a title of 88 px, so the deepest subtask row keeps a readable title at the
  minimum (brief 02, F1). Without chevrons and indent the title gets 228 px.
- 1200 is above the width an unset task column takes (its `1fr`) on any screen up to about
  1840 px wide with no field columns (at 1920 px: 1920 − 248 sidebar − 64 padding − 156 − 112 −
  28 − 4·8 = 1280), so its handle's first move starts where the column is drawn instead of
  jumping to a cap (F9). Wider than that, the first move clamps to 1200 (PLAN § 5).
- 80 = a 44 px sort target + 18 px on each side for the handles' touch rings (a 44 px ring
  centred in the 8 px gap reaches 22 − 4 = 18 px into each cell; brief 03, F5).
- 480 makes a notes column three times its starting width.

Values are clamped on write and on draw, and only integers are stored or drawn, so a bound
changed later never makes a stored width an error.

## Writes

- **Set / clear one column (R2, R4, R5):** `POST /p/{id}/view/width`, `column` and `width`
  (`""` clears that column). Visibility only, no `editing.require`, no activity (§ 2, list-sort
  R9); it joins `ALLOWED` in `tests/test_editing.py`. Read-modify-write of the person's map on
  the writer, like `views.mark`, so two tabs can't lose each other's columns; an empty map
  deletes the row. Unknown column or non-digits → `tasks.Invalid` (400), words from the request
  alone, like `ordering.parse`. Answers with the redraw, like `set_view`: the view control's
  "Reset to the project's view" must appear after a first width (R8).
- **Reset (R8):** `widths` in `VIEW_KEYS`; `reset_view` unchanged.
- **Make default (R3):** `set_default_view` also takes the editor's current widths — own over
  default, only set columns, only live ones — as the project's `widths` (unset = `{}`, which
  deletes the row), writes `activity.project(…, "widths", before, after)` (no row when equal,
  `activity.record`), and drops the editor's own `widths`. The editor's view is read once, in
  the route. Project activity is recorded only (no page reads it), so no history label.
- **Field removed (R7):** in `remove_column`'s write, strip `field:<id>` from every `widths` row
  of the project, personal and default (`json_remove`), deleting rows left `{}`. When the
  default held the column, a `widths` activity row records before and after: the default view
  is a project change (§ 2). An archived field is not removed from the project; its stored
  width is ignored while it isn't a column (`views` docstring rule) and returns with it.

## Budget test

`tests/test_redraw.py`'s 20/200 test counts statements, not store reads. R10 needs its own
assertion: a project list's draw (GET, and a tick's redraw) runs exactly one statement on
`view_personal`/`view_default`, with own widths, default widths and an own sort that no longer
resolves all present. The `statements` helper in `tests/test_row_rights.py` gives the SQL.
