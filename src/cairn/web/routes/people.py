"""A person's page: who they are, the teams they're on, and their open tasks the viewer can see.

It is a team's page with one predicate changed: the rows are the tasks assigned to them, not
the ones a team owns, through the same visibility rule. Anyone signed in may open it, as a
team's page; their email shows to an admin only, decided here, since a template never tests
who is asking. A missing or disabled person is a 404 to everyone.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from litestar import Request
from litestar.exceptions import NotFoundException
from litestar.response import Template

from cairn.db import tasks, teams, users, visibility
from cairn.web.http import DB, FromPath, get, page, settle


def person_page(
    request: Request, conn: sqlite3.Connection, person_id: int, **extra: Any
) -> Template:
    """A person: their names, their teams, and their open tasks, soonest due first."""
    person = users.get(conn, person_id)
    if person is None or person.disabled:
        raise NotFoundException()
    me = request.user
    rows = tasks.for_assignee(conn, me.id, person_id)
    ids = [row["id"] for row in rows]
    settle(request, extra.pop("asks", {}), task=ids, blockers=ids)  # with an open pane's
    context = {
        "person": person,
        "email": person.email if me.is_admin else None,
        "person_teams": teams.of_user(conn, person_id),
        "rows": rows,
        "homes_of": visibility.visible_homes_of(conn, me.id, ids),
        "here": f"/people/{person_id}",
        "mine": True,  # rows as in My Tasks: chips, no dragging, the pane at /t/<id>?mine=1
    }
    return page(request, "people/person.html", **{**context, **extra})


@get("/people/{person_id:int}")
def person_view(request: Request, db: DB, person_id: FromPath[int]) -> Template:
    return person_page(request, db.read, person_id)


ROUTES = [person_view]
