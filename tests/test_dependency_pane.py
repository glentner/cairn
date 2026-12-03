"""What a task waits on, in its pane: "Blocked by" and "Blocking", an editor's add and remove
controls (the same door as `/api/v1`), the page redrawn after each change, a refused loop as a
toast, and the history's lines, shown only to whoever sees both tasks."""

from __future__ import annotations

import re
from types import SimpleNamespace

import pytest

from cairn.db import activity, tasks
from tests import test_editing
from tests.test_dependencies import WAITS_ON, wait
from tests.test_editing import snapshot
from tests.test_projects import HTMX, make_editor, make_project, make_task, on_list, sign_in
from tests.test_redraw import htmx_load, split_answer, unmarked
from tests.test_row_html import normalise

people = test_editing.people
world = test_editing.world


@pytest.fixture
def db(client):
    return client.app.state.db


@pytest.fixture
def more(db, people, world):
    """A third task in Conference; Ada's private project and a task only there; a task in the
    trash; Cy listed as one of Conference's editors (who can't see the private project)."""
    ada, _bo, cy, _di = people
    private = make_project(db, ada, "Chairs only", "private")
    make_editor(db, world.conference, cy)
    binned = make_task(db, ada, world.conference, "Old banner")
    with db.write() as conn:
        tasks.trash(conn, binned)
    return SimpleNamespace(
        third=make_task(db, ada, world.conference, "Print the programme", world.program),
        private=private,
        hidden=make_task(db, ada, private, "Pick the hotel"),
        binned=binned,
    )


def pane(browser, task_id: int) -> str:
    answer = browser.get(f"/t/{task_id}", headers=HTMX)
    assert answer.status_code == 200, answer.text
    return answer.text


def listed(html: str, direction: str, task_id: int) -> str | None:
    """One direction's list in a pane (`blocked-by`, `blocking`), or None when it isn't drawn."""
    found = re.search(rf'<ul class="deps" id="{direction}-{task_id}">(.*?)</ul>', html, re.S)
    return found[1] if found else None


def entries(html: str | None) -> list[int]:
    """The tasks a list's entries open, in order."""
    return [int(i) for i in re.findall(r'<a class="subtask__title" href="/t/(\d+)"', html or "")]


ADD = 'hx-get="/t/{}/blockers/choices"'


# The pane --------------------------------------------------------------------------------------


def test_the_pane_lists_both_directions(db, people, world, more, browser):
    """Draft waits on Book and on a task Bo can't see, and on one in the trash; Print waits on
    Draft. Bo may change Draft (his committee's), not Book."""
    w = world
    for blocker in (w.stray, more.hidden, more.binned):
        wait(db, w.owned, blocker)
    wait(db, more.third, w.owned)
    wait(db, w.stray, more.third)
    sign_in(browser, "bo")

    html = pane(browser, w.owned)
    blocked_by, blocking = listed(html, "blocked-by", w.owned), listed(html, "blocking", w.owned)
    assert entries(blocked_by) == [w.stray] and entries(blocking) == [more.third]
    assert "Pick the hotel" not in html and "Old banner" not in html
    assert "Blocked by" in html and "Blocking" in html
    # Each entry: its completion as a still mark (never a control that completes it), and its
    # title opening its pane, as a subtask line does.
    assert 'class="tick tick--still"' in blocked_by and 'role="checkbox"' not in blocked_by
    assert f'hx-get="/t/{w.stray}" hx-target="#pane"' in blocked_by
    # Bo's controls: remove each, and add one; the other direction is read-only.
    assert f'hx-post="/t/{w.owned}/blockers/{w.stray}/remove"' in blocked_by
    assert ADD.format(w.owned) in html and 'hx-sync="this:replace"' in html
    assert "hx-post" not in blocking and 'class="tick tick--still"' in blocking

    # Book, which Bo can't change, reads the same way with no control at all.
    html = pane(browser, w.stray)
    blocked_by, blocking = listed(html, "blocked-by", w.stray), listed(html, "blocking", w.stray)
    assert entries(blocked_by) == [more.third] and entries(blocking) == [w.owned]
    assert f'hx-get="/t/{more.third}" hx-target="#pane"' in blocked_by
    assert "hx-post" not in blocked_by + blocking and ADD.format(w.stray) not in html

    # Completion shows.
    with db.write() as conn:
        tasks.set_done(conn, w.stray, True)
    blocked_by = listed(pane(browser, w.owned), "blocked-by", w.owned)
    assert 'class="tick tick--still is-checked"' in blocked_by


def test_an_empty_direction_takes_no_space(db, people, world, more, browser):
    w = world
    sign_in(browser, "bo")
    html = pane(browser, w.owned)  # Bo may change it: the add control alone
    assert "Blocked by" in html and ADD.format(w.owned) in html
    assert listed(html, "blocked-by", w.owned) is None and "Blocking" not in html
    html = pane(browser, w.stray)  # Bo may not: nothing
    assert "Blocked by" not in html and "Blocking" not in html
    assert ADD.format(w.stray) not in html
    # A task in the trash draws neither direction, even for Ada.
    wait(db, more.binned, w.stray)
    wait(db, w.owned, more.binned)
    sign_in(browser, "ada")
    html = pane(browser, more.binned)
    assert "Blocked by" not in html and "Blocking" not in html and "Book the hall" not in html


# Changing ---------------------------------------------------------------------------------


def test_adding_and_removing_answer_with_the_page(db, people, world, browser):
    w = world
    conference, pane_url = f"/p/{w.conference}", f"/t/{w.owned}"
    sign_in(browser, "bo")
    headers = on_list(conference, pane_url)

    for url, body, want in (
        (f"/t/{w.owned}/blockers", {"blocker": str(w.stray)}, [w.stray]),
        (f"/t/{w.owned}/blockers/{w.stray}/remove", {}, []),
    ):
        answer = browser.post(url, {"p": str(w.conference), **body}, htmx=True, headers=headers)
        assert answer.status_code == 200, answer.text
        assert answer.headers["hx-retarget"] == "#main"
        assert answer.headers["hx-reswap"] == "morph:innerHTML"
        assert answer.headers["cairn-list"] == conference
        assert answer.headers["cairn-pane"] == pane_url
        _, view, drawn = split_answer(answer.text)
        loaded_view, loaded_pane = htmx_load(browser, conference, f"{pane_url}?p={w.conference}")
        assert normalise(unmarked(view, None, w.owned)) == normalise(loaded_view)
        assert normalise(unmarked(drawn, None, w.owned)) == normalise(loaded_pane)
        assert entries(listed(drawn, "blocked-by", w.owned)) == want
        # The add control clears what was typed once a pick is taken, and only then.
        add = re.search(r'<div class="dep-add"[^>]*>', drawn)[0]
        assert "event.detail.successful" in add and "value = ''" in add, add

    rows = db.read.execute(
        "SELECT before, after, via_api FROM activity WHERE field = 'blocked_by' ORDER BY id"
    ).fetchall()
    assert [(r["before"], r["after"], r["via_api"]) for r in rows] == [
        ("null", f'{{"task": {w.stray}}}', 0),
        (f'{{"task": {w.stray}}}', "null", 0),
    ]


def test_a_hidden_trashed_or_missing_end_is_not_found(db, people, world, more, browser):
    """For an editor (Cy) and for someone who can't change the task (Bo, on "Book the hall"):
    404 before any 403, in the path and in the form, adding and removing."""
    w = world
    wait(db, w.stray, more.hidden)
    wait(db, w.stray, more.binned)
    before = snapshot(db)
    for name in ("cy", "bo"):
        sign_in(browser, name)
        for blocked, blocker in (
            (w.stray, more.hidden),
            (more.hidden, w.stray),
            (w.stray, more.binned),
            (more.binned, w.stray),
            (w.stray, 99999),
            (99999, w.stray),
        ):
            added = browser.post(f"/t/{blocked}/blockers", {"blocker": str(blocker)}, htmx=True)
            assert added.status_code == 404, (name, blocked, blocker, added.text)
            removed = browser.post(f"/t/{blocked}/blockers/{blocker}/remove", htmx=True)
            assert removed.status_code == 404, (name, blocked, blocker, removed.text)
    assert snapshot(db) == before
    # Seen and live, Bo is refused by the rule, in its words.
    refused = browser.post(f"/t/{w.stray}/blockers", {"blocker": str(w.owned)}, htmx=True)
    assert refused.status_code == 403 and refused.text == WAITS_ON
    assert snapshot(db) == before


def test_a_refused_loop_is_a_short_toast(db, people, world, browser):
    w = world
    with db.write() as conn:
        tasks.update(conn, w.owned, {"title": "D" * 500})
        tasks.update(conn, w.stray, {"title": "B" * 500})
    wait(db, w.owned, w.stray)
    sign_in(browser, "ada")
    before = snapshot(db)
    answer = browser.post(f"/t/{w.stray}/blockers", {"blocker": str(w.owned)}, htmx=True)
    assert answer.status_code == 400
    assert answer.headers["content-type"].startswith("text/plain")
    assert answer.text == f"“{'D' * 59}…” already waits on “{'B' * 59}…”."
    assert len(answer.text) < 240  # the toast shows nothing longer
    assert "cairn-pane" not in answer.headers  # nothing is redrawn
    nothing = browser.post(f"/t/{w.stray}/blockers", {}, htmx=True)
    assert nothing.status_code == 400 and nothing.text == "Which task?"
    assert snapshot(db) == before


def test_the_choices_are_tasks_it_could_wait_on(db, people, world, more, browser):
    """Nine "Plan" tasks Bo can see, then three that the task already waits on and the task
    itself, made last so that a search ranks them first; one in the trash and one in the private
    project. Bo types "plan": eight choices, none of them the task, its blockers, the trashed one
    or the hidden one."""
    ada = people[0]
    w = world
    others = [make_task(db, ada, w.conference, f"Plan step {n}") for n in range(9)]
    gone = make_task(db, ada, w.conference, "Plan the old banner")
    with db.write() as conn:
        tasks.trash(conn, gone)
    secret = make_task(db, ada, more.private, "Plan the hotel")
    blockers = [make_task(db, ada, w.conference, f"Plan step {n}") for n in range(9, 12)]
    draft = make_task(db, ada, w.conference, "Plan the call")
    for blocker in blockers:
        wait(db, draft, blocker)
    sign_in(browser, "bo")

    answer = browser.get(f"/t/{draft}/blockers/choices?q=plan", headers=HTMX)
    assert answer.status_code == 200, answer.text
    offered = [int(i) for i in re.findall(r'name="blocker" value="(\d+)"', answer.text)]
    assert len(offered) == 8, offered
    assert set(offered) <= set(others), offered
    for left_out in (draft, gone, secret, *blockers):
        assert left_out not in offered
    assert answer.text.count(f'hx-post="/t/{draft}/blockers"') == 8
    assert "Conference" in answer.text  # each choice names a home, so equal titles differ
    assert "hotel" not in answer.text
    # Nothing typed, nothing offered.
    empty = browser.get(f"/t/{w.owned}/blockers/choices?q=", headers=HTMX)
    assert empty.status_code == 200 and 'name="blocker"' not in empty.text


# History ----------------------------------------------------------------------------------


def history_of(html: str) -> str:
    return re.search(r'<details class="history".*?</details>', html, re.S)[0]


def test_the_history_shows_a_change_only_to_who_sees_both_tasks(db, people, world, more, browser):
    w = world
    ada, bo, *_ = people
    with db.write() as conn:
        for blocker, by in ((w.stray, bo), (more.hidden, ada)):
            conn.execute(
                "INSERT INTO dependency (task_id, blocker_id) VALUES (?, ?)", (w.owned, blocker)
            )
            activity.task(
                conn, activity.Actor(by.id), w.owned, "blocked_by", None, {"task": blocker}
            )
        conn.execute(
            "DELETE FROM dependency WHERE task_id = ? AND blocker_id = ?", (w.owned, w.stray)
        )
        activity.task(conn, activity.Actor(bo.id), w.owned, "blocked_by", {"task": w.stray}, None)

    sign_in(browser, "ada")
    seen = history_of(pane(browser, w.owned))
    assert "waits on “Pick the hotel”" in seen
    assert seen.count("waits on “Book the hall”") == 2  # added, then removed
    assert "no longer waits on “Book the hall”" in seen
    assert seen.count('class="history__line"') == 3
    sign_in(browser, "bo")
    seen = history_of(pane(browser, w.owned))
    assert "hotel" not in seen and seen.count('class="history__line"') == 2
    assert "no longer waits on “Book the hall”" in seen
    # Nothing on the blocker's side, and no line here offers a put-back.
    assert "waits on" not in history_of(pane(browser, w.stray))
    sign_in(browser, "ada")
    for line in re.findall(r'<li class="history__line">.*?</li>', pane(browser, w.owned), re.S):
        if "waits on" in line:
            assert "history__restore" not in line, line
