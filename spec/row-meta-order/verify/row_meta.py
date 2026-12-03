"""Every combination of a row's fields, measured where the browser draws them.

    uv run python -I spec/row-meta-order/verify/row_meta.py              # port 9113
    uv run python -I spec/row-meta-order/verify/row_meta.py --port 9114

Run from the worktree root (it puts the root on `sys.path` for `cairn` and `tests`). Seeds a
fresh data directory like browser step 10, adds the project "Rows" with two field columns
(Status, a select; Budget, a number) and 32 tasks in one section, one per combination of
assignee (none, Ada), team (none, "Ops", two long names), due date (none, in three days) and
field values (none, both); Ada keeps her own widths for it (Due date 160 px, Assignee 220 px),
Bo none. It serves Cairn on 127.0.0.1 and drives Chromium:

- at 375 by 812 with touch, the project's list and My Tasks: every dated row's date is the first
  item of the line under its title, at the line's start, on its first line; no line holds an
  item drawn with no width, an undated row's first item sits at the line's start, and every gap
  between two items on one line is the line's own gap; the line's items are the row's cells in
  their order, due date first;
- at 1280 by 900, the project's list for Ada and for Bo and My Tasks: the column names read Due
  date, Assignee, then the fields, left to right; each row's cells sit under their names; Ada's
  Due date and Assignee columns are drawn at her widths, and everyone else's at their starting
  widths (112 and 156 px), each with its own column;
- at 760 by 900, My Tasks in a view 720 px or narrower (as beside a pane): the same order, at the
  narrower starting widths (84 and 104 px).

It prints `ok  phone: …`, `ok  wide: …` and `ok  narrow: …` with the measurements, or raises.
Footprint: one server, one headless Chromium, a few hundred MB.
"""

from __future__ import annotations

import argparse
import itertools
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from playwright.sync_api import sync_playwright  # noqa: E402

from cairn.db import Database, fields, projects, sections, tasks, teams, views  # noqa: E402
from tests.browser import step10  # noqa: E402
from tests.browser.sorting import phone, settle  # noqa: E402

TEAMS = ("Ops", "Facilities and grounds", "Facilities, grounds and parking committee")
SET = {"due": 160, "assignee": 220}
STARTING = {"due": 112, "assignee": 156}  # the stylesheet's, in a view wider than 640 px
BESIDE = {"due": 84, "assignee": 104}  # My Tasks' in a view 720 px or narrower

# Each row's line under its title: its drawn items (the line's own children, and the avatar and
# pill inside the assignee's cell) with their boxes, its due date's box, and the line's gap.
PHONE = """() => [...document.querySelectorAll('.task-row')].map((row) => {
  const line = row.querySelector('.task-row__meta'), l = line.getBoundingClientRect();
  const drawn = (e) => getComputedStyle(e).display !== 'none';
  const box = (e) => { const r = e.getBoundingClientRect();
    return {left: r.left - l.left, right: r.right - l.left, top: r.top, mid: r.top + r.height / 2,
            width: r.width}; };
  const kind = (e) => e.matches('.task-row__due') ? 'due' : e.matches('.task-row__assignee')
    ? 'assignee' : e.matches('.fcell') ? 'field' : e.className;
  const items = [...line.children].filter(drawn).map((e) => ({kind: kind(e), ...box(e)}));
  const due = row.querySelector('.task-row__due');
  return {
    title: (row.querySelector('.task-row__title').value
      ?? row.querySelector('.task-row__title').textContent).trim(),
    dated: due.textContent.trim() !== '', items,
    gap: parseFloat(getComputedStyle(line).columnGap),
  };
})"""

# The head's named cells and each row's cells, left edges from the view's, by column.
WIDE = """() => {
  const v = document.querySelector('.view').getBoundingClientRect().left;
  const at = (e) => Math.round(e.getBoundingClientRect().left - v);
  const head = document.querySelector('.list__head');
  const mine = !!document.querySelector('.list--mine');
  const names = mine
    ? [...head.children].slice(3, 5).map((e) => ({name: e.textContent.trim(), left: at(e),
        key: {'Due date': 'due', Assignee: 'assignee'}[e.textContent.trim()],
        width: Math.round(e.getBoundingClientRect().width)}))
    : [...head.querySelectorAll(':scope > .list__col')].map((e) => ({
        name: e.querySelector('.list__sort').textContent.trim().split(/\\s+/).slice(0, 2).join(' '),
        key: e.querySelector('.list__handle')?.dataset.col, left: at(e),
        width: Math.round(
          e.getBoundingClientRect().width - parseFloat(getComputedStyle(e).paddingLeft)),
      }));
  const rows = [...document.querySelectorAll('.task-row')].map((row) => ({
    due: at(row.querySelector('.task-row__due')),
    assignee: at(row.querySelector('.task-row__assignee')),
    fields: [...row.querySelectorAll('.task-row__meta > .fcell')].map(at),
  }));
  return {names, rows};
}"""


# The view's content box: what its container query (`view`) measures.
VIEW = """() => { const v = document.querySelector('.view'), s = getComputedStyle(v);
  return Math.round(v.clientWidth - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight)); }"""


def ok(label: str, said: str) -> None:
    print(f"ok  {label}: {said}")


def seed(data: Path):
    world = step10.seed(data)
    with Database(data / "cairn.db") as db, db.write() as conn:
        made = [None, *(teams.create(conn, name=n, colour="mint") for n in TEAMS)]
        rows = projects.create(
            conn, name="Rows", owner_id=world.ada, visibility="public", colour="peach"
        )
        status = fields.create(conn, name="Status", type="single_select", created_by=world.ada)
        booked = fields.add_option(conn, status, "Booked", "sky")
        budget = fields.create(conn, name="Budget", type="number", created_by=world.ada)
        fields.add_column(conn, rows, status)
        fields.add_column(conn, rows, budget)
        section = sections.create(conn, rows, "All")
        soon = (date.today() + timedelta(days=3)).isoformat()
        for who, team, due, vals in itertools.product((0, 1), range(4), (0, 1), (0, 1)):
            tid = tasks.create(
                conn,
                title=f"A{who} T{team} D{due} F{vals}",
                created_by=world.ada,
                project_id=rows,
                section_id=section,
            )
            tasks.update(
                conn,
                tid,
                {
                    "assignee_id": str(world.ada) if who else "",
                    "team_id": str(made[team] or ""),
                    "due_date": soon if due else "",
                },
            )
            if vals:
                fields.set_value(conn, tid, fields.get(conn, status), str(booked))
                fields.set_value(conn, tid, fields.get(conn, budget), "1200")
        views.set_own(conn, rows, world.ada, "widths", SET)
    world.rows = rows
    return world


def on_phone(found: list[dict], where: str) -> tuple[int, int]:
    """The phone's checks on one page; how many dated and undated rows they measured."""
    dated = [r for r in found if r["dated"]]
    undated = [r for r in found if not r["dated"]]
    assert dated and undated, (where, len(dated), len(undated))
    for r in found:
        items = r["items"]
        assert all(i["width"] > 0 for i in items), (where, r["title"], "an empty item", items)
        kinds = [i["kind"] for i in items]
        order = ["due", "assignee", "field"]
        assert kinds == sorted(kinds, key=order.index), (where, r["title"], kinds)
        if not items:
            continue
        top = min(i["top"] for i in items)
        first = min(items, key=lambda i: (round(i["mid"]), i["left"]))
        if r["dated"]:
            assert kinds[0] == "due", (where, r["title"], kinds)
            due = items[0]
            assert round(due["left"]) == 0 and abs(due["top"] - top) < 8, (where, r["title"], due)
        else:
            assert round(first["left"]) == 0, (where, r["title"], first)
        for a, b in itertools.pairwise(items):
            if abs(a["mid"] - b["mid"]) < 8:  # on one line
                assert round(b["left"] - a["right"]) == r["gap"], (where, r["title"], a, b)
    return len(dated), len(undated)


def wide(found: dict, where: str, widths: dict) -> str:
    names = found["names"]
    want = ["Due date", "Assignee"]
    got = [n["name"] for n in names][:2]
    assert got == want, (where, got)
    lefts = [n["left"] for n in names]
    assert lefts == sorted(lefts), (where, names)
    for row in found["rows"]:
        assert row["due"] == names[0]["left"] and row["assignee"] == names[1]["left"], (where, row)
        assert row["fields"] == lefts[2 : 2 + len(row["fields"])], (where, row, names)
    drawn = {n["key"]: n["width"] for n in names if n.get("key") in widths}
    assert drawn == widths, (where, drawn)
    return f"{where} {[n['name'] for n in names]} at {lefts}"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=9113)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        world = seed(Path(tmp) / "data")
        with step10.serve(Path(tmp) / "data", port=args.port) as base, sync_playwright() as pw:
            browser = pw.chromium.launch()
            context = phone(browser, base)
            page = context.new_page()
            step10.sign_in(page, "ada")
            mine = on_phone(page.evaluate(PHONE), "My Tasks")
            page.goto(f"/p/{world.rows}")
            settle(page)
            rows = on_phone(page.evaluate(PHONE), "Rows")
            ok(
                "phone",
                f"375 px: Rows {rows[0]} dated rows led by the date at 0 px, {rows[1]} undated"
                f" starting at 0 px; My Tasks {mine[0]} and {mine[1]}; even gaps, no empty item",
            )
            context.close()
            said = []
            for who, widths in (("ada", SET), ("bo", STARTING)):
                desk = {"width": 1280, "height": 900}
                context = browser.new_context(base_url=base, viewport=desk)
                page = context.new_page()
                step10.sign_in(page, who)
                if who == "ada":
                    said.append(wide(page.evaluate(WIDE), "My Tasks", STARTING))
                page.goto(f"/p/{world.rows}")
                settle(page)
                said.append(wide(page.evaluate(WIDE), f"Rows for {who}", widths))
                context.close()
            ok("wide", "1280 px: " + "; ".join(said))
            context = browser.new_context(base_url=base, viewport={"width": 760, "height": 900})
            page = context.new_page()
            step10.sign_in(page, "ada")
            view = page.evaluate(VIEW)
            assert view <= 720, f"My Tasks' view is {view} px at 760"
            ok("narrow", wide(page.evaluate(WIDE), f"760 px: My Tasks in a {view} px view", BESIDE))
            context.close()
            browser.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
