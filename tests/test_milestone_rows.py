"""Milestones drawn: a milestone's tick is a diamond, wherever its own tick is drawn (its row in
every list, its line in a parent's pane, its pane's complete pill), open or done, a control for
whoever may change it and a still mark for everyone else, named as a milestone. Its pane lets
them mark and unmark it; others read "Yes" or "No".

Every diamond is found inside the element that draws it (a row's task column, a subtask line,
the pill), never by searching the page: the pane rides along with a list and carries the
class too."""

from __future__ import annotations

import re
from types import SimpleNamespace

import pytest

from cairn.db import tasks, views
from tests import test_editing
from tests.test_dependencies import wait
from tests.test_projects import HTMX, make_project, make_task, on_list, sign_in

people = test_editing.people
world = test_editing.world


@pytest.fixture
def db(client):
    return client.app.state.db


@pytest.fixture
def marks(db, people, world):
    """ "Draft the call" (the committee's, Bo's team) is a milestone, assigned to Cy so it shows
    on her page too; it waits on "Book the hall". "Ask the dean", a subtask of the hall, is a
    milestone, and Bo and Ada opened the hall in the Conference's list. Di sees it all and may
    change none of it."""
    ada, bo, cy, _di = people
    w = world
    with db.write() as conn:
        tasks.update(conn, w.owned, {"milestone": True, "assignee_id": cy.id})
        kid = tasks.create(conn, title="Ask the dean", created_by=ada.id, parent_id=w.stray)
        tasks.update(conn, kid, {"milestone": True})
        for person in (ada, bo):
            views.set_own(conn, w.conference, person.id, "expanded", [w.stray])
    wait(db, w.owned, w.stray)
    return SimpleNamespace(kid=kid)


def element(html: str, at: int) -> str:
    """The whole element whose opening tag starts at `at`, by counting its tag name."""
    name = re.match(r"<([a-z]+)", html[at:])[1]
    depth = 0
    for tag in re.finditer(rf"<(/?){name}\b[^>]*>", html[at:]):
        depth += -1 if tag[1] else 1
        if depth == 0:
            return html[at : at + tag.end()]
    raise AssertionError(f"<{name}> at {at} never closes")


def row(html: str, task_id: int) -> str:
    """A task's row in a list, asserted present."""
    found = re.search(rf'<div class="task-row[^"]*"\s+id="task-{task_id}"', html)
    assert found, f"no row for task {task_id}"
    return element(html, found.start())


def row_tick(html: str, task_id: int) -> str:
    """The opening tag of the tick in a row's task column (`#task-<id> .list__task`)."""
    whole = row(html, task_id)
    column = element(whole, whole.index('<span class="list__task">'))
    return re.search(r'<(?:button|span) class="tick[^"]*"[^>]*>', column, re.S)[0]


def line_tick(html: str, task_id: int) -> str:
    """The opening tag of a subtask line's tick in a parent's pane."""
    at = re.search(rf'<li class="subtask[^"]*" id="subtask-{task_id}"', html)
    assert at, f"no subtask line for task {task_id}"
    return re.search(r'<(?:button|span) class="tick[^"]*"[^>]*>', element(html, at.start()))[0]


def pill(html: str, task_id: int) -> str:
    """The pane's complete pill, whole."""
    at = re.search(rf'<(?:button|span) class="done-btn[^"]*"\s+id="detail-done-{task_id}"', html)
    assert at, f"no pill for task {task_id}"
    return element(html, at.start())


def diamond(tag: str) -> bool:
    return bool(re.search(r'class="tick\b[^"]*\btick--milestone\b', tag))


def name(tag: str) -> str:
    return re.search(r'aria-label="([^"]*)"', tag)[1]


def pane(browser, task_id: int) -> str:
    answer = browser.get(f"/t/{task_id}", headers=HTMX)
    assert answer.status_code == 200, answer.text
    return answer.text


# The diamond in every list ------------------------------------------------------------------


def lists(people, world) -> dict[str, str]:
    _ada, _bo, cy, _di = people
    return {
        "project": f"/p/{world.conference}",
        "team": f"/teams/{world.committee}",
        "person": f"/people/{cy.id}",
        "mine": "/",
    }


def test_a_milestone_row_has_a_diamond_in_every_list(db, people, world, marks, browser):
    """Bo, on the committee, may change "Draft the call": a diamond he can press, named as a
    milestone, on every list that draws its row. "Book the hall" beside it stays round."""
    w = world
    sign_in(browser, "bo")
    for kind, url in lists(people, w).items():
        if kind == "mine":
            continue  # below: Bo's My Tasks holds his team's task, not Cy's page
        html = browser.get(url, headers=HTMX).text
        tick = row_tick(html, w.owned)
        assert tick.startswith("<button") and diamond(tick), kind
        assert name(tick) == "Mark milestone complete", kind
    mine = browser.get("/", headers=HTMX).text
    assert diamond(row_tick(mine, w.owned)) and name(row_tick(mine, w.owned)).startswith("Mark")
    listed = browser.get(f"/p/{w.conference}", headers=HTMX).text
    assert not diamond(row_tick(listed, w.stray))
    assert name(row_tick(listed, w.stray)) == "Not completed"  # no one's: still, for Bo


def test_a_milestone_subtask_row_has_one_too(db, people, world, marks, browser):
    """The dean's subtask row, under the hall Ada and Bo opened: Ada (an admin) can press it,
    Bo (not the hall's) sees it still."""
    w = world
    sign_in(browser, "ada")
    tick = row_tick(browser.get(f"/p/{w.conference}", headers=HTMX).text, marks.kid)
    assert tick.startswith("<button") and diamond(tick)
    sign_in(browser, "bo")
    tick = row_tick(browser.get(f"/p/{w.conference}", headers=HTMX).text, marks.kid)
    assert tick.startswith("<span") and "tick--still" in tick and diamond(tick)
    assert name(tick) == "Milestone, not completed"


def test_a_mixed_list_gives_each_diamond_its_projects_colour(db, people, world, marks, browser):
    """On Cy's page and Cy's own list, "Draft the call" (the Conference's, mint) and "Launch the
    site" (Outreach's, lavender) each carry their own project's colour class on the tick; a
    task's tick carries none. In a project's list the page's own class colours it, so the
    tick carries none there either."""
    ada, _bo, cy, _di = people
    w = world
    outreach = make_project(db, ada, "Outreach", colour="lavender")
    launch = make_task(db, ada, outreach, "Launch the site")
    plain = make_task(db, ada, outreach, "Print the flyers")
    with db.write() as conn:
        tasks.update(conn, launch, {"milestone": True, "assignee_id": cy.id})
        tasks.update(conn, plain, {"assignee_id": cy.id})
    sign_in(browser, "cy")
    for url in (f"/people/{cy.id}", "/"):
        html = browser.get(url, headers=HTMX).text
        assert re.search(r'class="tick\b[^"]*\bc-mint\b', row_tick(html, w.owned)), url
        assert re.search(r'class="tick\b[^"]*\bc-lavender\b', row_tick(html, launch)), url
        assert " c-" not in row_tick(html, plain), url
    listed = browser.get(f"/p/{w.conference}", headers=HTMX).text
    assert " c-" not in row_tick(listed, w.owned)


def test_a_viewer_sees_a_still_diamond(db, people, world, marks, browser):
    w = world
    sign_in(browser, "di")
    for kind, url in lists(people, w).items():
        if kind == "mine":
            continue  # Di's own list holds nothing of the committee's
        tick = row_tick(browser.get(url, headers=HTMX).text, w.owned)
        assert tick.startswith("<span") and "tick--still" in tick and diamond(tick), kind
        assert name(tick) == "Milestone, not completed", kind


def test_a_done_milestone_keeps_its_diamond(db, people, world, marks, browser):
    w = world
    with db.write() as conn:
        tasks.set_done(conn, w.owned, True)
    url = f"/p/{w.conference}?completed=true"
    sign_in(browser, "bo")
    tick = row_tick(browser.get(url, headers=HTMX).text, w.owned)
    assert diamond(tick) and "is-checked" in tick and name(tick) == "Mark milestone incomplete"
    sign_in(browser, "di")
    tick = row_tick(browser.get(url, headers=HTMX).text, w.owned)
    assert diamond(tick) and "is-checked" in tick and name(tick) == "Milestone, completed"


# The pane ---------------------------------------------------------------------------------------


def test_the_pill_and_the_subtask_line(db, people, world, marks, browser):
    w = world
    sign_in(browser, "bo")
    got = pill(pane(browser, w.owned), w.owned)
    assert got.startswith("<button") and diamond(got)
    assert '<span class="sr-only"> (milestone)</span>' in got
    sign_in(browser, "di")
    got = pill(pane(browser, w.owned), w.owned)
    assert got.startswith("<span") and "done-btn--still" in got and diamond(got)
    assert '<span class="sr-only"> (milestone)</span>' in got
    # The hall is no milestone: a round pill, nothing said.
    plain = pill(pane(browser, w.stray), w.stray)
    assert not diamond(plain) and "(milestone)" not in plain
    # The hall's pane draws the dean's line with a diamond.
    sign_in(browser, "ada")
    tick = line_tick(pane(browser, w.stray), marks.kid)
    assert tick.startswith("<button") and diamond(tick) and name(tick) == "Mark milestone complete"


def test_a_dependency_entry_stays_round(db, people, world, marks, browser):
    """The hall's pane names the call, a milestone, in its Blocking list: an entry names a
    task without drawing its row."""
    w = world
    sign_in(browser, "bo")
    html = pane(browser, w.stray)
    entries = re.search(rf'<ul class="deps" id="blocking-{w.stray}">(.*?)</ul>', html, re.S)[1]
    assert "Draft the call" in entries
    assert "tick--milestone" not in entries


def radios(html: str, task_id: int) -> dict[str, bool] | None:
    """The pane's Milestone radios, {value: checked}, or None when it draws none."""
    found = re.findall(
        rf'<input type="radio" name="milestone" value="([01])"([^>]*)hx-post="/t/{task_id}"', html
    )
    return {value: " checked" in rest for value, rest in found} or None


def test_the_pane_offers_the_mark_to_who_may_change_it(db, people, world, marks, browser):
    w = world
    for person in ("bo", "cy"):  # the committee, and the assignee
        sign_in(browser, person)
        assert radios(pane(browser, w.owned), w.owned) == {"0": False, "1": True}, person
        assert radios(pane(browser, w.stray), w.stray) is None, person  # no one's
    sign_in(browser, "ada")
    assert radios(pane(browser, w.stray), w.stray) == {"0": True, "1": False}
    sign_in(browser, "di")
    for task_id, said in ((w.owned, "Yes"), (w.stray, "No")):
        html = pane(browser, task_id)
        assert radios(html, task_id) is None
        assert re.search(rf'<span id="milestone-{task_id}">{said}</span>', html), said


def test_the_mark_answers_with_the_page_drawn_anew(db, people, world, marks, browser):
    """Marking from the pane answers with the list and the pane as a load draws them: the
    diamond on the row and the pill, the radios checked as stored."""
    w = world
    sign_in(browser, "ada")
    answer = browser.post(
        f"/t/{w.stray}",
        {"milestone": "1", "p": str(w.conference)},
        htmx=True,
        headers=on_list(f"/p/{w.conference}", f"/t/{w.stray}"),
    )
    assert answer.status_code == 200, answer.text
    assert diamond(row_tick(answer.text, w.stray))
    assert diamond(pill(answer.text, w.stray))
    assert radios(answer.text, w.stray) == {"0": False, "1": True}


# Completing -------------------------------------------------------------------------------------


def test_a_blocker_never_completes_or_reopens_a_milestone(db, people, world, marks, browser):
    w = world
    sign_in(browser, "ada")
    for done in ("1", "0"):
        assert browser.post(f"/t/{w.stray}/complete", {"done": done}, htmx=True).is_success
        assert tasks.get(db.read, w.owned)["completed_at"] is None, done
    with db.write() as conn:
        tasks.set_done(conn, w.owned, True)
    stamp = tasks.get(db.read, w.owned)["completed_at"]
    for done in ("1", "0"):
        assert browser.post(f"/t/{w.stray}/complete", {"done": done}, htmx=True).is_success
        assert tasks.get(db.read, w.owned)["completed_at"] == stamp, done
