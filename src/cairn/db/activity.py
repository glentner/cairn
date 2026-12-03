"""The activity log (B19): every change to a project, a task or the field library, as it happens.

One row per field changed: who (`Actor`, which also says whether it came through the API),
when, the target, the field, and the value before and after as JSON. A row is written in the
same transaction as its change, by the code that makes the change, in one line:

    activity.task(conn, who, task_id, "title", before, after)
    activity.project(conn, who, project_id, "name", before, after)
    activity.field(conn, who, field_id, "name", before, after)

Nothing is written when before and after are equal. Values are stored raw (ids, ISO dates,
booleans), so a restore can put one back; labels are looked up when a history is shown.
`project_id` on a task's row marks the project it is about (a new home, a move inside a
project), so a history can leave out projects its viewer can't see.

The library's changes go in a table of their own, `field_activity`. A field is shown by every
project that adds it as a column, so its rows belong to the field (and to the option, for an
option's change), never to a project, and a task's history never reads one.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from typing import Any

from cairn.db.fields import Field, Value
from cairn.db.visibility import TASK_VISIBLE, project_visible

# The task fields a history can put back, besides custom fields (`field:<id>`).
RESTORABLE = frozenset(
    ("title", "notes", "start_date", "due_date", "due_time", "assignee_id", "team_id", "completed")
)


@dataclass(frozen=True)
class Actor:
    """Who is making a change, and whether through `/api/v1`."""

    user_id: int
    via_api: bool = False


def record(
    conn: sqlite3.Connection,
    who: Actor,
    kind: str,
    target_id: int,
    field: str,
    before: Any = None,
    after: Any = None,
    *,
    project_id: int | None = None,
    restores: int | None = None,
) -> int | None:
    """Write one row; returns its id, or None when nothing changed."""
    if before == after:
        return None
    return conn.execute(
        "INSERT INTO activity (actor_id, target_kind, target_id, project_id, field, before,"
        " after, via_api, restores) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id",
        (
            who.user_id,
            kind,
            target_id,
            project_id,
            field,
            json.dumps(before),
            json.dumps(after),
            int(who.via_api),
            restores,
        ),
    ).fetchone()[0]


def task(
    conn: sqlite3.Connection,
    who: Actor,
    task_id: int,
    field: str,
    before: Any = None,
    after: Any = None,
    **extra: Any,
) -> int | None:
    return record(conn, who, "task", task_id, field, before, after, **extra)


def project(
    conn: sqlite3.Connection,
    who: Actor,
    project_id: int,
    field: str,
    before: Any = None,
    after: Any = None,
) -> int | None:
    return record(conn, who, "project", project_id, field, before, after, project_id=project_id)


def task_edits(
    conn: sqlite3.Connection,
    who: Actor,
    before: sqlite3.Row,
    stored: dict[str, Any],
    **extra: Any,
) -> None:
    """`tasks.update`'s answer (what it stored) against the task's row from before it."""
    for name, value in stored.items():
        # A yes/no column is stored as 0 or 1; its row reads false or true, as `completed`'s.
        was = bool(before[name]) if isinstance(value, bool) else before[name]
        task(conn, who, before["id"], name, was, value, **extra)


def field(
    conn: sqlite3.Connection,
    who: Actor,
    field_id: int,
    what: str,
    before: Any = None,
    after: Any = None,
    *,
    option_id: int | None = None,
) -> int | None:
    """Write one row about a library field, or one of its options; returns its id, or None
    when nothing changed."""
    if before == after:
        return None
    return conn.execute(
        "INSERT INTO field_activity (actor_id, field_id, option_id, what, before, after, via_api)"
        " VALUES (?, ?, ?, ?, ?, ?, ?) RETURNING id",
        (
            who.user_id,
            field_id,
            option_id,
            what,
            json.dumps(before),
            json.dumps(after),
            int(who.via_api),
        ),
    ).fetchone()[0]


def raw(fld: Field, value: Value | None) -> Any:
    """A custom-field value as the log keeps it, in the form `fields.set_value` takes back."""
    if value is None:
        return None
    match fld.type:
        case "number":
            return value.number
        case "single_select":
            return value.option["id"] if value.option else None
        case "person":
            return value.person["id"] if value.person else None
        case "team":
            return value.team["id"] if value.team else None
        case "multi_select":
            return sorted(o["id"] for o in value.options) or None
    return value.text


# A dependency's row (`blocked_by`, `{"task": id}` before or after) shows only while the viewer
# can see the task it names (`cairn.db.dependencies`).
_DEPENDENCY_SEEN = (
    "EXISTS (SELECT 1 FROM task t WHERE t.id = coalesce(json_extract(a.after, '$.task'),"
    f" json_extract(a.before, '$.task')) AND {TASK_VISIBLE})"
)


def of_task(conn: sqlite3.Connection, user_id: int, task_id: int) -> list[sqlite3.Row]:
    """A task's history, newest first, without rows about projects or tasks the viewer can't
    see."""
    return conn.execute(
        "SELECT a.id, a.actor_id, u.display_name AS actor_name, u.colour AS actor_colour, a.at,"
        "       a.field, a.before, a.after, a.via_api, a.restores, a.project_id"
        "  FROM activity a JOIN user u ON u.id = a.actor_id"
        "  LEFT JOIN project p ON p.id = a.project_id"
        " WHERE a.target_kind = 'task' AND a.target_id = :task"
        f"  AND (a.project_id IS NULL OR {project_visible('p')})"
        f"  AND (a.field <> 'blocked_by' OR {_DEPENDENCY_SEEN})"
        " ORDER BY a.id DESC",
        {"task": task_id, "me": user_id},
    ).fetchall()


def get(conn: sqlite3.Connection, activity_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM activity WHERE id = ?", (activity_id,)).fetchone()


def of_project(conn: sqlite3.Connection, project_id: int, limit: int = 100) -> list[sqlite3.Row]:
    """A project's history, newest first: its own changes, and its tasks' homes and moves."""
    return conn.execute(
        "SELECT * FROM activity WHERE project_id = ? ORDER BY id DESC LIMIT ?",
        (project_id, limit),
    ).fetchall()


def of_field(conn: sqlite3.Connection, field_id: int) -> list[sqlite3.Row]:
    """A library field's history, its options' included, newest first, whichever projects
    show it now or did before."""
    return conn.execute(
        "SELECT * FROM field_activity WHERE field_id = ? ORDER BY id DESC", (field_id,)
    ).fetchall()
