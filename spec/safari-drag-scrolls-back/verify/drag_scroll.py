"""What a drag does to a list's and a board's scroll, in Chromium and WebKit, check by check.

    PYTHONPATH=. uv run python -P spec/safari-drag-scrolls-back/verify/drag_scroll.py --expect fixed
    PYTHONPATH=. uv run python -P spec/safari-drag-scrolls-back/verify/drag_scroll.py --expect base

Run from the repository's root. `-P` keeps this directory off `sys.path`; `PYTHONPATH=.` puts the
repository's `tests` package on it. It seeds smoke step 18's County Fair (with a 30-row section
added, so the list scrolls down too) and step 24's Spring Fair, and for each engine serves
fresh copies of both on 127.0.0.1 (ports 8863 and 8864 unless --port), drives real pointer
drags by the grip and prints one verdict per check:

- sideways: step 18's drag, the view scrolled to its right end; `scrollLeft` is unchanged and
  the row lands below its target.
- edge-left, edge-right: a row held on its own line 10 px inside the view's left edge (scrolled
  to its right end), then its right edge (scrolled to its left end), for a second each;
  `scrollLeft` is unchanged.
- press: a grip pressed and held still for half a second, then let go, with no drag; the
  view's `overflow-x` is as before the press throughout.
- no-jump: a drag started and held on the row's own line, then let go, at the list's top and
  scrolled to its bottom, first with overlay scrollbars (they take no room), then with
  scrollbars made to take room (a style on `::-webkit-scrollbar`). With overlay bars the view's
  `scrollTop` and another row's top are the same before, during and after, and a row held at
  the bottom edge of a list scrolled to its bottom, let go there, leaves the view where the drag
  left it. With bars that take room the same holds at the top; at the bottom the view may move
  by up to the bar's height, no more.
- down: the list at 1280 by 500 scrolled to its top, a row held 10 px above the view's bottom
  edge for a second; `scrollTop` grows by more than 40 px.
- board: the board at 1024 by 800 scrolled to its left end, a card held 10 px inside its right
  edge for a second; its `scrollLeft` grows by more than 100 px.

--expect fixed: every check passes in both engines. --expect base: the checks fail exactly where
the base fails them (sideways in WebKit; edge-left and edge-right in both), and pass elsewhere.
Exit 0 when the verdicts are as expected; 1 otherwise. Peak: one server pair and one browser at
a time (about 600 MB).
"""

from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

from cairn.db import Database, sections, tasks
from tests.browser import board as board_step
from tests.browser import columns as columns_step
from tests.browser import step10
from tests.browser.grouping import drag
from tests.browser.sorting import settle

CHECKS = ("sideways", "edge-left", "edge-right", "press", "no-jump", "down", "board")
BASE_FAILS = {
    "chromium": {"edge-left", "edge-right"},
    "webkit": {"sideways", "edge-left", "edge-right"},
}
VIEW = "document.querySelector('.view')"
# Scrollbars that take room, in both engines (Playwright's Chromium hides its own; a Mac's are
# overlays), so the sideways bar's going during a drag is part of what no-jump measures.
BARS = (
    ".view::-webkit-scrollbar { width: 12px; height: 12px; }"
    " .view::-webkit-scrollbar-thumb { background: #888; }"
)


def seed_list(data: Path):
    world = columns_step.seed(data)
    with Database(data / "cairn.db") as db, db.write() as conn:
        stalls = sections.create(conn, world.fair, "Stalls")
        for n in range(30):
            tasks.create(
                conn,
                title=f"Stall {n + 1}",
                created_by=world.ada,
                project_id=world.fair,
                section_id=stalls,
            )
    return world


def lift(page: Page, grip) -> tuple[float, float]:
    """Press on `grip` and move a few pixels, so the drag starts; where the press was."""
    grip.scroll_into_view_if_needed()
    box = grip.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    for n in range(1, 4):
        page.mouse.move(x + n * 4, y)
        page.wait_for_timeout(25)
    return x, y


def dragging(page: Page) -> bool:
    """Whether a drag is under way (SortableJS's dragged item), the precondition of a hold."""
    return page.evaluate("() => !!Sortable.dragged")


def hold_at(page: Page, start: tuple[float, float], to: tuple[float, float], ms: int = 1500):
    """Move from `start` to `to`, then stay there `ms`, moving a pixel to and fro: a held
    pointer sends no events, and a drag's autoscroll runs on them."""
    for n in range(1, 13):
        page.mouse.move(
            start[0] + (to[0] - start[0]) * n / 12, start[1] + (to[1] - start[1]) * n / 12
        )
        page.wait_for_timeout(30)
    for n in range(ms // 50):
        page.mouse.move(to[0] + n % 2, to[1])
        page.wait_for_timeout(50)


def list_checks(browser, base: str, state: dict, world, engine: str) -> dict[str, tuple]:
    """Each list check's (passed, measured)."""
    got: dict[str, tuple] = {}
    context = browser.new_context(base_url=base, viewport=columns_step.DESK, storage_state=state)
    page = context.new_page()
    page.goto(f"/p/{world.fair}")
    settle(page)
    m = world.made

    columns_step.scroll_to(page)
    target = page.locator(f"#task-{m['Hire the stage crew']}")
    step10.task_row(page, "Rent the tents").hover()
    held = columns_step.scrolled(page)
    posted = drag(page, "Rent the tents", target, edge="bottom")
    after = columns_step.scrolled(page)
    order = page.eval_on_selector_all(
        ".section .task-row", "els => els.map((e) => +e.dataset.taskId)"
    )
    landed = order.index(m["Rent the tents"]) == order.index(m["Hire the stage crew"]) + 1
    got["sideways"] = (after == held and posted and landed, (held, after, posted, landed))

    for side in ("left", "right"):
        page.reload()
        settle(page)
        columns_step.scroll_to(page, None if side == "left" else 0)
        row = step10.task_row(page, "Book the fiddle band")
        row.hover()
        grip = row.locator(".task-row__grip")
        grip.scroll_into_view_if_needed()
        before = columns_step.scrolled(page)
        view = page.locator(".view").bounding_box()
        start = lift(page, grip)
        x = view["x"] + 10 if side == "left" else view["x"] + view["width"] - 10
        hold_at(page, start, (x, start[1]))
        during, lifted = columns_step.scrolled(page), dragging(page)
        page.mouse.up()
        page.wait_for_timeout(300)
        settle(page)
        got[f"edge-{side}"] = (lifted and during == before, (before, during, lifted))

    page.reload()
    settle(page)
    columns_step.scroll_to(page)
    row = step10.task_row(page, "Book the fiddle band")
    row.hover()
    grip = row.locator(".task-row__grip")
    grip.scroll_into_view_if_needed()
    overflow = f"() => getComputedStyle({VIEW}).overflowX"
    rest = page.evaluate(overflow)
    box = grip.bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.down()
    seen = set()
    for _ in range(10):
        page.wait_for_timeout(50)
        seen.add(page.evaluate(overflow))
    page.mouse.up()
    page.wait_for_timeout(100)
    seen.add(page.evaluate(overflow))
    got["press"] = (seen == {rest}, (rest, sorted(seen)))

    context.close()
    jumps = {}
    for bars in ("overlay", "room"):
        # Its own context; with room, the scrollbars are styled before the page draws them:
        # WebKit keeps a scroller's overlay bar when the style comes later.
        context = browser.new_context(
            base_url=base, viewport=columns_step.DESK, storage_state=state
        )
        if bars == "room":
            context.add_init_script(
                "document.addEventListener('DOMContentLoaded', () => {"
                " const s = document.createElement('style');"
                f" s.textContent = {BARS!r}; document.head.append(s); }});"
            )
        page = context.new_page()
        for end, title, other in (
            ("top", "Book the fiddle band", "Hire the stage crew"),
            ("bottom", "Stall 28", "Stall 25"),
        ):
            page.goto(f"/p/{world.fair}")
            settle(page)
            columns_step.scroll_to(page)
            page.evaluate(f"(end) => {{ {VIEW}.scrollTop = end === 'top' ? 0 : 1e6; }}", end)
            row = step10.task_row(page, title)
            row.hover()
            grip = row.locator(".task-row__grip")
            grip.scroll_into_view_if_needed()
            ref = step10.task_row(page, other).get_attribute("id")
            where = (
                f"() => [{VIEW}.scrollTop,"
                f" document.getElementById('{ref}').getBoundingClientRect().top,"
                f" {VIEW}.offsetHeight - {VIEW}.clientHeight]"
            )
            before = page.evaluate(where)
            start = lift(page, grip)
            hold_at(page, start, (start[0] + 200, start[1]), ms=500)
            during, lifted = page.evaluate(where), dragging(page)
            page.mouse.up()
            page.wait_for_timeout(300)
            settle(page)
            after = page.evaluate(where)
            moved = max(abs(during[0] - before[0]), abs(after[0] - before[0]))
            bar = before[2]
            if bars == "overlay" or end == "top":
                held = before[:2] == during[:2] == after[:2]
            else:  # within the bar's height of the bottom, it may move by up to that height
                held = moved <= bar
            sane = bar == 0 if bars == "overlay" else bar > 0
            jumps[f"{bars} {end}"] = (
                lifted and sane and held,
                {"before": before, "during": during, "after": after, "lifted": lifted},
            )
        if bars == "overlay":
            # Held at the bottom edge of a list scrolled to its bottom, then let go there: the
            # view stays where the drag left it, with nothing to give back after the drop.
            page.goto(f"/p/{world.fair}")
            settle(page)
            page.evaluate(f"() => {{ {VIEW}.scrollTop = 1e6; }}")
            row = step10.task_row(page, "Stall 25")
            row.hover()
            grip = row.locator(".task-row__grip")
            grip.scroll_into_view_if_needed()
            view = page.locator(".view").bounding_box()
            start = lift(page, grip)
            hold_at(page, start, (start[0], view["y"] + view["height"] - 10))
            held, lifted = page.evaluate(f"() => {VIEW}.scrollTop"), dragging(page)
            page.mouse.up()
            page.wait_for_timeout(600)
            settle(page)
            final = page.evaluate(f"() => {VIEW}.scrollTop")
            jumps["overlay end"] = (lifted and final == held, {"held": held, "final": final})
        context.close()
    got["no-jump"] = (all(ok for ok, _ in jumps.values()), {e: v for e, (_, v) in jumps.items()})

    context = browser.new_context(
        base_url=base, viewport={"width": 1280, "height": 500}, storage_state=state
    )
    page = context.new_page()
    page.goto(f"/p/{world.fair}")
    settle(page)
    row = step10.task_row(page, "Rent the tents")
    row.hover()
    page.evaluate(f"() => {{ {VIEW}.scrollTop = 0; }}")
    room = page.evaluate(f"() => {VIEW}.scrollHeight - {VIEW}.clientHeight")
    view = page.locator(".view").bounding_box()
    start = lift(page, row.locator(".task-row__grip"))
    before = page.evaluate(f"() => {VIEW}.scrollTop")
    hold_at(page, start, (view["x"] + 400, view["y"] + view["height"] - 10))
    during, lifted = page.evaluate(f"() => {VIEW}.scrollTop"), dragging(page)
    page.mouse.up()
    page.wait_for_timeout(300)
    got["down"] = (lifted and room > 100 and during - before > 40, (room, before, during, lifted))
    context.close()
    return got


def board_check(browser, base: str, state: dict, world) -> tuple:
    context = browser.new_context(
        base_url=base, viewport={"width": 1024, "height": 800}, storage_state=state
    )
    page = context.new_page()
    page.goto(f"/p/{world.fair}")
    settle(page)
    if not page.locator("#board").count():
        board_step.show_as(page, "Board")
    page.evaluate("() => { document.querySelector('.board').scrollLeft = 0; }")
    room = page.evaluate(
        "() => { const b = document.querySelector('.board');"
        " return b.scrollWidth - b.clientWidth; }"
    )
    box = page.locator(".board").bounding_box()
    card = board_step.card(page, "Sketch the stall map")
    card.hover()
    start = lift(page, card.locator(".task-card__grip"))
    hold_at(page, start, (box["x"] + box["width"] - 10, box["y"] + 120))
    during = page.evaluate("() => document.querySelector('.board').scrollLeft")
    lifted = dragging(page)
    page.mouse.up()
    page.wait_for_timeout(300)
    context.close()
    return (lifted and room > 100 and during > 100, (room, during, lifted))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--expect", choices=("fixed", "base"), required=True)
    parser.add_argument("--port", type=int, default=8863)
    parser.add_argument("--engine", choices=("chromium", "webkit"), action="append")
    args = parser.parse_args()
    engines = args.engine or ["chromium", "webkit"]
    wrong: list[str] = []
    with (
        tempfile.TemporaryDirectory(prefix="cairn-drag-scroll-") as scratch,
        sync_playwright() as pw,
    ):
        root = Path(scratch)
        list_world = seed_list(root / "list")
        board_world = board_step.seed(root / "board")
        first = pw.chromium.launch()
        with step10.serve(root / "list", args.port) as base:
            list_state = board_step.session(first, base, "ada")
        with step10.serve(root / "board", args.port + 1) as base:
            board_state = board_step.session(first, base, "ada")
        first.close()
        for engine in engines:
            launch: Callable = getattr(pw, engine).launch
            options = {"ignore_default_args": ["--hide-scrollbars"]} if engine == "chromium" else {}
            browser = launch(**options)
            print(f"{engine} {browser.version}", flush=True)
            run = root / engine
            shutil.copytree(root / "list", run / "list")
            shutil.copytree(root / "board", run / "board")
            with (
                step10.serve(run / "list", args.port) as list_base,
                step10.serve(run / "board", args.port + 1) as board_base,
            ):
                got = list_checks(browser, list_base, list_state, list_world, engine)
                got["board"] = board_check(browser, board_base, board_state, board_world)
            browser.close()
            for check in CHECKS:
                passed, measured = got[check]
                want = args.expect == "fixed" or check not in BASE_FAILS[engine]
                verdict = "ok" if passed == want else "WRONG"
                if passed != want:
                    wrong.append(f"{engine} {check}")
                said, wanted = ("pass" if p else "fail" for p in (passed, want))
                print(f"  {verdict:5} {check:10} {said} (expected {wanted}): {measured}")
    print(f"{'ok' if not wrong else 'WRONG: ' + ', '.join(wrong)} (expect {args.expect})")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
