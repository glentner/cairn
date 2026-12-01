"""My Tasks, at `/`: what is mine to do, grouped by when it is due.

A task is mine when it is assigned to me or owned by a team I'm in (B9), and only while I can
see it (B8): `cairn.db.tasks.mine` asks both questions in one query. Team membership lives
only in `team_member`, so a change of team changes this page and touches no task.

Rows are the list's rows, with the project chips the viewer can see. A row opens the pane at
`/t/<id>?mine=1`, which loads by itself as this page with the pane open.

Quick-add sits at the top: a task with no project lands in your Inbox (B8), assigned to you so
it shows here at once (`add_to_inbox`). On a phone the round button focuses it.
"""

from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from typing import Any

from litestar import Request, Response
from litestar.response import Template

from cairn.db import activity, editing, projects, tasks, visibility
from cairn.db.editing import Action
from cairn.db.users import User
from cairn.web.filters import today
from cairn.web.http import DB, Form, FromQuery, actor, get, page, post, settle

# The groups, in the order they show; "done" appears only with completed tasks shown.
GROUPS = (
    ("overdue", "Overdue"),
    ("today", "Today"),
    ("soon", "Next seven days"),
    ("later", "Later"),
    ("undated", "No date"),
    ("done", "Completed"),
)


def group_of(task: sqlite3.Row, on: date) -> str:
    if task["completed_at"]:
        return "done"
    if not task["due_date"]:
        return "undated"
    due = date.fromisoformat(task["due_date"])
    if due < on:
        return "overdue"
    if due == on:
        return "today"
    if due <= on + timedelta(days=7):
        return "soon"
    return "later"


def mine_context(conn: sqlite3.Connection, me: User, *, completed: bool = False) -> dict[str, Any]:
    """My tasks in their groups (empty groups left out), and each row's visible chips."""
    rows = tasks.mine(conn, me.id, completed=completed)
    on = today()
    grouped: dict[str, list[sqlite3.Row]] = {key: [] for key, _ in GROUPS}
    for row in rows:
        grouped[group_of(row, on)].append(row)
    return {
        "groups": [(key, label, grouped[key]) for key, label in GROUPS if grouped[key]],
        "homes_of": visibility.visible_homes_of(conn, me.id, [r["id"] for r in rows]),
        "completed": completed,
        "mine": True,
        "here": "/",
    }


def mine_page(
    request: Request, conn: sqlite3.Connection, *, completed: bool = False, **extra: Any
) -> Template:
    context = mine_context(conn, request.user, completed=completed)
    settle(request, tasks=[row["id"] for _, _, rows in context["groups"] for row in rows])
    return page(request, "mine/list.html", **{**context, **extra})


@get("/")
def my_tasks(request: Request, db: DB, completed: FromQuery[bool] = False) -> Template:
    return mine_page(request, db.read, completed=completed)


@post("/inbox/tasks")
def add_to_inbox(request: Request, db: DB, data: Form) -> Template | Response:
    """My Tasks' quick-add: a new task in your Inbox, assigned to you; answered as the page,
    the box ready for the next one."""
    me = request.user
    inbox = projects.inbox_of(db.read, me.id)
    editing.require(db.read, me, inbox, Action.PROJECT, "its tasks")  # your own: always
    completed = data.get("completed") == "1"
    try:
        with db.write() as conn:
            who = actor(request)
            task_id = tasks.create(
                conn, title=data.get("title", ""), created_by=me.id, project_id=inbox
            )
            activity.task(conn, who, task_id, "created", None, True, project_id=inbox)
            tasks.update(conn, task_id, {"assignee_id": me.id})
            activity.task(conn, who, task_id, "assignee_id", None, me.id)
    except tasks.Invalid as error:
        return Response(str(error), status_code=400, media_type="text/plain")
    return mine_page(request, db.read, completed=completed, added=task_id, focus_quick_add=True)


ROUTES = [my_tasks, add_to_inbox]
