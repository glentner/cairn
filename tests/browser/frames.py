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


LAYER = PAGE + (
    '<div style="position: fixed; inset: 0 auto 0 0; width: 300px; transform: translateX(-100%);'
    ' box-shadow: 0 0 9px #000; transition: transform 0.4s">drawer</div>'
)


def layered(browser: Browser) -> None:
    """A plain page with a fixed, moved-aside panel, as Cairn's drawer is."""
    for label, options in (("desk", {}), ("phone", {"is_mobile": True, "has_touch": True})):
        page = browser.new_context(viewport={"width": 393, "height": 852}, **options).new_page()
        page.route(
            "http://probe.test/**", lambda r: r.fulfill(body=LAYER, content_type="text/html")
        )
        page.goto("http://probe.test/")
        print(f"frames layered {label}: {json.dumps(page.evaluate(MEASURE))}")
        page.context.close()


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


def frames_now(page: Page) -> int:
    return page.evaluate(MEASURE)["frames"]


def signed_in(browser: Browser, base: str, how: str) -> Page:
    if how == "desk":
        context = browser.new_context(base_url=base, viewport={"width": 1280, "height": 900})
    elif how == "phone-no-worker":
        context = step10.phone(browser, base, service_workers="block")
    else:
        context = step10.phone(browser, base)
    page = context.new_page()
    step10.sign_in(page, "ada")
    return page


TAPS = """<!doctype html><meta name=viewport content="width=device-width, initial-scale=1">
<style>div { height: 120px; margin: 8px; background: #ddd; } .hand { cursor: pointer; }</style>
<div id=plain>plain</div><div id=hand class=hand>cursor: pointer</div><div id=own>own listener</div>
<script>
  window.heard = [];
  for (const type of ['touchstart', 'touchend', 'pointerdown', 'pointerup', 'mousedown', 'click'])
    document.addEventListener(type, (e) =>
      heard.push(`${e.target.id || e.target.className}:${type}`));
  document.getElementById('own').addEventListener('click', () => {});
</script>"""

LISTEN = """() => { window.heard = [];
  for (const type of ['touchstart', 'touchend', 'pointerdown', 'pointerup', 'mousedown', 'click'])
    document.addEventListener(type, (e) => heard.push(`${e.target.className}:${type}`)); }"""


def taps(browser: Browser) -> None:
    """Which elements a tap clicks: one with no listener of its own (the document listens), one
    with `cursor: pointer`, and one with its own click listener."""
    context = browser.new_context(
        viewport={"width": 393, "height": 852}, is_mobile=True, has_touch=True
    )
    page = context.new_page()
    page.route("http://probe.test/**", lambda r: r.fulfill(body=TAPS, content_type="text/html"))
    page.goto("http://probe.test/")
    page.wait_for_timeout(1000)
    for target in ("plain", "hand", "own"):
        page.evaluate("window.heard = []")
        box = page.locator(f"#{target}").bounding_box()
        page.touchscreen.tap(box["x"] + 50, box["y"] + 50)
        page.wait_for_timeout(500)
        print(f"frames tap on {target}: {page.evaluate('window.heard')}")
    context.close()


def drawer(browser: Browser) -> None:
    """Cairn's drawer: what a tap on its scrim does, as it is and with `cursor: pointer`."""
    with tempfile.TemporaryDirectory(prefix="cairn-frames-") as scratch:
        data = Path(scratch) / "data"
        step10.seed(data)
        with step10.serve(data, 9091) as base:
            page = step10.phone(browser, base).new_page()
            step10.sign_in(page, "ada")
            page.evaluate(LISTEN)
            for way in ("as it is", "with cursor: pointer"):
                if way != "as it is":
                    page.add_style_tag(content=".scrim { cursor: pointer; }")
                page.locator(".topbar__menu").tap()
                page.wait_for_timeout(1000)
                page.evaluate("window.heard = []")
                page.touchscreen.tap(370, 600)
                page.wait_for_timeout(1000)
                print(
                    f"frames cairn scrim tap {way}: {page.evaluate(SAMPLE)}; "
                    f"{page.evaluate('window.heard')}"
                )
                if page.evaluate(SAMPLE).startswith("open"):
                    page.keyboard.press("Escape")
                    page.wait_for_timeout(800)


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
        taps(browser)
        drawer(browser)
        browser.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
