"""The API's search: tasks, projects, people, teams and comments, by the words they start with.

`search_for` answers `GET /search`, and the MCP's `search` tool (`cairn.web.mcp`) calls it too,
so both doors give the same results in the same shape, and refuse a bad `kind`, `limit` or
`cursor` (`Invalid`) in the same words, the parameter first. It finds only what the caller can see
(`cairn.db.search` applies the visibility rule in every statement), and runs every statement
of one search in one read transaction, so a write landing between two of them can't list a
task twice or show one with no homes.

`cairn.db.search` is imported as `index` here, so this module's name and that one's never meet.
"""

from __future__ import annotations

import base64
import hashlib
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

import msgspec
from litestar import Request

from cairn.db import search as index
from cairn.db import visibility
from cairn.db.tasks import Invalid
from cairn.db.users import User
from cairn.web.api import schemas
from cairn.web.http import DB, FromQuery, get

LIMIT = 5  # results of each kind, unless asked for more
LIMIT_MAX = 50
GROUPS = {"task": "tasks", "project": "projects", "person": "people", "team": "teams"}
GROUPS["comment"] = "comments"

NO_KIND = "kind: Pick one of task, project, person, team or comment."
NO_LIMIT = f"limit: Give a number from 1 to {LIMIT_MAX}."
STALE = "cursor: This page token doesn't fit this search; search again without it."


def search_for(
    conn: sqlite3.Connection,
    me: User,
    q: str | None,
    *,
    kind: str | None = None,
    limit: int | None = None,
    cursor: str | None = None,
) -> schemas.Found | schemas.Page:
    """What the caller can see that matches every word of `q`: grouped by kind, up to `limit`
    of each (5 unless given); or, given a `kind`, one page of it, with the `cursor` for the
    next. The arguments are checked before anything else, and a blank query finds nothing."""
    kind = kind or None  # an empty `kind=` or `cursor=` is none, as a blank `q` is
    if kind is not None and kind not in index.KINDS:
        raise Invalid(NO_KIND)
    if limit is None:
        limit = LIMIT
    elif not 1 <= limit <= LIMIT_MAX:
        raise Invalid(NO_LIMIT)
    found = index.words(q)
    start = _start(cursor, kind, found, me) if cursor else None
    if kind is not None:
        return _page(conn, me, kind, found, limit, start)
    if not found:
        return _empty()
    groups = {}
    with _snapshot(conn):
        for each in index.KINDS:
            hits = index.find(conn, each, found, me=me.id, admin=me.is_admin, limit=limit)
            results = shape(conn, me, each, [h.row for h in hits[:limit]], found)
            groups[GROUPS[each]] = schemas.KindResults(results=results, more=len(hits) > limit)
    return schemas.Found(**groups)


def _page(
    conn: sqlite3.Connection,
    me: User,
    kind: str,
    found: list[str],
    limit: int,
    start: tuple[int, int] | None,
) -> schemas.Page:
    if not found:
        return schemas.Page(results=[], next=None)
    with _snapshot(conn):
        hits = index.find(conn, kind, found, me=me.id, admin=me.is_admin, limit=limit, start=start)
        results = shape(conn, me, kind, [h.row for h in hits[:limit]], found)
    last = hits[limit - 1] if len(hits) > limit else None
    following = _cursor(kind, found, last.tier, last.row["id"]) if last else None
    return schemas.Page(results=results, next=following)


# The cursor: unpadded base64url of `[1, kind, qkey, tier, id]`, the format's version, the
# kind, a short hash of the query's words as the index reads them, and the last row shown (its
# tier and id). It isn't signed: a forged one only moves where a page starts, and every page
# is filtered for the caller again. It never says whether its row is still there to be seen:
# a row gone out of sight since only means the next page starts below it.


def _qkey(found: list[str]) -> str:
    return hashlib.sha256("\n".join(map(index.reading, found)).encode()).hexdigest()[:16]


def _cursor(kind: str, found: list[str], tier: int, row_id: int) -> str:
    packed = msgspec.json.encode([1, kind, _qkey(found), tier, row_id])
    return base64.urlsafe_b64encode(packed).rstrip(b"=").decode()


def _start(cursor: str, kind: str | None, found: list[str], me: User) -> tuple[int, int]:
    """Where the page a cursor asks for starts, `(tier, id)`; refused unless it fits."""
    try:
        packed = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4))
        version, made_for, qkey, tier, row_id = msgspec.json.decode(
            packed, type=tuple[int, str, str, int, int]
        )
    except (ValueError, msgspec.DecodeError):
        raise Invalid(STALE) from None
    fits = (
        version == 1
        and made_for == kind
        and qkey == _qkey(found)
        and 0 <= tier < len(index.tiers(kind, admin=me.is_admin))
        and 0 < row_id <= index.BEYOND
    )
    if not fits:
        raise Invalid(STALE)
    return tier, row_id


def _empty() -> schemas.Found:
    return schemas.Found(
        **{g: schemas.KindResults(results=[], more=False) for g in GROUPS.values()}
    )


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
        url=f"/people/{row['id']}",
        username=row["username"],
        **({"email": row["email"]} if me.is_admin else {}),
    )


# The route ------------------------------------------------------------------------------


@get("/search")
def search(
    request: Request,
    db: DB,
    q: FromQuery[str | None] = None,
    kind: FromQuery[str | None] = None,
    limit: FromQuery[int | None] = None,
    cursor: FromQuery[str | None] = None,
) -> schemas.Found | schemas.Page:
    return search_for(db.read, request.user, q, kind=kind, limit=limit, cursor=cursor)


ROUTES = [search]
