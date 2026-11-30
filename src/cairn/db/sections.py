"""Sections: named groups inside one project, in the order people drag them to.

A task with no section (`task_home.section_id IS NULL`) sits above the first section. Deleting
a section never deletes its tasks: they move to the end of that no-section group first.
"""

from __future__ import annotations

import json
import sqlite3

from cairn.db import positions


def of_project(conn: sqlite3.Connection, project_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT id, project_id, name, position FROM section WHERE project_id = ? ORDER BY position",
        (project_id,),
    ).fetchall()


def of_projects(conn: sqlite3.Connection, project_ids: list[int]) -> list[sqlite3.Row]:
    """The sections of several projects in one query, by project and then in order."""
    return conn.execute(
        "SELECT id, project_id, name, position FROM section"
        " WHERE project_id IN (SELECT value FROM json_each(?)) ORDER BY project_id, position",
        (json.dumps(project_ids),),
    ).fetchall()


def get(conn: sqlite3.Connection, section_id: int) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT id, project_id, name, position FROM section WHERE id = ?", (section_id,)
    ).fetchone()


def create(conn: sqlite3.Connection, project_id: int, name: str) -> int:
    """A new section at the end of the project."""
    last = conn.execute(
        "SELECT max(position) FROM section WHERE project_id = ?", (project_id,)
    ).fetchone()[0]
    return conn.execute(
        "INSERT INTO section (project_id, name, position) VALUES (?, ?, ?) RETURNING id",
        (project_id, name.strip(), positions.between(last, None)),
    ).fetchone()[0]


def rename(conn: sqlite3.Connection, section_id: int, name: str) -> None:
    conn.execute("UPDATE section SET name = ? WHERE id = ?", (name.strip(), section_id))


def delete(conn: sqlite3.Connection, section_id: int) -> int:
    """Delete a section, its tasks moving to the end of "no section"; returns how many."""
    section = get(conn, section_id)
    if section is None:
        return 0
    project_id = section["project_id"]
    moving = conn.execute(
        "SELECT task_id FROM task_home WHERE project_id = ? AND section_id = ? ORDER BY position",
        (project_id, section_id),
    ).fetchall()
    last = conn.execute(
        "SELECT max(position) FROM task_home WHERE project_id = ? AND section_id IS NULL",
        (project_id,),
    ).fetchone()[0]
    for row in moving:
        last = positions.between(last, None)
        conn.execute(
            "UPDATE task_home SET section_id = NULL, position = ?"
            " WHERE task_id = ? AND project_id = ?",
            (last, row["task_id"], project_id),
        )
    conn.execute("DELETE FROM section WHERE id = ?", (section_id,))
    return len(moving)


def move(
    conn: sqlite3.Connection, section_id: int, *, above: int | None, below: int | None
) -> None:
    """Put a section between two others of its project (either may be None: top or end)."""
    section = get(conn, section_id)
    lo, hi = _position(conn, above), _position(conn, below)
    if positions.crowded(lo, hi):
        _renumber(conn, section["project_id"])
        lo, hi = _position(conn, above), _position(conn, below)
    conn.execute(
        "UPDATE section SET position = ? WHERE id = ?", (positions.between(lo, hi), section_id)
    )


def _position(conn: sqlite3.Connection, section_id: int | None) -> float | None:
    if section_id is None:
        return None
    row = conn.execute("SELECT position FROM section WHERE id = ?", (section_id,)).fetchone()
    return row[0] if row else None


def _renumber(conn: sqlite3.Connection, project_id: int) -> None:
    for i, row in enumerate(of_project(conn, project_id), start=1):
        conn.execute("UPDATE section SET position = ? WHERE id = ?", (float(i), row["id"]))
