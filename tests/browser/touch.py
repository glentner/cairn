"""Smoke step 25: a row dragged by its grip with a finger, and a list swiped, on a phone.

    uv run python -m tests.browser.touch                  # the step; prints each check
    uv run python -m tests.browser.touch --shots DIR      # and a picture of the list after

It seeds step 19's Book Fair (`redraw.seed`: Ada's project, one section of 40 stalls), serves
Cairn on 127.0.0.1 (port 8803 unless --port), and signs Ada in at step 10's phone size (393 by
852, touch, an iPhone's user agent, so SortableJS takes the pointer-event path it takes on an
iPhone). In the engine `engine.py` names:

- `touch-drag`, in both engines: Stall 02 dragged by its grip to below Stall 05 lands there, its
  move is answered, and a reload keeps it. Playwright has no touch drag, so the finger is made
  the way each engine allows: in Chromium, trusted touches through CDP; in WebKit, which has no
  CDP and, on a Mac, no `Touch` constructor, the touch-type pointer events an iPhone's Safari
  gives SortableJS, made in the page.
- `swipe`, in both engines: a swipe up on Stall 02's title, not its grip, lifts no row and moves
  nothing, then or after a reload. In Chromium it also scrolls the list by more than three rows;
  only trusted touches show the engine choosing scroll over drag, and events made in the page
  never scroll, so WebKit's run says it skipped that part.

The pieces (`seed`, `touch`) are importable, for the full smoke to run as its step 25.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

from playwright.sync_api import Browser, Page, sync_playwright

from tests.browser import engine, redraw, step10
from tests.browser.sorting import settle

PORT = 8803
MOVED, BELOW = "Stall 02", "Stall 05"

# A finger made in the page: touch-type pointer events, each sent to what lies under it, as a
# browser sends them, with a pause between moves. Resolves once the finger is lifted.
MADE = """async (points) => {
  const pause = (ms) => new Promise((done) => setTimeout(done, ms));
  const under = ([x, y]) => document.elementFromPoint(x, y) || document.body;
  const send = (type, [x, y], target) => target.dispatchEvent(new PointerEvent(type, {
    bubbles: true, cancelable: true, composed: true, pointerId: 23, pointerType: 'touch',
    isPrimary: true, clientX: x, clientY: y, buttons: type === 'pointerup' ? 0 : 1,
  }));
  send('pointerdown', points[0], under(points[0]));
  for (const point of points.slice(1)) {
    await pause(40);
    send('pointermove', point, under(point));
  }
  await pause(300);
  send('pointerup', points.at(-1), under(points.at(-1)));
}"""


# Whether any row was lifted (SortableJS's chosen class) since the last `lifted()`.
WATCH_LIFTS = """() => {
  window.cairnLifted = false;
  new MutationObserver(() => {
    if (document.querySelector('.is-chosen')) window.cairnLifted = true;
  }).observe(document.body, { subtree: true, attributes: true, attributeFilter: ['class'] });
}"""


def seed(data: Path) -> SimpleNamespace:
    return redraw.seed(data)


def finger(page: Page, points: list[tuple[float, float]]) -> str:
    """Put a finger down at the first point, move it through the rest, lift it at the last; say
    how the touches were made."""
    if engine.webkit():
        page.evaluate(MADE, [list(p) for p in points])
        return "touch-type pointer events made in the page"
    cdp = page.context.new_cdp_session(page)

    def send(kind: str, at: tuple[float, float] | None) -> None:
        touched = [{"x": at[0], "y": at[1], "id": 23}] if at else []
        cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": touched})

    send("touchStart", points[0])
    for point in points[1:]:
        page.wait_for_timeout(40)
        send("touchMove", point)
    page.wait_for_timeout(300)
    send("touchEnd", None)
    cdp.detach()
    return "trusted touches through CDP"


def stalls(page: Page) -> list[str]:
    titles = page.eval_on_selector_all(
        "#view .task-row .task-row__title", "els => els.map((e) => e.defaultValue ?? e.textContent)"
    )
    return [t.strip() for t in titles if t.strip().startswith("Stall")]


def middle(page: Page, selector: str) -> tuple[float, float]:
    box = page.locator(selector).bounding_box()
    assert box, f"nothing to touch at {selector}"
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def path(start: tuple[float, float], end: tuple[float, float], steps: int = 12) -> list:
    (x, y), (to_x, to_y) = start, end
    return [(x + (to_x - x) * n / steps, y + (to_y - y) * n / steps) for n in range(steps + 1)]


def touch(browser: Browser, base: str, world: SimpleNamespace, shots: Path | None = None) -> None:
    """Each check prints as it passes; any failure raises."""

    def ok(name: str, what: str) -> None:
        print(f"  ok  {name}: {what}")

    context = step10.phone(browser, base)
    page = context.new_page()
    moves: list[int] = []
    page.on("response", lambda r: r.url.endswith("/move") and moves.append(r.status))
    step10.sign_in(page, "ada")
    page.goto(f"/p/{world.fair}")
    settle(page)
    row = f"#task-{world.made[MOVED]}"
    before = stalls(page)
    assert before.index(MOVED) < before.index(BELOW), before

    page.locator(row).scroll_into_view_if_needed()
    page.evaluate(WATCH_LIFTS)
    top = page.evaluate("document.getElementById('view').scrollTop")
    tall = page.locator(row).bounding_box()["height"]
    start = middle(page, f"{row} .task-row__name")
    made = finger(page, path(start, (start[0], start[1] - 300)))
    page.wait_for_timeout(300)
    scrolled = page.evaluate("document.getElementById('view').scrollTop") - top
    assert not page.evaluate("window.cairnLifted"), f"{made}: a swipe on a title lifted a row"
    assert not moves, f"{made}: a swipe on a title moved a row: {moves}"
    if engine.only(
        "chromium",
        "swipe scrolls the list",
        "only trusted touches show the engine choosing scroll over drag, and WebKit has none",
    ):
        assert scrolled > 3 * tall, f"the swipe scrolled the list {scrolled} px, not 3 rows"
    page.reload()
    settle(page)
    assert stalls(page) == before, stalls(page)
    ok("swipe", f"a swipe up on a title lifted no row and moved none; scrolled {scrolled} px")

    page.locator(row).scroll_into_view_if_needed()
    grip = middle(page, f"{row} .task-row__grip")
    under = page.evaluate(
        "([x, y]) => { const e = document.elementFromPoint(x, y)?.closest('.task-row__grip');"
        " return e ? e.closest('.task-row').id : null; }",
        list(grip),
    )
    assert under == row[1:], f"a finger at the grip's middle touches {under}, not {row[1:]}'s grip"
    below = page.locator(f"#task-{world.made[BELOW]}").bounding_box()
    made = finger(page, path(grip, (grip[0], below["y"] + below["height"] * 0.75)))
    page.wait_for_timeout(800)
    shown = stalls(page)
    assert shown.index(MOVED) == shown.index(BELOW) + 1, f"{made}: not moved: {shown[:6]}"
    assert moves == [200], f"{made}: the move answered {moves}"
    page.reload()
    settle(page)
    kept = stalls(page)
    assert kept == shown, f"{made}: a reload shows {kept[:6]}, not {shown[:6]}"
    step10.shoot(page, shots, "touch-after-drag")
    ok("touch-drag", f"{MOVED} dragged by its grip below {BELOW}, kept on reload ({made})")
    context.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--shots", type=Path, default=None, help="save screenshots here")
    parser.add_argument("--headed", action="store_true", help="show the browser")
    args = parser.parse_args()
    if args.shots:
        args.shots.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="cairn-touch-") as scratch:
        data = Path(scratch) / "data"
        world = seed(data)
        with step10.serve(data, args.port) as base, sync_playwright() as playwright:
            browser = engine.launch(playwright, args.headed)
            step10.watch(browser)
            try:
                print(f"step 25 in {engine.name()} at {step10.PHONE['width']} px against {base}")
                touch(browser, base, world, args.shots)
            finally:
                browser.close()
    if logged := step10.taken():
        print(f"step 25 FAILED: the console logged {logged}")
        return 1
    print("step 25 passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
