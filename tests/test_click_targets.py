"""What a document-level click listener acts on is a control.

Cairn's scripts handle most clicks with one listener on `document` that finds its target by a
`data-*` hook (`event.target.closest("[data-close-drawer]")`). WebKit on touch (iOS Safari,
Linux's WebKit) fires `click` from a tap only on an element that is itself clickable: a control,
or one with a click listener of its own. A listener on `document` doesn't count, so a plain
element carrying a hook works with a mouse and does nothing when tapped. Every element that
carries a hook is therefore a `<button>`, or an `<a>` with an `href` (without one it isn't a
link), in every template that draws it.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path

import cairn.web

WEB = Path(cairn.web.__file__).parent
SCRIPTS = [WEB / "static/js/cairn.js", WEB / "static/js/palette.js"]  # Cairn's own, not vendored
LISTENER = re.compile(
    r"""\b(?:document|document\.body|window)\.addEventListener\(\s*["']click["']"""
)


def delegated_hooks() -> dict[str, str]:
    """Each `data-*` hook a `document` click listener finds with `closest(…)`, and its script.

    A listener's body runs from its `document.addEventListener("click", …` line (or `body`'s, or
    `window`'s) to the first line after it that closes at the same indent."""
    hooks = {}
    for script in SCRIPTS:
        lines = script.read_text().splitlines()
        for start, line in enumerate(lines):
            if not LISTENER.search(line):
                continue
            indent = line[: len(line) - len(line.lstrip())]
            end = next(i for i in range(start + 1, len(lines)) if lines[i].startswith(indent + "}"))
            body = "\n".join(lines[start : end + 1])
            for selector in re.findall(r"""closest\(\s*["']([^"']*)["']""", body):
                for hook in re.findall(r"\[(data-[\w-]+)\]", selector):
                    hooks[hook] = script.name
    return hooks


class Hooked(HTMLParser):
    """Every start tag carrying one of the hooks: (template, line, tag, hook), the tag `a` only
    when it has an `href`."""

    def __init__(self, hooks: set[str]):
        super().__init__(convert_charrefs=True)
        self.hooks = hooks
        self.template = ""
        self.found: list[tuple[str, int, str, str]] = []

    def handle_starttag(self, tag, attrs):
        names = {name for name, _ in attrs}
        if tag == "a" and "href" not in names:
            tag = "a (no href)"
        for name in names & self.hooks:
            self.found.append((self.template, self.getpos()[0], tag, name))


def hooked_elements(hooks: set[str]) -> list[tuple[str, int, str, str]]:
    parser = Hooked(hooks)
    for template in sorted((WEB / "templates").rglob("*.html")):
        parser.reset()
        parser.template = str(template.relative_to(WEB / "templates"))
        parser.feed(template.read_text())
        parser.close()
    return parser.found


def test_the_drawers_close_hook_is_read_from_a_document_click_listener():
    # The reading below has to find the hooks it guards, or it passes on nothing.
    hooks = delegated_hooks()
    assert hooks.get("data-close-drawer") == "cairn.js", hooks
    assert hooks.get("data-close-palette") == "palette.js", hooks


def test_every_element_a_document_click_listener_acts_on_is_a_control():
    hooks = delegated_hooks()
    assert hooks, "found no document click listener's hooks"
    found = hooked_elements(set(hooks))
    drawn = {hook for _, _, _, hook in found}
    assert drawn == set(hooks), f"no template draws {sorted(set(hooks) - drawn)}"
    plain = [
        f"<{tag} {hook}> in {where}:{line}"
        for where, line, tag, hook in found
        if tag not in ("button", "a")
    ]
    assert not plain, f"a tap in WebKit on touch never clicks these: {plain}"
