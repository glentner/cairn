"""Plant a limit keyed on the key id into a copy of the tree, and check the token tests go red.

Hardening check for this cycle: the exchange must keep no limit keyed on the key id, and the
suite must notice one of any size. Each plant below adds such a limit to a copy of the staged
tree (the index, via `git write-tree`), at 21, 1,000 and 1,000,000 tries: counting every try,
wrong tries only, or only the tries already refused for their address; kept in a `RateLimit`, a
module-level dict or the app's state, the places Cairn keeps limits; keyed on the id, a hash of
it, or the key's owner. Two more shapes keep the counts in a list of 65,536 slots that never
grows, indexed by a hash of the key id, on the module or on the app's state, in all three
counting modes. The unplanted copy must pass `tests/test_token_limits.py`.
Each plant must make it fail (exit 1), and the failures must be the plant's doing, not a broken
app:
- a sentinel test that drives the exchange over HTTP and never repeats a key id must still pass;
- at least one of the cycle's three tests must fail;
- at 1,000 and above, only the cycle's tests may fail, since no other test sends that many tries;
- at 1,000,000, one of the two structural tests must be among them.
Each run's log line gives pytest's exit code, the junit file's `tests=` count, the failed tests
and the first `E ` line of the first failure.

Footprint: one pytest process at a time; well under 1 GB. The copy lives under the git-excluded
`.local/` and is kept, with `plants.log`, for a remediation to read. Run with `-I`.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

SLUG = "token-exchange-key-id-limit-coverage"
TOKEN = "src/cairn/web/api/token.py"
LIMITS = "src/cairn/auth/limits.py"
TESTS = "tests/test_token_limits.py"
SIZES = (21, 1_000, 1_000_000)

VERIFY = "    key = api_keys.verify(db.read, data.key_id, data.secret)\n"
MISSED = "    if key is None:\n"
GUARD = (  # the per-address limit's check; its body runs only for a refused try
    "    if not limits.TOKENS.allow(address):  # reserve a slot first, so a burst can't slip past\n"
)
IMPORTS = "from cairn.auth import limits\n"
ROUTE = "\n\n@post("
ROUTES = "\nROUTES = [token]"

SENTINEL = "test_twenty_unknown_key_ids_stop_that_address"
BEHAVIOUR = "test_wrong_tries_from_many_addresses_dont_stop_the_right_key"
STRUCTURAL = {
    "test_the_limits_asked_dont_depend_on_the_key_id",
    "test_wrong_tries_for_another_key_change_nothing_new_in_memory",
}
OURS = STRUCTURAL | {BEHAVIOUR}
OWNER = """

_OWNERS: dict[object, int] = {}


def _owner(db, key_id: str) -> object:
    row = db.read.execute("SELECT user_id FROM api_key WHERE key_id = ?", (key_id,)).fetchone()
    return row[0] if row else key_id
"""


def shapes(n: int) -> dict[str, dict[str, list[tuple[str, str]]]]:
    """Name -> {file: [(anchor, replacement)]}. Each anchor must occur exactly once."""
    mcp = "\nMCP = RateLimit("
    # main dropped RateLimit.blocked() (unused); the planted limiter brings its own check, the
    # same test without recording a try, so "wrong tries only" plants keep their shape.
    blocked = (
        "\n\ndef token_keys_blocked(key: str) -> bool:\n"
        "    now = time.monotonic()\n"
        "    with TOKEN_KEYS._lock:\n"
        "        seen = TOKEN_KEYS._seen.get(key)\n"
        "        return bool(seen) and sum(now - t <= TOKEN_KEYS.seconds for t in seen) >= (\n"
        "            TOKEN_KEYS.attempts\n"
        "        )\n"
    )
    limiter = [(mcp, f"\nTOKEN_KEYS = RateLimit(attempts={n}, seconds=300){blocked}{mcp}")]
    refuse = "        return Response(schemas.Error(SLOW_DOWN), status_code=429)\n"
    hashed = "hashlib.sha256(data.key_id.encode()).hexdigest()"
    zlib = (IMPORTS, f"import zlib\n\n{IMPORTS}")

    def slots(where: str, table: str, setup: list[tuple[str, str]]) -> dict:
        """A list of counts that never grows, indexed by a hash of the key id: only the values of
        its slots move, in each of the three counting modes."""
        at = f"{table}[zlib.crc32(data.key_id.encode()) % 65536]"
        count = f"        {at} += 1\n"

        def check(op: str) -> str:
            return f"    if {at} {op} {n}:\n{refuse}{VERIFY}"

        name = f"{where}, {{}}, by a hash of the key id"
        return {
            name.format("every try"): {TOKEN: [*setup, (VERIFY, f"    {at} += 1\n{check('>')}")]},
            name.format("wrong tries only"): {
                TOKEN: [*setup, (VERIFY, check(">=")), (MISSED, MISSED + count)]
            },
            name.format("refused tries only"): {
                TOKEN: [*setup, (GUARD, GUARD + count), (VERIFY, check(">="))]
            },
        }

    module_slots = slots(
        "list of slots", "_SLOTS", [zlib, (ROUTES, f"\n_SLOTS = [0] * 65536{ROUTES}")]
    )
    on_app = '    _slots = request.app.state.setdefault("key_slots", [0] * 65536)\n'
    app_slots = slots("app state list of slots", "_slots", [zlib, (GUARD, on_app + GUARD)])
    return {
        "limiter, every try, by key id": {
            LIMITS: limiter,
            TOKEN: [
                (VERIFY, f"    if not limits.TOKEN_KEYS.allow(data.key_id):\n{refuse}{VERIFY}"),
            ],
        },
        "limiter, wrong tries only, by key id": {
            LIMITS: limiter,
            TOKEN: [
                (VERIFY, f"    if limits.token_keys_blocked(data.key_id):\n{refuse}{VERIFY}"),
                (MISSED, f"{MISSED}        limits.TOKEN_KEYS.allow(data.key_id)\n"),
            ],
        },
        "limiter, wrong tries only, by a hash of the key id": {
            LIMITS: limiter,
            TOKEN: [
                (IMPORTS, f"import hashlib\n\n{IMPORTS}"),
                (VERIFY, f"    if limits.token_keys_blocked({hashed}):\n{refuse}{VERIFY}"),
                (MISSED, f"{MISSED}        limits.TOKEN_KEYS.allow({hashed})\n"),
            ],
        },
        "limiter, refused tries only, by key id": {
            LIMITS: limiter,
            TOKEN: [
                (GUARD, f"{GUARD}        limits.TOKEN_KEYS.allow(data.key_id)\n"),
                (VERIFY, f"    if limits.token_keys_blocked(data.key_id):\n{refuse}{VERIFY}"),
            ],
        },
        "dict, every try, by key id": {
            TOKEN: [
                (ROUTES, f"\n_TRIES: dict[str, int] = {{}}{ROUTES}"),
                (
                    VERIFY,
                    "    _TRIES[data.key_id] = _TRIES.get(data.key_id, 0) + 1\n"
                    f"    if _TRIES[data.key_id] > {n}:\n{refuse}{VERIFY}",
                ),
            ],
        },
        "dict, wrong tries only, by key id": {
            TOKEN: [
                (ROUTES, f"\n_MISSES: dict[str, int] = {{}}{ROUTES}"),
                (VERIFY, f"    if _MISSES.get(data.key_id, 0) >= {n}:\n{refuse}{VERIFY}"),
                (
                    MISSED,
                    f"{MISSED}        _MISSES[data.key_id] = _MISSES.get(data.key_id, 0) + 1\n",
                ),
            ],
        },
        "dict, refused tries only, by key id": {
            TOKEN: [
                (ROUTES, f"\n_REFUSED: dict[str, int] = {{}}{ROUTES}"),
                (
                    GUARD,
                    f"{GUARD}        _REFUSED[data.key_id] = _REFUSED.get(data.key_id, 0) + 1\n",
                ),
                (VERIFY, f"    if _REFUSED.get(data.key_id, 0) >= {n}:\n{refuse}{VERIFY}"),
            ],
        },
        "dict, wrong tries only, by a hash of the key id": {
            TOKEN: [
                (IMPORTS, f"import hashlib\n\n{IMPORTS}"),
                (ROUTES, f"\n_MISSES: dict[str, int] = {{}}{ROUTES}"),
                (VERIFY, f"    if _MISSES.get({hashed}, 0) >= {n}:\n{refuse}{VERIFY}"),
                (MISSED, f"{MISSED}        _MISSES[{hashed}] = _MISSES.get({hashed}, 0) + 1\n"),
            ],
        },
        "dict, wrong tries only, by the key's owner": {
            TOKEN: [
                (ROUTE, f"{OWNER}{ROUTE}"),
                (
                    VERIFY,
                    f"    if _OWNERS.get(_owner(db, data.key_id), 0) >= {n}:\n{refuse}{VERIFY}",
                ),
                (
                    MISSED,
                    f"{MISSED}        _who = _owner(db, data.key_id)\n"
                    "        _OWNERS[_who] = _OWNERS.get(_who, 0) + 1\n",
                ),
            ],
        },
        "app state, wrong tries only, by key id": {
            TOKEN: [
                (
                    VERIFY,
                    '    _misses = request.app.state.setdefault("key_misses", {})\n'
                    f"    if _misses.get(data.key_id, 0) >= {n}:\n{refuse}{VERIFY}",
                ),
                (
                    MISSED,
                    f"{MISSED}        _misses[data.key_id] = _misses.get(data.key_id, 0) + 1\n",
                ),
            ],
        },
        **module_slots,
        **app_slots,
    }


def fresh(path: Path, since: float) -> bool:
    return path.exists() and path.stat().st_mtime >= since - 1


def run(cmd: list[str], cwd: Path, env: dict[str, str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, env=env, text=True, **kw)


def main() -> int:
    top = Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True).strip())
    tree = subprocess.check_output(["git", "write-tree"], cwd=top, text=True).strip()
    out = top / ".local" / SLUG
    lab = out / "lab"
    lab.mkdir(parents=True, exist_ok=True)
    log = (out / "plants.log").open("w")

    def say(line: str) -> None:
        print(line, flush=True)
        log.write(line + "\n")
        log.flush()

    archive = subprocess.Popen(["git", "archive", tree], cwd=top, stdout=subprocess.PIPE)
    subprocess.run(["tar", "-x", "-C", str(lab)], stdin=archive.stdout, check=True)
    if archive.wait() != 0:
        say("FAIL could not copy the staged tree")
        return 1
    pristine = {
        f: subprocess.check_output(["git", "show", f"{tree}:{f}"], cwd=top, text=True)
        for f in (TOKEN, LIMITS)
    }

    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV" and not k.startswith("CAIRN_")}
    env["UV_PYTHON"] = (lab / ".python-version").read_text().strip()
    if run(["uv", "sync", "--locked", "-q"], lab, env).returncode != 0:
        say("FAIL uv sync in the copy")
        return 1

    def pytest(label: str) -> tuple[int, set[str], set[str]]:
        """Run the token tests in the copy; judged by exit code and the junit file, not the
        summary text."""
        xml = out / "plant.xml"  # overwritten each run; read only if this run wrote it
        began = time.time()
        done = run(
            [
                "uv",
                "run",
                "--locked",
                "pytest",
                "-p",
                "no:cacheprovider",
                f"--junitxml={xml}",
                TESTS,
            ],
            lab,
            env,
            capture_output=True,
        )
        root = ET.parse(xml).getroot() if fresh(xml, began) else ET.Element("testsuites")
        suite = root if root.tag == "testsuite" else root.find("testsuite")
        tests = suite.get("tests", "?") if suite is not None else "?"
        failed, passed, first = set(), set(), ""
        for case in root.iter("testcase"):
            bad = case.find("failure")
            bad = case.find("error") if bad is None else bad
            if bad is not None:
                failed.add(case.get("name"))
                lines = (bad.text or bad.get("message", "")).splitlines()
                first = first or next((x.strip() for x in lines if x.startswith("E ")), "")
            elif case.find("skipped") is None:
                passed.add(case.get("name"))
        shown = ", ".join(sorted(failed)) or "-"
        say(
            f"  {label}: exit {done.returncode}, tests={tests}, {len(passed)} passed, "
            f"failed {shown}" + (f"; first: {first}" if first else "")
        )
        return done.returncode, passed, failed

    bad = 0
    for f, text in pristine.items():
        (lab / f).write_text(text)
    code, passed, _ = pytest("no plant")
    if code != 0 or not OURS | {SENTINEL} <= passed:
        say("FAIL the unplanted copy must pass")
        bad += 1

    for n in SIZES:
        for name, edits in shapes(n).items():
            for f, text in pristine.items():
                (lab / f).write_text(text)
            for f, pairs in edits.items():
                text = pristine[f]
                for anchor, new in pairs:
                    if text.count(anchor) != 1:
                        say(f"FAIL plant '{name}' at {n}: anchor not found once in {f}")
                        return 1
                    text = text.replace(anchor, new)
                (lab / f).write_text(text)
            code, passed, failed = pytest(f"{name}, {n:,}")
            why = (
                f"exit {code}, not 1"
                if code != 1
                else f"{SENTINEL} failed, so the app is broken"
                if SENTINEL not in passed
                else "none of the cycle's tests failed"
                if not failed & OURS
                else f"tests outside the cycle's failed: {sorted(failed - OURS)}"
                if n >= 1_000 and failed - OURS
                else "no structural test failed"
                if n >= 1_000_000 and not failed & STRUCTURAL
                else ""
            )
            if why:
                say(f"FAIL plant '{name}' at {n:,}: {why}")
                bad += 1
    for f, text in pristine.items():
        (lab / f).write_text(text)
    say("ok plants" if not bad else f"FAIL plants: {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
