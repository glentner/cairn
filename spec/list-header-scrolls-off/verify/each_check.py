"""Each of step 18's checks of a project's header and the lines around it, run alone, with its
verdict: so a red on the base shows which check fails, and why, rather than the first only.

    PYTHONPATH=. uv run python spec/list-header-scrolls-off/verify/each_check.py \
        --port 9078 --expect base     # on the base's cairn.css: what must fail, fails
    PYTHONPATH=. uv run python spec/list-header-scrolls-off/verify/each_check.py \
        --port 9078 --expect fixed    # on the cycle's: every check passes

Run from the worktree's root. It seeds step 18's world (`tests.browser.columns.seed`), serves
Cairn on 127.0.0.1:PORT and, at each of step 18's header widths (`columns.SHAPES`), runs on the
County Fair: the header unscrolled where main draws it (`rest`) and going up with the page
(`goes_up`); scrolled to the right end, the header in view, having moved as far as a section's
head did (`pinned`), and its menu by its control (`menu`); and on the archived, empty Winter
Fair, the notice and the message in view at the left end (`lines-left`) and at the right end
(`lines-right`). On the phone, the header the view's content box (`phone`). It prints one line
per check, `RED` or `GREEN` and the first line of a failure, and exits 0 only when every verdict
is the one `--expect` names:

    base:  pinned and lines-right red at every width, lines-left red at 1024 (at 1440 the
           fair's list is only so wide that its message, centred on the list, still shows);
           rest, goes_up, menu and phone green
    fixed: every check green

`menu` is green on the base too: Playwright scrolls the control into view before it clicks,
so it guards the menu's placement under a pinned header and is not the base's defect.
Footprint: one server and one headless Chromium, about 400 MB.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

from tests.browser import columns, step10
from tests.browser.sorting import phone, settle

# The checks expected red, by (width, check); every other check is expected green.
EXPECT = {
    "base": {
        *((shape, check) for shape, _ in columns.SHAPES for check in ("pinned", "lines-right")),
        ("1024", "lines-left"),
        ("1024 touch", "lines-left"),
    },
    "fixed": set(),
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--expect", choices=sorted(EXPECT), required=True)
    args = parser.parse_args()
    verdicts: list[tuple[str, str, bool, str]] = []

    def check(shape: str, name: str, run) -> None:
        try:
            run()
            verdicts.append((shape, name, True, ""))
        except AssertionError as error:
            verdicts.append((shape, name, False, str(error).splitlines()[0][:160]))

    with tempfile.TemporaryDirectory(prefix="cairn-each-") as scratch:
        world = columns.seed(Path(scratch) / "data")
        with step10.serve(Path(scratch) / "data", args.port) as base, sync_playwright() as pw:
            browser = pw.chromium.launch()
            for shape, options in columns.SHAPES:
                page = browser.new_context(base_url=base, **options).new_page()
                step10.sign_in(page, "ada")
                page.goto(f"/p/{world.fair}")
                settle(page)
                check(shape, "rest", lambda page=page: columns.at_rest(page))
                rest = page.locator(".project__header").evaluate(columns._BOX)
                check(shape, "goes_up", lambda page=page, rest=rest: columns.goes_up(page, rest))
                check(shape, "pinned", lambda page=page: columns.header_pins(page))
                columns.scroll_to(page)
                check(shape, "menu", lambda page=page: columns.menu_beside(page))
                page.goto(f"/p/{world.winter}")
                settle(page)
                check(shape, "lines-left", lambda page=page: columns.lines_in_view(page))
                columns.scroll_to(page)
                check(shape, "lines-right", lambda page=page: columns.lines_in_view(page))
                page.context.close()
            small = phone(browser, base).new_page()
            step10.sign_in(small, "ada")
            small.goto(f"/p/{world.fair}")
            settle(small)

            def on_phone() -> None:
                content = small.evaluate(columns._CONTENT)
                header = small.locator(".project__header").evaluate(columns._BOX)
                assert columns.near(header["left"], content["left"]), (header, content)
                assert columns.near(header["right"], content["right"]), (header, content)

            check("375", "phone", on_phone)
            browser.close()

    want = EXPECT[args.expect]
    wrong = 0
    for shape, name, passed, why in verdicts:
        expected = (shape, name) not in want
        wrong += passed != expected
        mark = "" if passed == expected else "  <- not as expected"
        print(f"{'GREEN' if passed else 'RED  '} {shape:<10} {name:<12} {why}{mark}")
    print(f"{len(verdicts)} checks, {wrong} not as --expect {args.expect} says")
    return 1 if wrong or not verdicts else 0


if __name__ == "__main__":
    sys.exit(main())
