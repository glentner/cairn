"""The browser smoke's `serve`: a server slow to stop is killed and said, never the step's result.

A step's result is what its block raised or didn't. Before, a server that took longer than the
stop timeout raised from `serve`'s cleanup and replaced it, failing a step that had passed. These
tests run `serve` as the smoke does, against a stand-in `cairn` put first on PYTHONPATH, so
`python -m cairn serve` starts it instead: it answers /healthz and, when told to, ignores SIGTERM.
No browser; a half-second grace keeps them quick.
"""

from __future__ import annotations

import os
import socket
import time
from pathlib import Path

import pytest

from tests.browser import step10

GRACE = 0.5

STAND_IN = """\
import os, signal, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

data = Path(os.environ["CAIRN_DATA"])
(data / "pid").write_text(str(os.getpid()))
if os.environ.get("STAND_IN_STUBBORN"):
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
else:
    def stop(*_):
        print("stand-in: stopping", flush=True)
        os._exit(0)
    signal.signal(signal.SIGTERM, stop)


class Health(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args):
        pass


port = int(sys.argv[sys.argv.index("--port") + 1])
server = HTTPServer(("127.0.0.1", port), Health)
print("stand-in: holding the MCP session open", flush=True)
server.serve_forever()
"""


@pytest.fixture
def stand_in(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A data directory for `serve`, with the stand-in `cairn` in front of the real one."""
    package = tmp_path / "stand-in" / "cairn"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("")  # a regular package: a namespace one loses to cairn
    (package / "__main__.py").write_text(STAND_IN)
    monkeypatch.setenv("PYTHONPATH", str(package.parent))
    monkeypatch.delenv("STAND_IN_STUBBORN", raising=False)
    data = tmp_path / "data"
    data.mkdir()
    return data


@pytest.fixture
def stubborn(stand_in: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("STAND_IN_STUBBORN", "1")
    return stand_in


@pytest.fixture
def port() -> int:
    """A port the OS has free now, away from the ports the smoke binds."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def gone(data: Path) -> bool:
    try:
        os.kill(int((data / "pid").read_text()), 0)
    except ProcessLookupError:
        return True
    return False


def log_of(data: Path) -> str:
    text = (data / "serve.log").read_text()
    assert "stand-in: holding" in text, "the stand-in didn't run; the real cairn may have"
    return text


def test_a_server_that_stops_in_time_is_asked_not_killed(stand_in, port, capsys):
    with step10.serve(stand_in, port, grace=GRACE) as base:
        assert base == f"http://127.0.0.1:{port}"
    assert "stand-in: stopping" in log_of(stand_in)
    assert gone(stand_in)
    assert capsys.readouterr().err == ""


def test_a_stubborn_server_is_killed_and_the_step_still_passes(stubborn, port, capsys):
    with step10.serve(stubborn, port, grace=GRACE):
        began = time.monotonic()
    took = time.monotonic() - began
    assert gone(stubborn)
    assert GRACE <= took < 5, took
    said = capsys.readouterr().err
    first = said.splitlines()[0]
    assert f"port {port}" in first and f"within {GRACE:g} s" in first and "killed" in first
    assert "stand-in: holding the MCP session open" in said  # the end of its log
    log_of(stubborn)


def test_the_steps_own_error_wins_over_a_stubborn_server(stubborn, port, capsys):
    with (
        pytest.raises(ValueError, match="the step's own failure"),
        step10.serve(stubborn, port, grace=GRACE),
    ):
        raise ValueError("the step's own failure")
    assert gone(stubborn)
    assert f"port {port}" in capsys.readouterr().err


def test_the_steps_own_error_wins_over_a_server_that_stops(stand_in, port, capsys):
    with (
        pytest.raises(ValueError, match="the step's own failure"),
        step10.serve(stand_in, port, grace=GRACE),
    ):
        raise ValueError("the step's own failure")
    assert gone(stand_in)
    assert capsys.readouterr().err == ""
