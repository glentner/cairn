---
slug: ci-apt-install-stall
title: A slow apt mirror never times out the browser smoke
kind: test
appetite: small
status: in_review
branch: ci-apt-install-stall
base: main
current_phase: done
last_updated: '2026-12-04'
phases:
- id: P1
  name: The install script and its tests
  status: done
  satisfies:
  - R1
  - R3
  - R4
  depends_on: []
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run ruff check . && uv run ruff format --check . && bash -n .github/browser-deps.sh && git ls-files -s .github/browser-deps.sh | grep -q '^100755 ' && uv run pytest tests/test_browser_deps.py -q -rs
- id: P2
  name: The smoke jobs install through the script; AGENTS.md
  status: done
  satisfies:
  - R2
  - R4
  - R5
  - R8
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: uphill
  verify: uv run --no-project --with pyyaml python -I spec/ci-apt-install-stall/verify/workflow.py && uv run python -m tests.shards && uvx --from actionlint-py actionlint .github/workflows/ci.yml && uv run ruff check . && uv run pytest tests/test_browser_deps.py -q
- id: P3
  name: CI evidence, a cold run and a warm one
  status: done
  satisfies:
  - R1
  - R2
  - R6
  - R7
  depends_on:
  - P2
  parallel: false
  hammerable: false
  hill: uphill
  attempts: 3
  verify: uv run --no-project python -I spec/ci-apt-install-stall/verify/ci_evidence.py "$COLD_RUN" "$WARM_RUN" && uv run ruff check . && uv run ruff format --check . && uv run pytest -q
review:
  last_reviewed_commit: ee2f5d7
  verdict: approved
  blocked_reason: ''
  cycle: 1
---

# TECH.md — A slow apt mirror never times out the browser smoke

The **context engine and finite-state machine** for building this cycle. The YAML frontmatter
above is the resume ground-truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/{slug}/TECH.md`); the
per-phase checklists below are the work.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Authoritative design:** [`PLAN.md`](PLAN.md).
- **Prototype:** [`research/prototype.patch`](research/prototype.patch), the tree the gates were
  dry-run on.

## Conventions (apply to every phase)

- Commit conventions, code style, and load-bearing invariants come from the repo's `AGENTS.md` — it
  is the constitution. Walk the sections of its § Invariants that this change touches.
- One phase per `code-build` invocation by default; one atomic commit containing **both** the code
  and the `TECH.md` state change. The branch commit subject is code-build's
  (`$KB/skill/code-build.md` → Step 6), not restated here. Trailers follow the profile's
  `branch commits`.
- The last phase carries the standing last-phase items: the deferral ledger (`code-plan` Step 6.8).
- A PR body (when the profile's `landing` opens one) ends with an attribution naming the actual
  harness, model, and variant.
- Stage by path (code-build Step 6). No spec ids in `tests/` or the script.

---

## Phase P1 — The install script and its tests
**Satisfies:** R1, R3, R4 (the script's paths; CI proves R1 again in P3) · **Depends on:** —
**Goal:** `.github/browser-deps.sh` as PLAN § 2 designs it, every path tested with stand-ins.

- [x] Write `tests/test_browser_deps.py` first (the prototype's), and show it red on base for the
  reason that the script doesn't exist (`bash: …/browser-deps.sh: No such file`), log in
  `.local/ci-apt-install-stall/`.
- [x] Write `.github/browser-deps.sh` (mode 100755 in the index), as PLAN § 2 designs it: `key`
  and `install`; the hit's checks, two dpkg passes and the diff of what it changed against
  `changed.txt`; an unusable set's `::warning::` with its `gh cache delete` line, then the mirror;
  the mirror's tries of at most 120 s within a 240 s budget, each after killing a leftover
  `apt-get`/`dpkg`, with `dpkg --configure -a` inside the try's bound, the `::warning::` per stopped
  try, the final kill and the `::error::` naming the browser's system packages; `keep` (moves an
  unusable set aside, copies the `.deb` files new since the first try, writes `SHA256SUMS` and
  `changed.txt`, writes nothing when apt kept nothing).
- [x] See the tests fail once on planted mutants (a hit that also calls the mirror; one try
  instead of two; no deadline), then revert.
- **Verify:** ruff, `bash -n`, the executable bit in the index, the new tests (`-rs`: none skip).
- **Touches:** `.github/browser-deps.sh`, `tests/test_browser_deps.py`.

## Phase P2 — The smoke jobs install through the script; AGENTS.md
**Satisfies:** R2, R4, R5, R8 · **Depends on:** P1
**Goal:** both smoke job definitions run key → restore → install → save; WebKit's timeout is 14.

- [x] In `.github/workflows/ci.yml`, replace each `uv run playwright install --with-deps …` line
  with PLAN § 2's four steps (restore: `timeout-minutes: 1`, `continue-on-error: true`; save:
  `if: steps.restore.outputs.cache-hit != 'true'`), and the comments on both job timeouts; WebKit
  `timeout-minutes: 14`.
- [x] AGENTS.md § Invariants → 9. Tests: the cache bullet, with `.github/browser-deps.sh`,
  `gh cache list` and `gh cache delete` (the gate checks those three phrases).
- [x] See `verify/workflow.py` red on base (5 FAILs) and on a planted mutant (restore without
  `continue-on-error`), then revert.
- **Verify:** `verify/workflow.py` (every step, the timeouts, the worst case recomputed from the
  script's bound and the YAML), `tests.shards`, actionlint, ruff, the script's tests.
- **Touches:** `.github/workflows/ci.yml`, `AGENTS.md`.

## Phase P3 — CI evidence, a cold run and a warm one
**Satisfies:** R1, R2, R6, R7 (graded by the orchestrator from CI runs) · **Depends on:** P2
**Goal:** the real hit and miss on runners, inside the envelope.

Two runs (code-build Step 7): **Run A** commits P2's state and hands back asking the foreman to
push the branch and open a draft PR for CI; the first run is COLD (no entry for the branch). Then
the foreman re-runs or pushes again for WARM, and reports both run ids. **Run B** sets
`COLD_RUN`/`WARM_RUN` and runs the gate.

- [x] Run A: hand back with the branch ready to push; phase stays `in_progress`.
- [x] First CI pair (PR #51, run 47285237622, attempts 1 and 2): the Chromium hit failed on dpkg's
  name order and its fallback misreported the failure as a timeout. Amendment 2026-12-04 (PLAN
  § 2): the hit installs through `apt-get --no-download` after a dry run, and a failed try says
  so. Tests added, red on the shipped script. The gate now takes RUN/ATTEMPT and ignores apt's
  `Get:` lines for local files.
- [x] Second CI pair (run 47288405886, attempts 1 and 3, head `4bf4613`; `main` merged after):
  cold green and saved; the warm hits all fell back because `--no-download` refuses local files.
  Amendment 2026-12-04 (PLAN § 2): apt runs with an empty source list instead. Gate red; attempts
  recorded for both pairs.
- [x] Third CI pair (cold 47288405886/1, warm 47381819178/1, head `11d7e60`): every warm job hit and
  installed from the cache with the miss's packages and no mirror contact (Chromium 13.6 s, WebKit
  24.6 and 23.6 s, key to install). The gate had counted apt's `Need to get 0 B/…` as mirror
  traffic; it now flags only a non-zero amount, and retries a failed `gh` call once. Red only on
  R7: WebKit 1-17's smoke failed at its step 10 (the drawer's project tap left the title "My
  Tasks"), after a good install; the other WebKit half, with the same set, passed. A smoke flake,
  not this cycle's; no attempt recorded. Re-run that job for Run B.
- [x] Fourth grading (cold 47288405886/1, warm 47381819178/2, the WebKit 1-17 job re-run): all
  smoke jobs green, but the re-run job did not hit. Its runner had the same image version
  (20261129.15.1) on another cloud (AWS, where the others ran on Azure), without
  `libjson-glib-1.0-0` preinstalled; the set, built where it was, lacks it, so apt's dry run
  refused ("Reached two conflicting assignments") and the job fell back to the mirror (37.7 s,
  196 packages, not 194). The fallback held; the key is short. Gate red; attempt recorded.
  Stopped for a ruling: the key does not name the runner's base packages.
- [x] Ruling 2026-12-04 (foreman, option b, on budget): the key stays image + Playwright + browser.
  A runner whose base packages differ from the set's falls back to the mirror, and that is correct
  behaviour. The script now says so when apt refuses a sound set (no `gh cache delete` advice,
  which stays for a damaged set); the gate grades such a job "fallback: base differs", passing
  when its smoke passed and its install step ended within the two mirror tries (240 s).
- [x] Run B: `verify/ci_evidence.py 47288405886/1 47381819178/2` green (37 ok). Cold, all three
  saved: key 0.4–0.7 s, keep 0.2–1.5 s, save 0.7–2.7 s; wall 616 s. Warm, wall 373 s (the re-run):
  Chromium hit, 13.6 s key to install (median 18.7 s); WebKit 18-26 hit, 24.6 s (median 36.1 s);
  WebKit 1-17 fallback, base differs (AWS runner), 35.9 s. Against attempt 1 (every job hit, WebKit
  1-17 23.6 s) the gate is red only on that job's smoke flake (step 10, after a good install).
- [x] Human checklist (no gate sees these), handed to the maintainer:
  1. R2's sharing from `main` to other branches: the first pull request after landing should hit.
  2. A live stall's kill on a runner: the next stall should end the try at 120 s, then retry once.
  3. Runners of one image differ by cloud; expect a "does not fit" warning, then the mirror, there.
- [x] Deferral ledger, walked P1–P3: one deferral. Option (a) of the ruling, a hash of the runner's
  installed packages in the key, so each base gets its own set: a later improvement, recorded
  here only (not seeded, per the ruling). The WebKit drawer-tap smoke flake is not this cycle's;
  reported to the foreman.
- **Verify:** the evidence gate, ruff, the full suite.
- **Touches:** none beyond `spec/ci-apt-install-stall/TECH.md` (and a fix to the gate's own parsing
  if the first real logs show one, named in the commit body).
