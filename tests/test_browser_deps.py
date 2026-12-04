"""CI's install of the browser smoke's system packages (`.github/browser-deps.sh`).

CI itself only ever takes the script's two ordinary paths: a cache miss on a mirror at normal
speed, and a hit. These tests take every path, with sudo, dpkg, dpkg-query, pkill and uv replaced
by small stand-ins on `PATH`. A hit never meets the mirror and changes the same packages a miss
did. A set that is partial, corrupt, refused or that would change other packages falls back to the
mirror, with a warning, and the job stays green. A stalled mirror is stopped at the bound and tried
once more, then fails with the install named, and the whole install keeps to two tries' time.
"""

from __future__ import annotations

import os
import re
import subprocess
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / ".github" / "browser-deps.sh"

# The runner image before the install, and the files the mirror's install downloads: new fonts,
# and upgrades, among them a library and its data package, the data one breaking the old library.
BASE = ["libasound2-data 1.2 ii", "libasound2t64 1.2 ii", "libc6 2.43 ii", "libdrm2 2.4.120 ii"]
MIRROR = [
    "fonts-unifont_16_all.deb",
    "libasound2-data_1.3_all.deb",
    "libasound2t64_1.3_amd64.deb",
    "libdrm2_2.4.134_amd64.deb",
]
CHANGED = [
    "fonts-unifont 16 ii",
    "libasound2-data 1.3 ii",
    "libasound2t64 1.3 ii",
    "libdrm2 2.4.134 ii",
]

STANDINS = {
    "sudo": 'exec "$@"\n',
    "pkill": 'echo "pkill $*" >>"$FAKE/calls"; exit 1\n',
    "dpkg-query": 'sort "$FAKE/state"\n',
    # --install takes NAME_VERSION_ARCH.deb files into the state, in the order given. Like real
    # dpkg, it refuses a libasound2-data that Breaks the libasound2t64 installed before it.
    "dpkg": """
echo "dpkg $*" >>"$FAKE/calls"
[ "$1" = --install ] || exit 0
shift
for deb in "$@"; do
  name=$(basename "$deb" .deb); pkg=${name%%_*}; rest=${name#*_}; version=${rest%%_*}
  if [ "$pkg" = libasound2-data ] && ! grep -q "^libasound2t64 $version " "$FAKE/state"; then
    echo "dpkg: installing libasound2-data would break libasound2t64" >&2; exit 1
  fi
  grep -v "^$pkg " "$FAKE/state" >"$FAKE/state.new" || true
  echo "$pkg $version ii" >>"$FAKE/state.new"; mv "$FAKE/state.new" "$FAKE/state"
done
""",
    # install FILES with no sources: the files only, in dependency order (here: libasound2t64
    # before libasound2-data), through dpkg. Like the runner's apt, --no-download refuses even
    # local files. With a file "refuse" holding a path, it refuses files under that path, after N
    # seconds when "refuse-after" holds N; --simulate changes nothing.
    "apt-get": """
echo "apt-get $*" >>"$FAKE/calls"
case " $* " in *" --no-download "*)
  echo "E: Unable to fetch some archives, maybe run apt update?" >&2; exit 100 ;;
esac
case " $* " in *" Dir::Etc::SourceList=/dev/null "*" Dir::Etc::SourceParts=/dev/null "*) ;;
  *) exit 99 ;;  # would read the mirror's sources
esac
case " $* " in *" --simulate "*) simulate=1 ;; esac
while [ "${1#-}" != "$1" ] || [ "$1" = install ] || [ "${1#Dir::}" != "$1" ]; do shift; done
if [ -e "$FAKE/refuse" ]; then
  case "$1" in "$(cat "$FAKE/refuse")"/*)
    [ -e "$FAKE/refuse-after" ] && sleep "$(cat "$FAKE/refuse-after")"
    echo "E: Unmet dependencies." >&2; exit 100 ;;
  esac
fi
[ "$simulate" = 1 ] && exit 0
ordered=$(for deb in "$@"; do echo "$deb"; done | sort -t_ -k1,1 | sed -n '/libasound2t64/p')
rest=$(for deb in "$@"; do echo "$deb"; done | grep -v libasound2t64 || true)
exec dpkg --install $ordered $rest
""",
    "uv": """
echo "uv $*" >>"$FAKE/calls"
case "$*" in
  "run playwright --version") echo "Version 1.65.2" ;;
  "run playwright install --with-deps "*)
    tries=$(($(cat "$FAKE/tries" 2>/dev/null || echo 0) + 1)); echo $tries >"$FAKE/tries"
    if [ "$tries" -le "$(cat "$FAKE/stalls" 2>/dev/null || echo 0)" ]; then sleep 30; fi
    if [ -e "$FAKE/mirror-fails" ]; then echo "E: Unmet dependencies." >&2; exit 100; fi
    for deb in libasound2t64_1.3_amd64.deb libasound2-data_1.3_all.deb \\
      fonts-unifont_16_all.deb libdrm2_2.4.134_amd64.deb; do
      echo "contents of $deb" >"$BROWSER_DEPS_ARCHIVES/$deb"
    done
    cd "$BROWSER_DEPS_ARCHIVES" && dpkg --install libasound2t64_1.3_amd64.deb \\
      libasound2-data_1.3_all.deb fonts-unifont_16_all.deb libdrm2_2.4.134_amd64.deb ;;
  "run playwright install "*) ;;
  *) exit 99 ;;
esac
""",
}


class Runner:
    """One fresh runner: the image's packages, an apt archive and a log of the tools called."""

    def __init__(self, root: Path, base: list[str] = BASE) -> None:
        self.fake = root / "fake"
        self.bin = root / "bin"
        self.archives = root / "archives"
        for d in (self.fake, self.bin, self.archives):
            d.mkdir(parents=True)
        (self.fake / "state").write_text("\n".join(base) + "\n")
        (self.fake / "calls").write_text("")
        (self.archives / "already-there_1_all.deb").write_text("from the image")
        for name, body in STANDINS.items():
            tool = self.bin / name
            tool.write_text("#!/bin/sh\n" + body)
            tool.chmod(0o755)

    def run(
        self, *args: str, bound: int = 5, drop: tuple[str, ...] = (), **env: str
    ) -> subprocess.CompletedProcess[str]:
        environ = {k: v for k, v in os.environ.items() if k not in drop} | env
        environ.update(
            PATH=f"{self.bin}{os.pathsep}{os.environ['PATH']}",
            FAKE=str(self.fake),
            BROWSER_DEPS_ARCHIVES=str(self.archives),
            BROWSER_DEPS_ATTEMPT_SECONDS=str(bound),
        )
        return subprocess.run(
            ["bash", str(SCRIPT), *args], env=environ, capture_output=True, text=True, timeout=60
        )

    @property
    def calls(self) -> list[str]:
        return (self.fake / "calls").read_text().splitlines()

    def packages(self) -> list[str]:
        return sorted((self.fake / "state").read_text().splitlines())

    def stall(self, tries: int) -> None:
        (self.fake / "stalls").write_text(str(tries))

    def refuse(self, path: Path, once: bool = False, after: float = 0) -> None:
        (self.fake / "refuse").write_text(str(path))
        if once:
            (self.fake / "refuse-once").write_text("")
        if after:
            (self.fake / "refuse-after").write_text(str(after))


def mirror_installs(calls: list[str]) -> list[str]:
    return [c for c in calls if c.startswith("uv run playwright install --with-deps")]


@pytest.fixture
def cached(tmp_path: Path) -> Path:
    """The set a miss on one runner keeps, for a later runner on the same image."""
    first = Runner(tmp_path / "first")
    done = first.run("install", "webkit", str(tmp_path / "deps"))
    assert done.returncode == 0, done.stdout + done.stderr
    return tmp_path / "deps"


def test_a_miss_installs_from_the_mirror_and_keeps_what_apt_downloaded(tmp_path: Path) -> None:
    runner = Runner(tmp_path / "runner")
    deps = tmp_path / "deps"
    done = runner.run("install", "chromium", str(deps))
    assert done.returncode == 0, done.stdout + done.stderr
    assert mirror_installs(runner.calls) == [
        "uv run playwright install --with-deps --only-shell chromium"
    ]
    assert sorted(p.name for p in deps.glob("*.deb")) == MIRROR  # not the image's own
    assert len((deps / "SHA256SUMS").read_text().splitlines()) == len(MIRROR)
    assert (deps / "changed.txt").read_text().splitlines() == CHANGED
    assert "Kept 4 .deb files for the cache, changing 4 packages." in done.stdout
    assert "::warning::" not in done.stdout


def test_a_hit_changes_the_same_packages_without_the_mirror(tmp_path: Path, cached: Path) -> None:
    # The second runner differs from the first in a package the install doesn't touch.
    runner = Runner(tmp_path / "second", base=[*BASE, "zlib1g 1.3 ii"])
    done = runner.run("install", "webkit", str(cached))
    assert done.returncode == 0, done.stdout + done.stderr
    assert mirror_installs(runner.calls) == []
    assert not any(c.startswith("pkill") for c in runner.calls)
    assert "uv run playwright install webkit" in runner.calls
    assert runner.packages() == sorted([*CHANGED, "libc6 2.43 ii", "zlib1g 1.3 ii"])
    installs = [c for c in runner.calls if c.startswith(("apt-get", "dpkg --install"))]
    assert installs[0].startswith("apt-get install --yes --no-install-recommends -o Dir::Etc::")
    assert "--simulate" in installs[0] and "--simulate" not in installs[1]
    assert installs[1].count(".deb") == len(MIRROR)  # one transaction, apt's order
    assert "from the cache, not the apt mirror" in done.stdout
    assert "::warning::" not in done.stdout


def test_a_hit_upgrades_a_library_before_the_data_package_that_breaks_it(
    tmp_path: Path, cached: Path
) -> None:
    # The files in name order put libasound2-data first, which dpkg refuses while the old
    # libasound2t64 is installed (CI, a warm run); apt orders them.
    assert sorted(p.name for p in cached.glob("*.deb"))[1].startswith("libasound2-data")
    runner = Runner(tmp_path / "second")
    done = runner.run("install", "webkit", str(cached))
    assert done.returncode == 0, done.stdout + done.stderr
    assert "would break" not in done.stderr
    assert "libasound2-data 1.3 ii" in runner.packages()
    assert mirror_installs(runner.calls) == []


def test_a_mirror_install_that_fails_says_so_not_that_it_ran_out_of_time(tmp_path: Path) -> None:
    runner = Runner(tmp_path / "runner")
    (runner.fake / "mirror-fails").write_text("")
    start = time.monotonic()
    done = runner.run("install", "chromium", str(tmp_path / "deps"), bound=30)
    assert done.returncode != 0
    assert time.monotonic() - start < 10  # it didn't wait for the bound
    assert (
        "::warning::Try 1: installing the browser's system packages from the apt mirror failed"
        " (exit 100" in done.stdout
    )
    assert "within" not in done.stdout
    assert "::error::The browser's system packages did not install from the apt mirror" in (
        done.stdout
    )


@pytest.mark.parametrize(
    "damage", ["corrupt", "missing", "extra", "no-sums", "refused", "other-packages"]
)
def test_an_unusable_set_falls_back_to_the_mirror(
    tmp_path: Path, cached: Path, damage: str
) -> None:
    runner = Runner(tmp_path / "second")
    deb = cached / MIRROR[0]
    if damage == "corrupt":
        deb.write_text("a truncated download")
    elif damage == "missing":
        deb.unlink()
    elif damage == "extra":
        (cached / "stray_1_all.deb").write_text("not in the sums")
    elif damage == "no-sums":
        (cached / "SHA256SUMS").unlink()
    elif damage == "refused":
        runner.refuse(cached)
    else:  # the set's install would change other packages than the mirror's did
        (cached / "changed.txt").write_text("fonts-unifont 15 ii\nlibdrm2 2.4.134 ii\n")
    done = runner.run("install", "webkit", str(cached), ImageOS="ubuntu26", ImageVersion="1.2")
    assert done.returncode == 0, done.stdout + done.stderr
    assert len(mirror_installs(runner.calls)) == 1
    if damage in ("refused", "other-packages"):  # sound, but not for this runner's base packages
        assert "::warning::The cached set does not fit this runner's base packages" in done.stdout
        assert "gh cache delete" not in done.stdout
    else:
        assert "::warning::The cached set for this runner image could not be used" in done.stdout
        assert "gh cache delete browser-deps-ubuntu26-1.2-playwright-1.65.2-webkit" in done.stdout
    assert sorted(p.name for p in cached.glob("*.deb")) == MIRROR
    assert (tmp_path / "deps.unused").is_dir()
    if damage == "refused":  # apt's dry run refused, so nothing of the set went in
        assert [c for c in runner.calls if c.startswith("apt-get")] == [
            c for c in runner.calls if c.startswith("apt-get") and "--simulate" in c
        ]


def test_a_stalled_mirror_is_stopped_and_tried_once_more(tmp_path: Path) -> None:
    runner = Runner(tmp_path / "runner")
    runner.stall(1)
    start = time.monotonic()
    done = runner.run("install", "chromium", str(tmp_path / "deps"), bound=2)
    assert done.returncode == 0, done.stdout + done.stderr
    assert time.monotonic() - start < 15
    assert len(mirror_installs(runner.calls)) == 2
    assert runner.calls.count("pkill -KILL -x apt-get|dpkg") == 2
    assert runner.calls.count("dpkg --configure -a") == 2
    assert "::warning::Try 1: the browser's system packages did not install" in done.stdout
    assert (tmp_path / "deps" / "SHA256SUMS").is_file()


def test_a_mirror_that_stalls_twice_fails_naming_the_install(tmp_path: Path) -> None:
    runner = Runner(tmp_path / "runner")
    runner.stall(2)
    start = time.monotonic()
    done = runner.run("install", "chromium", str(tmp_path / "deps"), bound=2)
    assert done.returncode != 0
    assert time.monotonic() - start < 20
    assert len(mirror_installs(runner.calls)) == 2
    assert runner.calls[-1] == "pkill -KILL -x apt-get|dpkg"  # nothing left holding apt
    assert "::error::The browser's system packages did not install from the apt mirror" in (
        done.stdout
    )
    assert not (tmp_path / "deps").exists()


def test_time_a_refused_set_spends_comes_out_of_the_tries(tmp_path: Path, cached: Path) -> None:
    runner = Runner(tmp_path / "second")
    # apt's dry run takes 5 s of the 8 s two 4 s tries may take, then refuses.
    runner.refuse(cached, after=5)
    runner.stall(2)
    start = time.monotonic()
    done = runner.run("install", "webkit", str(cached), bound=4)
    spent = time.monotonic() - start
    assert done.returncode != 0
    assert "::error::The browser's system packages did not install" in done.stdout
    tries = [int(n) for n in re.findall(r"within (\d+) s", done.stdout)]
    assert sum(tries) <= 8 - 5 + 1, tries  # what the refused set left (whole seconds)
    assert spent < 8 + 5 + 3, spent  # the budget, timeout's kill grace, and slack


def test_the_key_names_the_image_playwright_and_browser(tmp_path: Path) -> None:
    runner = Runner(tmp_path / "runner")
    done = runner.run("key", "webkit", ImageOS="ubuntu26", ImageVersion="20261129.15.1")
    assert done.returncode == 0, done.stderr
    assert done.stdout == "key=browser-deps-ubuntu26-20261129.15.1-playwright-1.65.2-webkit\n"
    unset = runner.run("key", "webkit", drop=("ImageOS", "ImageVersion"))
    assert unset.returncode != 0
    assert "key=" not in unset.stdout


def test_an_unknown_browser_is_a_usage_error(tmp_path: Path) -> None:
    done = Runner(tmp_path / "runner").run("install", "firefox", str(tmp_path / "deps"))
    assert done.returncode == 2
    assert "usage:" in done.stderr
