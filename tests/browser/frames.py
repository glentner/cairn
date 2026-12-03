"""A diagnosis for CI's WebKit job, not a smoke step: does the engine's page clock run?

    uv run python -m tests.browser.frames --engine webkit

Prints, for one page and then for the first of two pages, how many animation frames run in a
second, whether a 300 ms CSS transition ends, and how long an `autofocus` field takes to get
the focus. Removed once the WebKit job is green.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import Browser, Page, sync_playwright

from tests.browser import engine, step10

PAGE = """<!doctype html><meta name=viewport content="width=device-width, initial-scale=1">
<style>.fade { opacity: 0; transition: opacity 300ms; } .fade.on { opacity: 1; }
.late { visibility: visible; }
.late.off { visibility: hidden; transition: visibility 0s linear 300ms; }</style>
<input id=a autofocus><input id=b>"""

MEASURE = """async () => {
  const frames = await new Promise((done) => {
    let n = 0; const end = performance.now() + 1000;
    const tick = (t) => { n += 1; if (t < end) requestAnimationFrame(tick); else done(n); };
    requestAnimationFrame(tick);
    setTimeout(() => done(n), 1500);
  });
  const box = document.createElement('div');
  box.className = 'fade';
  document.body.append(box);
  getComputedStyle(box).opacity;
  const ended = await new Promise((done) => {
    box.addEventListener('transitionend', () => done(true), { once: true });
    box.classList.add('on');
    setTimeout(() => done(false), 1500);
  });
  const opacity = getComputedStyle(box).opacity;
  const late = document.createElement('div');
  late.className = 'late'; late.textContent = 'late';
  document.body.append(late);
  getComputedStyle(late).visibility;
  late.classList.add('off');
  await new Promise((done) => setTimeout(done, 1000));
  const lateHidden = getComputedStyle(late).visibility;
  return { frames, transitionEnded: ended, opacity, lateHidden, hidden: document.hidden,
           visibility: document.visibilityState };
}"""


def focus_ms(page: Page) -> float | None:
    page.route(
        "http://probe.test/**", lambda route: route.fulfill(body=PAGE, content_type="text/html")
    )
    began = time.monotonic()
    page.goto("http://probe.test/")
    for _ in range(100):
        if page.evaluate("document.activeElement && document.activeElement.id") == "a":
            return round((time.monotonic() - began) * 1000)
        page.wait_for_timeout(50)
    return None


SAMPLE = """() => { const s = getComputedStyle(document.getElementById('sidebar'));
  return `${document.documentElement.classList.contains('drawer-open') ? 'open' : 'shut'} `
    + `${s.visibility} ${s.transform}`; }"""


def drawer(browser: Browser) -> None:
    """Cairn's own drawer at a phone's size: its style every 150 ms after opening and closing."""
    with tempfile.TemporaryDirectory(prefix="cairn-frames-") as scratch:
        data = Path(scratch) / "data"
        step10.seed(data)
        with step10.serve(data, 9091) as base:
            page = step10.phone(browser, base).new_page()
            began = time.monotonic()
            page.goto("/login")
            for _ in range(40):
                if page.evaluate("document.activeElement && document.activeElement.id") == "login":
                    break
                page.wait_for_timeout(50)
            print(f"frames cairn login autofocus: {round((time.monotonic() - began) * 1000)} ms")
            step10.sign_in(page, "ada")
            print(f"frames cairn page: {json.dumps(page.evaluate(MEASURE))}")
            for act, how in (
                ("open", lambda: page.locator(".topbar__menu").tap()),
                ("close", lambda: page.touchscreen.tap(370, 600)),
            ):
                how()
                seen = []
                for _ in range(10):
                    seen.append(page.evaluate(SAMPLE))
                    page.wait_for_timeout(150)
                print(f"frames cairn drawer {act}: {' | '.join(seen)}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--engine", choices=engine.ENGINES, default=None)
    args = parser.parse_args()
    if args.engine:
        engine.use(args.engine)
    with sync_playwright() as playwright:
        browser = engine.launch(playwright)
        print(f"frames: {engine.name()} {browser.version} on {sys.platform}")
        for label, options in (
            ("desk", {"viewport": {"width": 1280, "height": 900}}),
            (
                "phone",
                {"viewport": {"width": 393, "height": 852}, "is_mobile": True, "has_touch": True},
            ),
        ):
            one = browser.new_context(**options).new_page()
            ms = focus_ms(one)
            print(
                f"frames {label} one page: autofocus {ms} ms; {json.dumps(one.evaluate(MEASURE))}"
            )
            two = browser.new_context(**options).new_page()
            focus_ms(two)
            ms = focus_ms(one)
            print(
                f"frames {label} first of two: autofocus {ms} ms; "
                f"{json.dumps(one.evaluate(MEASURE))}"
            )
            one.bring_to_front()
            print(f"frames {label} brought to front: {json.dumps(one.evaluate(MEASURE))}")
        drawer(browser)
        browser.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
