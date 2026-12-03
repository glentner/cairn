"""What a surface spends on the editing rule: no more than when its templates asked it.

A handler settles every answer its templates read before it renders (`tests/test_row_rights.py`
shows none is asked while rendering). Settling must not cost more than asking did: each
question is asked once per request, and a page that draws the pane inside its list settles
both together. Each case here counts the statements the rule runs for one request, with the
trace of `tests/test_row_rights.py`, and holds it to a ceiling: what the same request spent,
in this world, while the templates still asked the rule as they rendered.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from cairn.db import comments, fields, views
from tests import test_row_html
from tests.test_projects import sign_in
from tests.test_row_html import Case, full_get, htmx_get, htmx_post, in_list, task_url
from tests.test_row_rights import statements

# The world of tests/test_row_html.py, on its fixed today.
db, world, fixed_today = test_row_html.db, test_row_html.world, test_row_html.fixed_today


def conference(name: str) -> Any:
    """A task's pane on a direct load, in the Conference's list."""
    return lambda w: f"/t/{w.tasks[name]}?p={w.projects['conference']}"


def open_call(database, w: SimpleNamespace) -> dict[str, Any]:
    """Tom has opened the call on the Conference's list, so its subtask is a row there too."""
    conf = w.projects["conference"]
    with database.write() as conn:
        views.mark(
            conn,
            conf,
            w.people["tom"].id,
            views.EXPANDED,
            w.tasks["owned"],
            True,
            prune=views.live_tasks(conf),
        )
    return {}


def remark(database, w: SimpleNamespace) -> dict[str, Any]:
    """Oz's comment on the call."""
    with database.write() as conn:
        return {"comment": comments.add(conn, w.tasks["owned"], w.people["oz"].id, "Agreed")}


def pickers(database, w: SimpleNamespace) -> dict[str, Any]:
    """A person column and a team column on the Conference."""
    with database.write() as conn:
        made = {
            kind: fields.create(conn, name=kind.title(), type=kind, created_by=w.people["owen"].id)
            for kind in ("person", "team")
        }
        for field in made.values():
            fields.add_column(conn, w.projects["conference"], field)
    return made


def pick(kind: str) -> Any:
    return lambda browser, w, made: browser.get(
        f"/t/{w.tasks['owned']}/fields/{made[kind]}/pick?where=pane", headers={"hx-request": "true"}
    )


# Each case, and the statements the rule ran for it when the templates asked as they rendered.
CEILINGS = (
    # The pane inside its list, loaded and redrawn: a task with no subtasks, which the list
    # settles too, and one whose subtask is a row on the list.
    (Case("page-no-subtasks.ted", full_get(conference("stray"))), 18),
    (
        Case(
            "redraw-no-subtasks.ted",
            htmx_post(
                task_url("stray"), lambda w: in_list(w, title="Book the hall!"), pane_open="stray"
            ),
        ),
        19,
    ),
    (Case("page-subtasks-listed.tom", full_get(conference("owned")), prepare=open_call), 16),
    (
        Case(
            "redraw-subtasks-listed.tom",
            htmx_post(
                task_url("owned"), lambda w: in_list(w, title="Draft the call!"), pane_open="owned"
            ),
            prepare=open_call,
        ),
        17,
    ),
    # A subtask's pane, which offers no homes; a comment's editor, which offers nothing; the
    # person and team pickers, which edit no column.
    (Case("pane-subtask.asa", htmx_get(task_url("child"))), 9),
    (
        Case(
            "comment-editor.ada",
            lambda browser, w, made: browser.get(
                f"/c/{made['comment']}/edit", headers={"hx-request": "true"}
            ),
            prepare=remark,
        ),
        2,
    ),
    (Case("picker-person.tom", pick("person"), prepare=pickers), 1),
    (Case("picker-team.tom", pick("team"), prepare=pickers), 1),
)


@pytest.mark.parametrize(
    ("case", "ceiling"), [pytest.param(case, most, id=case.name) for case, most in CEILINGS]
)
def test_a_surface_spends_no_more_on_the_rule_than_its_templates_did(
    client,
    browser,
    db,
    world,
    monkeypatch,
    record_property,
    case,
    ceiling,
):
    made = case.prepare(db, world) if case.prepare else {}
    sign_in(browser, case.viewer)
    with statements(db, monkeypatch) as seen:
        response = case.run(browser, world, made)
    assert response.status_code == 200, response.text
    spent = sum(s.rights for s in seen)
    record_property("rights", spent)
    assert 1 <= spent <= ceiling, spent
