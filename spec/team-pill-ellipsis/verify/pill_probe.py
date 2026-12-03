"""team-pill-ellipsis probe: does every pill too long for its room end in an ellipsis?

Run from the root of the tree to measure (it serves that tree's Cairn, through its uv project),
with `P=spec/team-pill-ellipsis/verify/pill_probe.py`:

    uv run python -I $P --out .local/team-pill-ellipsis/after
    uv run python -I $P --short --out .local/team-pill-ellipsis/short
    uv run python -I $P --compare BEFORE.json AFTER.json

The exit status is 1 when any pill or page is a defect (below), or when --compare finds a pill
that moved or a pill only one side has. Footprint: one `cairn serve` and one headless Chromium,
about 300 MB, about two minutes.

It seeds a fresh data directory (step 10's people, then a team whose name is 80 characters, the
most a team name holds, a short team, a select with a long label, a multi-select with a long tag),
serves the tree it runs in on 127.0.0.1:9201 (--port), and drives Chromium at 1440 by 900, 1024
by 800 and a 375 by 812 touch phone, light and dark, through every place a long pill is drawn:

  list      the County Fair list: the Crew (team), Status and Tags cells, and the row's owning team
  mine      Ada's My Tasks: the same rows, with their project and owning team
  pane      the task's pane as its editor (Ada): the same values, and the owning team's select
  pane-ro   the same pane as someone who can only view it (Bo): the owning team's plain pill
  picker    the Crew value's picker in the pane (desktop shapes only: a phone opens a sheet)
  lanes     the Harvest Fair grouped by owning team: the lane header's pill
  editors   the County Fair's settings dialog: the long team listed as an editor
  teams     /admin/teams: the long team's card

On each it reads every visible `.pill` and sorts it into one of:

  fits      its text is no wider than its box, on one line
  whole     its text is no wider than its box, on more than one line (the pane wraps a value)
  ellipsis  it overflows, and it is a block (block, inline-block, flow-root) with
            `text-overflow: ellipsis`, so its text ends in "..."
  CLIPPED   it overflows, but it is a flex box (`text-overflow` passes a flex box by) or it has
            no ellipsis: its text is cut mid-letter
  CUT       its own box fits, but an ancestor that hides overflow cuts the pill's box itself
  BUTTON-HIDDEN  a pill holding a button (an editor team's remove) has pushed it out of view
  NO-TITLE  it ends in an ellipsis, but neither it nor what holds it has its full text as `title`
  ELLIPSIS-IN-PANE  it ends in an ellipsis inside the pane's fields, which show a value whole
  SIDEWAYS  (a page row) the document, the pane, or a view with no list in it scrolls sideways

The owning team's select in an editor's pane is read too: its chosen name is measured against
its box, and it counts as an ellipsis only with `text-overflow: ellipsis`.

It writes `pills.json` (every pill: shape, scheme, page, text, box, display, verdict) and a
screenshot per shape, scheme and page into --out, and prints every pill that isn't `fits`.
--compare reads two pills.json and prints each pill that fits in both and moved (its left, top,
width or height) by more than half a pixel. With --short every name is short, so every pill
fits: a --short
run on `main` compared with one on the fix is R8 (a pill that fits looks as it does today), with
no long neighbour wrapping to move it (`r8.sh` beside this file runs both and compares).
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path.cwd()  # the tree to measure: its `tests.browser` helpers, and its Cairn through uv
assert (ROOT / "src/cairn").is_dir(), f"run from the root of a Cairn tree, not {ROOT}"
sys.path.insert(0, str(ROOT))

from playwright.sync_api import Page, sync_playwright  # noqa: E402

from cairn.db import Database, activity, fields, projects, tasks, teams, views  # noqa: E402
from tests.browser import step10  # noqa: E402

LONG_TEAM = "Regional volunteer committees for parking, signage, shuttles, and lost-and-found"
assert len(LONG_TEAM) == 80, len(LONG_TEAM)  # teams.NAME_MAX
LONG_STATUS = "Waiting on the county to confirm the parade route, and roads"
assert len(LONG_STATUS) == 60, len(LONG_STATUS)  # fields.NAME_MAX
LONG_TAG = "Family friendly, wheelchair accessible"
OWNED = "Rent the tents"

SHAPES = {
    "1440": {"viewport": {"width": 1440, "height": 900}},
    "1024": {"viewport": {"width": 1024, "height": 800}},
    "375": {
        "viewport": {"width": 375, "height": 812},
        "device_scale_factor": 2,
        "is_mobile": True,
        "has_touch": True,
        "user_agent": step10.IPHONE,
    },
}

READ = """() => {
  const out = [];
  const isBlock = d => d === "block" || d === "inline-block" || d === "flow-root";
  const ruler = document.createElement("canvas").getContext("2d");
  const wideList = innerWidth >= 720;  // only the wide grid scrolls sideways by design
  const PLACES = [".lane__value", ".picker__item", ".fields", ".editors", ".team-card",
                  ".task-row__team", ".fcell", ".history", ".project__header"];
  for (const el of document.querySelectorAll(".pill, select.pill-select")) {
    const r = el.getBoundingClientRect();
    if (!r.width || !r.height) continue;
    const cs = getComputedStyle(el);
    if (cs.visibility === "hidden") continue;
    const select = el.tagName === "SELECT";
    const where = PLACES.find(p => el.matches(p) || el.closest(p)) || "";
    let over, lines = 1;
    if (select) {  // a select's text isn't in scrollWidth: measure the chosen option's
      ruler.font = cs.font;
      const shown = el.selectedOptions[0] ? el.selectedOptions[0].text : "";
      over = ruler.measureText(shown).width > el.clientWidth - 40;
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
    let verdict = over ? "ellipsis" : lines > 1 ? "whole" : "fits";
    const ends = (select || (isBlock(cs.display) && cs.overflowX !== "visible"))
      && cs.textOverflow === "ellipsis";
    if (over && !ends) verdict = "CLIPPED";
    if (!select && el.scrollHeight > el.clientHeight + 1) verdict = "CLIPPED";  // lines cut off
    // A pill that holds a button (the editors list's team) ends its name, never its button.
    const button = el.querySelector("button");
    if (button) {  // its own box may scroll by its end padding: judge the name and the button
      verdict = "fits";
      const b = button.getBoundingClientRect();
      if (!b.width || b.right > r.right + 1) verdict = "BUTTON-HIDDEN";
      const name = el.firstElementChild;
      const named = name && name !== button && name.scrollWidth > name.clientWidth + 1;
      if (named && verdict !== "BUTTON-HIDDEN")
        verdict = getComputedStyle(name).textOverflow === "ellipsis" ? "ellipsis" : "CLIPPED";
    }
    // The pane shows a value whole: a pill there that ends in an ellipsis is a defect.
    if (verdict === "ellipsis" && !select && where === ".fields") verdict = "ELLIPSIS-IN-PANE";
    // Cut: the pill's box reaches past an ancestor that clips it, or past the window. A wide
    // list scrolls sideways by design, so the ancestors that hold a whole list don't count.
    let cutBy = null;
    const list = wideList ? el.closest(".list") : null;
    for (let a = el.parentElement; a && a !== document.documentElement; a = a.parentElement) {
      if (list && a.contains(list)) break;
      if (getComputedStyle(a).overflowX === "visible") continue;
      const ar = a.getBoundingClientRect();
      if (r.right > ar.right + 1 || r.left < ar.left - 1) {
        cutBy = (a.id ? "#" + a.id : (a.className || a.tagName)).toString().slice(0, 40);
        break;
      }
    }
    if (!cutBy && !list && (r.right > innerWidth + 1 || r.left < -1)) cutBy = "window";
    if (cutBy && verdict === "fits") verdict = "CUT";
    const text = (select && el.selectedOptions[0] ? el.selectedOptions[0].text : el.textContent)
      .trim().replace(/\\s+/g, " ");
    // An ellipsis keeps the full text a hover away: a title on the pill or what holds it.
    if (verdict === "ellipsis") {
      const held = el.closest("[title]");
      if (!held || !held.title.includes(text)) verdict = "NO-TITLE";
    }
    out.push({
      text: text.slice(0, 90),
      cls: el.className, where, lines,
      display: cs.display, textOverflow: cs.textOverflow,
      x: r.x, y: r.y, w: r.width, h: r.height,
      scrollWidth: el.scrollWidth, clientWidth: el.clientWidth,
      verdict, cutBy,
    });
  }
  // Sideways: the page, the pane, or a view wider than its box (a wide list's is by design).
  const wide = (el, name) => {
    if (el && el.getClientRects().length && el.scrollWidth > el.clientWidth + 1)
      out.push({text: name, cls: "(page)", where: "", lines: 0, display: "", textOverflow: "",
                x: 0, y: 0, w: 0, h: 0, scrollWidth: el.scrollWidth, clientWidth: el.clientWidth,
                verdict: "SIDEWAYS", cutBy: null});
  };
  wide(document.scrollingElement, "document");
  wide(document.getElementById("pane"), "#pane");
  if (!wideList || !document.querySelector("#view .list"))
    wide(document.getElementById("view"), "#view");
  return out;
}"""


SHORT = {"team": "Parking", "status": "Waiting", "tag": "Accessible"}


def seed(data: Path, short: bool = False):
    long_team, long_status, long_tag = (
        (SHORT["team"], SHORT["status"], SHORT["tag"])
        if short
        else (LONG_TEAM, LONG_STATUS, LONG_TAG)
    )
    world = step10.seed(data)
    with Database(data / "cairn.db") as db, db.write() as conn:
        ada = world.ada
        long_team = teams.create(conn, name=long_team, colour="sky")
        ops = teams.create(conn, name="Ops", colour="mint")
        fair = projects.create(
            conn, name="County Fair", owner_id=ada, visibility="public", colour="sky"
        )
        harvest = projects.create(
            conn, name="Harvest Fair", owner_id=ada, visibility="public", colour="butter"
        )
        crew = fields.create(conn, name="Crew", type="team", created_by=ada)
        status = fields.create(conn, name="Status", type="single_select", created_by=ada)
        tags = fields.create(conn, name="Tags", type="multi_select", created_by=ada)
        long_status = fields.add_option(conn, status, long_status, "butter")
        booked = fields.add_option(conn, status, "Booked", "mint")
        long_tag = fields.add_option(conn, tags, long_tag, "lilac")
        food = fields.add_option(conn, tags, "Food", "peach")
        music = fields.add_option(conn, tags, "Music", "sky")
        for project in (fair, harvest):
            for field in (crew, status, tags):
                fields.add_column(conn, project, field)
        made = {}
        for project in (fair, harvest):
            for title, team, values in (
                ("Rent the tents", long_team, (long_team, long_status, long_tag)),
                ("Hire the stage crew", ops, (ops, booked, food)),
            ):
                task = tasks.create(conn, title=title, created_by=ada, project_id=project)
                tasks.update(conn, task, {"team_id": team, "assignee_id": ada})
                fields.set_value(conn, task, fields.get(conn, crew), str(values[0]))
                fields.set_value(conn, task, fields.get(conn, status), str(values[1]))
                for tag in (values[2], food, music) if team == long_team else (values[2],):
                    fields.toggle_option(conn, task, fields.get(conn, tags), str(tag))  # "+1"
                made[(project, title)] = task
        tents = made[(fair, "Rent the tents")]
        projects.add_editor(conn, fair, added_by=ada, team_id=long_team)
        views.set_own(conn, harvest, ada, "group", "team")
        # A change made through the API: the pane's history draws its "via API" pill.
        activity.task(conn, activity.Actor(ada, via_api=True), tents, "title", "Tents", OWNED)
        inbox = projects.inbox_of(conn, ada)  # private: its header's lock and "Private"
    return {"fair": fair, "harvest": harvest, "tents": tents, "team": long_team, "inbox": inbox}


def sign_in(page: Page, login: str) -> None:
    page.goto("/login")
    page.fill("#login", login)
    page.fill("#password", step10.PASSWORD)
    page.click("button[type=submit]")
    page.wait_for_url("**/")


def run(out: Path, port: int, short: bool = False) -> int:
    out.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        data = Path(tmp) / "data"
        made = seed(data, short)
        fair, harvest, tents = made["fair"], made["harvest"], made["tents"]
        with step10.serve(data, port) as base:
            browser = pw.chromium.launch()
            states = {}
            for who in ("ada", "bo"):
                ctx = browser.new_context(base_url=base)
                sign_in(ctx.new_page(), who)
                states[who] = ctx.storage_state()
                ctx.close()
            for shape, options in SHAPES.items():
                for scheme in ("light", "dark"):
                    pages = {}
                    for who in ("ada", "bo"):
                        ctx = browser.new_context(
                            base_url=base, color_scheme=scheme, storage_state=states[who], **options
                        )
                        page = ctx.new_page()
                        pages[who] = page
                    ada, bo = pages["ada"], pages["bo"]

                    def visit(
                        page: Page,
                        name: str,
                        url: str | None = None,
                        then=None,
                        shape: str = shape,
                        scheme: str = scheme,
                    ) -> None:
                        if url:
                            page.goto(url)
                            page.wait_for_load_state("networkidle")
                        if then:
                            then(page)
                        page.wait_for_timeout(250)
                        found = page.evaluate(READ)
                        for each in found:
                            rows.append({"shape": shape, "scheme": scheme, "page": name, **each})
                        page.screenshot(path=str(out / f"{name}-{shape}-{scheme}.png"))

                    visit(ada, "list", f"/p/{fair}")
                    visit(ada, "mine", "/")
                    visit(ada, "pane", f"/t/{tents}")

                    def open_picker(page: Page, shape: str = shape) -> None:
                        pick = page.locator("#pane [aria-label^='Crew: ']")
                        pick.tap() if shape == "375" else pick.click()  # a sheet on a phone
                        page.wait_for_selector(".picker__item .pill")

                    visit(ada, "picker", f"/t/{tents}", open_picker)
                    visit(bo, "pane-ro", f"/t/{tents}")
                    visit(ada, "lanes", f"/p/{harvest}")

                    def open_settings(page: Page) -> None:
                        page.locator("[aria-label='Project settings']").first.click()
                        page.wait_for_selector("#dialog[open] .editors__team")

                    visit(ada, "editors", f"/p/{fair}", open_settings)
                    visit(
                        ada,
                        "teams",
                        "/admin/teams",
                        lambda page: page.locator(".team-card").last.scroll_into_view_if_needed(),
                    )
                    visit(ada, "people", "/admin/people")  # pills in table cells, beside text
                    visit(ada, "team", f"/teams/{made['team']}")
                    visit(ada, "inbox", f"/p/{made['inbox']}")  # the private header
                    for page in pages.values():
                        page.context.close()
            browser.close()
    (out / "pills.json").write_text(json.dumps(rows, indent=1))
    bad = [r for r in rows if r["verdict"] not in ("fits", "whole")]
    print(f"{len(rows)} pills read; {len(bad)} don't fit")
    for r in bad:
        print(
            f"{r['verdict']:8} {r['shape']:>4} {r['scheme']:5} {r['page']:8} "
            f"{r['display']:12} {r['clientWidth']:>4}/{r['scrollWidth']:<4} "
            f"{(r['cutBy'] or '')[:24]:24} {r['cls'][:34]:34} {r['text'][:40]}"
        )
    clipped = sum(r["verdict"] not in ("fits", "ellipsis", "whole") for r in rows)
    print(f"defects (anything but fits, ellipsis or whole): {clipped}")
    return 1 if clipped else 0


def compare(before: Path, after: Path) -> int:
    def keyed(path: Path) -> dict[tuple, dict]:
        """Every fitting pill, keyed by where it is, what it says and its place among the pills
        that share all of those, so two alike pills on one page are both compared."""
        seen: dict[tuple, int] = {}
        out = {}
        for r in json.loads(path.read_text()):
            if r["verdict"] != "fits":
                continue
            base = (r["shape"], r["scheme"], r["page"], r["cls"], r["text"])
            seen[base] = seen.get(base, 0) + 1
            out[(*base, seen[base])] = r
        return out

    a, b = keyed(before), keyed(after)
    moved = 0
    for k in sorted(a.keys() & b.keys()):
        d = {c: b[k][c] - a[k][c] for c in ("x", "y", "w", "h")}
        if any(abs(v) > 0.5 for v in d.values()):
            moved += 1
            print(f"moved {k}: " + " ".join(f"{c} {v:+.1f}" for c, v in d.items()))
    print(f"{len(a.keys() & b.keys())} fitting pills in both; {moved} moved")
    only = sorted(a.keys() ^ b.keys())
    for k in only:
        print(f"only in {'before' if k in a else 'after'}: {k}")
    if len(a.keys() & b.keys()) < 100:
        print("too few pills in both to compare")
        return 1
    return 1 if moved or only else 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / ".local/team-pill-ellipsis/probe")
    parser.add_argument("--port", type=int, default=9201)
    parser.add_argument("--compare", nargs=2, type=Path)
    parser.add_argument("--short", action="store_true", help="short names only: every pill fits")
    args = parser.parse_args()
    if args.compare:
        return compare(*args.compare)
    return run(args.out, args.port, args.short)


if __name__ == "__main__":
    sys.exit(main())
