# Research 01 — The browser smoke harness, and where the palette's step joins it

Read-only survey of `tests/browser/` at 30ecab4, for the browser criteria R1, R2, R7–R10, R13,
R14 (and R11, R12's pages). Paths are repo-relative.

## 1. How the smoke is organised

- **Steps** are methods `Smoke.stepN() -> str` (the returned string is the PASS reason), listed
  as `(number, callable)` pairs in `main()` (`tests/browser/smoke.py:1485-1500`) and run in list
  order inside one `with step10.serve(data, MAIN)` (`smoke.py:1503`). Each prints
  `PASS NN  <reason> (<s>s)` (`smoke.py:1522`) or
  `FAIL NN  <Exception>: <message ≤400 chars> (smoke.py:<lines>)` (`smoke.py:1513-1516`, `where()`
  at `smoke.py:235-240`), then screenshots every open page as `NN-FAILED-<who>`; later steps print
  `SKIP NN` (`smoke.py:1506`). Last line `smoke: all N steps passed` / `smoke: FAILED`
  (`smoke.py:1529`). Steps inside `smoke.py` fail through `check()` → `StepFailed`
  (`smoke.py:98-100`); delegated modules use plain `assert`.
- **No step filter.** `main()` takes only `--shots DIR` and `--headed` (`smoke.py:1456-1457`).
  One step runs alone only through a module's own `python -m` entry point.
- **Delegation (steps 10, 14).** `Smoke.step10` / `Smoke.step14` (`smoke.py:740-757`,
  `761-778`): seed a fresh dir under the smoke's scratch (`self.scratch / "phone"` /
  `"sorting"`), `step10.serve(data, PORT)`, run the module's function with stdout redirected into
  a `StringIO`, count the `  ok  …` lines into the PASS reason; on error, raise `StepFailed` with
  "after N checks (last ok line): error". Each module's checks print
  `print(f"  ok  {name}: {what}")` (`sorting.py:585-586`; `step10.py:229-230`).
- **Server:** `step10.serve(data, port)` (`step10.py:139-161`) runs
  `sys.executable -m cairn serve --host 127.0.0.1 --port N` with env
  `CAIRN_MODE=development, CAIRN_DATA=<dir>` on top of `os.environ`, logs to
  `<data>/serve.log`, polls `/healthz` 100 × 0.1 s, and `terminate()`/`wait(10)` on exit. The
  smoke's `main()` also sets `CAIRN_BASE_URL=http://127.0.0.1:8791` and
  `CAIRN_BACKUP_INTERVAL=0` in `os.environ` (`smoke.py:1461-1467`), which delegated servers
  inherit (harmless: links are read, never followed).
- **Seeding:** straight into SQLite with the db layer, before the server starts:
  `step10.seed(data)` (`step10.py:50-136`) migrates (`migrate(db, data / "backups")`), then
  `users.create`, `teams.create/add_member`, `projects.create`, `sections.create`,
  `tasks.create/update`, `fields.*`, returning a `SimpleNamespace` of ids. `sorting.seed`
  (`sorting.py:88-145`) calls `step10.seed` and adds to it in a second `db.write()`. The FTS
  index follows by triggers (`src/cairn/db/migrations/009_search.sql:57-140`), so seeded rows are
  searchable with no extra step. The main smoke (steps 1–9, 11–13) instead seeds through the
  browser and `cairn init`/`cairn invite` (`smoke.py:106-113`).
- **Sign-in:** `step10.sign_in(page, login)` (`step10.py:186-196`), one shared `PASSWORD`; it
  also asserts no sideways scroll and ≥16 px inputs below 720 px. Sign-in is rate limited to 10
  per 300 s per address (`src/cairn/auth/limits.py:68-69`), per server process; `sorting.py`
  signs in once per person and reuses `context.storage_state()` for every later context
  (`sorting.py:532-544`).
- **Standalone:** `main()` in each module (`step10.py:555-574`, `sorting.py:762-785`):
  `--port` (step10 default 8787, sorting `PORT = 8794`), `--shots`, `--headed`; a
  `TemporaryDirectory(prefix="cairn-…-")`, `seed`, `serve`, launch Chromium, run, print
  "step N passed".

## 2. Phone and wide contexts

- `step10.phone(browser, base, **options)` (`step10.py:164-174`): `viewport=PHONE`
  (393 × 852, `step10.py:44`), `device_scale_factor=2`, `is_mobile=True`, `has_touch=True`,
  `user_agent=IPHONE` (iOS 18 Safari string, `step10.py:40-43`). This is exactly GOAL's "phone".
- `sorting.phone(…, viewport=PHONE)` is the same with a parameter viewport, default 375 × 812
  (`sorting.py:216-225`); `sorting.desk(…, viewport=DESK, **options)` is 1440 × 960
  (`sorting.py:212-213`), and `smoke.desk` is 1440 × 960 too (`smoke.py:56,136-137`).
- **Nothing uses 1280 × 800 yet.** A new module defines `WIDE = {"width": 1280, "height": 800}`
  and calls `sorting.desk(browser, base, viewport=WIDE)`, and `step10.phone(browser, base)` for
  phone; both in one module is the established pattern (sorting does both).

## 3. Ports

Bound under `tests/` and `bin/`: 8791 main, 8792 restored, 8793 phone (step 10), 8794 sorting
(`smoke.py:55`; `sorting.py:47`); 8787 is `step10.py`'s standalone default (`step10.py:140,557`);
`bin/throwaway.sh:14` uses 8800. **8795–8797 are unbound in this tree**; 8795/8796 are reserved by
in-flight cycles per the cycle's instructions, so **8797 is free** for the palette.

## 4. Recommended shape

`tests/browser/palette.py`, smoke **step 15**, `PORT = 8797`, mirroring `sorting.py`:

- Docstring with the `uv run python -m tests.browser.palette [--shots DIR]` lines and what it
  seeds; `seed(data)`, `palette(browser, base, world, shots=None)` printing `  ok  name: what`,
  and `main()` with `--port/--shots/--headed`.
- In `smoke.py`: `PALETTE_PORT = 8797` beside line 55, `Smoke.step15` copied from `step14`
  (`smoke.py:761-778`) with `palette.seed`/`palette.palette`, `(15, smoke.step15)` appended at
  `smoke.py:1499`, and the module docstring's step list and port list (`smoke.py:1-17`) updated.
- **Seed** = `step10.seed(data)` (Ada admin, Bo on "Program committee", two public projects,
  seven tasks) plus, in one `db.write()`: a **private** project of Ada's with a task Bo can't see
  (`projects.create(..., visibility="private")`); enough tasks sharing one word to exceed five
  (R6 paging; the search's page size is up to 50); a title holding `<b>` and `**` (R4); a
  distinctive person and a **disabled** one (`users.create`, `users.set_disabled` — R12);
  comments by Bo and Ada (`comments.add(conn, task_id, author_id, body)`), one then
  `comments.delete`d (R10's second clause); an archived project (`projects.archive`).
- **Ground truth for "what the search answers":** read it in-process, read-only, with
  `cairn.web.api.search.search_for(conn, users.get(conn, id), q, kind=…, cursor=…)`
  (`src/cairn/web/api/search.py:41`) over `Database(...).read()`, as the smoke peeks the db
  (`smoke.py:116-122`); or `api_keys.mint(conn, user_id, label)` at seed time and `httpx` with a
  bearer, as `Smoke.api/token` do (`smoke.py:277-287`).
- **Reusable helpers:** `step10.serve`, `step10.seed`, `step10.phone`, `step10.sign_in`,
  `step10.no_sideways`, `step10.task_row`, `step10.tap_row`, `step10.shoot`, `step10.IPHONE`;
  `sorting.desk`, `sorting.settle`, `sorting.shoot`; the `storage_state` reuse pattern.

## 5. Timing (measured on a laptop, `UV_PYTHON=3.14`, headless shell Chromium 159)

- `uv run python -m tests.browser.sorting --port 8907`: **53 s** wall (`/usr/bin/time -p`,
  including uv start and seeding), 46 checks, passed. The list-sort plan had estimated
  "+10–15 s" (`spec/list-sort/PLAN.md:423`).
- `uv run python -m tests.browser.step10 --port 8908`: **12 s** wall, passed.
- Full smoke not run (not quick). CI: job *Browser smoke (§5)*, `timeout-minutes: 15`,
  `uv run playwright install --with-deps --only-shell chromium` then
  `uv run python -m tests.browser.smoke --shots .local/smoke`, uploading `.local/smoke/` on
  failure (`.github/workflows/ci.yml:29-46`). A palette step budget of ~30–60 s keeps the job well
  inside that; one sign-in per person per width, reused via `storage_state`, is the main lever.

## 6. Assertion idioms in use

- **Keyboard:** `page.keyboard.press("Escape" | "Enter" | "ArrowRight")`
  (`smoke.py:1218,1224`, `step10.py:416,433`), `keyboard.type` (`step10.py:414`). **No modifier
  chords and no `ControlOrMeta` anywhere** in `tests/`.
- **Focus:** by evaluating, never `to_be_focused`:
  `assert page.evaluate("document.activeElement.matches('.topbar__menu')"), "focus not back"`
  (`step10.py:495`; also `282`, `412`).
- **Scroll:** only inside an element — `menu.evaluate("(m) => { m.scrollTop += … }")`
  (`sorting.py:413,428`); nothing yet checks that the page behind stays put (R2 needs `scrollY`
  or `.main`'s `scrollTop` before/after scrolling the results).
- **44 px:** `box = loc.bounding_box(); assert box["height"] >= 44, box` (`step10.py:342-344,366`;
  `sorting.py:709,720`).
- **Sideways:** `step10.no_sideways(page, where)` compares `scrollWidth` with `innerWidth`
  (`step10.py:180-183`); for a dialog, `[d.scrollWidth, d.clientWidth]` (`step10.py:367-368`).
- **ARIA / roles:** `get_by_role("button", name=…, exact=True)` (`sorting.py:188`),
  `get_attribute("role") == "separator"` (`smoke.py:1227`), `[aria-label=…]` selectors.
  Nothing checks `aria-selected`/`aria-activedescendant` yet; `expect(loc).to_have_attribute`
  fits.
- **History / URL:** `page.go_back(); page.wait_for_url(f"**/p/{id}")` (`step10.py:393-394`),
  `page.url.endswith(...)` (`step10.py:297`), `wait_for_url(re.compile(r"/p/\d+$"))`
  (`smoke.py:369`).
- **Page errors:** `page.on("pageerror", lambda e: errors.append(str(e)))`, asserted empty at
  the end (`step10.py:235`, `sorting.py:593,757`).

## 7. Pitfalls (probed in headless shell on macOS)

- **`ControlOrMeta` follows the host OS, not the page.** `keyboard.press("ControlOrMeta+k")`
  sent `metaKey: true` on macOS in both desk and iPhone contexts; on CI's Linux it sends Ctrl.
  `navigator.platform` also reports the host (`"MacIntel"` here, even with the iPhone UA), and
  `navigator.userAgentData` was `null` in both contexts. So a palette that picks its chord and
  its R13 hint from `navigator.platform` agrees with `ControlOrMeta` on every runner; one that
  sniffs the UA (`/iPhone|Mac/`) would expect Cmd on CI's phone context while Playwright sends
  Ctrl. The test should derive the expected hint word from `navigator.platform` in the page,
  not from Python's `sys.platform`.
- **`preventDefault` is invisible headless** (no omnibox for Ctrl+K). Assert it by a
  bubbling-phase listener the test adds that records `event.defaultPrevented`.
- **Keys must not reach `KEYS`:** `cairn.js:96` already returns on any Cmd/Ctrl/Alt chord; R1's
  "`j`/`k`/`x`/`n`/Enter don't act behind it" needs a check with the palette open and a row
  highlighted.
- **Tap vs click:** `locator.tap()` needs `has_touch=True` (it errors otherwise); in the phone
  context it fires `pointerdown`/`click` with `pointerType: "touch"`. Use `tap()` at phone,
  `click()` at wide, as `sorting.choose` does (`sorting.py:184,191`). A long press can't be
  emulated usefully: check that each result is an `<a href=url>` instead, and never follow a
  modified click (the smoke never follows links off a page it doesn't drive).
- **Visual viewport:** headless emulates no on-screen keyboard, so focusing the box never
  shrinks `visualViewport`; "results above the keyboard" can only be checked geometrically
  (R2: first result's top < 852 / 2). A page without the viewport meta gets a 980 px layout
  under `is_mobile` (seen in the probe); Cairn's pages carry it
  (`src/cairn/web/templates/components/head_meta.html`), but any new page must too. The box
  needs ≥16 px text or iOS zooms on focus (the check in `step10.sign_in`, `step10.py:189-191`).
- **htmx settling:** act only after `settle(page)` (`smoke.py:140-145`) or a waited response
  (`answered`, `smoke.py:175-183`); CI's slower runner has caught races before.
- **Stale answers (R5):** to test that a late answer doesn't replace a newer one, delay the first
  response with `page.route(...)` before typing on; there is no precedent in `tests/browser/`.
