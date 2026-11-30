"""Tasks, and the homes that put them in projects.

A task lives in one or more projects (B7): each `task_home` row places it in a project, in a
section of that project (or none), at a fractional position. A task always has at least one
home, because visibility is decided by homes alone.

Subtasks are tasks with a `parent_id`. They are created with their parent's homes, so the one
visibility rule covers them too; the list view shows top-level tasks only and the detail pane
lists a task's subtasks.

Deleting is soft: `deleted_at` sends a task to the trash, and `restore()` brings it back.
"""

from __future__ import annotations

import re
import sqlite3
from datetime import date
from typing import Any

from cairn.db import now, positions

TITLE_MAX = 500

# What a list row shows; the subtask counts use the `task_parent` index.
_ROW_COLUMNS = """
SELECT t.id, t.title, t.assignee_id, t.due_date, t.due_time, t.completed_at, t.parent_id,
       u.display_name AS assignee_name, u.colour AS assignee_colour,
       (SELECT count(*) FROM task s WHERE s.parent_id = t.id AND s.deleted_at IS NULL)
           AS subtask_count,
       (SELECT count(*) FROM task s WHERE s.parent_id = t.id AND s.deleted_at IS NULL
           AND s.completed_at IS NOT NULL) AS subtask_done
"""

# The list view's one query. It walks `task_home_project` (project_id, section_id, position)
# for one project, so the rows come out grouped by section and in order with no sort step,
# then looks each task and assignee up by primary key.
# `tests/test_projects.py` runs EXPLAIN QUERY PLAN on it and fails on a full scan.
LIST_QUERY = (
    _ROW_COLUMNS
    + """     , h.section_id, h.position
  FROM task_home h
  JOIN task t ON t.id = h.task_id
  LEFT JOIN user u ON u.id = t.assignee_id
 WHERE h.project_id = :project
   AND t.parent_id IS NULL
   AND t.deleted_at IS NULL
   AND (:completed OR t.completed_at IS NULL)
 ORDER BY h.section_id, h.position
"""
)

_DETAIL = """
SELECT t.*, u.display_name AS assignee_name, u.colour AS assignee_colour,
       c.display_name AS creator_name
  FROM task t
  LEFT JOIN user u ON u.id = t.assignee_id
  JOIN user c ON c.id = t.created_by
"""


class Invalid(ValueError):
    """A change a person asked for that can't be stored; the message is for them."""


def for_project(
    conn: sqlite3.Connection, project_id: int, *, completed: bool = False
) -> list[sqlite3.Row]:
    """A project's top-level tasks, grouped by section id (None first) and in position order."""
    return conn.execute(LIST_QUERY, {"project": project_id, "completed": int(completed)}).fetchall()


def row(conn: sqlite3.Connection, task_id: int) -> sqlite3.Row | None:
    """One task shaped like a list row, to redraw a row after an edit."""
    return conn.execute(
        _ROW_COLUMNS + " FROM task t LEFT JOIN user u ON u.id = t.assignee_id WHERE t.id = ?",
        (task_id,),
    ).fetchone()


def get(conn: sqlite3.Connection, task_id: int) -> sqlite3.Row | None:
    return conn.execute(_DETAIL + " WHERE t.id = ?", (task_id,)).fetchone()


def subtasks(conn: sqlite3.Connection, task_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        _DETAIL + " WHERE t.parent_id = ? AND t.deleted_at IS NULL ORDER BY t.id", (task_id,)
    ).fetchall()


def home(conn: sqlite3.Connection, task_id: int, project_id: int) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT task_id, project_id, section_id, position FROM task_home"
        " WHERE task_id = ? AND project_id = ?",
        (task_id, project_id),
    ).fetchone()


def clean_title(title: str) -> str:
    title = " ".join((title or "").split())
    if not title:
        raise Invalid("A task needs a title.")
    if len(title) > TITLE_MAX:
        raise Invalid(f"Titles stop at {TITLE_MAX} characters.")
    return title


def create(
    conn: sqlite3.Connection,
    *,
    title: str,
    created_by: int,
    project_id: int | None = None,
    section_id: int | None = None,
    parent_id: int | None = None,
) -> int:
    """A new task at the end of a project's section, or a subtask in its parent's homes."""
    task_id = conn.execute(
        "INSERT INTO task (title, created_by, parent_id) VALUES (?, ?, ?) RETURNING id",
        (clean_title(title), created_by, parent_id),
    ).fetchone()[0]
    if parent_id is not None:
        homes = conn.execute(
            "SELECT project_id, section_id FROM task_home WHERE task_id = ?", (parent_id,)
        ).fetchall()
    else:
        homes = [{"project_id": project_id, "section_id": section_id}]
    if not homes or homes[0]["project_id"] is None:
        raise Invalid("A task needs a project.")
    for h in homes:
        add_home(conn, task_id, h["project_id"], h["section_id"])
    return task_id


def add_home(
    conn: sqlite3.Connection, task_id: int, project_id: int, section_id: int | None = None
) -> None:
    """Put a task at the end of a section of another project (B7). Already there: no change."""
    conn.execute(
        "INSERT INTO task_home (task_id, project_id, section_id, position) VALUES (?, ?, ?, ?)"
        " ON CONFLICT DO NOTHING",
        (task_id, project_id, section_id, _end_of(conn, project_id, section_id)),
    )


def remove_home(conn: sqlite3.Connection, task_id: int, project_id: int) -> bool:
    """Take a task out of a project, unless that is its last home; True if it was removed."""
    homes = conn.execute("SELECT count(*) FROM task_home WHERE task_id = ?", (task_id,))
    if homes.fetchone()[0] <= 1:
        return False
    conn.execute(
        "DELETE FROM task_home WHERE task_id = ? AND project_id = ?", (task_id, project_id)
    )
    return True


_TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def _clean_date(value: str | None, what: str) -> str | None:
    value = (value or "").strip()
    if not value:
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        raise Invalid(f"That {what} isn't a date.") from None


def clean(conn: sqlite3.Connection, changes: dict[str, Any]) -> dict[str, Any]:
    """Check and normalise the editable fields; unknown keys are ignored."""
    out: dict[str, Any] = {}
    if "title" in changes:
        out["title"] = clean_title(changes["title"])
    if "notes" in changes:
        out["notes"] = (changes["notes"] or "").replace("\r\n", "\n").strip()
    if "assignee_id" in changes:
        value = str(changes["assignee_id"] or "").strip()
        if not value:
            out["assignee_id"] = None
        else:
            row = conn.execute(
                "SELECT id FROM user WHERE id = ? AND disabled = 0",
                (int(value) if value.isdigit() else -1,),
            ).fetchone()
            if row is None:
                raise Invalid("That person isn't here.")
            out["assignee_id"] = row["id"]
    if "start_date" in changes:
        out["start_date"] = _clean_date(changes["start_date"], "start date")
    if "due_date" in changes:
        out["due_date"] = _clean_date(changes["due_date"], "due date")
    if "due_time" in changes:
        value = (changes["due_time"] or "").strip()[:5]
        if value and not _TIME.match(value):
            raise Invalid("That time isn't HH:MM.")
        out["due_time"] = value or None
    return out


def update(conn: sqlite3.Connection, task_id: int, changes: dict[str, Any]) -> dict[str, Any]:
    """Apply checked changes; returns what was stored. A time without a date is dropped."""
    fields = clean(conn, changes)
    # The schema allows a due time only with a due date: clearing the date clears the time,
    # and a time set on a task with no date is dropped rather than refused.
    if "due_date" in fields and fields["due_date"] is None:
        fields["due_time"] = None
    elif fields.get("due_time") and "due_date" not in fields:
        dated = conn.execute("SELECT due_date FROM task WHERE id = ?", (task_id,)).fetchone()
        if not (dated and dated[0]):
            fields["due_time"] = None
    if not fields:
        return fields
    sets = ", ".join(f"{name} = :{name}" for name in fields)
    conn.execute(
        f"UPDATE task SET {sets}, updated_at = :now WHERE id = :id",
        {**fields, "now": now(), "id": task_id},
    )
    return fields


def set_done(conn: sqlite3.Connection, task_id: int, done: bool) -> None:
    conn.execute(
        "UPDATE task SET completed_at = ?, updated_at = ? WHERE id = ?",
        (now() if done else None, now(), task_id),
    )


def trash(conn: sqlite3.Connection, task_id: int) -> None:
    conn.execute(
        "UPDATE task SET deleted_at = ?, updated_at = ? WHERE id = ?", (now(), now(), task_id)
    )


def restore(conn: sqlite3.Connection, task_id: int) -> None:
    conn.execute("UPDATE task SET deleted_at = NULL, updated_at = ? WHERE id = ?", (now(), task_id))


def move(
    conn: sqlite3.Connection,
    task_id: int,
    *,
    project_id: int,
    section_id: int | None,
    above: int | None = None,
    below: int | None = None,
) -> None:
    """Move a task's home in one project to a section, between two of its tasks.

    `above` and `below` are the tasks that will sit just above and below it, as the person
    dropped it; either may be None. A neighbour that isn't in that section any more (another
    tab moved it) is ignored, so a stale drop still lands somewhere sensible.
    """
    lo = _neighbour(conn, above, project_id, section_id)
    hi = _neighbour(conn, below, project_id, section_id)
    if lo is None and hi is None and (above is not None or below is not None):
        lo = _last(conn, project_id, section_id, excluding=task_id)  # stale: to the end
    elif lo is not None and hi is not None and hi < lo:
        hi = None
    if positions.crowded(lo, hi):
        _renumber(conn, project_id, section_id)
        lo = _neighbour(conn, above, project_id, section_id)
        hi = _neighbour(conn, below, project_id, section_id)
    conn.execute(
        "UPDATE task_home SET section_id = ?, position = ? WHERE task_id = ? AND project_id = ?",
        (section_id, positions.between(lo, hi), task_id, project_id),
    )


def _neighbour(
    conn: sqlite3.Connection, task_id: int | None, project_id: int, section_id: int | None
) -> float | None:
    if task_id is None:
        return None
    row = conn.execute(
        "SELECT position FROM task_home WHERE task_id = ? AND project_id = ? AND section_id IS ?",
        (task_id, project_id, section_id),
    ).fetchone()
    return row[0] if row else None


def _last(
    conn: sqlite3.Connection,
    project_id: int,
    section_id: int | None,
    *,
    excluding: int | None = None,
) -> float | None:
    """The position of the last task in a section, or None when it is empty."""
    return conn.execute(
        "SELECT max(position) FROM task_home"
        " WHERE project_id = ? AND section_id IS ? AND task_id IS NOT ?",
        (project_id, section_id, excluding),
    ).fetchone()[0]


def _end_of(conn: sqlite3.Connection, project_id: int, section_id: int | None) -> float:
    """The position just past the last task in a section."""
    return positions.between(_last(conn, project_id, section_id), None)


def _renumber(conn: sqlite3.Connection, project_id: int, section_id: int | None) -> None:
    rows = conn.execute(
        "SELECT task_id FROM task_home WHERE project_id = ? AND section_id IS ? ORDER BY position",
        (project_id, section_id),
    ).fetchall()
    for i, row in enumerate(rows, start=1):
        conn.execute(
            "UPDATE task_home SET position = ? WHERE task_id = ? AND project_id = ?",
            (float(i), row["task_id"], project_id),
        )
