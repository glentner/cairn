"""Long names in pills, in a real headless browser: a pill too long for its place ends in an
ellipsis, and the task's pane shows it whole.

    uv run python -m tests.browser.pills                 # the step; prints each check
    uv run python -m tests.browser.pills --shots DIR     # and screenshots into DIR

It seeds a fresh data directory like step 10 (`step10.seed`), adds a team whose name is as long
as a team's name can be, a short team, a select whose option is as long as a label can be and a
multi-select with a long tag, a County Fair whose first task the long team owns and holds every
long value, and a Harvest Fair like it grouped by owning team in Ada's view; the long team edits
the County Fair. It serves Cairn on 127.0.0.1 (port 8806 unless --port) and drives Chromium at
1440 by 900 with a mouse and at 375 by 812 with touch, through every place a long name is drawn:
a project's list, My Tasks, a grouped list's lane heads, a value's picker, the
pane as an editor and as someone who only views it, the project's settings, and Admin → Teams.

Every pill is read from the box the browser drew: one wider than its text either fits or ends
in an ellipsis inside its colour, with its full text as a title on it or what holds it; none
reaches past the pane, a dialog or the window; no page, pane or view scrolls sideways. In the
pane a long value wraps onto more lines instead, and the owning team's select ends in an
ellipsis. A team listed as an editor keeps its remove button in view, and the button works.

The pieces (`seed`, `pills`) are importable, for the full smoke to run as a step of its own.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

from playwright.sync_api import Browser, Page, sync_playwright

from cairn.db import Database, fields, projects, tasks, teams, views
from tests.browser import engine, step10
from tests.browser.sorting import phone
from tests.browser.subtasks import shoot
from tests.browser.waits import settle

PORT = 8806
DESK = {"width": 1440, "height": 900}
PHONE = {"width": 375, "height": 812}

LONG_TEAM = "Regional volunteer committees for parking, signage, shuttles, and lost-and-found"
LONG_STATUS = "Waiting on the county to confirm the parade route, and roads"
LONG_TAG = "Family friendly, wheelchair accessible"
OWNED, OTHER = "Rent the tents", "Hire the stage crew"

# Every visible pill (and the owning team's select), as the browser drew it: `where` names the
# place that holds it, and `kind` what went wrong, or "fits", "ellipsis" or "whole" (more than one
# line, every word showing). Only a wide list (720 px and up) scrolls sideways by design.
READ = """() => {
  const out = [], wideList = innerWidth >= 720;
  const ruler = document.createElement("canvas").getContext("2d");
  const PLACES = [".lane__value", ".picker__item", ".fields", ".editors", ".team-card",
                  ".task-row__team", ".fcell"];
  for (const el of document.querySelectorAll(".pill, select.pill-select")) {
    const r = el.getBoundingClientRect();
    const cs = getComputedStyle(el);
    if (!r.width || !r.height || cs.visibility === "hidden") continue;
    const select = el.tagName === "SELECT";
    const where = PLACES.find(p => el.closest(p)) || "";
    const text = (select ? el.selectedOptions[0]?.text ?? "" : el.textContent)
      .trim().replace(/\\s+/g, " ");
    let over, lines = 1;
    if (select) {
      ruler.font = cs.font;
      over = ruler.measureText(text).width > el.clientWidth - 40;
    } else {
      over = el.scrollWidth > el.clientWidth + 1;
      const tops = new Set(), walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
      for (let node = walk.nextNode(); node; node = walk.nextNode()) {
        const range = document.createRange();  // a text line's rects share a top
        range.selectNodeContents(node);
        for (const q of range.getClientRects()) if (q.width) tops.add(Math.round(q.top));
      }
      lines = Math.max(tops.size, 1);
    }
    const block = ["block", "inline-block", "flow-root"].includes(cs.display)
      && cs.overflowX !== "visible";
    let kind = !over ? (lines > 1 ? "whole" : "fits")
      : (select || block) && cs.textOverflow === "ellipsis" ? "ellipsis" : "cut mid-letter";
    if (!select && el.scrollHeight > el.clientHeight + 1) kind = "lines cut off";
    const button = el.querySelector("button");
    if (button) {
      const b = button.getBoundingClientRect(), name = el.firstElementChild;
      kind = !b.width || b.right > r.right + 1 ? "its button hidden"
        : name.scrollWidth > name.clientWidth + 1
          ? (getComputedStyle(name).textOverflow === "ellipsis" ? "ellipsis" : "cut mid-letter")
          : "fits";
    }
    if (kind === "ellipsis" && !select && where === ".fields") kind = "an ellipsis in the pane";
    const list = wideList ? el.closest(".list") : null;
    for (let a = el.parentElement; a && a !== document.documentElement; a = a.parentElement) {
      if (list && a.contains(list)) break;
      if (getComputedStyle(a).overflowX === "visible") continue;
      const box = a.getBoundingClientRect();
      if (r.right > box.right + 1 || r.left < box.left - 1) kind = "past " + (a.id || a.className);
      break;
    }
    if (!list && r.right > innerWidth + 1) kind = "past the window";
    if (kind === "ellipsis" && !el.closest("[title]")?.title.includes(text))
      kind = "an ellipsis with no title";
    out.push({text, kind, where, lines, cls: String(el.className)});
  }
  const view = wideList ? "#view:not(:has(.list))" : "#view";
  for (const [name, el] of [["the page", document.scrollingElement],
                            ["the pane", document.getElementById("pane")],
                            ["the view", document.querySelector(view)]])
    if (el && el.getClientRects().length && el.scrollWidth > el.clientWidth + 1)
      out.push({text: name, kind: "scrolls sideways", where: "", lines: 0, cls: ""});
  return out;
}"""
GOOD = {"fits", "ellipsis", "whole"}


def ok(what: str, detail: str) -> None:
    print(f"  ok  {what}: {detail}")


def seed(data: Path) -> SimpleNamespace:
    """Step 10's people, the long team and Ops, three columns with long values, the County Fair
    (the long team's task and Ops's; the long team an editor) and the Harvest Fair (the same,
    grouped by owning team in Ada's view)."""
    world = step10.seed(data)
    with Database(data / "cairn.db") as db, db.write() as conn:
        ada = world.ada
        assert len(LONG_TEAM) == teams.NAME_MAX and len(LONG_STATUS) == fields.NAME_MAX
        long_team = teams.create(conn, name=LONG_TEAM, colour="sky")
        ops = teams.create(conn, name="Ops", colour="mint")
        crew = fields.create(conn, name="Crew", type="team", created_by=ada)
        status = fields.create(conn, name="Status", type="single_select", created_by=ada)
        tags = fields.create(conn, name="Tags", type="multi_select", created_by=ada)
        waiting = fields.add_option(conn, status, LONG_STATUS, "butter")
        booked = fields.add_option(conn, status, "Booked", "mint")
        friendly = fields.add_option(conn, tags, LONG_TAG, "lilac")
        food = fields.add_option(conn, tags, "Food", "peach")
        music = fields.add_option(conn, tags, "Music", "sky")
        made: dict[str, int] = {}
        for name, colour in (("County Fair", "sky"), ("Harvest Fair", "butter")):
            project = projects.create(
                conn, name=name, owner_id=ada, visibility="public", colour=colour
            )
            made[name] = project
            for field in (crew, status, tags):
                fields.add_column(conn, project, field)
            for title, team, option, tag in (
                (OWNED, long_team, waiting, friendly),
                (OTHER, ops, booked, food),
            ):
                task = tasks.create(conn, title=title, created_by=ada, project_id=project)
                tasks.update(conn, task, {"team_id": team, "assignee_id": ada})
                fields.set_value(conn, task, fields.get(conn, crew), str(team))
                fields.set_value(conn, task, fields.get(conn, status), str(option))
                for each in (tag, food, music) if team == long_team else (tag,):  # and a "+1"
                    fields.toggle_option(conn, task, fields.get(conn, tags), str(each))
                made.setdefault(title, task)
        projects.add_editor(conn, made["County Fair"], added_by=ada, team_id=long_team)
        views.set_own(conn, made["Harvest Fair"], ada, "group", "team")
    return SimpleNamespace(**vars(world), made=made, long_team=long_team)


def read(page: Page, where: str) -> list[dict]:
    """Every pill on the page, each one sound; raises naming the first that isn't."""
    settle(page)
    found = page.evaluate(READ)
    bad = [f"{p['kind']}: {p['cls']} {p['text'][:40]!r}" for p in found if p["kind"] not in GOOD]
    assert not bad, f"{where}: {bad}"
    return found


def pills(browser: Browser, base: str, world: SimpleNamespace, shots: Path | None = None):
    """Each check prints as it passes; any failure raises."""
    fair, harvest, owned = world.made["County Fair"], world.made["Harvest Fair"], world.made[OWNED]
    for width, make in (
        (DESK["width"], lambda: browser.new_context(base_url=base, viewport=DESK)),
        (PHONE["width"], lambda: phone(browser, base, viewport=PHONE)),
    ):
        at = f"{width} px"
        ada, bo = make().new_page(), make().new_page()
        step10.sign_in(ada, "ada")
        step10.sign_in(bo, "bo")

        for where, url in (("the list", f"/p/{fair}"), ("My Tasks", "/")):
            ada.goto(url)
            found = read(ada, f"{where} at {at}")
            rows = [p for p in found if "task-row__team" in p["cls"] and p["text"] == LONG_TEAM]
            assert rows and all(p["kind"] == "ellipsis" for p in rows), (where, rows)
            ok(f"{where} at {at}", f"the row's owning team ends in an ellipsis; {len(found)} pills")
        shoot(ada, shots, f"pills-row-{width}")

        ada.goto(f"/p/{harvest}")
        heads = [p for p in read(ada, f"the lanes at {at}") if p["where"] == ".lane__value"]
        lane = [p["kind"] for p in heads if p["text"] == LONG_TEAM]
        assert lane == ["fits" if width == DESK["width"] else "ellipsis"], (
            heads
        )  # 240 px on a phone
        ok(f"the lanes at {at}", f"the long team's lane head {lane[0]}")

        for page, who in ((ada, "the pane"), (bo, "the pane, view only")):
            page.goto(f"/t/{owned}")
            found = [p for p in read(page, f"{who} at {at}") if p["where"] == ".fields"]
            whole = {p["text"] for p in found if p["kind"] == "whole"}
            assert {LONG_TEAM, LONG_STATUS} <= whole, (who, found)
            ok(f"{who} at {at}", "the long team and status wrap whole inside it")
        select = [p for p in found if p["cls"].startswith("pill-select")]
        assert not select, select  # Bo can't change the owning team: a plain pill, above
        select = [p for p in read(ada, "the pane") if p["cls"].startswith("pill-select")]
        assert select and select[0]["kind"] == "ellipsis", select
        ok(f"the pane's owning team at {at}", "an editor's select ends in an ellipsis")
        shoot(ada, shots, f"pills-pane-{width}")

        crew = ada.locator("#pane [aria-label^='Crew: ']")
        crew.tap() if width == PHONE["width"] else crew.click()  # a sheet on a phone
        ada.wait_for_selector(".picker__item .pill")
        choices = [p for p in read(ada, f"the picker at {at}") if p["where"] == ".picker__item"]
        assert any(p["text"] == LONG_TEAM and p["kind"] == "ellipsis" for p in choices), choices
        ok(f"the picker at {at}", "the long team's choice ends in an ellipsis, its name its title")

        ada.goto("/admin/teams")
        card = [p for p in read(ada, f"Admin → Teams at {at}") if p["text"] == LONG_TEAM]
        assert card and card[0]["kind"] == ("fits" if width == DESK["width"] else "ellipsis"), card
        ok(f"Admin → Teams at {at}", f"the long team's card {card[0]['kind']}; no sideways")
        ada.locator(".team-card").last.scroll_into_view_if_needed()
        shoot(ada, shots, f"pills-teams-{width}")

        ada.goto(f"/p/{fair}")
        ada.locator("[aria-label='Project settings']").first.click()
        ada.wait_for_selector("#dialog[open] .editors__team")
        found = read(ada, f"the project's settings at {at}")
        editor = [p for p in found if "editors__team" in p["cls"]]
        assert editor and editor[0]["kind"] == "ellipsis", editor
        ok(f"the project's settings at {at}", "the team's name ends in …, its button in view")
        shoot(ada, shots, f"pills-editors-{width}")
        if width == PHONE["width"]:
            ada.locator(".editors__team button").tap()
            settle(ada)
            assert ada.locator("#dialog .editors__team").count() == 0
            ok("the remove button", "a tap removes the long team as an editor")
        for page in (ada, bo):
            page.context.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--shots", type=Path, default=None, help="save screenshots here")
    args = parser.parse_args()
    if args.shots:
        args.shots.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="cairn-pills-") as scratch:
        data = Path(scratch) / "data"
        world = seed(data)
        with step10.serve(data, args.port) as base, sync_playwright() as playwright:
            browser = engine.launch(playwright)
            step10.watch(browser)
            try:
                print(f"step 23 at {DESK['width']} and {PHONE['width']} px against {base}")
                pills(browser, base, world, args.shots)
            finally:
                browser.close()
    if logged := step10.taken():
        print(f"step 23 FAILED: the console logged {logged}")
        return 1
    print("step 23 passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
