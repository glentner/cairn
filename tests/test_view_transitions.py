"""Only a navigation runs a view transition.

A view transition snapshots the whole page and cross-fades it, which for a swap in place (a
task's subtasks opening, the pane, a row redrawn) costs about 300 ms before the change shows
and makes the rows below it jump. So htmx's global setting is off, and a swap asks for one
(`transition:true` in its `hx-swap`) only where it takes the view to another page: it targets
`#view` and pushes that page's URL.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import cairn.web

TEMPLATES = Path(cairn.web.__file__).parent / "templates"
TAG = re.compile(r"<[a-z][^<>]*>", re.S)
CONFIG = re.compile(r"""<meta name="htmx-config" content='([^']*)'>""")


def asking() -> list[tuple[str, str]]:
    """Each tag in the templates whose swap asks for a view transition, and its template."""
    return [
        (path.relative_to(TEMPLATES).as_posix(), tag)
        for path in sorted(TEMPLATES.rglob("*.html"))
        for tag in TAG.findall(path.read_text())
        if "transition:true" in tag
    ]


def test_htmx_runs_no_transition_unless_asked():
    config = json.loads(CONFIG.search((TEMPLATES / "base.html").read_text()).group(1))
    assert config["globalViewTransitions"] is False


def test_only_a_navigation_asks_for_a_transition():
    tags = asking()
    assert any(name == "components/sidebar.html" for name, _ in tags), "the sidebar's links"
    for name, tag in tags:
        assert 'hx-target="#view"' in tag, (name, tag)
        pushed = re.search(r'hx-push-url="([^"]*)"', tag)
        assert pushed and pushed.group(1) != "false", (name, tag)


def test_a_chevron_swaps_its_branch_without_one():
    row = (TEMPLATES / "components/task_row.html").read_text()
    chevron = next(tag for tag in TAG.findall(row) if "task-row__chev" in tag)
    assert 'hx-swap="outerHTML"' in chevron
