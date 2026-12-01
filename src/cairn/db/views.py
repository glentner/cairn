"""How each person sees a project's list, kept on the server: the view-settings store.

A project's editors set its default view (`view_default`), and each person may override it
with their own settings (`view_personal`), one row per setting, so each setting is overridden
on its own and a setting with no row of the person's follows the project's. Values are JSON.

There are two kinds of key:

- **View settings** (`VIEW_KEYS`: `sort`, `cairn.db.ordering`'s, and `group`,
  `cairn.db.grouping`'s) have a project default. Editors set the default, with an activity row
  named after the key; a person overrides it with a row of their own; "Reset to the project's
  view" drops the person's rows for exactly these keys.
- **List state** (a person's folded sections, say) is personal only: it is never in
  `view_default`, has no default, and a reset leaves it alone.

Adding a key needs no migration: a key is lowercase letters and `_` (the tables check only
that), its value is JSON, and it joins `VIEW_KEYS` if it has a project default. A stored value
the list can no longer use (a field that is no longer a column, a section deleted) is ignored
when the list is drawn, never an error, and its row is kept.

Reads run on the per-thread read-only connection; every write is one statement inside the
caller's `db.write()`.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from cairn.db import now

VIEW_KEYS = ("sort", "group")


@dataclass(frozen=True)
class View:
    """What one person sees of one project: each setting's value, and which are their own."""

    values: dict[str, Any]
    own: frozenset[str]


# The person's own rows, then the defaults they haven't overridden: index searches only, on the
# two primary keys.
_EFFECTIVE = """
SELECT key, value, 1 AS own FROM view_personal WHERE project_id = :project AND user_id = :me
UNION ALL
SELECT d.key, d.value, 0 FROM view_default d
 WHERE d.project_id = :project
   AND NOT EXISTS (SELECT 1 FROM view_personal p
                    WHERE p.project_id = d.project_id AND p.user_id = :me AND p.key = d.key)
"""


def effective(conn: sqlite3.Connection, project_id: int, user_id: int) -> View:
    rows = conn.execute(_EFFECTIVE, {"project": project_id, "me": user_id}).fetchall()
    return View(
        values={r["key"]: json.loads(r["value"]) for r in rows},
        own=frozenset(r["key"] for r in rows if r["own"]),
    )


def set_own(conn: sqlite3.Connection, project_id: int, user_id: int, key: str, value: Any) -> None:
    conn.execute(
        "INSERT INTO view_personal (project_id, user_id, key, value, updated_at)"
        " VALUES (?, ?, ?, ?, ?) ON CONFLICT (project_id, user_id, key)"
        " DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
        (project_id, user_id, key, json.dumps(value), now()),
    )


def drop_own(conn: sqlite3.Connection, project_id: int, user_id: int, keys: Iterable[str]) -> None:
    """Drop these settings of a person's, so they follow the project's again."""
    conn.execute(
        "DELETE FROM view_personal WHERE project_id = ? AND user_id = ?"
        " AND key IN (SELECT value FROM json_each(?))",
        (project_id, user_id, json.dumps(list(keys))),
    )


def reset(conn: sqlite3.Connection, project_id: int, user_id: int) -> None:
    """Back to the project's view: drop the person's view settings, keep their list state."""
    drop_own(conn, project_id, user_id, VIEW_KEYS)


def default(conn: sqlite3.Connection, project_id: int, key: str) -> Any | None:
    """A project's default for one setting; None when it has no row (the setting's own)."""
    row = conn.execute(
        "SELECT value FROM view_default WHERE project_id = ? AND key = ?", (project_id, key)
    ).fetchone()
    return json.loads(row["value"]) if row else None


def set_default(conn: sqlite3.Connection, project_id: int, key: str, value: Any, unset: Any) -> Any:
    """Set a project's default for one setting; returns the value before.

    `unset` is the setting's own default (`"manual"` for sort). Setting that deletes the row,
    so no row stays the one way a project says it (and no project has one until an editor
    picks something else).
    """
    before = default(conn, project_id, key)
    if value == unset:
        conn.execute("DELETE FROM view_default WHERE project_id = ? AND key = ?", (project_id, key))
    else:
        conn.execute(
            "INSERT INTO view_default (project_id, key, value, updated_at) VALUES (?, ?, ?, ?)"
            " ON CONFLICT (project_id, key)"
            " DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
            (project_id, key, json.dumps(value), now()),
        )
    return unset if before is None else before
