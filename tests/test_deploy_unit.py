"""The example systemd unit, `deploy/cairn.service`, still starts Cairn.

The unit is documentation a site copies; nothing here runs systemd. So the first test reads the
unit the way systemd would and starts `cairn` as it says: its `ExecStart` arguments, its
`Environment=`, a from-scratch environment and `/` as the working directory, with only the data
directory, the port and the secret (which lives in the site's environment file) standing in.
If `cairn serve` changes so that the unit would no longer start, this fails. The second test runs
`systemd-analyze verify` on the unit where systemd is available (CI's Linux runner).
"""

from __future__ import annotations

import json
import os
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

from cairn.cli.serve import Serve

UNIT = Path(__file__).parents[1] / "deploy" / "cairn.service"
PORTS = range(8941, 8950)
SYSTEMD_PATH = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
CAIRN = Path(sys.executable).parent / "cairn"


def directives(path: Path) -> dict[tuple[str, str], list[str]]:
    """Every `Key=value` line, keyed by (section, key), values in order.

    A value is everything after the first `=`, as systemd reads it: systemd has no trailing
    comments, so a `# …` after a value stays part of it here too.
    """
    found: dict[tuple[str, str], list[str]] = {}
    section = ""
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith(("#", ";")):
            continue
        assert not line.endswith("\\"), f"no continuation lines in the unit: {line!r}"
        if line.startswith("["):
            section = line.strip("[]")
            continue
        key, _, value = line.partition("=")
        found.setdefault((section, key.strip()), []).append(value.strip())
    return found


def one(unit: dict[tuple[str, str], list[str]], key: str) -> str:
    """The value of a `[Service]` key that must appear exactly once."""
    values = unit.get(("Service", key), [])
    assert len(values) == 1, f"[Service] {key} should appear once, not {values}"
    return values[0]


def environment(unit: dict[tuple[str, str], list[str]]) -> dict[str, str]:
    env = {}
    for value in unit.get(("Service", "Environment"), []):
        assert value, "an empty Environment= resets the list; the unit has none"
        for word in shlex.split(value):
            name, _, setting = word.partition("=")
            env[name] = setting
    return env


def free_port() -> int:
    for port in PORTS:
        with socket.socket() as probe:
            try:
                probe.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    pytest.fail(f"no free port in {PORTS.start}-{PORTS.stop - 1}")


def test_unit_starts_cairn(tmp_path):
    unit = directives(UNIT)
    command = one(unit, "ExecStart")
    assert command.startswith("/"), "ExecStart is an absolute path with no systemd prefix"
    assert "%" not in command and "$" not in command, "systemd, not shlex, would expand these"
    argv = shlex.split(command)
    assert Path(argv[0]).name == "cairn" and argv[1] == "serve", argv
    assert Serve.interface.parse_args(argv[2:]).host == "127.0.0.1"

    env = environment(unit)
    assert env.pop("CAIRN_DATA") == "/var/lib/" + one(unit, "StateDirectory")
    assert set(env) <= {"PYTHONUNBUFFERED"}, "secrets and the mode belong in the environment file"
    one(unit, "EnvironmentFile")
    assert one(unit, "User") not in ("root", "0")
    assert one(unit, "Restart") == "on-failure"
    assert one(unit, "NoNewPrivileges") == "yes"
    assert one(unit, "PrivateTmp") == "yes"
    assert one(unit, "ProtectSystem") == "strict"

    port = free_port()
    run_env = {
        "PATH": SYSTEMD_PATH,
        **env,
        "CAIRN_DATA": str(tmp_path / "data"),
        "CAIRN_SECRET": "test-secret-standing-in-for-the-environment-file",
        "CAIRN_CONFIG": str(tmp_path / "missing.toml"),
    }
    log_path = tmp_path / "serve.log"
    with log_path.open("w") as log:
        server = subprocess.Popen(
            [str(CAIRN), *argv[1:], "--port", str(port)],
            env=run_env,
            cwd="/",
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        try:
            answer = None
            deadline = time.monotonic() + 20
            while answer is None and time.monotonic() < deadline and server.poll() is None:
                try:
                    with urllib.request.urlopen(
                        f"http://127.0.0.1:{port}/healthz", timeout=1
                    ) as reply:
                        answer = json.load(reply)
                except OSError:
                    time.sleep(0.1)
            assert answer is not None, f"no /healthz answer; log:\n{log_path.read_text()[-2000:]}"
            assert answer["status"] == "ok" and isinstance(answer["schema"], int), answer
            server.send_signal(signal.SIGTERM)
            # uvicorn shuts down, then re-raises the signal; systemd counts an exit by SIGTERM,
            # like an exit 0, as clean, so Restart=on-failure stays quiet on a stop.
            assert server.wait(timeout=10) in (0, -signal.SIGTERM), log_path.read_text()[-2000:]
        finally:
            if server.poll() is None:
                os.killpg(server.pid, signal.SIGKILL)
                server.wait()


def test_systemd_analyze_verify(tmp_path):
    analyze = shutil.which("systemd-analyze")
    if analyze is None:
        if sys.platform == "linux" and os.environ.get("CI"):
            pytest.fail("no systemd-analyze on CI's Linux runner: the unit goes unchecked")
        pytest.skip("no systemd-analyze here; CI's Linux runner verifies the unit")
    argv = shlex.split(one(directives(UNIT), "ExecStart"))
    copy = tmp_path / "cairn.service"
    text = UNIT.read_text()
    line = "ExecStart=" + argv[0]
    assert text.count(line) == 1
    copy.write_text(text.replace(line, "ExecStart=" + str(CAIRN)))
    done = subprocess.run(
        [analyze, "verify", "--man=no", "--recursive-errors=no", str(copy)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    output = done.stdout + done.stderr
    about_unit = [line for line in output.splitlines() if "cairn.service" in line]
    assert done.returncode == 0 and not about_unit, output
