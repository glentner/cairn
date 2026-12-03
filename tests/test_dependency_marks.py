"""A row's blocked mark and a complete control's question, from one count settled with the
page's rights: an open task with an open blocker the viewer sees carries a quiet mark in every
list, and every web control that would complete it asks first, saying how many still block
it. After any change to either task, the list shows what a reload shows."""

from __future__ import annotations

import html as markup
import re
from types import SimpleNamespace

import pytest

from cairn.db import tasks, views
from tests import test_editing
from tests.test_dependencies import wait
from tests.test_projects import HTMX, make_project, make_task, on_list, sign_in
from tests.test_redraw import htmx_load, split_answer, unmarked
from tests.test_row_html import normalise

people = test_editing.people
world = test_editing.world


@pytest.fixture
def db(client):
    return client.app.state.db


@pytest.fixture
def lists(db, people, world):
    """Bo's committee owns "Draft the call", which Cy is assigned. Draft waits on Book (open)
    and Print (open), on a done task, a trashed one and one in Ada's private project. "Ask the
    dean", a subtask of Book that Bo opened in the Conference's list, waits on Print."""
    ada, bo, cy, _di = people
    w = world
    third = make_task(db, ada, w.conference, "Print the programme", w.program)
    done = make_task(db, ada, w.conference, "Booked the caterer")
    binned = make_task(db, ada, w.conference, "Old banner")
    private = make_project(db, ada, "Chairs only", "private")
    hidden = make_task(db, ada, private, "Pick the hotel")
    with db.write() as conn:
        tasks.set_done(conn, done, True)
        tasks.trash(conn, binned)
        tasks.update(conn, w.owned, {"assignee_id": cy.id})
        kid = tasks.create(conn, title="Ask the dean", created_by=ada.id, parent_id=w.stray)
        views.set_own(conn, w.conference, bo.id, "expanded", [w.stray])
    for blocker in (w.stray, third, done, binned, hidden):
        wait(db, w.owned, blocker)
    wait(db, kid, third)
    return SimpleNamespace(third=third, done=done, binned=binned, hidden=hidden, kid=kid)


def row(html: str, task_id: int) -> str:
    """One task's row in a list, up to the next row."""
    start = html.index(f'id="task-{task_id}"')
    found = re.search(r'id="task-\d+"', html[start + 1 :])
    return html[start : start + 1 + found.start()] if found else html[start:]


def mark(html: str) -> str | None:
    """A row's blocked mark's accessible name, or None when it has none."""
    found = re.search(r'<span class="task-row__blocked" role="img" aria-label="([^"]*)"', html)
    return found[1] if found else None


def question(tag: str) -> str | None:
    found = re.search(r'hx-confirm="([^"]*)"', tag)
    return markup.unescape(found[1]) if found else None


def control(html: str, url: str) -> str:
    """The opening tag of the control that posts to `url`."""
    return re.search(rf'<button[^>]*hx-post="{re.escape(url)}"[^>]*>', html, re.S)[0]


TWO = "Blocked by 2 open tasks"
ASK_TWO = "2 open tasks still block this one. Complete it anyway?"


# The mark ---------------------------------------------------------------------------------------


def test_the_mark_is_on_every_list_that_draws_the_row(db, people, world, lists, browser):
    """Bo sees two open blockers of Draft (Book and Print): the done one, the trashed one and
    the hidden one don't count. The mark is on Draft's row in the Conference's list, the
    committee's page, Cy's page and Bo's My Tasks; on the dean's subtask row, one."""
    _ada, _bo, cy, _di = people
    w = world
    sign_in(browser, "bo")
    pages = {
        "project": f"/p/{w.conference}",
        "team": f"/teams/{w.committee}",
        "person": f"/people/{cy.id}",
        "mine": "/",
    }
    for name, url in pages.items():
        html = browser.get(url, headers=HTMX).text
        assert mark(row(html, w.owned)) == TWO, name
        assert 'title="Blocked by 2 open tasks"' in row(html, w.owned), name
    listed = browser.get(pages["project"], headers=HTMX).text
    assert mark(row(listed, lists.kid)) == "Blocked by 1 open task"
    for quiet in (w.stray, lists.third):
        assert mark(row(listed, quiet)) is None, quiet

    # Ada sees the hidden one too.
    sign_in(browser, "ada")
    assert mark(row(browser.get(pages["project"], headers=HTMX).text, w.owned)) == (
        "Blocked by 3 open tasks"
    )

    # Its blockers done, or itself done: no mark.
    sign_in(browser, "bo")
    with db.write() as conn:
        tasks.set_done(conn, w.stray, True)
        tasks.set_done(conn, lists.third, True)
    assert mark(row(browser.get(pages["team"], headers=HTMX).text, w.owned)) is None
    with db.write() as conn:
        tasks.set_done(conn, w.stray, False)
        tasks.set_done(conn, w.owned, True)
    completed = browser.get(f"{pages['project']}?completed=1", headers=HTMX).text
    assert mark(row(completed, w.owned)) is None


# The question -------------------------------------------------------------------------------


def test_every_control_that_completes_asks_first(db, people, world, lists, browser):
    w = world
    sign_in(browser, "bo")
    listed = browser.get(f"/p/{w.conference}", headers=HTMX).text
    tick = control(row(listed, w.owned), f"/t/{w.owned}/complete")
    assert question(tick) == ASK_TWO and 'data-confirm-label="Complete anyway"' in tick
    mine = browser.get("/", headers=HTMX).text
    assert question(control(row(mine, w.owned), f"/t/{w.owned}/complete")) == ASK_TWO

    pane = browser.get(f"/t/{w.owned}", headers=HTMX).text
    assert question(control(pane, f"/t/{w.owned}/complete")) == ASK_TWO  # its button

    # A subtask's line in its parent's pane (Ada may change the dean's task).
    sign_in(browser, "ada")
    parent = browser.get(f"/t/{w.stray}", headers=HTMX).text
    assert question(control(parent, f"/t/{lists.kid}/complete")) == (
        "1 open task still blocks this one. Complete it anyway?"
    )
    assert question(control(parent, f"/t/{w.stray}/complete")) is None  # nothing blocks it

    # Reopening never asks.
    with db.write() as conn:
        tasks.set_done(conn, w.owned, True)
    pane = browser.get(f"/t/{w.owned}", headers=HTMX).text
    assert question(control(pane, f"/t/{w.owned}/complete")) is None
    completed = browser.get(f"/p/{w.conference}?completed=1", headers=HTMX).text
    assert question(control(row(completed, w.owned), f"/t/{w.owned}/complete")) is None


def test_putting_back_a_completion_asks_too(db, people, world, lists, browser):
    """Ada completed Draft and reopened it: the reopening's Restore would complete it, so it
    asks; the completion's Restore would reopen it, so it doesn't."""
    w = world
    sign_in(browser, "ada")
    for done in ("1", "0"):
        browser.post(f"/t/{w.owned}/complete", {"done": done}, htmx=True)
    pane = browser.get(f"/t/{w.owned}", headers=HTMX).text
    lines = re.findall(r'<li class="history__line">.*?</li>', pane, re.S)
    reopened = next(line for line in lines if "reopened it" in line)
    completed = next(line for line in lines if "completed it" in line)
    assert question(reopened) == "3 open tasks still block this one. Complete it anyway?"
    assert question(completed) is None


def test_a_task_in_the_trash_asks_nothing(db, people, world, lists, browser):
    w = world
    with db.write() as conn:
        tasks.trash(conn, w.owned)
    sign_in(browser, "ada")
    pane = browser.get(f"/t/{w.owned}", headers=HTMX).text
    assert "hx-confirm" not in pane.split('<details class="history"')[0]


# After a change -------------------------------------------------------------------------------


def test_the_list_after_a_change_to_either_task_is_what_a_reload_draws(
    db, people, world, lists, browser
):
    """Each of the six changes, made to the blocker (Book) and to the waiting task (Draft),
    answers with the Conference's list as a fresh load draws it, marks and questions too."""
    w = world
    sign_in(browser, "ada")
    conference = f"/p/{w.conference}"
    headers = on_list(conference)
    for task, other in ((w.stray, w.owned), (w.owned, w.stray)):
        blocked, blocker = (other, task) if task == w.stray else (task, other)
        changes = (
            (f"/t/{blocked}/blockers/{blocker}/remove", {}),
            (f"/t/{blocked}/blockers", {"blocker": str(blocker)}),
            (f"/t/{task}/complete", {"done": "1"}),
            (f"/t/{task}/complete", {"done": "0"}),
            (f"/t/{task}/trash", {}),
            (f"/t/{task}/restore", {}),
        )
        for url, body in changes:
            answer = browser.post(url, body, htmx=True, headers=headers)
            assert answer.status_code == 200, (url, answer.text)
            _, view, _ = split_answer(answer.text)
            loaded, _ = htmx_load(browser, conference, None)
            assert normalise(unmarked(view, task, None)) == normalise(loaded), url
    # The walk ended where it began: Draft waits on Book again, and on Print.
    assert mark(row(browser.get(conference, headers=HTMX).text, w.owned)) == (
        "Blocked by 3 open tasks"
    )
