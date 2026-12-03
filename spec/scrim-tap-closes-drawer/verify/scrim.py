"""The drawer's scrim: a tap closes the drawer, and it looks and reads as before.

    uv run python -I spec/scrim-tap-closes-drawer/verify/scrim.py [--port 9253]

Run from the worktree root. Seeds a throwaway data directory (tests/browser/step10's made-up
people), serves Cairn on 127.0.0.1:PORT and, in Chromium and in WebKit, at the phone viewport
with touch on (step10's `phone`), checks:

- the scrim is `<button type="button" tabindex="-1" aria-hidden="true">` carrying
  `data-close-drawer`, so a tap clicks it in WebKit on touch too;
- closed: it is drawn but invisible and lets taps through (opacity 0, pointer-events none);
- open: it covers the viewport, above the page and below the drawer, in the base's colour
  (rgba(0, 0, 0, 0.24), z-index 45, on base e6659bc), with no border, padding or margin of a
  button's own; Tab, pressed past every item in the drawer, never lands on it;
- a tap on it (370, 600) closes the drawer; then, opened again, a mouse click there closes it;
- at 1280 px wide it isn't drawn at all.

macOS's WebKit clicks whatever a tap lands on, so the tap passing here doesn't show Linux's
WebKit; the element being a control is what does (tests/test_click_targets.py). Prints each
check's precondition and result; red (exit 1) on the first failure.
Footprint: one Cairn server and one browser at a time, a few hundred MB.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from playwright.sync_api import sync_playwright  # noqa: E402

from tests.browser.step10 import phone, seed, serve, sign_in  # noqa: E402

LOOK = """() => {
  const s = document.querySelector('.scrim'); const st = getComputedStyle(s);
  const r = s.getBoundingClientRect();
  return {tag: s.tagName.toLowerCase(), type: s.getAttribute('type'),
    tabindex: s.getAttribute('tabindex'),
    hidden: s.getAttribute('aria-hidden'), hook: s.hasAttribute('data-close-drawer'),
    display: st.display, opacity: st.opacity, events: st.pointerEvents, bg: st.backgroundColor,
    z: st.zIndex, border: st.borderTopWidth + ' ' + st.borderLeftWidth,
    padding: st.paddingTop + ' ' + st.paddingLeft,
    margin: st.marginTop + ' ' + st.marginLeft, box: [r.x, r.y, r.width, r.height],
    view: [innerWidth, innerHeight], hit: document.elementFromPoint(370, 600)?.className || ''};
}"""
OPEN = "document.documentElement.classList.contains('drawer-open')"


def check(ok: bool, what: str, seen: object) -> None:
    print(f"  {'ok ' if ok else 'red'} {what}: {seen}")
    if not ok:
        raise SystemExit(1)


def engine(pw, name: str, base: str) -> None:
    browser = getattr(pw, name).launch()
    try:
        print(name)
        page = phone(browser, base).new_page()
        sign_in(page, "ada")
        look = page.evaluate(LOOK)
        check(
            (look["tag"], look["type"], look["tabindex"], look["hidden"], look["hook"])
            == ("button", "button", "-1", "true", True),
            "a button, out of the tab order and the tree, with the close hook",
            look,
        )
        closed = look["opacity"] == "0" and look["events"] == "none"
        check(closed, "closed: invisible, taps pass", look)
        page.locator(".topbar__menu").tap()
        page.wait_for_timeout(400)
        check(page.evaluate(OPEN), "the mark opens the drawer", True)
        look = page.evaluate(LOOK)
        check(
            look["box"] == [0, 0, *look["view"]]
            and look["bg"] == "rgba(0, 0, 0, 0.24)"
            and look["z"] == "45"
            and look["opacity"] == "1"
            and look["border"] == "0px 0px"
            and look["padding"] == "0px 0px"
            and look["margin"] == "0px 0px"
            and look["hit"] == "scrim",
            "open: covers the view in the base's colour, no button look, under the tap",
            look,
        )
        landed = []
        for _ in range(page.locator("#sidebar a[href], #sidebar button").count() + 2):
            page.keyboard.press("Tab")
            landed.append(page.evaluate("document.activeElement.className"))
        check("scrim" not in landed, "Tab never lands on the scrim", len(landed))
        page.touchscreen.tap(370, 600)
        page.wait_for_timeout(400)
        check(not page.evaluate(OPEN), "a tap on the scrim closes the drawer", "closed")
        page.locator(".topbar__menu").tap()
        page.wait_for_timeout(400)
        page.mouse.click(370, 600)
        page.wait_for_timeout(400)
        check(not page.evaluate(OPEN), "a mouse click on the scrim closes it", "closed")
        page.set_viewport_size({"width": 1280, "height": 800})
        look = page.evaluate(LOOK)
        check(look["display"] == "none", "wide: not drawn", look["display"])
    finally:
        browser.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=9253)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="cairn-scrim-gate-") as scratch:
        data = Path(scratch) / "data"
        seed(data)
        with serve(data, args.port) as base, sync_playwright() as pw:
            for name in ("chromium", "webkit"):
                engine(pw, name, base)
    print("ok  scrim")
    return 0


if __name__ == "__main__":
    sys.exit(main())
