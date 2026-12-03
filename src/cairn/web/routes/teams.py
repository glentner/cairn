"""Teams (B9): a team's own page, and `/admin/teams` to make and staff them.

`/teams/<id>` shows a team's members and its open tasks, and the sidebar lists the teams you're
on. Teams aren't secret (their names show on every task they own), so anyone signed in may open
one; its tasks still pass the visibility rule (B8), so a private project's task never shows.

`/admin/teams` is admins only, like the rest of `/admin`: make teams, rename and recolour
them, add and remove members. Each team is one card (`admin/team_card.html`) that
answers its own edits; making a team redraws the list. Membership changes write only
`team_member`, never a task: that is what lets a committee change hands without reassigning.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from litestar import Request
from litestar.exceptions import NotFoundException
from litestar.response import Template

from cairn import ids
from cairn.db import Database, tasks, teams, users, visibility
from cairn.web.filters import COLOURS
from cairn.web.http import DB, Form, FromPath, FromQuery, fragment, get, page, post, settle
from cairn.web.routes.admin import admins_only

GUARDS = {"guards": [admins_only]}


def team_page(request: Request, conn: sqlite3.Connection, team_id: int, **extra: Any) -> Template:
    """A team: who is on it, and its open tasks that the viewer can see, soonest due first."""
    team = teams.get(conn, team_id)
    if team is None:
        raise NotFoundException()
    rows = tasks.for_team(conn, request.user.id, team_id)
    drawn = [row["id"] for row in rows]
    settle(request, extra.pop("asks", {}), task=drawn, blockers=drawn)  # with an open pane's
    context = {
        "team": team,
        "members": teams.members(conn, team_id),
        "rows": rows,
        "homes_of": visibility.visible_homes_of(conn, request.user.id, [r["id"] for r in rows]),
        "here": f"/teams/{team_id}",
        "mine": True,  # rows as in My Tasks: chips, no dragging, the pane at /t/<id>?mine=1
    }
    return page(request, "teams/team.html", **{**context, **extra})


@get("/teams/{team_id:int}")
def team_view(request: Request, db: DB, team_id: FromPath[int]) -> Template:
    return team_page(request, db.read, team_id)


def _card(db: Database, team_id: int, **extra: Any) -> Template:
    team = teams.get(db.read, team_id)
    if team is None:
        raise NotFoundException()
    return fragment("admin/team_card.html", **_card_context(db, team), **extra)


def _card_context(db: Database, team) -> dict[str, Any]:
    members = teams.members(db.read, team["id"])
    on = {m["id"] for m in members}
    return {
        "team": team,
        "members": members,
        "joinable": [u for u in users.everyone(db.read, include_disabled=False) if u.id not in on],
        "colours": COLOURS,
    }


def _teams_context(db: Database) -> dict[str, Any]:
    return {
        "cards": [_card_context(db, team) for team in teams.everything(db.read)],
        "colours": COLOURS,
    }


@get("/admin/teams", **GUARDS)
def team_list(request: Request, db: DB) -> Template:
    return page(request, "admin/teams.html", values={"colour": "lilac"}, **_teams_context(db))


@post("/admin/teams", **GUARDS)
def create_team(db: DB, data: Form) -> Template:
    """Make a team; the answer is the form (cleared, or with its error) and the list."""
    values = {k: data.get(k, "") for k in ("name", "description", "colour")}
    try:
        clean = teams.clean(values["name"], values["description"], values["colour"], COLOURS)
    except teams.Invalid as error:
        return fragment("admin/team_new.html", error=str(error), values=values, colours=COLOURS)
    with db.write() as conn:
        teams.create(conn, **clean)
    return fragment(
        "admin/team_new.html", values={"colour": "lilac"}, made=True, **_teams_context(db)
    )


@get("/admin/teams/{team_id:int}", **GUARDS)
def team_card(db: DB, team_id: FromPath[int], edit: FromQuery[bool] = False) -> Template:
    """One team's card; `?edit=1` swaps in its rename form."""
    return _card(db, team_id, editing=edit)


@post("/admin/teams/{team_id:int}", **GUARDS)
def update_team(db: DB, team_id: FromPath[int], data: Form) -> Template:
    if teams.get(db.read, team_id) is None:
        raise NotFoundException()
    values = {k: data.get(k, "") for k in ("name", "description", "colour")}
    try:
        clean = teams.clean(values["name"], values["description"], values["colour"], COLOURS)
    except teams.Invalid as error:
        return _card(db, team_id, editing=True, error=str(error), values=values)
    with db.write() as conn:
        teams.update(conn, team_id, **clean)
    return _card(db, team_id)


@post("/admin/teams/{team_id:int}/members", **GUARDS)
def add_member(db: DB, team_id: FromPath[int], data: Form) -> Template:
    if teams.get(db.read, team_id) is None:
        raise NotFoundException()
    value = data.get("user", "")
    person = users.get(db.read, user_id) if (user_id := ids.read(value)) is not None else None
    if person is None or person.disabled:
        return _card(db, team_id, error="Pick someone to add.")
    with db.write() as conn:
        teams.add_member(conn, team_id, person.id)
    return _card(db, team_id)


@post("/admin/teams/{team_id:int}/members/{user_id:int}/remove", **GUARDS)
def remove_member(db: DB, team_id: FromPath[int], user_id: FromPath[int]) -> Template:
    if teams.get(db.read, team_id) is None:
        raise NotFoundException()
    with db.write() as conn:
        teams.remove_member(conn, team_id, user_id)
    return _card(db, team_id)


ROUTES = [team_view, team_list, create_team, team_card, update_team, add_member, remove_member]
