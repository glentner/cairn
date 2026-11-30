"""Comments on a task: its conversation, oldest first. Deleting one is soft (`deleted_at`).

Who may comment, and who may delete a comment, is `cairn.db.editing`'s question (B19):
anyone who can see the task comments; the author, or an admin, deletes.
"""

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


BODY_MAX = 5000


class Invalid(ValueError):
    """A comment that can't be stored; the message is for the person writing it."""


def get(conn: sqlite3.Connection, comment_id: int) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT id, task_id, author_id, body, created_at, edited_at, deleted_at FROM comment"
        " WHERE id = ?",
        (comment_id,),
    ).fetchone()


def add(conn: sqlite3.Connection, task_id: int, author_id: int, body: str) -> int:
    """A new comment at the end of the conversation; Markdown, rendered when shown."""
    body = (body or "").replace("\r\n", "\n").strip()
    if not body:
        raise Invalid("Say something first.")
    if len(body) > BODY_MAX:
        raise Invalid(f"Comments stop at {BODY_MAX} characters.")
    return conn.execute(
        "INSERT INTO comment (task_id, author_id, body) VALUES (?, ?, ?) RETURNING id",
        (task_id, author_id, body),
    ).fetchone()[0]


def delete(conn: sqlite3.Connection, comment_id: int) -> None:
    conn.execute(
        "UPDATE comment SET deleted_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE id = ?",
        (comment_id,),
    )
