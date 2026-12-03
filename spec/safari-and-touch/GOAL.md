# GOAL — Run the smoke in WebKit, and check touch and the iPhone install

> **Origin spec.** The *what* and *why* — the locked contract `code-review` grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md) (written by `code-plan`).

- **slug:** safari-and-touch
- **kind:** test
- **appetite:** small · *the existing smoke made to run in WebKit as well as Chromium, one
  touch-reorder check, the install's machine-checkable parts, a short manual iPhone checklist in
  `docs/`, and a CI job. No product change: WebKit's product findings become seeds.*

## Problem

The §5 smoke (`tests/browser/smoke.py` and its step modules) has only ever run in Chromium.
Cairn's design leans on Safari: B18 (`spec/spike-0.1.0/DESIGN.md`) asks for a phone layout and an
install to an iPhone's home screen, and the wordmark uses `ui-rounded`. Three things have never
been exercised there: WebKit's rendering and events, drag-to-reorder by touch (SortableJS on the
row's grip), and the install's manifest, Apple tags and icons. The gap dates from the spike
(`spike-0.1.0`), whose end report deferred it (2026-11-30): Playwright's WebKit wasn't installed
where the spike was built, and a real home-screen install can't run in CI.

### Measured (2026-12-03, base `53e6290`)

Probe: `.local/safari-and-touch/probe.py` (not committed; its docstring has the run line). It
runs the smoke's own steps unchanged, on ports 9091–9099, in a chosen engine; with `--phone`,
every context it opens is a 393 by 852 touch phone; a failed step doesn't skip the rest. Host: a
Mac (arm64), Playwright 1.65.2, WebKit 27.2 (macOS build) and Chromium 159.

**WebKit at desktop sizes (each step's own contexts): 16 of 22 pass.** The six failures:

| Step | First failure | Cause | Kind |
|---|---|---|---|
| 10 | all 21 checks pass, then the console holds `Failed to load resource: WebKit encountered an internal error` at `/p/<workshop>` | most likely the offline navigation's: WebKit logs the worker's failed `fetch` in the page, and the step's offline refusal patterns know Chromium's wording only (`net::ERR_`); the plan confirms | test assumption |
| 16 | `#chev-8` not focused after a click on it | WebKit, like Safari on a Mac, doesn't focus a button on click; with clicks made to focus (`--click-focus`) all 18 checks pass | engine behaviour, test assumption |
| 17 | no request seen for `lantern` (after 24 checks) | `page.route` in WebKit doesn't see requests from a page the service worker controls, even ones it passes through; with workers blocked (`--block-sw`) it passes 45 checks, then `Mouse.wheel` isn't supported in mobile WebKit | Playwright limits, test assumption |
| 18 | a drag by the pinned grip, on a list scrolled sideways, scrolls it back (`scrollLeft` 881 → 751) | SortableJS's own autoscroll: in Safari it takes its mouse path, not its pointer path, and with `scroll: false` (`--no-autoscroll`) all 9 checks pass | **our behaviour in Safari** (seed below) |
| 19 | no request held for `/t/<id>/complete` | as 17 (route under a worker); with workers blocked all 36 checks pass | test assumption |
| 22 | no request held, as 19; then `new_cdp_session` (the touch drag in `widths.py`) is Chromium's only | as 17, and a Chromium-only API | test assumption |

With all three diagnosis switches on (and step 10 left out, since it tests the worker), 19 of 21
pass, and the two left fail only on the Chromium-only APIs (`Mouse.wheel` at a phone size, CDP).
So, with one exception, WebKit runs Cairn as Chromium does; what breaks is the tests' Chromium
assumptions. The exception is step 18's: in Safari, dragging a row while the list is scrolled
sideways scrolls it back.

**WebKit and Chromium with every context a touch phone (`--phone`):** 1 of 22 passes in each
(step 20), and the two fail alike, step for step, on the desktop flows the steps were written
for: the Admin link and New project in a sidebar that is a drawer at that width, a team chip's
hover, a row's Details link, a drop off the screen. The only differences between the engines
are the two above (step 16's click focus, step 19's routes under a worker). Phone sizes add no
WebKit finding beyond those the steps' own phone passes already reach.

**Touch reorder** (`.local/safari-and-touch/touch.py`): Playwright has no touch drag (only
`touchscreen.tap`), and WebKit on a Mac has no `Touch` constructor, so a touch can be made three
ways. Each dragged Stall 02 by its grip below Stall 05 at 393 by 852 and found it there after a
reload:

| How the touches were made | SortableJS path | Result |
|---|---|---|
| Chromium, trusted touches through CDP (`Input.dispatchTouchEvent`), iPhone user agent | pointer (as on an iPhone) | moved and kept |
| Chromium, CDP touches, Mac Safari user agent (an iPad asks for the desktop site) | touch events | moved and kept |
| WebKit, `PointerEvent`s of type touch made in the page, iPhone user agent | pointer | moved and kept |
| Chromium, a trusted swipe up on the row's title, not its grip | pointer | nothing moved, no `/move`; `#view` scrolled 284 px |

Untrusted events reach SortableJS but not the engine's own choice between scroll and drag, nor
the long-press callout: those stay a check on a real iPhone.

**Install:** what the server sends is already pinned without a browser: `tests/test_pwa.py` and
`tests/test_site_identity.py` check the manifest's fields, each icon's size against its entry,
the Apple tags (`apple-touch-icon` at 180 by 180, `apple-mobile-web-app-title`, `-capable`, the
status-bar style) and `viewport-fit=cover`. Step 10 checks in Chromium what only a browser can:
the manifest and its icons load through the page, the worker takes control and precaches the
shell, and a navigation offline gets the offline page. In WebKit, step 10's checks all pass; only
its console line fails it (above). So the stand-in for *Add to Home Screen* is step 10 in WebKit,
plus the page's `apple-touch-icon` loaded through it (Safari's home-screen icon, which nothing
loads in a browser today). The install itself, the standalone window, the safe areas and the
separate sign-in of an installed app can't be automated in any engine.

**Cost.** Local wall, the same machine, no screenshots: Chromium 289 s for all 22 steps; WebKit
271 s for 21 steps with the diagnosis switches (step 10 ran 13 s alone), so WebKit costs about
what Chromium does, within ±10%. On CI (ubuntu-latest, run 47081855443 on `main`), the smoke job
takes 7 min 6 s: 31 s to install Chromium's shell, 6 min 23 s for the steps. The slowest job is
"Lint and tests" at about 9 min, so CI's wall is 9 min of its 15. CI's WebKit is Playwright's
Linux build (WPE), not the Mac build measured here, and its install pulls more system packages;
neither could be measured from here (no container runtime, no push). The estimate for a WebKit
smoke job is 8 to 9 min, under the slowest job if it runs beside it.

## Outcome / vision

Every pull request is checked in both engines Cairn's people use: the smoke runs in WebKit as it
does in Chromium, and a failure in either is a red CI. A row dragged by its grip with a finger is
tested, and so is a swipe that should scroll instead. What a machine can check of the install
(the tags, the icons and their sizes, the manifest, the worker, the offline page) is checked in
WebKit, and what only a person holding an iPhone can see is a short checklist in `docs/` they can
run through in five minutes after a release or a change to the phone layout.

## Acceptance criteria (the contract)

"Both engines" means Playwright's Chromium and WebKit. "Phone" means 393 by 852 with touch and
an iPhone user agent (`step10.PHONE`, `step10.phone`).

- **R1** — WHEN the smoke runs (`python -m tests.browser.smoke`), it SHALL run in Chromium or in
  WebKit as asked on its command line or in its environment, defaulting to Chromium, and SHALL
  print which engine and its version. Every step SHALL take the engine from that one place.
- **R2** — WHEN the smoke runs on `main`, in either engine, every step SHALL pass, but for the one
  WebKit check Q3 rules on. No check Chromium makes today SHALL be dropped or weakened to get
  there; a check moved to one engine is R3's.
- **R3** — WHERE a check needs a browser API one engine lacks (CDP touches, the mouse wheel at a
  phone size), the smoke SHALL run it in the engine that has it and, in the other, SHALL print
  that it was skipped and why. No step SHALL fail for an API its engine lacks.
- **R4** — WHEN a task row is dragged by its grip with touch at the phone size, the row SHALL land
  where it is let go, and SHALL be there after a reload. The check SHALL run in the engines Q2
  rules on.
- **R5** — WHEN a row is swiped with touch anywhere but its grip, at the phone size, the list SHALL
  scroll and no row SHALL move (no `/move` request). B18: "a scroll never starts a drag".
- **R6** — WHEN step 10 runs in WebKit, its install checks (the manifest and its icons load
  through the page, the worker takes control, a navigation offline gets the offline page) SHALL
  pass, and the step SHALL also load the page's `apple-touch-icon` through the page and find a
  180 by 180 PNG, in both engines. The tags and the manifest's fields stay pinned by the unit
  tests that already hold them (`tests/test_pwa.py`, `tests/test_site_identity.py`).
- **R7** — `docs/` SHALL hold a manual iPhone check: each step a person takes on a real iPhone,
  with what they should see, for what R1–R6 can't reach (Q4 says where it lives and what it
  covers).
- **R8** — WHEN CI runs on a pull request or on `main`, it SHALL run the smoke in WebKit, in the
  shape Q1 rules on, and a WebKit failure SHALL fail the run. WHILE it does, every CI run SHALL
  finish in under 15 minutes of wall time, measured on this cycle's own pull request; a WebKit
  smoke job over 12 minutes there is sharded in this cycle (Q1).
- **R9** — IF the service worker never takes control in step 10 (in either engine), THEN the step
  SHALL fail within a bounded wait, naming the worker, and SHALL NOT hang the smoke.

## Non-goals (no-gos)

- **No product change.** A WebKit or touch failure that is Cairn's own behaviour becomes a seed
  (see Related materials); this cycle doesn't touch `src/`. Other cycles are changing
  `cairn.js`, `cairn.css` and `projects/list.html` now.
- Firefox. Nothing in B18 or the people Cairn serves asks for it.
- A real iPhone or iOS Simulator in CI; *Add to Home Screen* stays a person's check (R7).
- Forcing every step to a phone size (`--phone` in the probe): the steps already choose their
  phone sizes where the contract has one.
- Visual comparison of screenshots between engines.
- `light-dark()` fallbacks (`issues/light-dark-fallback.md`, declined): Playwright's WebKit is
  current and has it.

## Clarifications

- **Q1** — How does the WebKit smoke fit CI's 15-minute envelope?
  - **A.** A second smoke job beside Chromium's (an engine matrix on the `smoke` job), the whole
    smoke, on every pull request and push to `main`. Jobs run side by side, so the wall stays the
    slowest job's (about 9 min today); it costs about 8 runner-minutes a run.
  - **B.** Every pull request runs a WebKit subset (steps 10 and 14–22, the phone, drag and
    redraw steps, about two thirds of the time), and a nightly runs the whole smoke.
  - **C.** WebKit only nightly and on demand (`workflow_dispatch`).
  - **Recommended: A.** The measured cost is Chromium's, a parallel job adds no wall time, and
    B and C let a WebKit break land on `main` unseen. If this PR's own CI run measures the WebKit
    job over 12 min, the plan shards it (chain steps 1–13 in one job, the stand-alone steps
    14–22 in another) rather than dropping to B.
  - **Ruling (2026-12-03, the foreman): A.** A second smoke job beside Chromium's, the whole
    smoke, on every pull request and push to `main`. Measure the WebKit job on the pull request's
    own CI; if it takes more than 12 minutes, shard it (steps 1–13, 14–22) in this cycle rather
    than drop to B. The engine is chosen in one place (an option or environment variable the
    smoke reads), not by forks in each step.
- **Q2** — Which touches stand for a finger in R4?
  - **A.** Both: Chromium with trusted CDP touches (the engine itself decides scroll against
    drag, as `widths.py` already does for column handles), and WebKit with touch-type pointer
    events made in the page (SortableJS's iPhone path, in Safari's engine; the events are
    untrusted).
  - **B.** Chromium's CDP touches only; WebKit's half stays on the manual checklist.
  - **C.** WebKit's made-in-page events only.
  - **Recommended: A.** Each covers what the other can't: CDP is a real gesture, WebKit is the
    real engine. R5 (the swipe) needs trusted touches, so it runs in Chromium only, and the
    smoke says so (R3).
  - **Ruling (2026-12-03, the foreman): A.** Both; the smoke says which engine runs the swipe
    check, and why.
- **Q3** — Step 18 fails in WebKit for Cairn's own reason (a drag by the
  pinned grip, while scrolled sideways, scrolls the list back). R2 asks every step to pass, and
  this cycle changes no product code. What does WebKit's run do with that check?
  - **A.** The smoke names it a known WebKit failure, tied to its seed: in WebKit it runs, and
    prints `known: <seed>` when it fails as expected, and fails the step if it starts to pass,
    so the seed's fix must remove the mark.
  - **B.** Skip that check in WebKit, naming the seed, until its fix lands.
  - **C.** This cycle waits for the seed's fix before it lands.
  - **Recommended: A.** CI goes green without hiding the defect, and the mark can't outlive the
    fix. C holds this cycle behind a `cairn.js` change while another cycle is in that file.
  - **Ruling (2026-12-03, the foreman): A.** A known-WebKit-failure mark tied to the seed, which
    fails the step if the check starts passing. The seed is filed in this cycle:
    `issues/safari-drag-scrolls-back.md` (kind fix, appetite small, lane public) and its
    `ROADMAP.md` entry in Part I. It notes that `scroll: false` would also drop the vertical
    autoscroll a long list needs when a row is dragged near an edge, so the fix is a decision,
    not that one line.
- **Q4** — Where does the manual iPhone check live, and what does it
  cover?
  - **A.** A new `docs/iphone.md`, linked from `docs/deploy.md`'s site-name row, covering: add to
    the home screen (the icon, the site's name under it); open it (no Safari chrome, the status
    bar and safe areas clear of the notch and the home indicator, every view has its way back);
    sign in once inside the installed app; type in a field (the keyboard doesn't cover it, no
    zoom); drag a row by its grip with a finger (it moves; a long press shows no callout or text
    selection); swipe the list (it scrolls); airplane mode (the offline page).
  - **B.** The same, as a section of `docs/deploy.md`.
  - **Recommended: A.** It is run by whoever holds the phone, not by the operator deploying,
    and it has a release-time use of its own.
  - **Ruling (2026-12-03, the foreman): A.** `docs/iphone.md`, linked from `docs/deploy.md`;
    generic, with no real people or hosts.
- **Also in scope** (2026-12-03, the foreman): a missing service worker fails step 10 within a
  bounded wait, never hangs it (R9). The test-assumption fixes (step 10's refusal wording, step
  16's focus, steps 17, 19 and 22's routes under a worker and Chromium-only APIs) go in the
  tests, each engine-aware in the narrowest way; no Chromium check is weakened to make WebKit
  pass (R2).

## Related materials

- Seed: [`issues/safari-and-touch.md`](../../issues/safari-and-touch.md)
- B18 (phone and PWA) and its design: `spec/spike-0.1.0/DESIGN.md` → "Responsive and installable"
- The smoke: `tests/browser/smoke.py`, `tests/browser/step10.py` (phone, manifest, worker,
  offline), `tests/browser/widths.py` (CDP touch drag, the precedent for R4), `tests/browser/redraw.py`
  (the phone drag by mouse), `.github/workflows/ci.yml` (`smoke` job)
- SortableJS 1.15.7 (`src/cairn/web/static/js/Sortable.min.js`): `supportPointer` is off for a
  Safari user agent that isn't an iPhone, iPad or iPod, so a Mac (or an iPad asking for the
  desktop site) takes its mouse and touch path and its own autoscroll.
- Playwright: `page.route` and service workers (block workers where a step routes requests);
  `Mouse.wheel` unsupported in mobile WebKit; `new_cdp_session` Chromium only.
- Seed, filed in this cycle (Q3): [`issues/safari-drag-scrolls-back.md`](../../issues/safari-drag-scrolls-back.md),
  *In Safari, dragging a row while the list is scrolled sideways scrolls it back.* Pre-existing
  since `list-wide-columns` (#22), whose smoke check (`drag-scrolled`) runs only in Chromium.
