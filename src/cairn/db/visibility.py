"""Who sees what (B8), in one place.

The whole rule: a user sees every public project and the private projects they own; a task is
visible exactly when one of its homes is a visible project. Seeing is also editing: public means
anyone on the server may change it. Archiving hides a project from lists, not from its people,
so an archived project still answers by its URL.

Everything else asks here, either by calling a function or by splicing one of the SQL fragments
below into its own query. The fragments use the named parameter `:me` for the viewer's id.
Routes answer 404 for anything invisible, never 403, so a private project's existence never leaks.
"""

from __future__ import annotations

import sqlite3


def project_visible(alias: str = "p") -> str:
    """A WHERE fragment: the project row `alias` is visible to `:me`."""
    return f"({alias}.visibility = 'public' OR {alias}.owner_id = :me)"


# The ids of every project `:me` can see, archived or not; for `… IN (VISIBLE_PROJECT_IDS)`.
VISIBLE_PROJECT_IDS = f"SELECT p.id FROM project p WHERE {project_visible('p')}"

# A WHERE fragment: the task row `t` has a home in a project `:me` can see.
TASK_VISIBLE = (
    "EXISTS (SELECT 1 FROM task_home vh JOIN project vp ON vp.id = vh.project_id"
    f" WHERE vh.task_id = t.id AND {project_visible('vp')})"
)


def can_see_project(conn: sqlite3.Connection, user_id: int, project_id: int) -> bool:
    row = conn.execute(
        f"SELECT 1 FROM project p WHERE p.id = :project AND {project_visible('p')}",
        {"project": project_id, "me": user_id},
    ).fetchone()
    return row is not None


def can_see_task(conn: sqlite3.Connection, user_id: int, task_id: int) -> bool:
    row = conn.execute(
        f"SELECT 1 FROM task t WHERE t.id = :task AND {TASK_VISIBLE}",
        {"task": task_id, "me": user_id},
    ).fetchone()
    return row is not None


def visible_homes(conn: sqlite3.Connection, user_id: int, task_id: int) -> list[sqlite3.Row]:
    """The task's homes the viewer can see, with each project's look and the home's section.

    This is what a task's project chips show, so a private project's name never reaches
    anyone who can't see the project. Unarchived homes come first, then the oldest project.
    """
    return conn.execute(
        "SELECT p.id, p.name, p.icon, p.colour, p.visibility, p.is_inbox, p.archived_at,"
        "       h.section_id, s.name AS section_name, h.position"
        " FROM task_home h"
        " JOIN project p ON p.id = h.project_id"
        " LEFT JOIN section s ON s.id = h.section_id"
        f" WHERE h.task_id = :task AND {project_visible('p')}"
        " ORDER BY p.archived_at IS NOT NULL, p.id",
        {"task": task_id, "me": user_id},
    ).fetchall()
