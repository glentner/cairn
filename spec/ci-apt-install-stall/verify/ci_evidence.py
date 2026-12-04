"""Gate for ci-apt-install-stall's CI evidence (R1, R2, R6, R7): a cold run and a warm run.

    uv run --no-project python -I spec/ci-apt-install-stall/verify/ci_evidence.py COLD WARM

COLD and WARM are CI runs on this cycle's pull request, each a run id or RUN/ATTEMPT: COLD the
first (an empty cache for this branch, so every smoke job installs from the mirror and saves),
WARM a later run or attempt on the same pull request (its jobs hit). It reads them with `gh`.
Each check prints `ok <label>` or `FAIL <label>: why`; exit 1 on any FAIL.

- both runs: the three smoke jobs passed, and the run ended under 15 minutes from its creation
  (this attempt's start, for a re-run) to its last job's end, queueing included (R7);
- cold: each install went to the mirror and kept a non-empty set; each job's save step saved it,
  or found the other WebKit half saving the same key, within the 10 s verify/workflow.py allows;
  the time the cache adds to a miss, the key step and keeping the files, is under 10 s (R2, R6);
- warm: each job whose key (printed by its key step) the cold run saved installed from the cache,
  changed the packages the miss changed (the script's in-band diff), and fetched nothing from an
  apt mirror, no index either (apt's "Get:" lines for the local files and its "Need to get 0 B/"
  are not mirror traffic); its key, restore and install steps together took no longer than
  today's median install for the browser, 18.7 s for Chromium and 36.1 s for WebKit (R1, R6). A
  warm job on a runner image the cold run never saw misses honestly: it is reported, not graded,
  and each browser needs at least one graded hit, or the gate asks for another warm run. A
  warm job whose runner's base packages differ from the set's (apt's dry run refused it on unmet
  dependencies: runners of one image differ by cloud) is a "fallback: base differs", correct
  behaviour: it passes when its smoke passed and its install step ended within the step's two
  mirror tries (240 s).

Footprint: one process and a few `gh` calls; no local load.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from datetime import datetime

MEDIAN = {"chromium": 18.7, "webkit": 36.1}
SAVE = 10  # seconds; the save step's allowance in verify/workflow.py's worst case
BUDGET = 240  # seconds; the install step's two mirror tries (the script's deadline)
UNFIT = re.compile(r"E: Unable to satisfy dependencies|unmet dependencies")
STAMP = re.compile(r"^\ufeff?(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d+)Z (.*)$")
failures = 0


def check(label: str, ok: bool, why: str = "") -> None:
    global failures
    print(f"ok {label}" if ok else f"FAIL {label}: {why}")
    failures += not ok


def gh(*args: str) -> str:
    # One more try: a lone `gh` call sometimes fails on the network, and the gate shouldn't.
    for last in (False, True):
        done = subprocess.run(["gh", *args], capture_output=True, text=True)
        if done.returncode == 0 or last:
            done.check_returncode()
            return done.stdout
        time.sleep(5)
    raise AssertionError


def when(text: str) -> datetime:
    return datetime.fromisoformat(text.rstrip("Z")[:26])


def steps(log: str) -> list[tuple[str, list[tuple[datetime, str]]]]:
    """The log cut at each step's `##[group]Run …` header: (header, timed lines)."""
    out: list[tuple[str, list[tuple[datetime, str]]]] = [("", [])]
    for raw in log.splitlines():
        m = STAMP.match(raw)
        if not m:
            continue
        t, line = when(m.group(1)), m.group(2)
        if line.startswith("##[group]Run "):
            out.append((line.removeprefix("##[group]Run "), []))
        out[-1][1].append((t, line))
    return out


def find(parts, prefix: str):
    return next(((i, lines) for i, (h, lines) in enumerate(parts) if h.startswith(prefix)), None)


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    repo = gh("repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner").strip()
    saved_keys: set[str] = set()
    graded: dict[str, int] = {"chromium": 0, "webkit": 0}
    for kind, which in (("cold", sys.argv[1]), ("warm", sys.argv[2])):
        run_id, _, attempt = which.partition("/")
        base = f"repos/{repo}/actions/runs/{run_id}" + (f"/attempts/{attempt}" if attempt else "")
        run = json.loads(gh("api", base))
        jobs = json.loads(gh("api", f"{base}/jobs?per_page=50"))["jobs"]
        smoke = [j for j in jobs if j["name"].startswith("Browser smoke")]
        check(f"{kind} has three smoke jobs", len(smoke) == 3, f"{len(smoke)}")
        # From this attempt's start, so a re-run counts its own time, queueing included.
        wall = (max(when(j["completed_at"]) for j in jobs) - when(run["run_started_at"])).seconds
        check(f"{kind} run under 15 min ({wall} s)", wall < 900, "over the envelope")
        for job in smoke:
            name = job["name"]
            browser = "webkit" if "WebKit" in name else "chromium"
            check(f"{kind} {name} passed", job["conclusion"] == "success", job["conclusion"])
            logs = f"repos/{repo}/actions/jobs/{job['id']}/logs"
            log = gh("api", "--allow-escape-sequences", logs)
            parts = steps(log)
            key = find(parts, ".github/browser-deps.sh key")
            install = find(parts, ".github/browser-deps.sh install")
            if not key or not install:
                check(f"{kind} {name} steps", False, "no key or install step in the log")
                continue
            text = "\n".join(line for _, line in install[1])
            printed = [m[1] for _, s in key[1] if (m := re.match(r"key=(\S+)$", s))]
            cache_key = printed[0] if printed else ""
            check(f"{kind} {name} key printed", bool(cache_key), "no key= line")
            if kind == "cold":
                kept = re.search(r"Kept (\d+) \.deb files", text)
                check(
                    f"{kind} {name} installed from the mirror and kept a set",
                    "installing from the apt mirror" in text and bool(kept) and int(kept[1]) > 0,
                    "no mirror install, or nothing kept",
                )
                save = find(parts, "actions/cache/save")
                saved = "\n".join(line for _, line in save[1]) if save else ""
                check(
                    f"{kind} {name} saved the set",
                    "Cache saved" in saved or "another job may be creating this cache" in saved,
                    "no save",
                )
                saved_keys.add(cache_key)
                at = next((i for i, (_, s) in enumerate(install[1]) if "Kept " in s), None)
                keep_s = (install[1][at][0] - install[1][at - 1][0]).total_seconds() if at else 99.0
                key_s = (install[1][0][0] - key[1][0][0]).total_seconds()  # key + restore
                save_s = (
                    (parts[save[0] + 1][1][0][0] - save[1][0][0]).total_seconds() if save else 0
                )
                restore = find(parts, "actions/cache/restore")
                restore_s = (
                    (install[1][0][0] - restore[1][0][0]).total_seconds() if restore else 0.0
                )
                added = key_s - restore_s + keep_s
                print(
                    f"   {kind} {name}: key {key_s - restore_s:.1f} s, keep {keep_s:.1f} s, "
                    f"restore (a miss) {restore_s:.1f} s, save {save_s:.1f} s"
                )
                check(f"{kind} {name} adds under 10 s besides the save", added < 10, f"{added}")
                check(f"{kind} {name} saved within {SAVE} s", save_s <= SAVE, f"{save_s}")
            elif cache_key not in saved_keys:
                print(f"   {kind} {name}: {cache_key} is an image the cold run never saw; a miss")
            elif UNFIT.search(text) and "from the cache, not the apt mirror" not in text:
                spent = (parts[install[0] + 1][1][0][0] - install[1][0][0]).total_seconds()
                print(
                    f"   {kind} {name}: fallback: base differs (apt refused the set), {spent:.1f} s"
                )
                check(
                    f"{kind} {name} fallback installed within budget", spent <= BUDGET, f"{spent}"
                )
            else:
                graded[browser] += 1
                mirror = [
                    s
                    for _, lines in parts[key[0] : install[0] + 1]
                    for _, s in lines
                    if re.match(r"(Get|Hit|Ign):\d+ https?://|Need to get (?!0 B/)", s)
                ]
                check(
                    f"{kind} {name} installed from the cache, matching the miss's packages",
                    "from the cache, not the apt mirror" in text
                    and "The install changed the packages the mirror's did" in text,
                    "not a hit",
                )
                check(f"{kind} {name} fetched nothing from a mirror", not mirror, mirror[:2])
                spent = (parts[install[0] + 1][1][0][0] - key[1][0][0]).total_seconds()
                check(
                    f"{kind} {name} key+restore+install {spent:.1f} s <= {MEDIAN[browser]} s",
                    spent <= MEDIAN[browser],
                    "slower than today's median",
                )
    for browser, hits in graded.items():
        check(f"warm has a hit to grade for {browser}", hits > 0, "ask for another warm run")
    print("EXIT", 1 if failures else 0)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
