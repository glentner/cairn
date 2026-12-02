"""Teams (B9): a named group of people that can own tasks, as a committee owns its work.

A task's `team_id` names its team; membership lives only in `team_member`. So changing who is
on a team changes everyone's My Tasks at once and never touches a task row.

A team's slug is derived from its name, lowercase words joined by hyphens, and kept unique by
a numeric suffix (`program`, `program-2`). Renaming a team derives it again.
"""

from __future__ import annotations

import re
import sqlite3

NAME_MAX = 80
DESCRIPTION_MAX = 280

_COLUMNS = "t.id, t.name, t.slug, t.colour, t.description, t.created_at"


class Invalid(ValueError):
    """A team change that can't be stored; the message is for the person who asked."""


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug[:48].rstrip("-") or "team"


def _unique_slug(conn: sqlite3.Connection, name: str, team_id: int | None = None) -> str:
    base = slugify(name)
    slug, n = base, 1
    while conn.execute(
        "SELECT 1 FROM team WHERE slug = ? AND id IS NOT ?", (slug, team_id)
    ).fetchone():
        n += 1
        slug = f"{base}-{n}"
    return slug


def clean(name: str, description: str, colour: str, colours: tuple[str, ...]) -> dict[str, str]:
    """Check a team's name, description and colour; raises Invalid with a friendly line."""
    name = " ".join((name or "").split())
    description = " ".join((description or "").split())
    if not name:
        raise Invalid("A team needs a name.")
    if len(name) > NAME_MAX:
        raise Invalid(f"Team names stop at {NAME_MAX} characters.")
    if len(description) > DESCRIPTION_MAX:
        raise Invalid(f"Descriptions stop at {DESCRIPTION_MAX} characters.")
    if colour not in colours:
        raise Invalid("Pick one of the colours.")
    return {"name": name, "description": description, "colour": colour}


def create(conn: sqlite3.Connection, *, name: str, colour: str, description: str = "") -> int:
    return conn.execute(
        "INSERT INTO team (name, slug, colour, description) VALUES (?, ?, ?, ?) RETURNING id",
        (name, _unique_slug(conn, name), colour, description),
    ).fetchone()[0]


def update(
    conn: sqlite3.Connection, team_id: int, *, name: str, colour: str, description: str
) -> None:
    conn.execute(
        "UPDATE team SET name = ?, slug = ?, colour = ?, description = ? WHERE id = ?",
        (name, _unique_slug(conn, name, team_id), colour, description, team_id),
    )


def get(conn: sqlite3.Connection, team_id: int) -> sqlite3.Row | None:
    return conn.execute(f"SELECT {_COLUMNS} FROM team t WHERE t.id = ?", (team_id,)).fetchone()


def everything(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Every team, by name, with how many people are on it."""
    return conn.execute(
        f"SELECT {_COLUMNS}, (SELECT count(*) FROM team_member m WHERE m.team_id = t.id) AS size"
        " FROM team t ORDER BY t.name COLLATE NOCASE, t.id"
    ).fetchall()


def named(conn: sqlite3.Connection, name: str) -> list[sqlite3.Row]:
    """The teams called `name`, ignoring case and extra spaces, by id: names aren't unique.

    Compared in Python with `casefold()`, because SQLite's `NOCASE` and `lower()` fold ASCII
    only ("Straße" is "STRASSE"); the team list is short, and admins make it.
    """
    wanted = " ".join(name.split()).casefold()
    rows = conn.execute(f"SELECT {_COLUMNS} FROM team t ORDER BY t.id").fetchall()
    return [r for r in rows if r["name"].casefold() == wanted]


def of_user(conn: sqlite3.Connection, user_id: int) -> list[sqlite3.Row]:
    """The teams someone is on, by name: the sidebar's Teams group."""
    return conn.execute(
        f"SELECT {_COLUMNS} FROM team_member m JOIN team t ON t.id = m.team_id"
        " WHERE m.user_id = ? ORDER BY t.name COLLATE NOCASE, t.id",
        (user_id,),
    ).fetchall()


def members(conn: sqlite3.Connection, team_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT u.id, u.display_name, u.colour, u.disabled FROM team_member m"
        " JOIN user u ON u.id = m.user_id WHERE m.team_id = ?"
        " ORDER BY u.display_name COLLATE NOCASE",
        (team_id,),
    ).fetchall()


def member_ids(conn: sqlite3.Connection, team_id: int) -> list[int]:
    rows = conn.execute("SELECT user_id FROM team_member WHERE team_id = ?", (team_id,))
    return [r[0] for r in rows]


def add_member(conn: sqlite3.Connection, team_id: int, user_id: int) -> None:
    conn.execute(
        "INSERT INTO team_member (team_id, user_id) VALUES (?, ?) ON CONFLICT DO NOTHING",
        (team_id, user_id),
    )


def remove_member(conn: sqlite3.Connection, team_id: int, user_id: int) -> None:
    conn.execute("DELETE FROM team_member WHERE team_id = ? AND user_id = ?", (team_id, user_id))
