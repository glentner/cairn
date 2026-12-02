# REVIEW — Run Cairn without a container: an example systemd unit

> Adversarial QA by `code-review`, run in an isolated context (a fresh subagent). The correctness
> pass graded the branch diff against [`GOAL.md`](GOAL.md) and the repo's `AGENTS.md` § Invariants
> **only**; it did not see `PLAN.md`/`TECH.md`. Every finding cites an **executed** command.

- **Reviewed commit:** ffb62b0  ·  **Base:** main (9f100dc)  ·  **Date:** 2026-12-02
- **Verdict:** changes-requested (two LOW CONFIRMED, both doc-only lines in `docs/deploy.md`)
- **Cycle:** 1 of ≤3, mirrors `review.cycle` in `TECH.md`

## Verification run

Orchestrator (evidence in `.local/review1/orchestrator/`):

- `uv run ruff check . && uv run ruff format --check .` → exit 0, "All checks passed!", 258 files
  already formatted.
- `uv run pytest` (full suite, once) → exit 0 in 2:36.
- `uv run pytest tests/test_deploy_unit.py -q -rs` → `.s`; the skip reads "no systemd-analyze
  here; CI's Linux runner verifies the unit".
- Browser smoke: not run. GOAL Clarifications rule it out for this cycle (nothing in the
  interface changes).
- Contract drift: `git log origin/main..HEAD -- spec/deploy-systemd/GOAL.md` shows only the shape
  commit `fd638aa`.

Blind reviewer (evidence in `.local/review1/reviewer/`):

- `tests/test_deploy_unit.py` against 14 hand-made unit mutations (`controls.py`, `controls.log`),
  each restored by byte comparison. 13 fail the test: `serv`, `backup`, host `0.0.0.0`, host
  missing, `--workers 2`, `--bind`, `--port http`, `CAIRN_DATADIR`, `CAIRN_DATA` removed,
  `CAIRN_DATA=/srv/cairn`, `EnvironmentFile=` removed, a trailing `#` comment on `ExecStart`, and
  `CAIRN_MODE` in `Environment=`. `Type=notify` survives: no command short of systemd catches it,
  and its reach is constructed. A 15th control (`ReadOnlyPaths=/var/lib/cairn`) was never built,
  because its anchor string appears twice in the unit. The unit was not modified.
- Two source mutations of `src/cairn/cli/serve.py` (exit 1; ignore `--port`), restored → both fail
  with "no /healthz answer" (`controls_src.py`, `controls_src.log`).
- `bin/throwaway.sh` drives of `cairn serv …`, `cairn backup` and `cairn serve … --port http` →
  exits 2, 1 and 2 (`launch_exit.log`).
- The doc's `cairn()` function and an alternative, each run under sh, bash, zsh and dash against a
  stub `cairn` that prints `$CAIRN_DATA` and its arguments (`probe_fn.sh`, `probe_alt.sh`,
  `probe_shell.log`).
- Tree clean on hand-back: `git status --porcelain` empty, sorted `uv pip freeze` identical before
  and after. The orchestrator re-ran `git status --porcelain` and it was empty.

**Not observed:** R4's `systemd-analyze verify` branch. This macOS host has no systemd. CI's Linux
runner is the only place it runs; @code-publish reads that rollup.

## Requirement → evidence matrix

All five R-IDs are graded on the spec-excluded diff, so the blind reviewer verified them all. No
R-ID is an artifact deliverable.

| R-ID | Implemented by | Verified how | Status |
|------|----------------|--------------|--------|
| R1 | `deploy/cairn.service` | Unit read against the source. Every write Cairn makes lands under `CAIRN_DATA`: the database, `backups/` (partial, then rename), `files/` and `files/.partial`, and restore's set-aside copies (`backup.py`, `files.py`, `db/__init__.py`). So `StateDirectory=` with `ProtectSystem=strict` is enough. SQLite temp files go to the private `/tmp`. `ExecStart` matches `Serve` (`--host`, `--port`). Every directive is in systemd 242 (`RestrictSUIDSGID` 242, `Type=exec` 240); those versions were checked by reading, not by running systemd. | ✅ |
| R2 | `docs/deploy.md` "Without a container" | Each claim checked against the source: the trusted-proxies default `127.0.0.1` (`config.py:24`); `X-Forwarded-For` the only forwarded header read (`web/http.py:124-133`, `cli/serve.py:44`); `/etc/cairn.toml` read (`config.py:80`); the 64 KB envelope (`web/routes/attachments.py:76,306`); restore matches `cli/data.py`. Shell function probed (F1). | ✅ (F1, F2 against its text) |
| R3 | `tests/test_deploy_unit.py::test_unit_starts_cairn` | 13 of 14 unit controls and 2 of 2 source controls fail the test, as listed above. | ✅ |
| R4 | `tests/test_deploy_unit.py::test_systemd_analyze_verify` | By reading only. It skips with the stated reason here, and fails on Linux when `CI` is set and the tool is absent. It swaps only the `ExecStart` program, guarded by a count of 1, and fails on rc ≠ 0 or any output line naming `cairn.service`. | ✅ by reading; verify branch **not observed** |
| R5 | unit, section | The added lines were searched for hosts, institutions and people. The only domain is `cairn.example.org`. `you@example.org` repeats section 4's existing reserved example. No spec ids in `deploy/` or the test (`git grep`). | ✅ |

Unmapped changes (possible scope creep): F2. The AGENTS.md "What this is" line, the README
pointer, the ROADMAP entry and the issue seed all map to the cycle. The seed's
`status: adopted:deploy-systemd` and ROADMAP placement match the GOAL clarification.

## Findings

### F1 [LOW/CONFIRMED] In a POSIX-mode `sh`, the drill's `CAIRN_DATA=/tmp/drill` sticks to every later `cairn` call
- **Where:** `docs/deploy.md:70-71`
- **Reach:** edge. Only shells that keep a prefix assignment on a function call are affected:
  `sh` where it is bash (macOS, RHEL-family) and `bash --posix`. bash, zsh and dash are not.
- **Failure scenario:** in one `sh` session, an operator runs the drill, then the real restore
  (`systemctl stop cairn; cairn restore /var/lib/cairn/backups/<file>.db; systemctl start cairn`).
  The restore lands in `/tmp/drill/cairn.db`, and the service comes back on the old database. It
  fails safe: live data is never overwritten, and the restore's output names `/tmp/drill`.
- **Evidence:** `probe_shell.log`, under `fn sh`. The third line, a plain restore after the drill,
  prints `CAIRN_DATA=/tmp/drill … args=restore /var/lib/cairn/backups/x.db`. The bash, zsh and dash
  runs print `/var/lib/cairn`.
- **Touches:** R2 ("how to run a `cairn` command where those sections say to use the container's
  terminal").
- **Spot fix:** the DESIGN-1 form below, which removes this by construction.

### F2 [LOW/CONFIRMED] An install recipe past the GOAL's "how a site gets it there is the site's"
- **Where:** `docs/deploy.md:41-45`
- **What:** the assumption bullet goes beyond saying where Cairn is expected. It gives a recipe: a
  checkout, `uv sync --locked --no-dev --no-editable`, `UV_COMPILE_BYTECODE=1`, and
  `UV_PYTHON_INSTALL_DIR` with `/opt/cairn/python`. That crosses the non-goal "No step-by-step
  install or upgrade walkthrough … how a site gets it there is the site's", and the foreman's
  scope ruling in the Clarifications.
- **Evidence:** the text at those lines, set against the GOAL's Non-goals.
- **Keep:** "The interpreter must live outside `/home` and `/root`, which the unit hides." That is a
  consequence of the unit's `ProtectHome=yes`, not an install step.
- **Spot fix:**
  ```diff
  -- **Cairn installed with its own Python 3.14** at the path in `ExecStart` (`/opt/cairn/.venv` in
  -  the example), for instance a checkout of this repository and `uv sync --locked --no-dev
  -  --no-editable`, with `UV_COMPILE_BYTECODE=1`. The interpreter must live outside `/home` and
  -  `/root`, which the unit hides: uv downloads one into the installing user's home unless
  -  `UV_PYTHON_INSTALL_DIR` points elsewhere (`/opt/cairn/python`, say).
  +- **Cairn installed with its own Python 3.14** at the path in `ExecStart` (`/opt/cairn/.venv` in
  +  the example). The interpreter must live outside `/home` and `/root`, which the unit hides.
  ```

### DESIGN-1 The `cairn()` function: a shell as `cairn` is the plainer counterpart of "the container's terminal"
- **Where:** `docs/deploy.md:64-73`
- **Complexity:** the reader has to follow four concepts to trust the drill: the function wrapper,
  `sh -ac` quoting, a value passed in as `$0`, and the caller-side `${CAIRN_DATA:-…}` that the
  inner shell reassigns after loading the file. F1 is a seam those concepts open.
- **Simpler design:** open a shell as `cairn` with the environment file loaded. Sections 4 to 6 then
  run as written:
  ```diff
  -Where sections 4 to 6 say to use the container's terminal, run the same command on the host as
  -`cairn`, with the environment file loaded. This shell function does that; it sets `CAIRN_DATA`
  -after loading the file, so the restore drill's `CAIRN_DATA=/tmp/drill` still lands in a scratch
  -directory:
  -
  -```sh
  -cairn() { sudo -u cairn sh -ac '. /etc/cairn/cairn.env && CAIRN_DATA=$0 &&
  -  exec /opt/cairn/.venv/bin/cairn "$@"' "${CAIRN_DATA:-/var/lib/cairn}" "$@"; }
  -cairn invite --email you@example.org --admin
  -```
  +Where sections 4 to 6 say to use the container's terminal, open a shell on the host as `cairn`
  +with the environment file loaded, and run their commands there as written, the drill's
  +`CAIRN_DATA=/tmp/drill` included:
  +
  +```sh
  +sudo -u cairn sh
  +set -a; . /etc/cairn/cairn.env; set +a
  +PATH=/opt/cairn/.venv/bin:$PATH
  +cairn invite --email you@example.org --admin
  +```
  ```
  Under this form, "A real restore is `systemctl stop cairn`, then `cairn restore …`, then
  `systemctl start cairn`" runs the two `systemctl` calls from the operator's own shell, the same
  as the container procedure.
- **Meets the R-IDs:** `probe_alt.sh`, run under sh, bash, zsh and dash, with an env file that sets
  `CAIRN_DATA` and one that doesn't (8 runs). The drill line got `CAIRN_DATA=/tmp/drill` every
  time. Every command after it returned to live data: the `/var/lib/cairn` default
  (`config.py` DEFAULTS) or the file's value. The secret loaded every time. R2's "how to run a
  `cairn` command" is met, and a prefix assignment on an external command never persists, so F1
  cannot occur.
- **Deletes:** the function, the `$0` trick, the `sh -c` quoting and the caller-side default.

### Test size (question b): no DESIGN finding
- **A shorter test:** a launch-only test about 60 lines shorter would read `ExecStart` and
  `Environment=` with a flat line filter, launch, and poll `/healthz`.
- **What it still catches:** a wrong subcommand, a bad flag, a non-integer port, a trailing comment,
  and a serve that exits or ignores `--port`.
- **What it loses:** host `0.0.0.0`, a missing, renamed or wrong `CAIRN_DATA`, a missing
  `EnvironmentFile=`, and the mode in `Environment=`. None of those stop Cairn from starting; the
  test's static asserts on R1 catch them.
- **Why it isn't simpler:** restoring those cases brings back the section-aware parser and its
  helpers. That saves lines but not concepts, so the 164 lines are not avoidable complexity by the
  rubric's measure.

### Observations (not findings)
- A future Cairn write outside `CAIRN_DATA`, to `$HOME` or a cache, would pass the test but fail
  under `ProtectSystem=strict`/`ProtectHome=`. R3 as written does not ask for more. The only check
  that would see it is a systemd boot, which the GOAL rules out of CI.
- `Type=notify` and `ReadOnlyPaths=` mutations would pass both tests. Their reach is constructed.

## Human-gate triggers

None. Neither CONFIRMED finding cites a path on § Invariants' high-blast-radius list, and neither
touches a `[human gate]` section. The diff changes no `src/`.

## Routing

Both CONFIRMED findings are LOW, in one doc-only section, so code-review Step 6's exception
applies. The orchestrator proposes the F2 diff and the DESIGN-1 diff as one spot fix (the DESIGN-1
diff also closes F1). It verifies the fix by re-running `probe_alt.sh` on the new text, plus ruff
and `tests/test_deploy_unit.py`, then records a ruled approval. This needs the foreman's ruling
or Geoffrey's approval. `set_phase.py` has no `--ruled` flag yet, so an approval recorded now
also counts a review cycle. The other route is a `code cairn build` round on R2's text.

## Cycle 2 — foreman ruling and spot fix

- **Ruling:** the foreman applied code-review Step 6's LOW-only exception: F2's diff and
  DESIGN-1's diff as one spot fix, no build round. DESIGN-1 closes F1 by construction.
- **Fix:** `9a504e5` (`[docs] Build deploy-systemd R1`), `docs/deploy.md` only. The install recipe
  is gone; the bullet keeps that the interpreter must live outside `/home` and `/root`. The
  `cairn()` function is replaced by a shell opened as `cairn` with the environment file loaded and
  the venv on `PATH`; the real restore's `systemctl stop`/`start` run from the operator's own shell.
  A sweep outside `spec/` finds no `cairn()`, `sh -ac` or `UV_PYTHON_INSTALL_DIR` left.
- **Verified:** `probe_alt.sh` re-run under sh, bash, zsh and dash, with both env files (8 runs):
  the drill line got `/tmp/drill` 8 times, and no later line did. The doc's own block, extracted
  from the new text with the paths pointed at the reviewer's stub, gave the same result in all 8
  runs (`.local/r1/doc_block.log`). `ruff check` and `ruff format --check` exit 0;
  `tests/test_deploy_unit.py` exit 0, 2 tests, `.s` (the same systemd-analyze skip as cycle 1);
  full `pytest` exit 0, 4930 tests, 1 skipped, 152 s. P1's static gate steps exit 0.
- **Verdict:** approved on `9a504e5`. `set_phase.py` has no `--ruled` flag, so recording it
  counts review cycle 2.
