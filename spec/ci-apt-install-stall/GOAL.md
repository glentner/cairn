# GOAL — A slow apt mirror never times out the browser smoke

> **Origin spec.** The *what* and *why*, the locked contract review grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md), written at the plan step.

- **slug:** ci-apt-install-stall
- **kind:** test
- **appetite:** small

## Problem

Each of CI's three smoke jobs (`.github/workflows/ci.yml`: *Browser smoke (§5)*, and the WebKit
smoke's two halves) starts with `uv run playwright install --with-deps <browser>`, which runs
`apt-get update` and then `apt-get install` against the runner's Ubuntu mirror on a fresh runner.
The step has no bound of its own, so when the mirror crawls, the job's timeout (15 minutes for
Chromium, 13 for each WebKit half) ends the job, after most of the run's 15-minute envelope is
spent, and the failure reads as a cancelled smoke rather than a slow install.

Measured with `.local/ci-apt-install-stall/probe.py` over the last 60 CI runs (2026-12-03 09:51
to 2026-12-04 06:08 UTC; 90 smoke jobs, every attempt):

| | Chromium | WebKit (each half) |
|---|---|---|
| install step, median (max of non-stalled) | 18.7 s (106 s) | 36.1 s (119 s) |
| of which apt: index update · archive download · unpack and set-up, median | 4 s · 1.8 s · 6 s | 4 s · 5.1 s · 20 s |
| of which the browser's own download (Playwright's CDN), median | 6 s | 6 s |
| what apt downloads, every run | 35.1 MB: 9 new packages (fonts), 10 upgraded (mesa, libdrm, alsa) | 151–152 MB: 185–187 new, 9 upgraded |
| green job wall, median (max) | 430 s (586 s) | 447 s (504 s) |
| green smoke step, max · the job's other steps, max | 531 s · 37 s | 444 s · 18 s |

- **The stall.** 11 of 90 jobs spent over 30 s in apt's archive download, all from
  `azure.archive.ubuntu.com`. Five were ended by the job's timeout because of it, in three runs:
  PR #45 (job 144355741030: 35.1 MB in 12 min 31 s, 46.7 kB/s, flat throughout), `main` at
  `47268722123` (a WebKit half), and PR #49's run `47275143808`, where attempt 1 lost the Chromium
  job and a WebKit half and attempt 2 lost the Chromium job again, each cancelled inside the install
  with packages arriving seconds apart. A sixth (an earlier single WebKit job) spent 280 s there
  before its own timeout.
- **It is the mirror's package pool, per runner, not the runner's network or the whole mirror.**
  In every slow job the index update from the same host was fast (2.4–16.5 s; the PR #45 job
  fetched 5.4 MB of index at 13.2 MB/s). On PR #49's attempt 2, a WebKit half fetched its 151 MB
  from the same host name at 62 MB/s four seconds before the Chromium job on another runner began
  to crawl. A stalled job's rate stayed flat for 12–15 minutes; none recovered.
- **The runner image changes between runs, and between jobs of one run.** Two versions,
  `20261122.9.1` and `20261129.15.1` (Ubuntu 26.04), were interleaved across the 90 jobs, within a
  single run too; the package set apt fetched was the same on both. Five jobs drew an EC2 mirror
  (`us-west-2`, `us-east-1`) instead of Azure's; one of those ran at 2.2 MB/s.
- **The fonts can't be skipped:** they set the text metrics the smoke measures. The browser
  download (3–6 s, a separate CDN) has never been slow, so caching it would not help.

Where it came from: the unbounded `--with-deps` install landed with the Chromium smoke job in
`5d4505f`, the commit that adopted the factory (pre-factory), and was copied into the WebKit jobs
by `safari-and-touch` (`0fff555`, #40), whose plan flagged the install only for package
availability. The trigger itself is environmental: no Cairn change made the mirror slow.

## Outcome / vision

The mirror's speed is off a normal run's critical path. A smoke job on a runner image it has seen
before installs the browser's system packages from a cache, untouched by the mirror; only the first
job on a new image (or a new Playwright) goes to the mirror, and that install has its own bound and
one retry, so a stall there fails fast with the install named, never a cancelled smoke. A normal
run is no slower than today, and every bound fits inside the 15-minute envelope with the arithmetic
shown.

## Acceptance criteria (the contract)

- **R1** — WHEN a smoke job runs on a runner image version and Playwright version whose package set
  for its browser is in the cache, it SHALL install the browser's system packages from that set,
  and its log SHALL show no package archive fetched from an apt mirror. A hit fetches no index
  either (Q2).
- **R2** — WHEN the set is not in the cache, the job SHALL install from the mirror as today and SHALL
  save the set it downloaded, keyed so that a new runner image version or a new Playwright version
  starts a fresh set; WHEN that job ran on `main`, the next smoke job of that browser on that image,
  on any branch, SHALL hit it.
- **R3** — IF an install attempt from the mirror runs past its bound, THEN it SHALL be stopped and
  tried once more; IF the retry runs past the bound too, THEN the job SHALL fail at that step, in a
  step whose name says it installs the browser's system packages, and not at the job's timeout.
  The retry uses the same mirror (Q3).
- **R4** — IF restoring the cache runs past its own bound, THEN the job SHALL go on as on a miss.
- **R5** — With every bound spent (the cache restore and both mirror attempts), plus the slowest
  other steps and the slowest green smoke step measured here (Chromium 37 s and 531 s, WebKit 18 s
  and 444 s), each smoke job SHALL still end inside its own timeout, and no smoke job's timeout SHALL
  exceed 15 minutes. PLAN shows the arithmetic. (A bound over this table's measured runs, not over a
  smoke made slower on purpose.) The bounds are Q4's: 1 minute on the restore, 2 per mirror
  attempt; WebKit's timeout is 14 minutes, Chromium's 15.
- **R6** — WHEN the cache hits, the install (restore included) SHALL take no longer than today's
  median for its browser (Chromium 18.7 s, WebKit 36.1 s); WHEN it misses on a mirror at normal
  speed, the job's only added time SHALL be saving the set. (Measured on this cycle's PR runs with
  the probe, read by the foreman; not a local gate.)
- **R7** — WHEN this cycle's PR runs CI once with a cold cache and once with a warm one, all three
  smoke jobs SHALL pass both times, and each run SHALL finish in under 15 minutes from its creation
  to its last job's end, queueing included. (Measured on those runs, read by the foreman.)
- **R8** — `AGENTS.md`'s CI paragraph SHALL say that the smoke jobs install their system packages
  from a cache keyed on the runner image and Playwright versions, and how to drop that cache.

## Non-goals (no-gos)

- Caching the browser download itself (3–6 s from Playwright's CDN, never slow here).
- Running the smoke in a container image, on another OS, or on another runner.
- Bounding or retrying CI's other network steps (checkout, uv, the container build).
- Making the smoke faster, or changing its steps or the WebKit halves' split.
- Proving the retry beats a live stall: a stall can't be called up on demand. The cache is the fix;
  the bound and retry are its backstop, checked by the workflow's shape and a forced short bound if
  the plan finds one cheap.
- The local install commands in `AGENTS.md` (developers' machines don't use the cache).
- PR #49's attempt 3 Chromium failure: its install took 32 s, and it failed in the smoke step, a
  separate matter.

## Clarifications

- **Escape (foreman, 2026-12-04):** `none`, the environment; recorded by the foreman.
- **Seed draft absorbed (2026-12-04).** The seed's R1 (own bound, one retry, fail with the install
  named) is R3; its R2 (no slower than today) is R6. Its premise that a retry is the remedy is
  weighed in Q1 against the measurement above.
- **Q1:** the mechanism. — **A:** (a), ruled by the foreman (resolved 2026-12-04): cache the `.deb`
  set, keyed on the runner image version, the Playwright version and the browser; the mirror only
  on a miss.
  - (a) **Recommended.** Cache the downloaded `.deb` set with `actions/cache`, keyed on the runner
    image version, the Playwright version and the browser; install from it on a hit; go to the
    mirror only on a miss, behind R3's bound and retry. A hit never meets the mirror, so the stall's
    odds fall from every job to the first job per image per browser. Misses: about two image
    versions live at once, each new one costs one miss per browser on `main`, and PR branches read
    `main`'s entries. Size: 35 + 151 MB per image, inside the repository's 10 GB.
  - (b) Bound and one retry against the same mirror only (the seed's sketch). Least change; but a
    stalled runner's rate stayed flat for 12–15 minutes, and a fresh runner 16 minutes later stalled
    again, so the retry is a gamble and the mirror stays on every run's critical path.
  - (c) Point apt at another mirror. Still a mirror on the critical path; which one is fast from
    these runners is unmeasured, and the EC2 mirror some jobs drew ran at 2.2 MB/s once.
  - (d) Run the smoke jobs in Playwright's container image (no apt at all). It is Ubuntu 24.04, not
    the runner's 26.04, so the fonts and text metrics the smoke measures may shift, and each job
    pulls a large image; past a small appetite.
- **Q2:** on a hit, how the packages go in. — **A:** (a), ruled by the foreman (resolved
  2026-12-04): the cached `.deb` files with no index fetch and no mirror contact, then
  `playwright install <browser>` without `--with-deps`. Two conditions came with it. The hit must
  be shown to install the same packages, and so the same fonts and text metrics, as `--with-deps`:
  the installed package set on a hit is listed and diffed against the miss's, and the smoke is green
  on a hit. And a partial or corrupt restore falls back to the miss path, not a broken job (R4).
  - (a) **Recommended.** Install the cached `.deb` files directly, with no `apt-get update` and no
    mirror contact; then `playwright install <browser>` without `--with-deps` for the browser alone.
    The set is fixed for the life of the image version, so the smoke's fonts are too.
  - (b) Put the files in apt's archive directory and run today's `--with-deps` install. Simpler to
    read, but it still fetches the index, and any package the archive updates after the save
    (the mesa and libdrm upgrades are 12.8 MB of the Chromium set) comes from the mirror again.
- **Q3:** the retry on a miss. — **A:** (a), ruled by the foreman (resolved 2026-12-04): one retry
  on the same mirror, then fail with the install named.
  - (a) **Recommended.** Retry once against the same mirror, then fail naming the install. Cheapest
    and clearest; with the cache it runs only on a miss. The same-host evidence (one runner at
    62 MB/s while another crawled) suggests a fresh connection may land elsewhere, unproven.
  - (b) Retry once against a different mirror (for example `archive.ubuntu.com`). Avoids a repeat of
    the same backend, but adds a second mirror to reason about, with unmeasured speed from Azure.
  - (c) No retry: bound the attempt and fail fast naming the install; a person re-runs.
- **Q4:** the bounds and the WebKit job's timeout, worst case against each job's timeout
  (other steps + restore bound + two mirror attempts + slowest green smoke). — **A:** (a), ruled by
  the foreman (resolved 2026-12-04): 1 minute on the restore, 2 per mirror attempt, WebKit's timeout
  13 → 14 minutes, Chromium's stays 15. A green run's wall is unchanged or faster, inside the
  envelope; the before/after table below stands as the case.
  - (a) **Recommended.** 1 min on the cache restore, 2 min per mirror attempt, WebKit timeout 13 → 14
    min, Chromium unchanged at 15. Chromium 37 + 60 + 240 + 531 = 868 s of 900; WebKit 18 + 60 +
    240 + 444 = 762 s of 840. Two minutes sits above every non-stalled install measured (106 s,
    119 s). A green run is unchanged (median 430–447 s per smoke job, the run's longest jobs).
  - (b) The same bounds, WebKit timeout left at 13 min: 762 s of 780, an 18 s margin.
  - (c) 90 s per mirror attempt, timeouts unchanged: WebKit 702 s of 780; but it cuts the slowest
    non-stalled installs seen (106 s, 119 s), so a slow but moving mirror costs a retry.

  | Smoke job wall | today, green | today, stalled | after, hit | after, miss | after, both attempts stall |
  |---|---|---|---|---|---|
  | Chromium | 430 s median, 586 s max | cancelled at 900 s | today's, less apt's index and download (≈ 6 s), plus the restore | today's, plus the save | fails at the install, ≤ 868 s with (a) |
  | WebKit half | 447 s median, 504 s max | cancelled at 780 s | today's, less ≈ 9 s, plus the restore | today's, plus the save | fails at the install, ≤ 762 s with (a) |

## Related materials

- Seed: [`issues/ci-apt-install-stall.md`](../../issues/ci-apt-install-stall.md)
- The workflow: `.github/workflows/ci.yml` (jobs `smoke` and `smoke-webkit`, their `playwright
  install --with-deps` steps)
- Earlier contracts on the same file: `spec/ci-test-shards/GOAL.md` R8 (a run under 15 minutes,
  queueing included), `spec/safari-and-touch/GOAL.md` R8 (the WebKit smoke on every PR and `main`,
  under the envelope). Neither changes: R5 and R7 restate the envelope for this cycle's bounds.
- Evidence runs: PR #45 job 144355741030 (run 47135327458); `main` run 47268722123; PR #49 run
  47275143808, attempts 1 and 2.
- The probe: `.local/ci-apt-install-stall/probe.py` (not committed; run line in its docstring).
