"""Gate: the pane and its kin read settled answers, spend no more on rights, and draw the same HTML.

Run from the worktree root (one process at a time, about 30 s, under 300 MB):

    uv run python -I spec/pane-rights-before-render/verify/pane_gate.py

It runs `pane_probe.py` twice: on the base (`$GATE_BASE`, else the merge-base of HEAD and
origin/main), its `src/` exported with `git archive` into a fresh temporary directory and put
first on `PYTHONPATH`; then on the working tree. It checks, printing `ok <label>` for each:

- `base-source`, `head-source`: each run imported the `cairn` it was meant to;
- `base-asks`: the base's pane asks the rule while rendering (the probe can see it);
- `status`: every surface answers with the base's status;
- `no-rights-in-render`, `no-blockers-in-render`: no such statement on any surface, any size;
- `rights-no-more`: on every surface and size, rights statements are no more than the base's;
- `subtasks-flat`: each pane surface spends the same rights for 20 subtasks as for 2;
- `html`: every surface's HTML is the base's, byte for byte after the probe's normalisation.

The log of each run is kept under `.local/pane-rights-before-render/gate/`.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path.cwd()
HERE = Path(__file__).resolve().parent
PROBE = HERE / "pane_probe.py"
KEEP = ROOT / ".local" / "pane-rights-before-render" / "gate"


def git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def probe(out: Path, src: Path | None) -> dict:
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    if src is not None:
        env["PYTHONPATH"] = str(src)
    log = KEEP / f"{out.name}.log"
    with log.open("w") as sink:
        done = subprocess.run(
            [sys.executable, str(PROBE), "--out", str(out)],
            env=env,
            stdout=sink,
            stderr=subprocess.STDOUT,
            timeout=600,
            start_new_session=True,
        )
    if done.returncode != 0:
        fail(f"the probe exited {done.returncode}; see {log}")
    return json.loads((out / "counts.json").read_text())


FAILED: list[str] = []


def fail(why: str) -> None:
    print(f"FAIL {why}")
    FAILED.append(why)


def check(label: str, problems: list) -> None:
    if problems:
        fail(f"{label}: {problems[:8]}")
    else:
        print(f"ok {label}")


def main() -> int:
    base = os.environ.get("GATE_BASE") or git("merge-base", "HEAD", "origin/main").strip()
    KEEP.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="pane-gate-", dir=KEEP))
    tree = work / "base-tree"
    tree.mkdir()
    archive = subprocess.run(["git", "archive", base, "src"], check=True, capture_output=True)
    subprocess.run(["tar", "-x", "-C", str(tree)], input=archive.stdout, check=True)
    print(f"base {base[:12]} in {work}")

    was = probe(work / "base", tree / "src")
    now = probe(work / "head", None)
    check("base-source", [] if was["source"].startswith(str(tree)) else [was["source"]])
    check("head-source", [] if now["source"].startswith(str(ROOT / "src")) else [now["source"]])
    sizes = [k for k in was if k != "source"]

    check("base-asks", [] if was["base"]["pane.asa"]["rights_in_render"] > 0 else ["none"])
    check(
        "status",
        [
            (size, name, was[size][name]["status"], now[size][name]["status"])
            for size in sizes
            for name in was[size]
            if now[size].get(name, {}).get("status") != was[size][name]["status"]
        ],
    )
    for key, label in (
        ("rights_in_render", "no-rights-in-render"),
        ("blockers_in_render", "no-blockers-in-render"),
    ):
        check(
            label,
            [(s, n, c[key]) for s in sizes for n, c in now[s].items() if c[key] != 0],
        )
    check(
        "rights-no-more",
        [
            (s, n, was[s][n]["rights"], c["rights"])
            for s in sizes
            for n, c in now[s].items()
            if c["rights"] > was[s][n]["rights"]
        ],
    )
    panes = [n for n in now["base"] if n.startswith(("pane", "redraw"))]
    check(
        "subtasks-flat",
        [
            (n, now["base"][n]["rights"], now["subtasks=20"][n]["rights"])
            for n in panes
            if now["base"][n]["rights"] != now["subtasks=20"][n]["rights"]
        ]
        + ([] if panes else ["no pane surface"]),
    )
    old = {p.name: p.read_bytes() for p in (work / "base" / "html").glob("*.html")}
    new = {p.name: p.read_bytes() for p in (work / "head" / "html").glob("*.html")}
    check(
        "html",
        sorted(set(old) ^ set(new))
        + sorted(n for n in old.keys() & new.keys() if old[n] != new[n])
        + ([] if old else ["no html"]),
    )
    print("EXIT", 1 if FAILED else 0)
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
