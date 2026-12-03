---
slug: safari-and-touch
title: Run the smoke in WebKit, and check touch and the iPhone install
kind: test
appetite: small
status: in_review
branch: test/safari-and-touch
base: main
current_phase: R1
last_updated: '2026-12-03'
phases:
- id: P1
  name: The engine in one place, a smoke green in WebKit, and touch
  status: done
  satisfies:
  - R1
  - R2
  - R3
  - R4
  - R5
  - R6
  - R9
  depends_on: []
  parallel: false
  hammerable: false
  hill: downhill
  attempts: 1
  verify: sh spec/safari-and-touch/verify/gate.sh p1
- id: P2
  name: The WebKit CI job, the iPhone check, and the docs
  status: done
  satisfies:
  - R7
  - R8
  depends_on:
  - P1
  parallel: false
  hammerable: false
  hill: downhill
  verify: sh spec/safari-and-touch/verify/gate.sh p2
- id: R1
  name: 'Remediation: Linux WebKit''s own console line, and a smoke CI can run past a failure'
  status: done
  satisfies:
  - R1
  - R2
  - R8
  depends_on:
  - P2
  parallel: false
  hammerable: false
  hill: downhill
  attempts: 4
  verify: sh spec/safari-and-touch/verify/gate.sh p2
review:
  last_reviewed_commit: 2848c8f
  verdict: approved
  blocked_reason: ''
  cycle: 1
---

# TECH.md — Run the smoke in WebKit, and check touch and the iPhone install

The **context engine and finite-state machine** for building this change. The YAML frontmatter
above is the resume ground truth (read it from the cycle worktree with
`uv run --no-project --with pyyaml python "$KB/bin/factory/next_phase.py" spec/safari-and-touch/TECH.md`);
the per-phase checklists below are the work. `code-build` executes the next actionable phase, runs
its `verify:` command, updates state via
`uv run --no-project --with pyyaml python "$KB/bin/factory/set_phase.py" …`, and makes one atomic
code+state commit.

- **Vision / requirements (locked):** [`GOAL.md`](GOAL.md) — R-IDs are the contract.
- **Authoritative design:** [`PLAN.md`](PLAN.md).

## Conventions (apply to every phase)

- Commit conventions, code style, and load-bearing invariants come from the repo's `AGENTS.md` — it
  is the constitution. Walk the sections of its § Invariants that this change touches; that is the
  curated footgun checklist.
- One phase per `code-build` invocation by default; one atomic commit containing **both** the code
  and the `TECH.md` state change. The branch commit subject is code-build's
  (`$KB/skill/code-build.md` → Step 6), not restated here; branch commits are squashed away at
  `code-publish` per the profile's `landing`. Trailers follow the profile's `branch commits`.
- The last phase carries the standing last-phase items: the deferral ledger (`code-plan` Step 6.8).
- A PR body (when the profile's `landing` opens one) ends with an attribution naming the actual
  harness, model, and variant.
- A CLI/feature change obeys the profile's `same-commit rules` (§ Conventions in `AGENTS.md`).
- **Running the gate.** Each `p<n>` runs `static` (ruff, format, no spec ids in the added
  `tests/` lines, `src/` untouched, pytest), then the full smoke in Chromium, then in WebKit. The
  smoke binds the shared ports: run the gate with `SMOKE_WRAP` set to the host's smoke lock, or
  run `static` first and each `smoke ENGINE N` mode alone under the lock (the modes are the same
  checks). Stage new files by path before the gate (code-build Step 6). `src/` stays untouched
  in every phase: a product fault WebKit shows is a seed, not a fix.

---

## Phase P1 — The engine in one place, a smoke green in WebKit, and touch
**Satisfies:** R1, R2, R3, R4, R5, R6, R9 · **Depends on:** —
**Goal:** the whole smoke, with a new step 23, runs in Chromium or WebKit from one setting and
passes in both; every check WebKit makes differently is listed in `engine.DIFFER` and named on
its step's PASS line.

One phase, not two: the engine switch, the WebKit fixes and step 23 share `smoke.py` and
`step10.py`, and step 23's WebKit half can't run before the switch exists (PLAN § 4).

- [x] Red first: on the base, `sh spec/safari-and-touch/verify/gate.sh smoke webkit 23` is red (the
  smoke has no `--engine`), and the probe's WebKit run fails steps 10, 16, 17, 18, 19 and 22 for
  the reasons in GOAL → Measured; the evidence is under `.local/safari-and-touch/`.
- [x] `tests/browser/engine.py` as PLAN § 2 says: `name`, `use`, `launch`, `no_workers`, `only`,
  `instead`, `known` (with the failure's shape), `notes`, `unexpected`, and `DIFFER`.
- [x] Every `playwright.chromium.launch(…)` in `tests/browser/` becomes `engine.launch(…)`; the smoke
  takes `--engine`, prints `engine: <name> <version>` first, appends `engine.notes()` to each
  PASS line, and fails the run when `engine.unexpected()` says anything.
- [x] Steps 17, 19 and 22 (and their modules run alone) run inside `engine.no_workers()`.
- [x] Step 10: the worker's readiness waits at most 20 s and fails naming the worker; the
  offline page's stylesheet is checked; in WebKit only, the offline page's failed manifest load
  (`<base>/manifest.webmanifest`, matched with the URL the console names) is let pass; the
  `apple-touch-icon` loads through the page as a 180 by 180 PNG.
- [x] Subtasks' `toggle`, palette's paging scroll: WebKit's way, through `engine.instead`.
  Palette's phone wheel check and widths' CDP touch drag: through `engine.only("chromium", …)`.
- [x] Columns: `drag-scrolled` through `engine.known(…, after == held, after < held, …)`.
- [x] `tests/browser/touch.py`, step 23 on 8803: `swipe` (both engines; the scroll part Chromium
  only) and `touch-drag` (both; CDP touches or made-in-page pointer events, after checking a
  finger at the grip's middle touches that grip).
- [x] Teeth, each in a throwaway worktree, red then reverted: (a) the worker's registration
  removed from `cairn.js`: step 10 fails within ~25 s naming the worker, both engines (R9);
  (b) `scroll: false` added to `DRAG`: WebKit's step 18 fails "now passes in WebKit"; (c) the
  `onEnd` POST removed: `touch-drag` fails, both engines; (d) the rows' `handle` option removed:
  `swipe` fails, both engines; (e) the `apple-touch-icon` link pointed at the 192 px icon: step
  10 fails, both engines; (f) a check named in `DIFFER` left out (an `instead` call removed):
  WebKit's smoke fails on `unexpected`.
- **Verify:** `sh spec/safari-and-touch/verify/gate.sh p1` (static; the smoke in Chromium, 23
  steps, nothing made differently; in WebKit, 23 steps, the known line, the skip and instead
  lines).
- **Touches:** `tests/browser/engine.py`, `tests/browser/touch.py` (new);
  `tests/browser/{smoke,step10,subtasks,palette,widths,columns,sorting,grouping,redraw,dependencies,milestones}.py`.

## Phase P2 — The WebKit CI job, the iPhone check, and the docs
**Satisfies:** R7, R8 · **Depends on:** P1
**Goal:** CI runs the smoke in WebKit beside Chromium; a person has the iPhone check; the docs
name both engines.

- [x] `.github/workflows/ci.yml`: the `smoke-webkit` job, "Browser smoke (§5), WebKit", as PLAN § 2
  says, with `timeout-minutes: 13`; the `smoke` job unchanged.
- [x] `docs/iphone.md` (generic; GOAL's Q4 list, each step with what a person should see), linked
  from `docs/deploy.md`'s `CAIRN_SITE_NAME` row. This R-ID's evidence is a committed document: the
  orchestrator grades R7's content, the gate only its presence, its words and the link.
- [x] `AGENTS.md`: Commands (WebKit's install, `--engine webkit`, `tests.browser.touch`, ports
  8791–8803), the profile's `ci` row and build environment; `docs/architecture.md`'s smoke
  paragraph.
- [ ] R8 is measured on the pull request's own CI run, which build can't start (build doesn't
  push): at publish, read the jobs' times with `gh run view <id> --json jobs`; a WebKit job over
  12 minutes is sharded in this cycle (a step range per job) before landing, and every run stays
  under 15 minutes of wall time. The new job's check name joins the required checks, or the
  merge rule reads every check (a foreman item).
- [x] Deferral ledger: walk P1–P2's bodies and commits for deferral words; each names an `issues/`
  seed with a `ROADMAP.md` entry (`issues/safari-drag-scrolls-back.md` is the one known; walked
  at P2, it is the only one).
- [ ] For a person: run `docs/iphone.md` on a real iPhone once the branch is served; desktop
  Safari for the step 18 seed.
- **Verify:** `sh spec/safari-and-touch/verify/gate.sh p2` (static; files: the CI job's shape, the
  doc, the link, AGENTS.md; the smoke in both engines).
- **Touches:** `.github/workflows/ci.yml`, `docs/iphone.md` (new), `docs/deploy.md`, `AGENTS.md`,
  `docs/architecture.md`.

## Phase R1 — Remediation: Linux WebKit's own console line, and a smoke CI can run past a failure
**Satisfies:** R1, R2, R8 · **Depends on:** P2

Pull request #40's first run (2026-12-03) failed CI's WebKit job at step 1: Linux's WebKit (WPE)
logs `Viewport argument key "interactive-widget" not recognized and ignored.` as a console error
on every page, which the macOS build doesn't. The tag stays (Chromium and iOS use it; Safari
ignores it), and steps 2–23 went unseen behind it.

- [x] `engine.DIFFER` names the platforms each difference holds on (`Differs.where`; every one
  when unset), and holds a console line an engine logs on its own whole (`Differs.logs`, with
  `why`); `engine.logged` lets exactly that text pass, on exactly those platforms; `unexpected`
  and `known` read the platform's list, so a Linux-only line that stops appearing fails the run,
  and a mark that doesn't hold on a platform is checked there as written.
- [x] `step10.heard` asks `engine.logged` first; no broader console allowance.
- [x] `smoke --keep-going` (CI's WebKit job passes it): a failure skips only the steps that build
  on it (`CHAIN`: 1–9, 11–13), so one run shows every failing step. The local default is unchanged.
- [x] Each further Linux-only difference CI shows, the same way: named in `DIFFER` with why; a
  product fault is reported, not declared. At most four CI rounds.
- [x] R8 on the green run: the WebKit job's time, the run's wall time, against 15 minutes; shard
  past 12.
- [x] Each door waits for its autofocus before typing (round 1: Linux's WebKit focused the name
  field late, and the second password went into it).
- **Blocked after four CI rounds (2026-12-03):** step 10's drawer doesn't close when the scrim is
  tapped in Linux's WebKit. A tap fires `click` only on an element with a click listener of its
  own (round 4's probe: a div the document listens for gets no `mousedown` or `click`, with or
  without `cursor: pointer`; one with its own listener gets both), and the scrim is closed through
  the document's listener. iOS Safari has the same rule for an element with no listener of its
  own, so this is likely a product fault on a real iPhone, not an engine gap: reported to the
  foreman, not declared. `tests/browser/frames.py` and its CI step are the diagnosis, removed
  (`35b9992`).
- **Unblocked (2026-12-03):** the cause was the product's, as reported: the scrim, a `<div>`
  closed only through the document's click listener, took no click from a tap. Pull request #44
  made it a `<button tabindex="-1" aria-hidden="true">`, with a test that every delegated `data-*`
  click target is a control; merged here. Main's pills step (#43) is step 23 on 8806, so touch
  is step 24 on 8803; the pills step passes in WebKit with nothing made differently.
- [x] Round 5 (run 47138444291): step 10, scrim and all, passes on Linux, and so do 1–18; the
  job then hit its 13-minute limit, after a 5-minute install on a slow runner. With main's pills
  (23, 8806) and board (24, 8804) steps the whole smoke in WebKit is past 12 minutes on a runner,
  so it is sharded (GOAL R8): `smoke --steps FIRST-LAST` runs a range that takes steps 1–9 and
  11–13 whole or not at all, `DIFFER` names each difference's steps so a half expects only its
  own, and CI runs `1-17` and `18-25` as a matrix. Touch is step 25 on 8803; board runs inside
  `engine.no_workers()`, as it routes requests.
- [x] Round 6 (run 47147533848, 2026-12-03): every check green. WebKit steps 1-17 took 6m19s,
  steps 18-25 6m58s, Chromium's smoke 8m26s; the run 8m31s of wall time, inside 15 minutes.
- **Verify:** `sh spec/safari-and-touch/verify/gate.sh p2`, then pull request #40's checks green.
- **Touches:** `tests/browser/{engine,step10,smoke}.py`, `.github/workflows/ci.yml`.

---

## How `code-build` drives this

1. `next_phase.py` prints the next actionable phase (statuses are authoritative; the
   `current_phase` pointer is reconciled against them).
2. Pre-flight: the cycle worktree is clean, on `branch`, and `base` is reachable.
3. Execute every `[ ]` in the phase (consult `PLAN.md` for detail).
4. Run the phase's `verify:` command — never advance on a checkbox alone.
5. Amend this file freely if reality diverges (regenerate frontmatter with `set_phase.py`; note the
   amendment in the commit body). STOP and escalate only on a **`GOAL.md` contradiction**.
6. Mark the phase `done`, advance `current_phase`, `--touch`; one `[{category}]` commit; stop and
   report.
