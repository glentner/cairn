"""A milestone's progress: how many of the blockers its viewer sees are done, out of how many,
on its row in every list and in its pane's "Blocked by" heading, in place of the blocked mark,
read from the one count a page settles with its rights. Hidden and trashed blockers never
count, done or not. Completing a milestone asks first while open blockers remain, as for any
task; after any change, the list shows what a reload shows."""

from __future__ import annotations

import json
import re
from types import SimpleNamespace

import pytest

from cairn.db import dependencies, tasks
from tests import test_editing
from tests.test_dependencies import wait
from tests.test_dependency_marks import control, mark, question
from tests.test_milestone_rows import pane, row
from tests.test_projects import HTMX, make_project, make_task, on_list, sign_in
from tests.test_redraw import htmx_load, split_answer, unmarked

people = test_editing.people
world = test_editing.world


@pytest.fixture
def db(client):
    return client.app.state.db


@pytest.fixture
def gate(db, people, world):
    """ "Draft the call" (the committee's, so Bo's) is a milestone. It waits on "Book the hall"
    (open) and a done task, both seen; on an open and a done task in Ada's private project;
    and on an open and a done task in the trash. "Plain", an ordinary task beside it, waits on
    exactly the same six."""
    ada, *_ = people
    w = world
    private = make_project(db, ada, "Chairs only", "private")
    plain = make_task(db, ada, w.conference, "Plain", w.program)
    done = make_task(db, ada, w.conference, "Booked the caterer")
    hidden = make_task(db, ada, private, "Pick the hotel")
    hidden_done = make_task(db, ada, private, "Paid the deposit")
    binned = make_task(db, ada, w.conference, "Old banner")
    binned_done = make_task(db, ada, w.conference, "Old poster")
    with db.write() as conn:
        tasks.update(conn, w.owned, {"milestone": True})
        for finished in (done, hidden_done, binned_done):
            tasks.set_done(conn, finished, True)
        for gone in (binned, binned_done):
            tasks.trash(conn, gone)
    blockers = (w.stray, done, hidden, hidden_done, binned, binned_done)
    for waiting in (w.owned, plain):
        for blocker in blockers:
            wait(db, waiting, blocker)
    return SimpleNamespace(
        plain=plain, done=done, hidden=hidden, hidden_done=hidden_done, private=private
    )


def progress(html: str) -> tuple[str, str, str] | None:
    """A row's count: (text, name, title), or None when it has none."""
    found = re.search(
        r'<span class="task-row__progress" role="img" aria-label="([^"]*)" title="([^"]*)">'
        r"([^<]*)</span>",
        html,
    )
    return (found[3], found[1], found[2]) if found else None


def heading(html: str, task_id: int) -> str:
    """The pane's "Blocked by" heading, whole, asserted present and the task's."""
    assert f'data-task-id="{task_id}"' in html
    found = re.search(r'<h3 class="detail__label">Blocked by.*?</h3>', html, re.S)
    assert found, "no Blocked by"
    return found[0]


def heading_count(html: str, task_id: int) -> tuple[str, str] | None:
    found = re.search(
        r'<span class="faint" role="img" aria-label="([^"]*)" title="[^"]*">· ([^<]*)</span>',
        heading(html, task_id),
    )
    return (found[2], found[1]) if found else None


def lists(people, world) -> dict[str, str]:
    _ada, _bo, cy, _di = people
    return {
        "project": f"/p/{world.conference}",
        "team": f"/teams/{world.committee}",
        "person": f"/people/{cy.id}",
        "mine": "/",
    }


# The count ------------------------------------------------------------------------------------


def test_the_count_is_of_what_the_viewer_sees(db, people, world, gate, browser):
    """Bo sees the hall (open) and the caterer (done): 1 of 2, on every list, never the mark.
    Plain, waiting on the same six, carries the mark and no count. Ada sees Chairs only too."""
    _ada, _bo, cy, _di = people
    w = world
    with db.write() as conn:
        tasks.update(conn, w.owned, {"assignee_id": cy.id})
    sign_in(browser, "bo")
    for kind, url in lists(people, w).items():
        html = row(browser.get(url, headers=HTMX).text, w.owned)
        assert progress(html) == ("1/2", "1 of 2 done", "1 of 2 done"), kind
        assert mark(html) is None, kind
    listed = browser.get(f"/p/{w.conference}", headers=HTMX).text
    assert mark(row(listed, gate.plain)) == "Blocked by 1 open task"
    assert progress(row(listed, gate.plain)) is None
    assert heading_count(pane(browser, w.owned), w.owned) == ("1/2", "1 of 2 done")
    assert heading_count(pane(browser, gate.plain), gate.plain) is None

    sign_in(browser, "ada")
    listed = browser.get(f"/p/{w.conference}", headers=HTMX).text
    assert progress(row(listed, w.owned)) == ("2/4", "2 of 4 done", "2 of 4 done")
    assert heading_count(pane(browser, w.owned), w.owned) == ("2/4", "2 of 4 done")


def test_no_count_without_a_blocker_seen(db, people, world, browser):
    """A milestone whose only blockers are hidden or trashed shows no count, nor a heading
    count; with none at all, nothing either."""
    ada, *_ = people
    w = world
    private = make_project(db, ada, "Chairs only", "private")
    hidden = make_task(db, ada, private, "Pick the hotel")
    binned = make_task(db, ada, w.conference, "Old banner")
    with db.write() as conn:
        tasks.update(conn, w.owned, {"milestone": True})
        tasks.update(conn, w.stray, {"milestone": True})
        tasks.trash(conn, binned)
    wait(db, w.owned, hidden)
    wait(db, w.owned, binned)
    sign_in(browser, "bo")
    listed = browser.get(f"/p/{w.conference}", headers=HTMX).text
    for task_id in (w.owned, w.stray):
        assert progress(row(listed, task_id)) is None, task_id
        assert mark(row(listed, task_id)) is None, task_id
    assert heading_count(pane(browser, w.owned), w.owned) is None


def test_a_done_milestone_keeps_its_count_and_unmarking_brings_the_mark(
    db, people, world, gate, browser
):
    w = world
    sign_in(browser, "bo")
    with db.write() as conn:
        tasks.set_done(conn, w.owned, True)
    listed = browser.get(f"/p/{w.conference}?completed=true", headers=HTMX).text
    assert progress(row(listed, w.owned)) == ("1/2", "1 of 2 done", "1 of 2 done")
    with db.write() as conn:
        tasks.set_done(conn, w.owned, False)
    assert browser.post(f"/t/{w.owned}", {"milestone": "0"}, htmx=True).is_success
    listed = browser.get(f"/p/{w.conference}", headers=HTMX).text
    assert progress(row(listed, w.owned)) is None
    assert mark(row(listed, w.owned)) == "Blocked by 1 open task"
    assert heading_count(pane(browser, w.owned), w.owned) is None


def test_all_done_reads_full(db, people, world, gate, browser):
    w = world
    with db.write() as conn:
        tasks.set_done(conn, w.stray, True)
    sign_in(browser, "bo")
    listed = browser.get(f"/p/{w.conference}", headers=HTMX).text
    assert progress(row(listed, w.owned)) == ("2/2", "2 of 2 done", "2 of 2 done")
    assert mark(row(listed, gate.plain)) is None


# Completing asks first ---------------------------------------------------------------------------


ASK_ONE = "1 open task still blocks this one. Complete it anyway?"


def test_completing_asks_while_a_seen_blocker_is_open(db, people, world, gate, browser):
    """At 1 of 2 the diamond and the pane's pill ask; at 2 of 2 neither does; with the only
    open blocker hidden from Bo, neither does for him."""
    w = world
    sign_in(browser, "bo")
    complete = f"/t/{w.owned}/complete"

    def asked() -> tuple[str | None, str | None]:
        listed = browser.get(f"/p/{w.conference}", headers=HTMX).text
        return question(control(row(listed, w.owned), complete)), question(
            control(pane(browser, w.owned), complete)
        )

    assert asked() == (ASK_ONE, ASK_ONE)
    with db.write() as conn:
        tasks.set_done(conn, w.stray, True)
    assert asked() == (None, None)
    # Only the hidden one open: Bo isn't asked (Ada would be).
    with db.write() as conn:
        tasks.set_done(conn, gate.hidden_done, False)
    assert asked() == (None, None)
    sign_in(browser, "ada")
    assert asked() == ("2 open tasks still block this one. Complete it anyway?",) * 2


# After a change ---------------------------------------------------------------------------------


def test_a_blocker_completed_elsewhere_moves_the_count(db, people, world, browser):
    """A blocker in another project, completed from its own pane opened over the milestone's
    list: the answer's list carries the new count, as a fresh load draws it."""
    ada, *_ = people
    w = world
    elsewhere = make_project(db, ada, "Garden")
    far = make_task(db, ada, elsewhere, "Rent chairs")
    with db.write() as conn:
        tasks.update(conn, w.owned, {"milestone": True})
    wait(db, w.owned, far)
    wait(db, w.owned, w.stray)
    sign_in(browser, "ada")
    listed = f"/p/{w.conference}"
    before = browser.get(listed, headers=HTMX).text
    assert progress(row(before, w.owned))[0] == "0/2"
    answer = browser.post(
        f"/t/{far}/complete",
        {"done": "1", "p": str(elsewhere)},
        htmx=True,
        headers=on_list(listed, f"/t/{far}"),
    )
    assert answer.status_code == 200, answer.text
    _title, view, _side = split_answer(answer.text)
    assert progress(row(view, w.owned))[0] == "1/2"
    fresh, _fresh_pane = htmx_load(browser, listed, f"/t/{far}")
    assert unmarked(view, far, far) == unmarked(fresh, far, far)


# The statement ----------------------------------------------------------------------------------


def test_the_count_reads_by_index_and_sorts_nothing(db, people, world, gate):
    """The count runs for every page of rows, so its plan scans nothing but the ids it is
    given and builds no temporary B-tree to group or order them."""
    _, bo, *_ = people
    ids = [r["id"] for r in db.read.execute("SELECT id FROM task")]
    params = {"me": bo.id, "ids": json.dumps(ids * 10)}
    query = f"EXPLAIN QUERY PLAN {dependencies._BLOCKERS}"
    plan = [r["detail"] for r in db.read.execute(query, params)]
    scans = re.findall(r"\bSCAN (?!CONSTANT ROW)(?:TABLE )?(\w+)", "\n".join(plan))
    assert plan and set(scans) <= {"json_each"}, "\n".join(plan)
    assert not [step for step in plan if "TEMP B-TREE" in step], "\n".join(plan)
    # Ids asked twice count once.
    found = dependencies.blockers(db.read, bo.id, [world.owned, world.owned])
    assert (found[world.owned].done, found[world.owned].total) == (1, 2)
