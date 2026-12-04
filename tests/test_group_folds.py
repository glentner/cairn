"""Folds kept on the server, and dragging inside lanes.

Each person's folded sections and lanes are theirs, on every device: the tests post exactly the
tokens the page drew (a section's id, a lane's `data-fold`), then sign in afresh and read the
page's HTML. Dragging is checked through what the page gives the browser's Sortable (each
lane's `data-lane`, who gets `data-sortable-tasks`) and through the move route a drop posts.
Bo edits the board by name; Cy and Di only see it (nothing on it is Di's); Ada owns it.
"""

# The made-up people of tests/test_editing.py are its fixtures, used here by name.
# ruff: noqa: F811

from __future__ import annotations

import json
import re

import pytest

from cairn.db import fields, projects, sections, tasks, views
from tests.test_editing import db, main_part, people  # noqa: F401
from tests.test_group_view import board, choose, lanes_of, listing, sections_of  # noqa: F401
from tests.test_projects import make_project, on_list, sign_in


def fold_url(project: int) -> str:
    return f"/p/{project}/view/fold"


def drawn_folds(page: str) -> tuple[set[str], set[tuple[str, str]]]:
    """The sections drawn folded (by id), and the lanes drawn folded ((section, data-fold));
    each checked to say so to assistive tech too."""
    folded_sections, folded_lanes = set(), set()
    for sid, chunk in sections_of(page):
        head = chunk.split('<div class="section__body"', 1)[0]
        if "is-folded" in chunk.split(">", 1)[0]:
            assert 'aria-expanded="false"' in head
            folded_sections.add(sid)
        else:
            assert 'aria-expanded="false"' not in head
        for lane in re.split(r'(?=<div class="lane[ "])', chunk)[1:]:
            opening = lane.split(">", 1)[0]
            token = re.search(r'data-fold="([^"]+)"', opening)[1]
            toggle = re.search(r'<button class="lane__toggle"[^>]*>', lane)[0]
            if "is-folded" in opening:
                assert 'aria-expanded="false"' in toggle
                folded_lanes.add((sid, token))
            else:
                assert 'aria-expanded="true"' in toggle
    return folded_sections, folded_lanes


def tokens(page: str) -> list[tuple[str, str]]:
    """Every lane's (section, data-fold), as the page drew them."""
    out = []
    for sid, chunk in sections_of(page):
        for lane in re.split(r'(?=<div class="lane[ "])', chunk)[1:]:
            out.append((sid, re.search(r'data-fold="([^"]+)"', lane.split(">", 1)[0])[1]))
    return out


def post_fold(browser, project: int, section: str, lane: str | None, folded: bool):
    data = {"section": section, "folded": "1" if folded else "0"}
    if lane is not None:
        data["lane"] = lane
    return browser.post(fold_url(project), data, htmx=True)


# folds, kept on the server ------------------------------------------------------------------------


@pytest.mark.parametrize("viewer", ["bo", "di"])
def test_folds_follow_the_person_and_no_one_else(db, people, board, browser, viewer):
    """A person folds a section on an ungrouped list, and a section and a lane on a grouped
    one, posting what the page drew; signed in afresh they see each drawn folded, the same
    value's lane in another section stays open, and another person sees nothing folded.
    A view-only person folds the same way."""
    b = board
    program, venue = str(b.where["Program"]), str(b.where["Venue"])
    sign_in(browser, viewer)
    page = listing(browser, b.project)
    assert f'data-section-id="{program}"' in page
    got = post_fold(browser, b.project, program, None, True)
    assert got.status_code == 204, got.text
    stage = f"field:{b.stage}"
    page = choose(browser, b.project, group=stage)
    drawn = tokens(page)
    review = next(
        tok for sid, tok in drawn if sid == venue and tok.endswith(f"/{b.options['Review']}")
    )
    assert (program, review) in drawn  # the same value's lane in Program
    assert post_fold(browser, b.project, venue, review, True).status_code == 204
    assert post_fold(browser, b.project, venue, review, True).status_code == 204  # idempotent

    sign_in(browser, viewer)  # another session
    folded_sections, folded_lanes = drawn_folds(listing(browser, b.project))
    assert folded_sections == {program}
    assert folded_lanes == {(venue, review)}
    choose(browser, b.project, group="none")
    folded_sections, _ = drawn_folds(listing(browser, b.project))
    assert folded_sections == {program}

    sign_in(browser, "cy")
    choose(browser, b.project, group=stage)
    assert drawn_folds(listing(browser, b.project)) == (set(), set())

    sign_in(browser, viewer)
    choose(browser, b.project, group=stage)
    assert post_fold(browser, b.project, venue, review, False).status_code == 204
    assert post_fold(browser, b.project, program, None, False).status_code == 204
    assert drawn_folds(listing(browser, b.project)) == (set(), set())
    user = {"bo": people[1], "di": people[3]}[viewer]
    assert set(views.effective(db.read, b.project, user.id).values) == {"group"}


def test_a_lane_in_the_tasks_in_no_section_folds_too(db, people, board, browser):
    b = board
    sign_in(browser, "bo")
    page = choose(browser, b.project, group="team")
    loose = [tok for sid, tok in tokens(page) if sid == ""]
    assert loose
    assert post_fold(browser, b.project, "", loose[0], True).status_code == 204
    assert drawn_folds(listing(browser, b.project))[1] == {("", loose[0])}


def test_reset_keeps_the_folds(db, people, board, browser):
    """Going back to the project's view drops your sort and grouping, never your folds."""
    b = board
    program = str(b.where["Program"])
    sign_in(browser, "bo")
    choose(browser, b.project, group="team", sort="due")
    assert post_fold(browser, b.project, program, None, True).status_code == 204
    got = browser.post(
        f"/p/{b.project}/view/reset", {}, htmx=True, headers=on_list(f"/p/{b.project}")
    )
    assert got.status_code == 200
    assert drawn_folds(main_part(got.text))[0] == {program}


def test_a_fold_that_isnt_this_lists_is_refused(db, people, board, browser):
    """A section of another project, or of a private one, is a 404 as for any id in a request;
    the tasks in no section fold only by lane; a lane's grouping must be one of the list's and
    its value `none` or digits; `folded` is 1 or 0. Nothing refused is kept."""
    b = board
    ada, _, _, di = people
    other = make_project(db, ada, "Elsewhere")
    private = make_project(db, ada, "Chairs only", "private")
    with db.write() as conn:
        theirs = sections.create(conn, other, "Theirs")
        hidden = sections.create(conn, private, "Hidden")
    sign_in(browser, "di")
    program = str(b.where["Program"])
    for section in (str(theirs), str(hidden), "99999", "x"):
        assert post_fold(browser, b.project, section, None, True).status_code == 404, section
    assert post_fold(browser, b.project, "", None, True).status_code == 400
    for lane in ("team/x", "team/٣", "team/", "team", f"field:{b.tags}/1", "bogus/1", "none/1"):
        got = post_fold(browser, b.project, program, lane, True)
        assert got.status_code == 400, lane
    got = browser.post(fold_url(b.project), {"section": program, "folded": "yes"}, htmx=True)
    assert got.status_code == 400
    assert post_fold(browser, private, str(hidden), None, True).status_code == 404
    assert views.effective(db.read, b.project, di.id).values == {}


def test_folds_are_bounded(db, people, board, browser):
    """A key keeps at most 500 entries, the newest; a lane's value id is kept canonical."""
    b = board
    _, bo, _, _ = people
    program = b.where["Program"]
    old = [f"{program}/team/{n}" for n in range(1, 500)]
    with db.write() as conn:
        views.set_own(conn, b.project, bo.id, "group_folds", old)
    sign_in(browser, "bo")
    assert post_fold(browser, b.project, str(program), "team/0700", True).status_code == 204
    assert post_fold(browser, b.project, str(program), "team/701", True).status_code == 204
    kept = views.effective(db.read, b.project, bo.id).values["group_folds"]
    assert len(kept) == 500
    assert kept[-2:] == [f"{program}/team/700", f"{program}/team/701"]
    assert old[0] not in kept and old[1] in kept


def test_a_fold_write_keeps_only_folds_of_live_sections(db, people, board, browser):
    """Each fold write drops the entries of sections that are no longer the project's (one
    deleted while another tab folded it, say), and keeps the lanes of the tasks in no
    section."""
    b = board
    _, bo, _, _ = people
    program, venue = b.where["Program"], b.where["Venue"]
    with db.write() as conn:
        views.set_own(conn, b.project, bo.id, "section_folds", [program, 424242])
        views.set_own(conn, b.project, bo.id, "group_folds", ["424242/team/1", "none/team/2"])
    sign_in(browser, "bo")
    assert post_fold(browser, b.project, str(venue), None, True).status_code == 204
    assert post_fold(browser, b.project, str(venue), "team/3", True).status_code == 204
    kept = views.effective(db.read, b.project, bo.id).values
    assert kept["section_folds"] == [program, venue]
    assert kept["group_folds"] == ["none/team/2", f"{venue}/team/3"]


def test_deleting_a_section_forgets_its_folds_and_no_other(db, people, browser):
    """Folding sections 9 and 19 (and a lane in each), then deleting 9, leaves 19's folds; a
    new section that gets id 9 again, as SQLite reuses the highest id, draws open."""
    ada, bo, _, _ = people
    project = make_project(db, ada, "Numbers")
    with db.write() as conn:
        made = [sections.create(conn, project, f"S{n}") for n in range(1, 20)]
        projects.add_editor(conn, project, added_by=ada.id, user_id=bo.id)
    assert 9 in made and 19 in made and max(made) == 19
    with db.write() as conn:
        for sid in (9, 19):
            task = tasks.create(conn, title=f"In {sid}", created_by=ada.id, project_id=project)
            tasks.move_to_end(conn, task, project_id=project, section_id=sid)
    sign_in(browser, "bo")
    choose(browser, project, group="assignee")
    for sid in ("9", "19"):
        assert post_fold(browser, project, sid, None, True).status_code == 204
        assert post_fold(browser, project, sid, "assignee/none", True).status_code == 204
    got = browser.post("/s/9/delete", {}, htmx=True)
    assert got.status_code == 200
    stored = views.effective(db.read, project, bo.id).values
    assert stored["section_folds"] == [19]
    assert stored["group_folds"] == ["19/assignee/none"]
    with db.write() as conn:
        for sid in range(10, 20):
            sections.delete(conn, sid)
        again = sections.create(conn, project, "New nine")
    assert again == 9
    folded_sections, folded_lanes = drawn_folds(listing(browser, project))
    assert folded_sections == set() and folded_lanes == set()


def test_deleting_a_section_keeps_the_folds_of_ids_it_begins(db, people, browser):
    """Folding section 1 and sections 10 to 19 (and a lane in each), then deleting 1, keeps
    every fold of 10 to 19, section and lane alike: an id that begins another's digits matches
    only itself."""
    ada, bo, _, _ = people
    project = make_project(db, ada, "Numbers")
    with db.write() as conn:
        made = [sections.create(conn, project, f"S{n}") for n in range(1, 20)]
        projects.add_editor(conn, project, added_by=ada.id, user_id=bo.id)
    kept = list(range(10, 20))
    assert made[0] == 1 and set(kept) <= set(made)
    with db.write() as conn:
        for sid in (1, *kept):
            task = tasks.create(conn, title=f"In {sid}", created_by=ada.id, project_id=project)
            tasks.move_to_end(conn, task, project_id=project, section_id=sid)
    sign_in(browser, "bo")
    choose(browser, project, group="assignee")
    for sid in (1, *kept):
        assert post_fold(browser, project, str(sid), None, True).status_code == 204
        assert post_fold(browser, project, str(sid), "assignee/none", True).status_code == 204
    got = browser.post("/s/1/delete", {}, htmx=True)
    assert got.status_code == 200
    stored = views.effective(db.read, project, bo.id).values
    assert stored["section_folds"] == kept
    assert stored["group_folds"] == [f"{sid}/assignee/none" for sid in kept]
    folded_sections, folded_lanes = drawn_folds(listing(browser, project))
    assert folded_sections == {str(sid) for sid in kept}
    assert folded_lanes == {(str(sid), "assignee/none") for sid in kept}


# drag inside lanes --------------------------------------------------------------------------------


def rows_attrs(page: str) -> list[dict[str, str]]:
    """Each `.rows` the page drew, by its attributes."""
    out = []
    for attrs in re.findall(r'<div class="rows"([^>]*)>', page):
        found = {
            name: double or single
            for name, double, single in re.findall(r'([\w-]+)=(?:"([^"]*)"|\'([^\']*)\')', attrs)
        }
        found.update({flag: "" for flag in re.findall(r"\s(data-[\w-]+)(?=[\s>]|$)", attrs)})
        out.append(found)
    return out


def test_each_lane_names_its_value_for_the_drag(db, people, board, browser):
    """Every lane's rows carry `data-lane="<key>:<value|none>"`, the same in every section for
    one value and different between values; only an empty grouped section's rows carry
    `data-lane-any`; an editor's lanes are Sortable, and sorted keep no order of their own but
    still name their value, so a row joins its value's lane in another section; a view-only
    person's never."""
    b = board
    stage = f"field:{b.stage}"
    sign_in(browser, "bo")
    page = choose(browser, b.project, group=stage)
    by_lane: dict[str, set[str]] = {}
    for lane in lanes_of(page):
        by_lane.setdefault(lane.data_lane, set()).add(lane.section)
    assert f"{stage}:{b.options['Draft']}" in by_lane and f"{stage}:none" in by_lane
    assert len(by_lane[f"{stage}:{b.options['Review']}"]) == 2  # Program and Venue
    rows = rows_attrs(page)
    lanes = [r for r in rows if "data-lane" in r]
    assert lanes and all("data-sortable-tasks" in r for r in lanes)
    anys = [r for r in rows if "data-lane-any" in r]
    assert [json.loads(r["data-drop-values"])["section"] for r in anys] == [str(b.where["Later"])]
    assert all("data-lane" not in r for r in anys)
    page = choose(browser, b.project, sort="due")
    sorted_rows = rows_attrs(page)
    assert all("data-sortable-tasks" in r and "data-no-reorder" in r for r in sorted_rows)
    assert [r.get("data-lane") for r in sorted_rows] == [r.get("data-lane") for r in rows]
    page = choose(browser, b.project, group="none", sort="manual")
    assert all("data-lane" not in r and "data-lane-any" not in r for r in rows_attrs(page))
    sign_in(browser, "di")
    page = choose(browser, b.project, group=stage)
    assert all("data-sortable-tasks" not in r for r in rows_attrs(page))
    assert any("data-lane" in r for r in rows_attrs(page))


def test_a_drop_between_lane_neighbours_keeps_the_lanes_order(db, people, board, browser):
    """Under a grouping, a drop posts the dragged row's neighbours in its lane, with other
    lanes' tasks between them in the section; the lane keeps that order on reload. A drop into
    the same value's lane in another section moves the task there and leaves its value."""
    b = board
    ada = people[0]
    program = b.where["Program"]
    with db.write() as conn:
        stage = fields.get(conn, b.stage)
        extra = {}
        for title, option in (
            ("Draft two", "Draft"),
            ("Review two", "Review"),
            ("Draft three", "Draft"),
        ):
            extra[title] = tasks.create(
                conn, title=title, created_by=ada.id, project_id=b.project, section_id=program
            )
            fields.set_value(conn, extra[title], stage, str(b.options[option]))
    sign_in(browser, "bo")
    key = f"field:{b.stage}"
    draft = f"{key}:{b.options['Draft']}"

    def lane(page: str, section: int, token: str) -> list[int]:
        return next(
            ln.tasks
            for ln in lanes_of(page)
            if ln.section == str(section) and ln.data_lane == token
        )

    page = choose(browser, b.project, group=key)
    first, second, third = lane(page, program, draft)
    assert third == extra["Draft three"]
    got = browser.post(
        f"/t/{third}/move",
        {
            "project": str(b.project),
            "section": str(program),
            "above": str(first),
            "below": str(second),
        },
        htmx=True,
    )
    assert got.status_code == 204
    assert lane(listing(browser, b.project), program, draft) == [first, third, second]

    venue = b.where["Venue"]
    review = f"{key}:{b.options['Review']}"
    (only,) = lane(listing(browser, b.project), venue, review)
    moving = extra["Review two"]
    got = browser.post(
        f"/t/{moving}/move",
        {"project": str(b.project), "section": str(venue), "above": str(only), "below": ""},
        htmx=True,
    )
    assert got.status_code == 204
    assert lane(listing(browser, b.project), venue, review) == [only, moving]
    assert fields.value(db.read, moving, b.stage).option["id"] == b.options["Review"]
    assert tasks.home(db.read, moving, b.project)["section_id"] == venue


def test_the_script_restricts_drops_to_a_lanes_value(client):
    """The page's script makes a lane's Sortable group from its `data-lane` and gives a `put`
    function only to an empty grouped section's rows; the one other `put` is a board column's
    that has nowhere to post a drop."""
    script = client.get("/static/js/cairn.js").text
    assert "`tasks:${rows.dataset.lane}`" in script
    assert script.count("put:") == 2 and "data-lane-any" in script
    assert "put: false" in script
    assert "cairn:folded" in script and "localStorage.removeItem" in script
    assert ".add-task:not([data-add-subtask])" in script
