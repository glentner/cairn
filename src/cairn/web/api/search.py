"""The API's search: tasks, projects, people, teams and comments, by the words they start with.

`search_for` answers `GET /search`, and the MCP's `search` tool (`cairn.web.mcp`) calls it too,
so both doors give the same results in the same shape. It finds only what the caller can see
(`cairn.db.search` applies the visibility rule in every statement), and runs every statement
of one search in one read transaction, so a write landing between two of them can't list a
task twice or show one with no homes.

`cairn.db.search` is imported as `index` here, so this module's name and that one's never meet.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from litestar import Request

from cairn.db import search as index
from cairn.db import visibility
from cairn.db.users import User
from cairn.web.api import schemas
from cairn.web.http import DB, FromQuery, get

LIMIT = 5  # results of each kind
GROUPS = {"task": "tasks", "project": "projects", "person": "people", "team": "teams"}
GROUPS["comment"] = "comments"


def search_for(conn: sqlite3.Connection, me: User, q: str | None) -> schemas.Found:
    """What the caller can see that matches every word of `q`, grouped by kind, up to
    `LIMIT` of each; a blank query finds nothing."""
    found = index.words(q)
    if not found:
        return _empty()
    groups = {}
    with _snapshot(conn):
        for kind in index.KINDS:
            hits = index.find(conn, kind, found, me=me.id, admin=me.is_admin, limit=LIMIT)
            results = shape(conn, me, kind, [h.row for h in hits[:LIMIT]], found)
            groups[GROUPS[kind]] = schemas.Group(results=results, more=len(hits) > LIMIT)
    return schemas.Found(**groups)


def _empty() -> schemas.Found:
    return schemas.Found(**{g: schemas.Group(results=[], more=False) for g in GROUPS.values()})


@contextmanager
def _snapshot(conn: sqlite3.Connection) -> Iterator[None]:
    """One read transaction: every statement inside sees the database as it was at the first."""
    if conn.in_transaction:
        yield
        return
    conn.execute("BEGIN")
    try:
        yield
    finally:
        conn.execute("COMMIT")


def shape(
    conn: sqlite3.Connection, me: User, kind: str, rows: list[sqlite3.Row], found: list[str]
) -> list[schemas.AnyHit]:
    """Rows of one kind as results, each with what the caller may see of it."""
    match kind:
        case "task":
            return _tasks(conn, me, rows, found)
        case "project":
            return [
                schemas.ProjectHit(
                    id=r["id"],
                    title=r["name"],
                    excerpt=index.excerpt(r["name"], found),
                    url=f"/p/{r['id']}",
                    archived=r["archived_at"] is not None,
                    visibility=r["visibility"],
                )
                for r in rows
            ]
        case "person":
            return [_person(me, r, found) for r in rows]
        case "team":
            return [
                schemas.TeamHit(
                    id=r["id"],
                    title=r["name"],
                    excerpt=index.excerpt(
                        r["name"] if index.holds(r["name"], found) else r["description"], found
                    ),
                    url=f"/teams/{r['id']}",
                )
                for r in rows
            ]
    return [
        schemas.CommentHit(
            id=r["id"],
            title=r["task_title"],
            excerpt=index.excerpt(r["body"], found, markdown=True),
            url=f"/t/{r['task_id']}#comment-{r['id']}",
            task=schemas.TaskRef(id=r["task_id"], title=r["task_title"]),
            author=schemas.Ref(id=r["author_id"], name=r["author_name"]),
        )
        for r in rows
    ]


def _tasks(
    conn: sqlite3.Connection, me: User, rows: list[sqlite3.Row], found: list[str]
) -> list[schemas.AnyHit]:
    ids = [r["id"] for r in rows]
    homes = visibility.visible_homes_of(conn, me.id, ids)
    parents = index.parents(conn, me.id, [r["parent_id"] for r in rows if r["parent_id"]])
    return [
        schemas.TaskHit(
            id=r["id"],
            title=r["title"],
            excerpt=(
                index.excerpt(r["title"], found)
                if index.holds(r["title"], found) or not r["notes"]
                else index.excerpt(r["notes"], found, markdown=True)
            ),
            url=f"/t/{r['id']}",
            homes=[
                schemas.Home(
                    project_id=h["id"],
                    project=h["name"],
                    section_id=h["section_id"],
                    section=h["section_name"],
                )
                for h in homes[r["id"]]
            ],
            completed=r["completed_at"] is not None,
            parent=(
                schemas.TaskRef(id=r["parent_id"], title=parents[r["parent_id"]])
                if r["parent_id"] in parents
                else None
            ),
        )
        for r in rows
    ]


def _person(me: User, row: sqlite3.Row, found: list[str]) -> schemas.PersonHit:
    """A person: their names, and their email only to an admin, who alone matches on it."""
    texts = [row["display_name"], row["username"]] + ([row["email"]] if me.is_admin else [])
    shown = next((t for t in texts if index.holds(t, found)), row["display_name"])
    return schemas.PersonHit(
        id=row["id"],
        title=row["display_name"],
        excerpt=index.excerpt(shown, found),
        url=None,
        username=row["username"],
        **({"email": row["email"]} if me.is_admin else {}),
    )


# The route ------------------------------------------------------------------------------


@get("/search")
def search(request: Request, db: DB, q: FromQuery[str | None] = None) -> schemas.Found:
    return search_for(db.read, request.user, q)


ROUTES = [search]
