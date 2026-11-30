"""Projects: a name, an emoji or a colour dot, public or private, and an owner.

Who may see a project is `cairn.db.visibility`'s question, not this module's. Projects are
never deleted, only archived: archiving takes one out of the sidebar and keeps its tasks.
"""

from __future__ import annotations

import sqlite3

from cairn.db import now

_COLUMNS = "id, name, icon, colour, visibility, owner_id, is_inbox, created_at, archived_at"


def create(
    conn: sqlite3.Connection,
    *,
    name: str,
    owner_id: int,
    visibility: str = "private",
    colour: str = "sky",
    icon: str = "",
    is_inbox: bool = False,
) -> int:
    return conn.execute(
        "INSERT INTO project (name, owner_id, visibility, colour, icon, is_inbox)"
        " VALUES (?, ?, ?, ?, ?, ?) RETURNING id",
        (name.strip(), owner_id, visibility, colour, icon.strip(), int(is_inbox)),
    ).fetchone()[0]


def create_inbox(conn: sqlite3.Connection, owner_id: int) -> int:
    """Everyone gets a private Inbox at join; quick-add with no project lands there."""
    return create(conn, name="Inbox", owner_id=owner_id, colour="slate", icon="📥", is_inbox=True)


def inbox_of(conn: sqlite3.Connection, owner_id: int) -> int:
    return conn.execute(
        "SELECT id FROM project WHERE owner_id = ? AND is_inbox = 1", (owner_id,)
    ).fetchone()[0]


def get(conn: sqlite3.Connection, project_id: int) -> sqlite3.Row | None:
    return conn.execute(f"SELECT {_COLUMNS} FROM project WHERE id = ?", (project_id,)).fetchone()


def update(
    conn: sqlite3.Connection,
    project_id: int,
    *,
    name: str,
    icon: str,
    colour: str,
    visibility: str | None = None,
) -> None:
    """Rename and restyle; `visibility` is left alone when None (only the owner changes it)."""
    conn.execute(
        "UPDATE project SET name = ?, icon = ?, colour = ?, visibility = coalesce(?, visibility)"
        " WHERE id = ?",
        (name.strip(), icon.strip(), colour, visibility, project_id),
    )


def archive(conn: sqlite3.Connection, project_id: int) -> None:
    """Archive a project; the Inbox can't be archived, quick-add needs somewhere to land."""
    conn.execute(
        "UPDATE project SET archived_at = ? WHERE id = ? AND is_inbox = 0", (now(), project_id)
    )


def unarchive(conn: sqlite3.Connection, project_id: int) -> None:
    conn.execute("UPDATE project SET archived_at = NULL WHERE id = ?", (project_id,))


def sidebar(conn: sqlite3.Connection, user_id: int) -> list[sqlite3.Row]:
    """The projects a person sees in the sidebar: public ones, then their own private ones.

    The two halves of the visibility rule are two queries joined by UNION ALL, so each can
    use its own index (`project_public`, `project_owner`) instead of one OR scanning the table.
    The Inbox leads the private list.
    """
    return conn.execute(
        f"SELECT {_COLUMNS} FROM project"
        " WHERE visibility = 'public' AND archived_at IS NULL"
        " UNION ALL"
        f" SELECT {_COLUMNS} FROM project"
        " WHERE owner_id = :me AND visibility = 'private' AND archived_at IS NULL"
        " ORDER BY visibility DESC, is_inbox DESC, name COLLATE NOCASE",
        {"me": user_id},
    ).fetchall()
