"""How wide each column of a project's list is drawn: one view setting, `widths`, in the
view-settings store (`cairn.db.views`).

The setting maps each column's identity, its sort key (`title`, `assignee`, `due`,
`field:<id>`), to its whole width in px; the task column's runs from the grip to `task-end`.
Each column resolves on its own: the person's width, else the project's, else its starting
width (a field's, from `fields.widths`; the stylesheet draws the others). That is why the list
reads the project's defaults beside the person's own (`views.View.defaults`).

Widths are clamped to `BOUNDS` on write and on draw, and a stored value the list can't use is
skipped. Removing a field from a project strips its width from every map (`forget`).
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
# The task column's minimum leaves the deepest subtask an 88 px title beside the chevrons;
# every other column's leaves a viewer a whole 44 px sort target between its handles' rings.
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


def _usable(stored: Any) -> dict[str, int]:
    if not isinstance(stored, dict):
        return {}
    return {k: px for k, px in stored.items() if type(px) is int}


def current(
    view: views.View, columns: Sequence[Field], starting: Mapping[int, int] | None = None
) -> tuple[dict[str, int], bool]:
    """The width each column is drawn at, by identity (a column with none is left out), and
    whether the person has widths of their own. Without `starting`, the widths that are set:
    what "Make this the project's view" makes the project's."""
    own = KEY in view.own
    found = {f"field:{f.id}": starting[f.id] for f in columns} if starting else {}
    found |= _usable(view.defaults.get(KEY))
    if own:
        found |= _usable(view.values.get(KEY))
    return {k: clamp(k, found[k]) for k in keys(columns) if k in found}, own


def parse(
    column: str | None, width: str | None, columns: Sequence[Field]
) -> tuple[str, int | None]:
    """A requested width for one column, None to put it back (an empty width), or a refusal
    whose words come from the request alone, as `ordering.parse`'s."""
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
    """Set one column's width in a person's own map, or take it out (None). Read on the write
    connection, so two tabs keep each other's columns; an empty map goes."""
    row = conn.execute(
        "SELECT value FROM view_personal WHERE project_id = ? AND user_id = ? AND key = ?",
        (project_id, user_id, KEY),
    ).fetchone()
    mine = _usable(json.loads(row["value"])) if row else {}
    mine.pop(key, None)
    if px is not None:
        mine[key] = px
    if mine:
        views.set_own(conn, project_id, user_id, KEY, mine)
    else:
        views.drop_own(conn, project_id, user_id, [KEY])


def forget(conn: sqlite3.Connection, project_id: int, field_id: int) -> tuple[Any, Any]:
    """Strip a removed field from every width map of the project, in the removal's write; a
    map left empty goes. Returns the default's map before and after, for its activity row."""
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
