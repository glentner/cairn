"""Mutants of the drag rule in `cairn.css`, each graded by the drag gate in one engine.

    PYTHONPATH=. uv run python -P spec/safari-drag-scrolls-back/verify/mutants.py \
        spec/safari-drag-scrolls-back/verify/drag_scroll.py [mutant ...]

Run from the repository's root on the built tree. Each mutant edits the stylesheet (confirmed
changed before it counts), runs the gate with `--expect fixed` on port 8868 in the engine that
shows it, and is killed when the gate exits 1 with the named check marked WRONG. The stylesheet
is copied aside first and restored after each mutant and at exit, then compared byte for byte.
Exit 0 when every mutant is killed. Peak: the gate's (one server pair, one browser).
"""

from __future__ import annotations

import filecmp
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CSS = Path("src/cairn/web/static/css/cairn.css")
RULE = ".view:has(.list .is-ghost) { overflow-x: hidden; }"
# The cycle's first build: room after the list for the drag, which a held row autoscrolls into
# and which snaps back after the drop (review cycle 1, F1).
ROOM = '.view:has(.list .is-ghost)::after { content: ""; display: block; height: var(--s5); }'
MUTANTS = {
    "chosen": ("chromium", "press", [(RULE, RULE.replace("is-ghost", "is-chosen"))]),
    "both-axes": ("chromium", "down", [(RULE, RULE.replace("overflow-x", "overflow"))]),
    "board-too": (
        "chromium",
        "board",
        [(RULE, RULE.replace(".view:has(.list .is-ghost)", ":is(.view, .board):has(.is-ghost)"))],
    ),
    "phantom-room": ("chromium", "no-jump", [(RULE, f"{RULE}\n{ROOM}")]),
    "no-rule": ("webkit", "sideways", [(RULE, "")]),
}


def main() -> int:
    gate = sys.argv[1]
    picked = sys.argv[2:] or list(MUTANTS)
    saved = Path(tempfile.mkdtemp()) / "cairn.css"
    shutil.copyfile(CSS, saved)
    bad = []
    try:
        for name in picked:
            engine, check, edits = MUTANTS[name]
            text = saved.read_text()
            for old, new in edits:
                assert text.count(old) == 1, (name, old)
                text = text.replace(old, new)
            CSS.write_text(text)
            assert not filecmp.cmp(CSS, saved, shallow=False), f"{name} didn't land"
            command = [sys.executable, "-P", gate, "--expect", "fixed", "--engine", engine]
            run = subprocess.run([*command, "--port", "8868"], capture_output=True, text=True)
            line = next((ln for ln in run.stdout.splitlines() if f" {check} " in ln), "")
            killed = run.returncode == 1 and "WRONG" in line
            said = "killed" if killed else "SURVIVED"
            print(f"{name}: {said} (exit {run.returncode}) {line.strip()}", flush=True)
            if not killed:
                bad.append(name)
            shutil.copyfile(saved, CSS)
    finally:
        shutil.copyfile(saved, CSS)
        CSS.touch()
    assert filecmp.cmp(CSS, saved, shallow=False), "the stylesheet wasn't restored"
    print("restored;", "all killed" if not bad else f"survivors: {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
