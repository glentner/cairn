"""Projects and their sections."""

from __future__ import annotations

import sqlite3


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
        (name.strip(), owner_id, visibility, colour, icon, int(is_inbox)),
    ).fetchone()[0]


def create_inbox(conn: sqlite3.Connection, owner_id: int) -> int:
    """Everyone gets a private Inbox at join; quick-add with no project lands there."""
    return create(conn, name="Inbox", owner_id=owner_id, colour="slate", icon="📥", is_inbox=True)


def inbox_of(conn: sqlite3.Connection, owner_id: int) -> int:
    return conn.execute(
        "SELECT id FROM project WHERE owner_id = ? AND is_inbox = 1", (owner_id,)
    ).fetchone()[0]
