"""Comments on a task: its conversation, oldest first. Editing one stamps `edited_at`;
deleting one is soft (`deleted_at`).

Who may comment, and who may edit or delete a comment, is `cairn.db.editing`'s question
(B19): anyone who can see the task comments; the author, or an admin, edits and deletes.
Each add, edit and delete is an activity row on the task (`log`), field `comment`, its value
`{id, body}`, written by the caller in the same transaction.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from cairn.db import activity, now
from cairn.db.activity import Actor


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


def clean(body: str | None) -> str:
    body = (body or "").replace("\r\n", "\n").strip()
    if not body:
        raise Invalid("Say something first.")
    if len(body) > BODY_MAX:
        raise Invalid(f"Comments stop at {BODY_MAX} characters.")
    return body


def add(conn: sqlite3.Connection, task_id: int, author_id: int, body: str) -> int:
    """A new comment at the end of the conversation; Markdown, rendered when shown."""
    return conn.execute(
        "INSERT INTO comment (task_id, author_id, body) VALUES (?, ?, ?) RETURNING id",
        (task_id, author_id, clean(body)),
    ).fetchone()[0]


def edit(conn: sqlite3.Connection, comment_id: int, body: str) -> None:
    """Replace a comment's words, stamping `edited_at` (unless nothing changed)."""
    conn.execute(
        "UPDATE comment SET body = ?1, edited_at = ?2 WHERE id = ?3 AND body IS NOT ?1",
        (clean(body), now(), comment_id),
    )


def delete(conn: sqlite3.Connection, comment_id: int) -> None:
    conn.execute(
        "UPDATE comment SET deleted_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE id = ?",
        (comment_id,),
    )


def ref(row: sqlite3.Row | None) -> dict[str, Any] | None:
    """A comment as the activity log keeps it."""
    return {"id": row["id"], "body": row["body"]} if row else None


def log(conn: sqlite3.Connection, who: Actor, task_id: int, before: Any, after: Any) -> int | None:
    """One activity row on the task, field `comment`: before and after as `ref` gives them
    (None before an add, None after a delete)."""
    return activity.task(conn, who, task_id, "comment", before, after)
