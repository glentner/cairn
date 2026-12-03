"""How each person sees a project's list, kept on the server: the view-settings store.

A project's editors set its default view (`view_default`), and each person may override it
with their own settings (`view_personal`), one row per setting, so each setting is overridden
on its own and a setting with no row of the person's follows the project's. Values are JSON.

There are two kinds of key:

- **View settings** (`VIEW_KEYS`: `sort`, `cairn.db.ordering`'s, `group`,
  `cairn.db.grouping`'s, `widths`, `cairn.db.widths`', and `layout`, whether the project's
  page draws its list, its board or its graph, `layout` below) have a project default. Editors set
  the default, with an activity row named after the key; a person overrides it with a row of
  their own; "Reset to the project's view" drops the person's rows for exactly these keys.
  `widths` is overridden column by column, not as a whole, so a person's read carries the
  project's defaults beside their own (`View.defaults`).
- **List state** is personal only: it is never in `view_default`, has no default, and a reset
  leaves it alone. `section_folds` holds the ids of the sections a person folded, and
  `group_folds` the lanes, each `"<section id|none>/<grouping key>/<value id|none>"` (one
  lane in one section). `expanded` holds the ids of the tasks a person opened in the list to
  show their subtasks, at any depth, sorted. Each is a JSON array changed one entry at a time
  by `mark`, inside the write, so two tabs can't lose each other's changes; a key's own
  `prune` keeps it bounded: the folds by the project's live sections and a cap, `expanded` by
  the project's live tasks alone, so no open row is ever dropped to a cap.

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
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from cairn import ids
from cairn.db import now, sections

VIEW_KEYS = ("sort", "group", "widths", "layout")
LAYOUTS = ("list", "board", "graph")  # the first is every project's until someone picks another
SECTION_FOLDS = "section_folds"
GROUP_FOLDS = "group_folds"
EXPANDED = "expanded"
FOLD_CAP = 500  # entries per fold key; the oldest go first

Prune = Callable[[sqlite3.Connection, list[Any]], list[Any]]


@dataclass(frozen=True)
class View:
    """What one person sees of one project: each setting's value (their own over the
    project's), which are their own, and every default the project has, overridden or not."""

    values: dict[str, Any]
    own: frozenset[str]
    defaults: dict[str, Any]


# Every default of the project, then the person's own rows, in one statement: index searches
# only, on the two primary keys. Defaults come first, so a key both hold ends on the person's.
_EFFECTIVE = """
SELECT key, value, 0 AS own FROM view_default WHERE project_id = :project
UNION ALL
SELECT key, value, 1 FROM view_personal WHERE project_id = :project AND user_id = :me
ORDER BY own
"""


def effective(conn: sqlite3.Connection, project_id: int, user_id: int) -> View:
    rows = conn.execute(_EFFECTIVE, {"project": project_id, "me": user_id}).fetchall()
    return View(
        values={r["key"]: json.loads(r["value"]) for r in rows},
        own=frozenset(r["key"] for r in rows if r["own"]),
        defaults={r["key"]: json.loads(r["value"]) for r in rows if not r["own"]},
    )


def expanded(view: View) -> frozenset[int]:
    """The tasks a person has open in a project's list. Anything else stored there (an id
    that isn't a number) is ignored, never an error; ids the list doesn't draw just never
    match a row."""
    stored = view.values.get(EXPANDED)
    if not isinstance(stored, list):
        return frozenset()
    return frozenset(e for e in stored if isinstance(e, int) and not isinstance(e, bool))


def layout(view: View) -> tuple[str, bool]:
    """Whether a person sees a project's list, its board or its graph, and whether that is their own
    choice: theirs if it is one of `LAYOUTS`, else the project's default if it is, else the
    list, as `grouping.current` falls through. A value no layout names is ignored."""
    own = "layout" in view.own
    for stored in (view.values.get("layout"), view.defaults.get("layout")):
        if stored in LAYOUTS:
            return stored, own
    return LAYOUTS[0], own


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


def mark(
    conn: sqlite3.Connection,
    project_id: int,
    user_id: int,
    key: str,
    entry: Any,
    on: bool,
    *,
    prune: Prune,
    cap: int | None = None,
) -> None:
    """Add one entry to a person's list state, or take it away, inside the caller's write.

    The row is read on the write connection, so the change can't lose another's made since the
    page drew. `prune` (the key's own rule, run on the writer) drops entries that name nothing
    any more; at most `cap` entries stay, the newest. An empty list deletes the row.
    """
    row = conn.execute(
        "SELECT value FROM view_personal WHERE project_id = ? AND user_id = ? AND key = ?",
        (project_id, user_id, key),
    ).fetchone()
    entries = [e for e in (json.loads(row["value"]) if row else []) if e != entry]
    if on:
        entries.append(entry)
    entries = prune(conn, entries)
    if cap is not None:
        entries = entries[-cap:]
    if entries:
        set_own(conn, project_id, user_id, key, entries)
    else:
        drop_own(conn, project_id, user_id, [key])


def _section_of(entry: Any) -> int | None:
    """The section a fold entry names: a `section_folds` id, or a lane's leading id; None for
    the tasks in no section."""
    if isinstance(entry, int):
        return entry
    head = str(entry).split("/", 1)[0]
    return ids.read(head)


def live_sections(project_id: int) -> Prune:
    """The fold keys' prune: keep entries whose section is still one of the project's (and
    the lanes of the tasks in no section)."""

    def prune(conn: sqlite3.Connection, entries: list[Any]) -> list[Any]:
        live = {s["id"] for s in sections.of_project(conn, project_id)}
        return [e for e in entries if (sid := _section_of(e)) is None or sid in live]

    return prune


def live_tasks(project_id: int) -> Prune:
    """`expanded`'s prune: keep the ids of tasks that are live and homed in the project, sorted
    and once each, so the list stays bounded by the project's own tasks."""

    def prune(conn: sqlite3.Connection, entries: list[Any]) -> list[Any]:
        ids = sorted({e for e in entries if isinstance(e, int) and not isinstance(e, bool)})
        live = {
            r[0]
            for r in conn.execute(
                "SELECT h.task_id FROM task_home h JOIN task t ON t.id = h.task_id"
                " WHERE h.project_id = ? AND h.task_id IN (SELECT value FROM json_each(?))"
                "   AND t.deleted_at IS NULL",
                (project_id, json.dumps(ids)),
            )
        }
        return [e for e in ids if e in live]

    return prune


def forget_section(conn: sqlite3.Connection, project_id: int, section_id: int) -> None:
    """Strip a deleted section from everyone's folds in its project, in the delete's write.

    SQLite gives the next section the highest free id again, so a fold left behind would draw
    a new section folded. An id matches exactly, and a lane by its whole prefix up to `/`, so
    deleting 9 never touches 19 or 91.
    """
    conn.execute(
        "UPDATE view_personal SET value = ("
        " SELECT json_group_array(j.value) FROM json_each(view_personal.value) j"
        " WHERE NOT (view_personal.key = :folds AND j.type = 'integer' AND j.value = :section)"
        "   AND NOT (view_personal.key = :lanes"
        "            AND substr(j.value, 1, length(:prefix)) = :prefix))"
        " WHERE project_id = :project AND key IN (:folds, :lanes)",
        {
            "folds": SECTION_FOLDS,
            "lanes": GROUP_FOLDS,
            "section": section_id,
            "prefix": f"{section_id}/",
            "project": project_id,
        },
    )
