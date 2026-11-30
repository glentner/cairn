"""Comments on a task: its conversation, oldest first. Deleting one is soft (`deleted_at`)."""

from __future__ import annotations

import sqlite3


def of_task(conn: sqlite3.Connection, task_id: int) -> list[sqlite3.Row]:
    """A task's comments, oldest first, each with its author's name; deleted ones left out."""
    return conn.execute(
        "SELECT c.id, c.author_id, u.display_name AS author_name, c.body, c.created_at,"
        "       c.edited_at"
        " FROM comment c JOIN user u ON u.id = c.author_id"
        " WHERE c.task_id = ? AND c.deleted_at IS NULL ORDER BY c.created_at, c.id",
        (task_id,),
    ).fetchall()
