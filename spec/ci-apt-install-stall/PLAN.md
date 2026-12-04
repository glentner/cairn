# PLAN — A slow apt mirror never times out the browser smoke

> **Status:** Draft for review · **Last updated:** 2026-12-04
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). The prototype the gates were dry-run on
> is [`research/prototype.patch`](research/prototype.patch) (lean path: no research fan-out).

## 1. Summary

One small script, `.github/browser-deps.sh`, owns the smoke jobs' install. It installs the
browser's system packages from a cached `.deb` set when the cache holds a good one for this runner
image, Playwright and browser, and otherwise runs today's `playwright install --with-deps` against
the mirror, in tries of at most 120 s and at most 240 s in all, keeping what apt downloaded for
the cache. A set it can't use (incomplete, corrupt, refused, or changing other packages than the
mirror's install did) sends the job to the mirror with a warning, never to a red job. Each smoke
job swaps its one install line for four steps: the key, a restore bounded at a minute, the script,
and a save on a miss. The WebKit job's timeout goes from 13 to 14 minutes. A pytest file drives the script with
stand-ins for sudo, dpkg and uv, so every path is tested, including the ones CI never takes (a
stall, a corrupt restore).

## 2. Design

**The script** (`.github/browser-deps.sh`, bash, run by both smoke job definitions):

- `key BROWSER` prints `key=browser-deps-$ImageOS-$ImageVersion-playwright-<version>-BROWSER`.
  `ImageOS` and `ImageVersion` are set on every GitHub-hosted runner; unset, the step fails rather
  than share a set across images. The version comes from `uv run playwright --version`, the
  locked Playwright, so a dependency bump starts a fresh set.
- `install BROWSER DIR` first records the installed package list (`dpkg-query`: name, version,
  state; `LC_ALL=C` sorted) and sets a deadline two tries away (240 s).
- A **hit** (DIR holds `SHA256SUMS`, `changed.txt` and exactly the `.deb` files the sums list,
  all intact): `sudo apt-get install --yes --no-install-recommends -o
  Dir::Etc::SourceList=/dev/null -o Dir::Etc::SourceParts=/dev/null DIR/*.deb`: with no sources,
  apt can take nothing but the files and what is installed, so no index and no mirror. It runs
  after the same command's `--simulate` dry run has passed (so a set apt can't install leaves the
  system untouched for the mirror's install). apt, not dpkg, so the files go in in dependency
  order (both amended 2026-12-04, below). Then the lines the install changed in the package list are diffed against
  `changed.txt`, the lines the miss's `--with-deps` install changed on the same image version. Only
  the change is compared, so a runner that differs in an unrelated package still hits. Then
  `playwright install BROWSER` fetches the browser alone (Playwright's CDN, as today).
- A set that fails any of that is **unusable**: a `::warning::` says so, with the `gh cache delete`
  line for its key, and the job installs from the mirror, which is `--with-deps` itself, so the
  smoke still runs on `--with-deps`' packages and the job stays green. The entry stays (a hit's key
  is never saved again) until deleted or the image rolls; the warning is how anyone notices.
- A **miss**, or an unusable set: tries of `timeout --kill-after=5 <bound> bash -c 'sudo dpkg
  --configure -a; exec uv run playwright install --with-deps BROWSER'`, the bound being 120 s or
  what is left before the deadline, whichever is less, so time an unusable set spent comes out of
  the tries. Before each try, and after the last failed one, any root `apt-get` or `dpkg` is
  killed: timeout's TERM reaches sudo's shell, not the root `apt-get` under it, which would
  otherwise hold apt's locks and the step's output. A stopped try prints a `::warning::`; when no
  try succeeds, an `::error::` names the browser's system packages and the step fails, at most 245
  s after it began rather than at the job's timeout. After a good try, the `.deb` files that were
  not in apt's archive directory before the first try are copied into DIR (an unusable set is moved
  aside first), with their checksums and `changed.txt`. If apt kept none, DIR isn't written and the
  save step finds nothing to save.

**The workflow** (`.github/workflows/ci.yml`, jobs `smoke` and `smoke-webkit`): the line
`uv run playwright install --with-deps …` becomes

1. `browser-deps.sh key <browser> | tee -a "$GITHUB_OUTPUT"` (id `deps`, `shell: bash` for
   pipefail; the key shows in the log, where the evidence gate reads it);
2. `actions/cache/restore@v4` into `${{ runner.temp }}/browser-deps`, `timeout-minutes: 1`,
   `continue-on-error: true` (id `restore`): a slow or failed restore is a miss, and a partial one
   fails the script's checks, so it is a miss too;
3. `browser-deps.sh install <browser> "$RUNNER_TEMP/browser-deps"`, named for the system packages;
4. `actions/cache/save@v4` of the same path and key, `if` the restore was not a hit. It saves as
   soon as the install is done, so a failing smoke doesn't throw the set away; when both WebKit
   halves miss at once, one saves and the other logs that the key is being saved, a warning.

GitHub's cache scoping gives R2's sharing: an entry saved on `main` is read by every branch, one
saved on a pull request by that pull request only. The WebKit job's `timeout-minutes` becomes 14.

**AGENTS.md**, § Invariants → 9. Tests: one bullet after the shards' one, saying the smoke jobs
install from a cache keyed on the image, Playwright and the browser, pointing at the script, and
giving `gh cache list --key browser-deps-` and `gh cache delete <key>` to drop an entry.

### Worst case against the job timeouts (R5)

The worst case in which the smoke still runs: the slowest other steps measured (Chromium 37 s,
WebKit 18 s); the key step (2 s allowed; it is one `uv run`); a restore at its 60 s bound plus the
runner's 10 s to stop a timed-out step (SIGINT, 7.5 s, SIGTERM, 2.5 s, KILL); the install step's
whole budget, 240 s, plus timeout's 5 s kill grace (an unusable set's time and the clean-up run
inside it); the save (10 s allowed, checked on the cold run); and the slowest green smoke step
measured (531 s, 444 s):

| Job | other | key | restore | install | save | smoke | worst | timeout |
|---|---|---|---|---|---|---|---|---|
| Chromium | 37 | 2 | 70 | 245 | 10 | 531 | **895 s** | 900 s |
| WebKit half | 18 | 2 | 70 | 245 | 10 | 444 | **789 s** | 840 s |

When no try succeeds the job fails at the install, at most 37 + 2 + 70 + 245 = 354 s in. A green
run: a hit spends the key
(under a second), the restore (a few seconds) and dpkg's unpack, and saves apt's index fetch and
download (median 6 s Chromium, 9 s WebKit); a miss spends today's install, the key step, copying
and hashing the files (about a second) and the save.

### Design fit

- **Seam:** the smoke jobs' install line in `.github/workflows/ci.yml`; the install itself stays
  Playwright's `--with-deps`, now the miss path.
- **Adds:** one rule: CI's browser packages come from a cache keyed on the image, Playwright and
  the browser, else from the mirror in two bounded tries.
- **Cost:** about 120 lines of bash and 45 of YAML (four steps in two job definitions), 6 of
  AGENTS.md; about 250 of tests; no `src/` lines.
- **Case analyses:** none grown in the product. The script's own branches (hit, miss, unusable
  restore) are its whole job, each tested.
- **Deleted:** the two `playwright install --with-deps` lines.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1 | `install`'s hit path: checks, `dpkg --install`, no apt; tests `a_hit_changes_the_same_packages_without_the_mirror`, `a_hit_takes_a_second_dpkg_pass…`; CI evidence (warm run) |
| R2 | `key`; the miss path's `keep`; the save step; GitHub's branch scoping; tests `a_miss_…keeps_what_apt_downloaded`; CI evidence (cold run) |
| R3 | `from_mirror`'s two bounded tries and its `::error::`; the install step's name; tests `a_stalled_mirror_is_stopped_…`, `…stalls_twice_fails_naming_the_install`, `time_a_refused_set_spends_comes_out_of_the_tries` |
| R4 | the restore step's `timeout-minutes: 1` and `continue-on-error`; the hit path's checks; tests `an_unusable_set_falls_back_to_the_mirror` (corrupt, missing, extra, no sums, refused, other packages) |
| R5 | the bounds (restore 60 s, tries 120 s within a 240 s budget, 5 s kill grace), the timeouts 15 and 14; the table above; `verify/workflow.py` recomputes it from the files |
| R6 | the hit path skips apt's index and download; `verify/ci_evidence.py` measures both runs |
| R7 | `verify/ci_evidence.py` on the cold and warm runs |
| R8 | the AGENTS.md bullet |
| Q2's conditions | the hit's in-band diff of the packages it changed against those the miss changed (`changed.txt`); a difference falls back to `--with-deps` (test `…[other-packages]`); the smoke green on the warm run; unusable restores fall back (R4) |

## 3. Invariant gate (AGENTS.md constitution check)

Touched: § Factory (profile `ci` row: job names unchanged, so no edit), § 9 Tests, § Conventions.
No high-blast-radius path is touched, and no `src/` file.

- § 9 Tests — tests touch no real data directory (the new tests work in `tmp_path`, with stand-ins
  for every system tool, and never call sudo); every test still runs once: the shard split is a
  rule, so `tests/test_browser_deps.py` lands in a shard with no edit, and `tests.shards` still
  passes because the `tests` job is untouched.
- § Conventions — the release gate mirrors CI: the gate's steps are unchanged (the cache is CI
  plumbing, not a check). Deleting files: the script never deletes; an unusable restore is moved
  aside, and the tests' stand-ins rename rather than delete. No spec ids in `tests/` or the script. Public repo: no hosts or paths beyond the public
  mirror's name in spec records. Point to a rule, don't restate it: AGENTS.md points at the
  script's header for how the cache works.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| Four plumbing steps repeated in two job definitions | the restore needs its own `timeout-minutes`, which a composite action's steps don't support (GitHub's metadata syntax lists no `timeout-minutes` for them) | a composite action (one copy) would leave the restore bounded only per download segment, not at R4's minute |

## 4. Rabbit holes (resolved)

- **Is the stall the mirror's pool or the runner?** The pool, per runner: index fetches stayed fast
  in every slow job (GOAL, Problem). So a hit that skips apt entirely removes it.
- **Does apt keep the files?** `apt-get` keeps downloaded archives by default (only the `apt`
  front end drops them). Unproven on this image until the cold run. If nothing were kept, the set
  would be empty, the next job's checks would reject it (`SHA256SUMS` empty), and every job would
  install from the mirror as today, bounded; never a broken job. The cold run's `Kept N .deb files`
  line is the evidence, and `verify/ci_evidence.py` requires N > 0.
- **Does a stopped try leave apt locked?** timeout signals its process group; sudo relays TERM to
  its shell, and the root `apt-get` under it can survive. Hence the kill and `dpkg --configure -a`
  before each try (tested by call order; the real kill is unproven until a live stall).
- **Same packages on a hit as `--with-deps`?** Checked in-band on every hit, by diffing the whole
  installed package list against the miss's on the same image version, not only the cached files.
- **Adversarial review** (one pass, a fresh reviewer, on the GOAL, this design, the prototype and
  both gates; 2026-12-04). Folded:
  - HIGH: a hit whose package list differed failed the job, for every job on that image until
    someone deleted the entry. Now it falls back to the mirror with a warning, and the comparison
    is of what the install changed, not the whole system (a runner differing in an unrelated
    package no longer trips it).
  - Pre-dependencies inside the set: a second dpkg pass (superseded by apt, amendment below). A refused or unusable set used to fall
    to the mirror silently; it now warns with the entry's `gh cache delete` line, and a miss that
    kept nothing writes no entry.
  - R5's sum left out the key step, the runner's grace to stop a timed-out restore, the
    unbounded `dpkg --configure -a`, and a refused hit's time; the save's 15 s was never checked.
    Now the clean-up runs inside a try's bound, the install step has one 240 s budget that a refused
    set's time comes out of, the kill grace is 5 s, every term is in the table, and the evidence
    gate checks the save within 10 s. Chromium's worst case is 895 of 900 s.
  - The evidence gate would have failed a good design when a warm job drew a runner image the cold
    run never saw: the key now shows in the log, and only keys the cold run saved are graded.
  - `sha256sum --strict` dropped (Ubuntu 26.04's coreutils may differ; the count check covers
    stray files); a final kill after the last failed try; the gate rejects overrides of the
    script's settings in the workflow; the key step runs under pipefail.
  - Not changed: WebKit's slowest non-stalled install (119 s) sits 1 s under a try's bound, so a
    slow but moving mirror will now and then cost a warning and a retry, which reuses what was
    already downloaded.

### Amendment 2026-12-04: the hit installs through apt (P3, first CI pair)

On PR #51's warm run (47285237622, attempt 2) the Chromium hit failed and its fallback failed too:

- **What ran.** The restore hit. `dpkg --install DIR/*.deb` took the files in name order, so
  `libasound2-data` 1.3 came before `libasound2t64` 1.3. dpkg refused it ("libasound2-data breaks
  libasound2t64 (<< 1.3)", the image's 1.2 still installed) and left `libasound2t64` 1.3 unpacked
  and unconfigured. `dpkg --configure -a` failed on that, so the second pass never ran. The set fell
  back to the mirror with a warning. Both mirror tries then failed within seconds ("Unmet
  dependencies") on the half-installed state, and the script reported each as "did not install
  within 120 s".
- **Not version skew.** The cold run's apt fetched the same versions (`1.2.15.3-1ubuntu1.3` of both)
  on the same image (`20261129.15.1`, 1.2 installed), and installed them in the order apt chose:
  the library, then the data package. Keying on the image version holds: a hit installs the
  versions the miss fetched for that image, a snapshot of that hour, and its in-band check compares
  against that miss, not against today's mirror. The defect was the hit installing with dpkg in
  name order, which only apt's ordering avoids by construction (dpkg alone would need
  `--auto-deconfigure` and passes).
- **Fix.** The hit runs `apt-get install --no-download` on the files: one transaction in apt's
  order, still no index and no mirror (Q2 holds as ruled). Its `--simulate` dry run first, so a set
  apt can't install changes nothing and the mirror's install starts from a clean system. The
  two-pass dpkg is gone. A try that fails rather than times out now says "failed (exit N)", and the
  final error no longer claims a timeout. Tests: the stand-in dpkg refuses the data package before
  its library, as real dpkg did, and the stand-in apt orders them; a mirror failure is reported as a
  failure. Both were red on the shipped script.
- **Measured on that pair** (`verify/ci_evidence.py 47285237622/1 47285237622/2`): the WebKit hits
  took 24.3 and 25.5 s for key, restore and install (today's median 36.1 s) and fetched nothing
  from a mirror; the cold run's cache added 0.3–0.5 s for the key, 0.3–1.1 s to keep the files and
  1.0–2.6 s to save. Chromium's hit is the case above; WebKit 1-17's cold install met a real mirror
  stall and failed at 4 minutes with the install named, as R3 asks.
- **Second CI pair** (run 47288405886, attempt 1 cold, attempt 3 warm; all smoke jobs green). The
  cold run kept and saved all three sets (key 0.4–0.7 s, keeping 0.2–1.5 s, saving 0.7–2.7 s).
  No warm job hit: each dry run stopped at once with "E: Unable to fetch some archives", because
  `--no-download` stops apt copying in local `.deb` files as well as downloading. Each set fell
  back to the mirror, with the warning, and the smoke passed (so the fallback holds on a real
  runner), but WebKit's install then took 41–49 s. The hit now runs apt with an empty source list
  instead of `--no-download`: it still cannot reach the mirror, by construction. The stand-in
  apt refuses `--no-download` as the runner's did and refuses a call that would read the sources;
  the hit tests were red on `4bf4613` with it.
- **Residual:** an apt failure partway through its dpkg run (after a dry run that passed) would
  still leave the system half done for the mirror's tries. Not seen; the fallback then fails with
  apt's own message, not a timeout.

## 5. Risks & open questions

- Ubuntu 26.04 may ship Rust coreutils and sudo-rs. The script uses `timeout`, `sha256sum`,
  `comm`, `pkill` and `sudo` in their common forms only; the tests run them as GNU or BSD tools.
  If `timeout` signals only its child, the kill after a stopped try still reaches the root
  `apt-get` and `dpkg`. The cold and warm runs are the first check on the real image.
- The hit's speed for WebKit (R6: ≤ 36.1 s) rests on dpkg's unpack and triggers (fontconfig, man-db),
  about 20 s of today's 36 s; the restore of 151 MB must stay under ~10 s. Measured only on the warm
  run; if it misses, the remedy is in the plan's reach (skip man-db's trigger) and is a question back.
- The worst case for Chromium has 5 s to spare (895 of 900 s), and rests on the smoke's slowest
  measured 531 s. A smoke that grows past ~535 s needs the bound or the timeout revisited; the gate
  `verify/workflow.py` recomputes the sum from the files, not from this table.
- A stall during a hit's `playwright install BROWSER` (Playwright's CDN) is not bounded here: never
  seen slow (GOAL, Non-goals).
- An unusable entry sends every job on that image to the mirror, bounded, with a warning, until it
  is deleted or the image rolls (about weekly): the stall's exposure returns for that image only.

## 6. Verification strategy

- P1, the script: `tests/test_browser_deps.py` (red on base: the script doesn't exist), ruff,
  `bash -n`, the file's executable bit in the index.
- P2, the wiring: `verify/workflow.py` (red on base: 5 FAILs), `tests.shards`, `actionlint`.
- P3, CI: the foreman pushes; `verify/ci_evidence.py COLD WARM` on the cold run and a warm one.
  It is the only check of the real hit and miss, the real `dpkg`, and the timings.
- No gate sees: a live stall's kill on a real runner (the tests prove the order of calls, not that
  root `apt-get` dies), and R2's sharing from `main` to other branches (GitHub's scoping; first
  visible after landing, on the next pull request's run). Both go to the foreman as checklist items.
- The local smoke is not run: nothing under `src/` or `tests/browser/` changes, and CI's warm and
  cold runs run the smoke in both engines on the new install.
