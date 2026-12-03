"""The order a list row draws a task's fields in: its due date, then its assignee and team, then
the project's fields, in a project's list and in My Tasks, with the column names in the same
order. A phone draws the same cells, in the same order, on one line under the title (B18), so
the date leads that line whenever there is one (cairn.css).
"""

# The made-up people of tests/test_projects.py are its fixtures, used here by name.
# ruff: noqa: F811

from __future__ import annotations

import pytest

from cairn.db import fields, tasks, teams
from tests.test_projects import HTMX, db, make_project, make_task, people, sign_in  # noqa: F401

DATED, UNDATED = "Write the call", "Find chairs"


@pytest.fixture
def shop(db, people):
    """Ada's Workshop with a text column Room: one task with every field set, due, assigned to
    Ada and owned by the stage crew; and one with nothing set but Ada."""
    ada, _bo = people
    workshop = make_project(db, ada, "Workshop")
    ids = {title: make_task(db, ada, workshop, title) for title in (DATED, UNDATED)}
    with db.write() as conn:
        crew = teams.create(conn, name="Stage crew", colour="sky")
        room = fields.create(conn, name="Room", type="text", created_by=ada.id)
        fields.add_column(conn, workshop, room)
        tasks.update(
            conn,
            ids[DATED],
            {"assignee_id": str(ada.id), "team_id": str(crew), "due_date": "2026-12-11"},
        )
        fields.set_value(conn, ids[DATED], fields.get(conn, room), "Hall A")
        tasks.update(conn, ids[UNDATED], {"assignee_id": str(ada.id)})
    return workshop, ids


def row(page: str, task: int) -> str:
    return page.split(f'id="task-{task}"')[1].split('class="task-row__open"')[0]


def head(page: str) -> str:
    return page.split('class="list__head"')[1].split('class="task-row')[0]


def in_order(text: str, marks: list[str]) -> list[int]:
    """Where each mark first appears in `text`; every mark must be there."""
    found = [text.find(mark) for mark in marks]
    assert -1 not in found, dict(zip(marks, found, strict=True))
    return found


@pytest.mark.parametrize("where", ["project", "mine"])
def test_a_rows_fields_start_with_its_due_date(db, people, shop, browser, where):
    """Due date, then the assignee's avatar and the team's pill, then the fields, as drawn and
    as read; the column names follow the same order."""
    workshop, ids = shop
    sign_in(browser, "ada")
    page = browser.get(f"/p/{workshop}" if where == "project" else "/", headers=HTMX).text
    cells = ['class="task-row__due', 'class="avatar', 'class="pill task-row__team']
    names = ["Due date", "Assignee"]
    if where == "project":
        cells.append('class="fcell')
        names.append("Room")
    found = in_order(row(page, ids[DATED]), cells)
    assert found == sorted(found), dict(zip(cells, found, strict=True))
    found = in_order(head(page), names)
    assert found == sorted(found), dict(zip(names, found, strict=True))


@pytest.mark.parametrize("where", ["project", "mine"])
def test_an_undated_rows_due_date_cell_holds_nothing(db, people, shop, browser, where):
    """A phone's line leaves out an empty due date cell by `:empty`, which a space defeats."""
    workshop, ids = shop
    sign_in(browser, "ada")
    page = browser.get(f"/p/{workshop}" if where == "project" else "/", headers=HTMX).text
    assert 'class="task-row__due"></span>' in row(page, ids[UNDATED])
    assert 'class="task-row__due"></span>' not in row(page, ids[DATED])
