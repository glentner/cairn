"""Run one browser step module with the page's own focus() calls landing late.

    uv run python spec/smoke-serve-teardown/verify/late_focus.py tests.browser.palette --port 8975

Every context the step opens gets an init script that defers `HTMLElement.prototype.focus` by
LATE_FOCUS_MS (default 250 ms). Playwright's own focus and clicks run in its isolated world and
are not deferred, so only the page's programmatic focus moves arrive late: the race a one-shot
focus read loses. A step whose focus checks wait passes; one that reads focus once fails there.

Footprint: one Chromium and one `cairn serve`, the step module's own; nothing runs in parallel.
"""

from __future__ import annotations

import os
import runpy
import sys

from playwright.sync_api._generated import Browser

DELAY_MS = int(os.environ.get("LATE_FOCUS_MS", "250"))
LATE = f"""(() => {{
  const focus = HTMLElement.prototype.focus;
  HTMLElement.prototype.focus = function (...args) {{
    setTimeout(() => focus.apply(this, args), {DELAY_MS});
  }};
}})();"""

made = Browser.new_context


def new_context(self, *args, **kwargs):
    context = made(self, *args, **kwargs)
    context.add_init_script(LATE)
    return context


def main() -> None:
    module, *rest = sys.argv[1:]
    sys.path.insert(0, os.getcwd())  # as `python -m` would, from the repo's root (-I drops it)
    Browser.new_context = new_context
    print(f"late_focus: {module}, the page's focus() deferred {DELAY_MS} ms", flush=True)
    sys.argv = [module, *rest]
    runpy.run_module(module, run_name="__main__", alter_sys=True)


main()
