"""Real regressions still fail the three steps the cycle made patient: one-line mutants of the
app, each graded by its step alone under the probe, with no injection.

    PYTHONPATH=. uv run python -P spec/smoke-waits-for-state/verify/mutants.py [mutant ...]

Run from the repository's root. Each mutant edits one file under `src/` (confirmed changed
before it counts), runs its step once on port 8913, and is killed when the step fails at the
check that guards what the mutant broke (its error names it). Every file is copied aside first,
restored after each mutant and at exit, then compared byte for byte. Exit 0 when every mutant is
killed and every file is back.

- `h1-covered`: with a task's pane open, the project's name takes no hits, so what a tap at its
  centre reaches is the header behind it (step 18's `heads-in-view`).
- `board-scroll-reset`: each redraw puts the board back to its left edge (step 24's
  `tick-redraws`: the board kept where the tick was sent).
- `drop-sends-nothing`: a node dropped on the graph is put back and nothing is posted (step 26's
  date drag).

Footprint: one probe (one server, one Chromium) at a time.
"""

from __future__ import annotations

import filecmp
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CSS = Path("src/cairn/web/static/css/cairn.css")
JS = Path("src/cairn/web/static/js/cairn.js")
PROBE = Path(__file__).with_name("probe.py")

H1 = ".project__header h1 { overflow-wrap: anywhere; }"
LANDED = "  landed += 1;\n}"
DROP = "  dropped(event, `/t/${node.dataset.taskId}${to.dataset.dropPath}`, values, putBack);"

# name: (step, file, [(old, new)], what the failure names)
MUTANTS = {
    "h1-covered": (
        "columns",
        CSS,
        [(H1, f"{H1}\nbody:has(#pane .detail) .project__header h1 {{ pointer-events: none; }}")],
        ".project__header h1",
    ),
    "board-scroll-reset": (
        "board",
        JS,
        [(LANDED, '  landed += 1;\n  document.getElementById("board")?.scrollTo({ left: 0 });\n}')],
        "the redraw moved the board",
    ),
    "drop-sends-nothing": ("graph", JS, [(DROP, "  putBack();")], "expect_request"),
}


def main() -> int:
    picked = sys.argv[1:] or list(MUTANTS)
    aside = Path(tempfile.mkdtemp(prefix="mutants-"))
    saved = {path: aside / path.name for path in (CSS, JS)}
    for path, copy in saved.items():
        shutil.copyfile(path, copy)
    killed_all = True
    try:
        for name in picked:
            step, path, edits, names = MUTANTS[name]
            text = saved[path].read_text()
            for old, new in edits:
                assert text.count(old) == 1, (name, old)
                text = text.replace(old, new)
            path.write_text(text)
            assert not filecmp.cmp(path, saved[path], shallow=False), f"{name} didn't land"
            run = subprocess.run(
                [sys.executable, "-P", str(PROBE), step, "--port", "8913"],
                capture_output=True,
                text=True,
            )
            shutil.copyfile(saved[path], path)
            line = next((ln for ln in run.stdout.splitlines() if " run 1: " in ln), "")
            killed = run.returncode == 1 and " FAIL " in line and names in line
            killed_all &= killed
            said = "killed" if killed else "SURVIVED"
            print(f"{name}: {said} ({step}) {line.strip()}", flush=True)
    finally:
        for path, copy in saved.items():
            shutil.copyfile(copy, path)
    back = all(filecmp.cmp(path, copy, shallow=False) for path, copy in saved.items())
    print(f"{'ok ' if back else 'red'} restored: {', '.join(str(p) for p in saved)}")
    return 0 if killed_all and back else 1


if __name__ == "__main__":
    sys.exit(main())
