# PLAN — Run the smoke in WebKit, and check touch and the iPhone install

> **Status:** Draft for review · **Last updated:** 2026-12-03
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Lean plan (appetite small, no
> research fan-out); the measurements it stands on are in GOAL → Measured.

## 1. Summary

One small module, `tests/browser/engine.py`, owns the choice of browser engine: every step
module launches its browser through it, and the few checks that differ by engine ask it, by
name, what to do. The test-assumption failures the probe found are fixed at their own call
sites, each in the narrowest way the engine allows; step 18's sideways-scroll check carries a
known-WebKit-failure mark naming its seed. A new step 23 (`tests/browser/touch.py`, port 8803)
drags a row by touch and swipes a list; step 10 gains the `apple-touch-icon` check and a bounded
wait for its worker. CI gets a second smoke job, in WebKit, beside Chromium's; a manual iPhone
check lands in `docs/iphone.md`.

## 2. Design

### The engine, in one place (`tests/browser/engine.py`, new, ~60 lines)

- `name()`: `"chromium"` or `"webkit"`, from `CAIRN_SMOKE_ENGINE` (default `chromium`); `use(name)`
  sets it for the run (the smoke's `--engine` option calls it, so the option and the variable are
  one setting). Anything else is refused with the two names.
- `launch(playwright, headed)`: `getattr(playwright, name()).launch(headless=…)`; its contexts
  keep the service worker, as today, except inside `no_workers()`.
- `no_workers()`: around steps 17, 19 and 22, the three that hold requests by routing them (and
  their modules run alone): in WebKit, their contexts block the worker, since Playwright's
  WebKit doesn't route the requests of a page a worker controls (GOAL → Measured; Playwright's
  own advice is to block workers where requests are routed). Chromium is untouched. Every other
  step keeps the worker in both engines, as a real iPhone does.
- `only(engine, check, why) -> bool`: true in `engine`; elsewhere it prints
  `  skip <check> (<name()>): <why>`, notes it, and returns false. An engine name outside
  `ENGINES` is refused, so a typo can't skip a check everywhere.
- `instead(check, how)`: WebKit makes the check another way; noted the same way.
- `known(check, seed, held, as_known)`: for a check that fails in WebKit for a reason a seed
  records. In Chromium it is a plain assertion of `held`. In WebKit, a failure of the recorded
  shape (`as_known`: step 18's list scrolled *back*) is noted as `known <check> (webkit): <seed>`;
  any other failure fails, and a pass fails with "now passes in WebKit: remove its mark and close
  <seed>", so the mark can't outlive the fix.
- `notes()`: what was noted since the last call. The smoke's main loop appends it to the step's
  PASS line, so the line itself says what WebKit skipped or made another way, and why.
- `DIFFER` and `unexpected()`: `DIFFER` lists, per engine, every check made differently (empty for
  Chromium). At the end of a run the smoke fails if the checks noted aren't exactly those, so a
  new `only` or `instead` can't drop a check from one engine without a line here, and CI, which
  reads only the exit status, sees it.

All eleven `playwright.chromium.launch(…)` sites (the smoke and each step module's `main`) call
`engine.launch`. The smoke gets `--engine {chromium,webkit}` and prints
`engine: <name> <browser.version>` before step 1. Step modules run alone read the variable.

### The test-assumption fixes, each at its own site

| Site | Today | Change |
|---|---|---|
| `step10.py`, the offline page (`:537`) | WebKit's console line fails the step | the red run named its URL: the offline page's own `<link rel="manifest">`, which the worker doesn't keep (Chromium fails the same load silently). In WebKit only, exactly that line, matched with the URL the console names (`heard` now matches `<text> @ <url>`), is let pass during the offline navigation; in both engines the offline page's stylesheet is checked (`.center-stage` is a grid), so a subresource failure that matters still fails |
| `step10.py`, worker ready (`:347`) | `navigator.serviceWorker.ready`, unbounded | raced against a 20 s timer; on expiry the step fails "the service worker never became active" (R9, both engines); the reload's controller check says the same |
| `subtasks.py`, `toggle` (`:144`) | click only | in WebKit, the chevron is focused before the click (`engine.instead("chevron focus", …)`), as a click focuses it in Chromium; Safari doesn't. The check that focus survives the redraw stays as it is |
| `palette.py`, results scroll @phone (`:772`) | `mouse.wheel` | `engine.only("chromium", …)` around that check alone: Playwright's mobile WebKit has no wheel, and a programmatic scroll can't show the page behind holding still |
| `palette.py`, one kind's pages @phone (`:1085`) | `mouse.wheel` to reach the end | in WebKit, the file's own `to_end` (`engine.instead`); the check is that the next page loads, not how the scroll was made |
| `widths.py`, touch drag (`:720`) | CDP touches | `engine.only("chromium", …)` around the drag only; the taps beside it run in both |
| `columns.py`, `drag-scrolled` (`:321`) | `assert scrolled == held` | `engine.known("drag-scrolled", "issues/safari-drag-scrolls-back.md", after == held, after < held)`; the drop and the order after a reload stay plain assertions in both engines |

### Touch, step 23 (`tests/browser/touch.py`, new, ~150 lines; port 8803)

Seeds step 19's Book Fair (`redraw.seed`: one section of 40 stalls) and signs Ada in on step
10's phone context (`step10.phone`: 393 by 852, touch, an iPhone user agent, so SortableJS takes
its pointer path, as on an iPhone).

- **Touch reorder (R4), both engines.** Stall 02 is dragged by its grip to below Stall 05:
  `/move` answers 200, the list shows the new order, and a reload keeps it. First, a finger at
  the grip's middle must touch that grip (`elementFromPoint`), so a covered or empty grip fails
  in both engines. A finger is made by `finger(page, points)`: in Chromium, trusted touches
  through CDP (`Input.dispatchTouchEvent`, the way `widths.py` already makes them); in WebKit,
  pointer events of type `touch` made in the page and sent to what lies under each point, the
  events an iPhone's Safari gives SortableJS. The step says which it used.
- **A swipe on a title (R5).** A swipe up on Stall 02's title (not its grip) lifts no row (no
  `.is-chosen`, watched by a mutation observer), sends no `/move`, and leaves the order a reload
  shows unchanged, in both engines: WebKit's half tests the grip filter on Safari's pointer path.
  In Chromium, with trusted touches, the list also scrolls by more than three rows; WebKit's run
  skips that part, saying why (events made in the page never scroll).

`smoke.py` runs it as step 23 on `TOUCH_PORT = 8803`, like steps 14–22.

### The install (R6), step 10

Beside the manifest check, the page's `link[rel=apple-touch-icon]` is fetched through the page
and decoded (`createImageBitmap`): 200, `image/png`, 180 by 180. In both engines.

### CI (R8), `.github/workflows/ci.yml`

A fourth job, `smoke-webkit` ("Browser smoke (§5), WebKit"): the `smoke` job's steps with
`uv run playwright install --with-deps webkit` and
`uv run python -m tests.browser.smoke --engine webkit --shots .local/smoke`, its screenshots kept
on failure under their own artifact name, `timeout-minutes: 13`, so a run creeping past the
12-minute shard line fails loudly instead of eating the envelope. The `smoke` job is left as it
is, so the check name branch protection may require doesn't change. AGENTS.md's profile `ci`
row names the new job. If the pull request's own run puts the WebKit job over 12 minutes, P3
shards it in two jobs by a step range (1–13, 14–23) before landing (the ruling on Q1). A red
WebKit job blocks a merge only if its check is required, or the merge rule reads every check:
the foreman confirms which at publish.

### Docs (R7)

`docs/iphone.md`: the check a person makes with a real iPhone, step by step with what they should
see (GOAL Q4's list). Generic: no names, hosts or real addresses. Linked from `docs/deploy.md`'s
`CAIRN_SITE_NAME` row. `AGENTS.md` Commands (WebKit's install, `--engine`, step 23 alone, ports
8791–8803) and its build-environment line; `docs/architecture.md`'s smoke paragraph says both
engines; the smoke's docstring adds step 23 and port 8803.

### Design fit

- **Seam:** the browser smoke's step modules and their shared helpers (`step10.watch` already
  wraps every context; `engine.launch` sits one layer below it).
- **Adds:** one rule: *a check that differs by engine asks `engine`, by name, and says why.*
- **Cost:** production lines under `src/`: none. Tests: ~150 (engine) + ~200 (step 23) + ~60 across
  the fixed sites; CI ~25 lines; docs ~60.
- **Case analyses:** a handful of `engine` questions at the sites above. The by-construction
  alternative, one harness that emulates Chromium in WebKit (focus on click, workers blocked
  everywhere), would hide real differences from every check; rejected.
- **Deleted:** eleven copies of `playwright.chromium.launch(…)`.

### Requirement → design map

| R-ID | Design element(s) |
|------|-------------------|
| R1 | `engine.name/use/launch`; the smoke's `--engine` and its `engine:` line; every `main` launches through `engine` |
| R2 | the site fixes above; the smoke green in both engines; no Chromium assertion removed or loosened (each change is WebKit-only or adds a check) |
| R3 | `engine.only` at palette `:772`, widths `:720` and step 23's swipe scroll; `engine.notes()` on the PASS line; `DIFFER` enforced by `engine.unexpected()` |
| R4 | step 23's touch reorder, `touch.drag` per engine |
| R5 | step 23's swipe: no row lifted or moved in both engines; the scroll in Chromium, WebKit's skip line for it |
| R6 | step 10's `apple-touch-icon` check; step 10 green in WebKit |
| R7 | `docs/iphone.md`, linked from `docs/deploy.md` |
| R8 | the `smoke-webkit` job; its time read from the pull request's run; shard if over 12 min |
| R9 | step 10's 20 s bound on the worker's readiness |
| Q3 ruling | `engine.known` at columns `:321`, seed `issues/safari-drag-scrolls-back.md` (filed) |

## 3. Invariant gate (AGENTS.md constitution check)

Touched sections: § 9 Tests, § 8 The interface (read only: the worker and B18 targets are what
the new checks observe), § Conventions. No high-blast-radius path; nothing under `src/`.

- § 9: the smoke and step 23 bind 127.0.0.1 only (`step10.serve`); fresh data under a temporary
  directory; made-up people (`step10.seed`'s); no goldens touched.
- § 8, the worker: unchanged; in WebKit most smoke contexts run without it, and step 10 keeps
  checking it in both engines.
- § Conventions: no spec ids in `tests/` (the gate scans the added lines); a user-visible doc
  (`docs/iphone.md`) and the commands (`AGENTS.md`) move in the commits that need them; no real
  people or hosts in the new doc.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| In WebKit, steps 17, 19 and 22 run without the worker | Playwright's WebKit can't route a worker-controlled page's requests, and those three steps route | blocking in both engines changes Chromium's run, which the rulings forbid; blocking in every WebKit context hides the worker from steps that pass with it |
| Step 23's WebKit drag uses untrusted events | Playwright has no touch drag, and WebKit has no CDP | trusted touches exist only in Chromium; skipping WebKit leaves Safari's SortableJS path untested (the Q2 ruling: both) |

## 4. Rabbit holes (resolved)

- *Can WebKit drive the smoke at all?* Yes: 16/22 as is, 19/21 with the three workarounds; the
  rest are named API gaps (GOAL → Measured; probes `.local/safari-and-touch/probe.py`).
- *Touch drag in WebKit:* no `Touch` constructor on a Mac; touch-type `PointerEvent`s reach
  SortableJS's iPhone path and move the row (probe `touch.py`).
- *Routing under a worker:* with workers blocked, step 19 passes all 36 checks in WebKit.
- *Adversarial review* (one fresh reviewer, GOAL and this design, 2026-12-03): 1 HIGH, 6 MEDIUM,
  3 LOW, all folded. HIGH: a broad offline refusal would swallow a real offline failure in both
  engines; now WebKit-only, one URL, with a styled-page check. MEDIUM: workers blocked only in
  the routing steps; step 23 at step 10's size; the grip checked reachable; `DIFFER` makes the
  set of WebKit differences exact and enforced in CI; the job's timeout below the envelope; the
  swipe asserts no row lifted and a three-row scroll. LOW: `known` requires the failure's shape;
  a 20 s worker wait; substitutions noted on the PASS line.
- *Step 10's WebKit console line* was the offline page's manifest load, not the navigation (a
  red run with the URL the console names). The offline page links a manifest the worker doesn't
  keep; Chromium fails the same load silently. Harmless (an installed app has its manifest
  already), so it stays a let-pass in WebKit, not a seed.
- *Phases:* the engine switch, the WebKit fixes and step 23 share `smoke.py` and `step10.py`, and
  step 23's WebKit half can't run before the switch exists, so they are one phase (P1); CI and
  the docs are P2.

## 5. Risks & open questions

- **CI's WebKit is Linux's (WPE), not the Mac's measured here,** and no container runtime or push
  is available to this cycle. Its first run is the pull request's. Fonts (`ui-rounded` is
  Apple-only), scrollbar widths and event timing can differ; a Linux-only failure found there is
  sorted, as here, into test assumption (fixed in this cycle) or product (seed).
- **The `--with-deps webkit` install** on the runner's image (Ubuntu 26.04) is unmeasured: if
  Playwright 1.65 lacks its packages there, the job fails at install, before any step.
- **The known mark depends on the drag reproducing in Linux WebKit.** If it doesn't (the check
  passes there), the mark fails the step by design; the mark then needs the Mac/Linux split
  recorded in the seed, which is a question back to the foreman.
- **R8's timing can't be gated in build:** build doesn't push. P3 gates the job's shape; the
  minutes come from the pull request's run (`gh run view <id> --json jobs`), read at publish.

## 6. Verification strategy

`spec/safari-and-touch/verify/gate.sh <mode>`: `static` (ruff, format, no spec ids in added
`tests/` lines, `src/` untouched, pytest), `smoke <engine> <n>` (the full smoke in that engine,
through `$SMOKE_WRAP` when set, asserting `engine: <engine>`, all n steps PASS, nothing made
differently in Chromium, and the phase's expected lines), `files` (CI job shape, docs,
AGENTS.md), and `p1`, `p2`, each the phase's set in order. Red before green:
the WebKit smoke on the base fails steps 10, 16, 17, 18, 19 and 22 (GOAL → Measured). Teeth for
the new checks, by mutants in a throwaway worktree (TECH P1 lists six): step 23's reorder goes
red with `cairn.js`'s `onEnd` post removed; its swipe goes red with the grip `handle` option
removed; step 10 goes red in bounded time with the worker's registration removed, and with the
icon link pointed at a 192 px icon; the known mark goes red in WebKit with `scroll: false` added
to `DRAG`; a difference left out of `DIFFER` fails the WebKit run.

What no gate sees, for a person: the iPhone checklist itself (`docs/iphone.md`), run on a real
phone; and Safari on a Mac for the step 18 seed.
