"""Pytest plugin: the census of template asks whose answer the handler hadn't settled.

Run from the worktree root (the P2 gate runs it as the suite's one run):

    PYTHONPATH=spec/pane-rights-before-render/verify uv run pytest -p asks_plugin \
        --asks-out <file>.json

Wraps the two template globals before any app is built; each ask whose answer the request
hadn't already settled is recorded as (handler, action, innermost template), before the global
answers or raises. Nothing else changes, so the suite's own verdicts stand. An empty list means
no test drew an unsettled ask, including one that tolerated the error it raises.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

from jinja2 import pass_context

from cairn.web import http

SEEN: Counter = Counter()


def _where(request) -> str:
    handler = request.scope.get("route_handler")
    fn = getattr(handler, "fn", None)
    name = getattr(fn, "__qualname__", None) or getattr(handler, "handler_name", "?")
    module = getattr(fn, "__module__", "?").rsplit(".", 1)[-1]
    return f"{module}.{name} {request.method}"


def _template() -> str:
    frame = sys._getframe(2)
    while frame is not None:
        name = frame.f_code.co_filename
        if name.endswith(".html"):
            return name.rsplit("/templates/", 1)[-1]
        frame = frame.f_back
    return "?"


def served(request) -> bool:
    """A signed-in request the app is serving: a test that calls a global by hand, with a
    stand-in request (no route handler), asks on purpose and is not counted."""
    scope = getattr(request, "scope", None) or {}
    return scope.get("user") is not None and scope.get("route_handler") is not None


def pytest_addoption(parser):
    parser.addoption("--asks-out", default=None)


def pytest_configure(config):
    real, real_blockers = http.can_edit, http.blockers

    @pass_context
    def can_edit(context, target, action):
        request = context.get("request")
        if served(request) and (action, target) not in request.scope.get("cairn.can_edit", {}):
            SEEN[(_where(request), action, _template())] += 1
        return real(context, target, action)

    @pass_context
    def blockers(context, task_id):
        request = context.get("request")
        if served(request) and task_id not in request.scope.get(http.BLOCKERS, {}):
            SEEN[(_where(request), "blockers", _template())] += 1
        return real_blockers(context, task_id)

    http.can_edit, http.blockers = can_edit, blockers


def pytest_unconfigure(config):
    out = config.getoption("--asks-out")
    rows = [
        {"handler": h, "action": a, "template": t, "asks": n}
        for (h, a, t), n in sorted(SEEN.items())
    ]
    if out:
        Path(out).write_text(json.dumps(rows, indent=1) + "\n")
