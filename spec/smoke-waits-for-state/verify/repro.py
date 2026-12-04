"""The three steps that failed on runners (18, 24 and 26) pass every injection the probe has.

    PYTHONPATH=. uv run python -P spec/smoke-waits-for-state/verify/repro.py

Run from the repository's root on the branch. Each step runs 5 times under each of the probe's
injections (`--starts`, `--held`, `--late 400`), one probe at a time; then step 24 runs 10 times
under load (`--cpu 6 --hogs 3`), as two probes of 5 at once. A row is red unless every run
passed and, for `--starts` and `--held`, every run injected at least one transition (an
injection that never fired proves nothing). The log goes to
`.local/smoke-waits-for-state/repro.log`, never deleted. Exit 0 when every row is green.

Footprint: at most two probes at once (each one server and one Chromium) and six busy
processes, on ports 8911 and 8912.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

PROBE = Path(__file__).with_name("probe.py")
LOG = Path(".local/smoke-waits-for-state/repro.log")
STEPS = ("columns", "board", "graph")
INJECTIONS = (("--starts",), ("--held",), ("--late", "400"))


def probe(step: str, args: tuple[str, ...], runs: int, port: int) -> subprocess.Popen:
    command = [sys.executable, "-P", str(PROBE), step, *args, "--runs", str(runs)]
    return subprocess.Popen(
        [*command, "--port", str(port)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
    )


def graded(label: str, outputs: list[str], runs: int, injected: bool) -> bool:
    lines = [ln for out in outputs for ln in out.splitlines() if re.search(r" run \d+: ", ln)]
    passed = sum(" PASS " in ln for ln in lines)
    fired = all(int(re.search(r"injected=(\d+)", ln).group(1)) > 0 for ln in lines)
    ok = len(lines) == runs and passed == runs and (fired or not injected)
    why = "" if ok else (" (an injection never fired)" if passed == runs else "")
    print(f"{'ok ' if ok else 'red'} {label}: {passed}/{runs} passed{why}", flush=True)
    return ok


def main() -> int:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    green = True
    with LOG.open("a") as log:
        for step in STEPS:
            for args in INJECTIONS:
                out = probe(step, args, 5, 8911).communicate()[0]
                log.write(out)
                log.flush()
                injected = args[0] in ("--starts", "--held")
                green &= graded(f"{step} {' '.join(args)}", [out], 5, injected)
        load = ("--cpu", "6", "--hogs", "3")
        pair = [probe("board", load, 5, port) for port in (8911, 8912)]
        outs = [each.communicate()[0] for each in pair]
        log.write("".join(outs))
        green &= graded("board --cpu 6 --hogs 3, two at once", outs, 10, False)
    return 0 if green else 1


if __name__ == "__main__":
    sys.exit(main())
