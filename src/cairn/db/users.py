"""People who have walked through a door."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from cairn.db import projects

COLOURS = ("sky", "lilac", "rose", "peach", "butter", "mint", "sage", "teal", "lavender", "coral")


@dataclass(frozen=True)
class User:
    id: int
    username: str
    display_name: str
    email: str
    is_admin: bool
    disabled: bool
    session_epoch: int
    colour: str
    theme: str = "system"  # 'system', 'light' or 'dark': the person's choice in Settings

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> User:
        return cls(
            id=row["id"],
            username=row["username"],
            display_name=row["display_name"],
            email=row["email"],
            is_admin=bool(row["is_admin"]),
            disabled=bool(row["disabled"]),
            session_epoch=row["session_epoch"],
            colour=row["colour"],
            theme=row["theme"],
        )


_COLUMNS = "id, username, display_name, email, is_admin, disabled, session_epoch, colour, theme"
THEMES = {"system": "System", "light": "Light", "dark": "Dark"}


def get(conn: sqlite3.Connection, user_id: int) -> User | None:
    row = conn.execute(f"SELECT {_COLUMNS} FROM user WHERE id = ?", (user_id,)).fetchone()
    return User.from_row(row) if row else None


def by_email(conn: sqlite3.Connection, email: str) -> User | None:
    row = conn.execute(
        f"SELECT {_COLUMNS} FROM user WHERE email = ?", (email.strip().lower(),)
    ).fetchone()
    return User.from_row(row) if row else None


def by_login(conn: sqlite3.Connection, name: str) -> User | None:
    """Find someone by username or email, as typed on the sign-in form."""
    name = name.strip()
    row = conn.execute(
        f"SELECT {_COLUMNS} FROM user WHERE username = ? OR email = lower(?)", (name, name)
    ).fetchone()
    return User.from_row(row) if row else None


def password_hash(conn: sqlite3.Connection, user_id: int) -> str | None:
    row = conn.execute("SELECT password_hash FROM user WHERE id = ?", (user_id,)).fetchone()
    return row[0] if row else None


def everyone(conn: sqlite3.Connection, *, include_disabled: bool = True) -> list[User]:
    where = "" if include_disabled else "WHERE disabled = 0"
    rows = conn.execute(f"SELECT {_COLUMNS} FROM user {where} ORDER BY display_name COLLATE NOCASE")
    return [User.from_row(r) for r in rows]


def disabled_ids(conn: sqlite3.Connection) -> set[int]:
    """Everyone disabled: nobody can be given a task or a value as them."""
    return {r["id"] for r in conn.execute("SELECT id FROM user WHERE disabled = 1")}


def count(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT count(*) FROM user").fetchone()[0]


def username_taken(conn: sqlite3.Connection, username: str) -> bool:
    return conn.execute("SELECT 1 FROM user WHERE username = ?", (username,)).fetchone() is not None


def create(
    conn: sqlite3.Connection,
    *,
    username: str,
    display_name: str,
    email: str,
    password_hash: str,
    is_admin: bool = False,
) -> int:
    """Add a person, with their private Inbox project. Returns the new id."""
    colour = COLOURS[count(conn) % len(COLOURS)]
    user_id = conn.execute(
        "INSERT INTO user (username, display_name, email, password_hash, is_admin, colour)"
        " VALUES (?, ?, ?, ?, ?, ?) RETURNING id",
        (
            username.strip(),
            display_name.strip(),
            email.strip().lower(),
            password_hash,
            int(is_admin),
            colour,
        ),
    ).fetchone()[0]
    projects.create_inbox(conn, user_id)
    return user_id


def set_password(conn: sqlite3.Connection, user_id: int, password_hash: str) -> None:
    """Set a new password and sign the person out everywhere."""
    conn.execute(
        "UPDATE user SET password_hash = ?, session_epoch = session_epoch + 1 WHERE id = ?",
        (password_hash, user_id),
    )


def set_theme(conn: sqlite3.Connection, user_id: int, theme: str) -> None:
    """Light, dark, or the device's own choice; anything else is ignored."""
    if theme in THEMES:
        conn.execute("UPDATE user SET theme = ? WHERE id = ?", (theme, user_id))


def set_admin(conn: sqlite3.Connection, user_id: int, is_admin: bool) -> None:
    conn.execute("UPDATE user SET is_admin = ? WHERE id = ?", (int(is_admin), user_id))


def set_disabled(conn: sqlite3.Connection, user_id: int, disabled: bool) -> None:
    """Disabling also signs the person out everywhere."""
    conn.execute(
        "UPDATE user SET disabled = ?, session_epoch = session_epoch + 1 WHERE id = ?",
        (int(disabled), user_id),
    )


def admin_count(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT count(*) FROM user WHERE is_admin = 1 AND disabled = 0").fetchone()[
        0
    ]
