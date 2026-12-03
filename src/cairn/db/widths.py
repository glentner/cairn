"""How wide each column of a project's list is drawn: one view setting, `widths`, in the
view-settings store (`cairn.db.views`).

A width is a column's whole width in px, an integer: for the task column, from the grip to
`task-end` (grip, the chevrons' column, checkbox and title), the width its handle is dragged
to; for any other column, its track. The setting is a map from each column's identity, its sort
key (`title`, `assignee`, `due`, `field:<id>`, as `cairn.db.ordering` names them), to its
width, with no order in it. A field's identity is its id, so moving its column changes nothing
stored, and a setting for the columns' order can sit beside this one, keyed the same way.

Each column resolves on its own: the person's width, else the project's default, else its
starting width (a field's, from `fields.widths`; the task column, Assignee and Due date have
none, and the stylesheet draws them as it always has). The map is per column, not per key,
because putting one column back has to fall to the project's width for that column and leave
the person's others alone; that is why the list reads the project's defaults beside the
person's own (`views.View.defaults`) in its one read of the store.

Widths are clamped to `BOUNDS` on write and on draw, so a bound changed later never makes a
stored width an error, and a stored value the list can't use (not an integer, or a column it no
longer draws) is ignored when drawn. Removing a field from a project strips its width from
every stored map (`forget`); an archived field's is kept and comes back with it.
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Mapping, Sequence
from typing import Any

from cairn.db import views
from cairn.db.fields import Field
from cairn.db.tasks import Invalid

KEY = "widths"
TITLE = "title"
# The narrowest and widest each column may be, in px. The task column's minimum leaves the
# deepest subtask an 88 px title beside the chevrons; every other column's leaves a whole
# 44 px sort target between its two handles' touch rings.
BOUNDS = {TITLE: (288, 1200)}
OTHER = (80, 480)
_PX = re.compile(r"[0-9]{1,6}")  # ASCII digits only: `isdigit` takes "٣" too


def bounds(key: str) -> tuple[int, int]:
    return BOUNDS.get(key, OTHER)


def clamp(key: str, px: int) -> int:
    low, high = bounds(key)
    return min(max(int(px), low), high)


def keys(columns: Sequence[Field]) -> list[str]:
    """Every column of the list that has a width, in the list's order."""
    return [TITLE, "assignee", "due", *(f"field:{f.id}" for f in columns)]


def _usable(stored: Any, live: Sequence[str]) -> dict[str, int]:
    """The widths in a stored map the list can use, clamped; anything else is skipped."""
    if not isinstance(stored, dict):
        return {}
    return {
        key: clamp(key, px)
        for key, px in stored.items()
        if key in live and isinstance(px, int) and not isinstance(px, bool)
    }


def current(
    view: views.View, columns: Sequence[Field], starting: Mapping[int, int]
) -> tuple[dict[str, int], bool]:
    """The width each column is drawn at, by identity, and whether the person has widths of
    their own. A column with no width of the person's, the project's or its own (the task
    column, Assignee and Due date, until one is set) is left out. `starting` is
    `fields.widths` for the columns."""
    live = keys(columns)
    own = KEY in view.own
    mine = _usable(view.values.get(KEY), live) if own else {}
    project = _usable(view.defaults.get(KEY), live)
    drawn = {}
    for key in live:
        if key in mine:
            drawn[key] = mine[key]
        elif key in project:
            drawn[key] = project[key]
        elif key.startswith("field:"):
            drawn[key] = clamp(key, starting[int(key[6:])])
    return drawn, own


def parse(
    column: str | None, width: str | None, columns: Sequence[Field]
) -> tuple[str, int | None]:
    """A requested width for one column, or None to put the column back (an empty width), or a
    refusal whose words come from the request alone, as `ordering.parse`'s."""
    if column not in keys(columns):
        raise Invalid(f"column: \"{column or ''}\" isn't one of this list's columns.")
    if width == "":
        return column, None
    if width is None or not _PX.fullmatch(width):
        raise Invalid(f'width: "{width or ""}" isn\'t a width in px.')
    return column, clamp(column, int(width))


def set_own(
    conn: sqlite3.Connection, project_id: int, user_id: int, key: str, px: int | None
) -> None:
    """Set one column's width in a person's own map, or take it out (None), inside the caller's
    write. The map is read on the write connection, so two tabs can't lose each other's
    columns; an empty map deletes the row, so the person follows the project's widths."""
    row = conn.execute(
        "SELECT value FROM view_personal WHERE project_id = ? AND user_id = ? AND key = ?",
        (project_id, user_id, KEY),
    ).fetchone()
    stored = json.loads(row["value"]) if row else {}
    mine = {k: v for k, v in stored.items() if k != key} if isinstance(stored, dict) else {}
    if px is not None:
        mine[key] = px
    if mine:
        views.set_own(conn, project_id, user_id, KEY, mine)
    else:
        views.drop_own(conn, project_id, user_id, [KEY])


def made_default(view: views.View, columns: Sequence[Field]) -> dict[str, int]:
    """The widths an editor's "Make this the project's view" makes the project's: the ones
    they see that are set, their own over the project's, for the columns the list draws."""
    live = keys(columns)
    made = _usable(view.defaults.get(KEY), live)
    if KEY in view.own:
        made.update(_usable(view.values.get(KEY), live))
    return made


def forget(conn: sqlite3.Connection, project_id: int, field_id: int) -> tuple[Any, Any]:
    """Strip a field removed from a project from every width map of the project, everyone's
    and the default, in the removal's write; a map left empty goes. Returns the default's
    map before and after (`{}` for none), for its activity row."""
    path = f'$."field:{field_id}"'
    before = views.default(conn, project_id, KEY) or {}
    for table in ("view_personal", "view_default"):
        conn.execute(
            f"UPDATE {table} SET value = json_remove(value, ?)"
            " WHERE project_id = ? AND key = ? AND json_type(value) = 'object'",
            (path, project_id, KEY),
        )
        conn.execute(
            f"DELETE FROM {table} WHERE project_id = ? AND key = ? AND value = '{{}}'",
            (project_id, KEY),
        )
    return before, views.default(conn, project_id, KEY) or {}
