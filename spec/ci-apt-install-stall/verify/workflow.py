"""Gate for the workflow wiring of ci-apt-install-stall (R1-R5, R8), read from the working tree.

    uv run --no-project --with pyyaml python -I spec/ci-apt-install-stall/verify/workflow.py [ROOT]

ROOT defaults to the repository this file sits in. Checks, each printing `ok <label>` or
`FAIL <label>: why`, exit 1 on any FAIL:

- no step in the workflow runs `--with-deps` itself (the script is the only install);
- each smoke job, with its browser, runs: the key step (id `deps`, under bash's pipefail, its key
  in the log too), the restore (id `restore`,
  actions/cache/restore, `timeout-minutes: 1`, `continue-on-error: true`), the install
  (`browser-deps.sh install <browser> "$RUNNER_TEMP/browser-deps"`, named for the system
  packages), the save (actions/cache/save, only when the restore was not a hit), and then the
  smoke; restore and save share one path (the install's directory) and the key step's key;
- the job timeouts are 15 (Chromium) and 14 (WebKit) minutes, none over 15;
- the worst case where the smoke still runs fits each timeout: the slowest other steps and smoke
  measured at shaping, the key step, the restore's bound plus the runner's grace to stop it, the
  install step's whole budget (two tries, which a refused set's time comes out of) plus timeout's
  kill grace, and the save;
- nothing in the workflow overrides the script's bound or archive directory;
- AGENTS.md says where the cache is described and how to drop an entry.

Footprint: one process, no network, under a second.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[3]
JOBS = {"smoke": ("chromium", 15), "smoke-webkit": ("webkit", 14)}
# Measured at shaping (GOAL, Problem): the slowest other steps and green smoke step per job.
OTHER = {"smoke": 37, "smoke-webkit": 18}
SMOKE = {"smoke": 531, "smoke-webkit": 444}
KEY = 2  # seconds allowed for the key step (one `uv run playwright --version`)
CANCEL = 10  # the runner's grace to stop a timed-out step: SIGINT, 7.5 s, SIGTERM, 2.5 s, KILL
SAVE = 10  # seconds allowed for the save step; verify/ci_evidence.py checks it on the cold run
DIR = "${{ runner.temp }}/browser-deps"
CACHE_KEY = "${{ steps.deps.outputs.key }}"

failures = 0


def check(label: str, ok: bool, why: str = "") -> None:
    global failures
    print(f"ok {label}" if ok else f"FAIL {label}: {why}")
    failures += not ok


def main() -> int:
    workflow = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text())
    path = ROOT / ".github/browser-deps.sh"
    script = path.read_text() if path.is_file() else ""
    bound = re.search(r"ATTEMPT_SECONDS:-(\d+)\}", script)
    kill = re.search(r"timeout --kill-after=(\d+) ", script)
    attempt, grace = int(bound.group(1)) if bound else 10**6, int(kill.group(1)) if kill else 0
    check("script bound is 120 s", attempt == 120, f"found {bound and bound.group(0)}")
    check(
        "the install step's budget is two tries",
        "deadline=$((SECONDS + 2 * ATTEMPT_SECONDS))" in script,
        "no deadline of two tries",
    )

    runs = [s.get("run", "") for job in workflow["jobs"].values() for s in job["steps"]]
    check("no step runs --with-deps", not any("--with-deps" in r for r in runs), "found one")
    text = (ROOT / ".github/workflows/ci.yml").read_text()
    check("no override of the script's settings", "BROWSER_DEPS_" not in text, "found one")

    for name, (browser, minutes) in JOBS.items():
        job = workflow["jobs"][name]
        steps = job["steps"]
        at = next((i for i, s in enumerate(steps) if s.get("id") == "deps"), None)
        if at is None or at + 4 >= len(steps):
            check(f"{name} steps", False, "no key step, or too few steps after it")
            continue
        key, restore, install, save, smoke = steps[at : at + 5]
        check(
            f"{name} key step",
            key.get("run") == f'.github/browser-deps.sh key {browser} | tee -a "$GITHUB_OUTPUT"'
            and key.get("shell") == "bash",
            repr(key.get("run")),
        )
        check(
            f"{name} restore step",
            restore.get("id") == "restore"
            and restore.get("uses") == "actions/cache/restore@v4"
            and restore.get("timeout-minutes") == 1
            and restore.get("continue-on-error") is True
            and restore.get("with") == {"path": DIR, "key": CACHE_KEY},
            repr(restore),
        )
        check(
            f"{name} install step",
            install.get("run")
            == f'.github/browser-deps.sh install {browser} "$RUNNER_TEMP/browser-deps"'
            and "system packages" in install.get("name", "")
            and "if" not in install
            and "continue-on-error" not in install,
            repr(install),
        )
        check(
            f"{name} save step",
            save.get("uses") == "actions/cache/save@v4"
            and save.get("if") == "steps.restore.outputs.cache-hit != 'true'"
            and save.get("with") == {"path": DIR, "key": CACHE_KEY},
            repr(save),
        )
        check(
            f"{name} smoke follows",
            "tests.browser.smoke" in smoke.get("run", "")
            and (browser == "chromium") == ("--engine webkit" not in smoke["run"]),
            repr(smoke.get("run")),
        )
        timeout = job.get("timeout-minutes")
        check(f"{name} timeout", timeout == minutes <= 15, f"{timeout} min")
        restore_s = 60 * restore.get("timeout-minutes", 99) + CANCEL
        worst = OTHER[name] + KEY + restore_s + 2 * attempt + grace + SAVE + SMOKE[name]
        check(
            f"{name} worst case fits ({worst} s of {minutes * 60} s)",
            worst <= (timeout or 0) * 60,
            "over the job timeout",
        )

    agents = (ROOT / "AGENTS.md").read_text()
    check(
        "AGENTS.md names the cache and how to drop it",
        all(t in agents for t in (".github/browser-deps.sh", "gh cache delete", "gh cache list")),
        "a phrase is missing",
    )
    print("EXIT", 1 if failures else 0)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
