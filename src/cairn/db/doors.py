"""Doors: single-use ways in, bound to one email. See `cairn.auth.doors` for the rules."""

from __future__ import annotations

import sqlite3

from cairn.db import now

# A door's state, computed in SQL so the admin list and the walk-through agree.
_STATE = """
    CASE
        WHEN used_at IS NOT NULL THEN 'used'
        WHEN revoked_at IS NOT NULL THEN 'revoked'
        WHEN expires_at <= strftime('%Y-%m-%dT%H:%M:%SZ', 'now') THEN 'expired'
        WHEN tries_left <= 0 THEN 'locked'
        ELSE 'open'
    END
"""


def create(
    conn: sqlite3.Connection,
    *,
    purpose: str,
    email: str,
    token_hash: str,
    code_hash: str,
    tries: int,
    expires_at: str,
    user_id: int | None = None,
    is_admin: bool = False,
    note: str = "",
    created_by: int | None = None,
) -> int:
    """Make a door, revoking any open one for the same email first."""
    email = email.strip().lower()
    conn.execute(
        "UPDATE door SET revoked_at = ? WHERE email = ? AND used_at IS NULL AND revoked_at IS NULL",
        (now(), email),
    )
    return conn.execute(
        "INSERT INTO door (purpose, email, user_id, token_hash, code_hash, tries_left, is_admin,"
        " note, created_by, expires_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id",
        (
            purpose,
            email,
            user_id,
            token_hash,
            code_hash,
            tries,
            int(is_admin),
            note.strip(),
            created_by,
            expires_at,
        ),
    ).fetchone()[0]


def by_token_hash(conn: sqlite3.Connection, token_hash: str) -> sqlite3.Row | None:
    return conn.execute(
        f"SELECT *, {_STATE} AS state FROM door WHERE token_hash = ?", (token_hash,)
    ).fetchone()


def get(conn: sqlite3.Connection, door_id: int) -> sqlite3.Row | None:
    return conn.execute(
        f"SELECT *, {_STATE} AS state FROM door WHERE id = ?", (door_id,)
    ).fetchone()


def cost_a_try(conn: sqlite3.Connection, door_id: int) -> int:
    """Spend one try; returns how many are left."""
    return conn.execute(
        "UPDATE door SET tries_left = max(tries_left - 1, 0) WHERE id = ? RETURNING tries_left",
        (door_id,),
    ).fetchone()[0]


def spend(conn: sqlite3.Connection, door_id: int) -> bool:
    """Mark the door used; False if it was no longer open (a race, or a second use)."""
    row = conn.execute(
        f"UPDATE door SET used_at = ? WHERE id = ? AND ({_STATE}) = 'open' RETURNING id",
        (now(), door_id),
    ).fetchone()
    return row is not None


def revoke(conn: sqlite3.Connection, door_id: int) -> None:
    conn.execute(
        "UPDATE door SET revoked_at = ? WHERE id = ? AND used_at IS NULL AND revoked_at IS NULL",
        (now(), door_id),
    )


def recent(conn: sqlite3.Connection, limit: int = 50) -> list[sqlite3.Row]:
    """Doors for the admin list, newest first, with their state and who made them."""
    return conn.execute(
        f"""SELECT door.*, {_STATE} AS state, maker.display_name AS made_by
            FROM door LEFT JOIN user AS maker ON maker.id = door.created_by
            ORDER BY door.id DESC LIMIT ?""",
        (limit,),
    ).fetchall()


def prune_expired(conn: sqlite3.Connection, *, older_than_days: int = 90) -> int:
    """Forget doors that closed long ago; the admin list only needs recent history."""
    cursor = conn.execute(
        "DELETE FROM door WHERE expires_at < strftime('%Y-%m-%dT%H:%M:%SZ', 'now', ?)",
        (f"-{older_than_days} days",),
    )
    return cursor.rowcount
