# PLAN — Run Cairn without a container: an example systemd unit

> **Status:** Draft for review · **Last updated:** 2026-12-02
> **Authoritative technical design.** The *how*. Vision/contract is [`GOAL.md`](GOAL.md);
> the phased executable roadmap is [`TECH.md`](TECH.md). Lean path (`appetite: small`): no
> `research/`.

## 1. Summary

One new file, `deploy/cairn.service`, a commented example unit; one short section in
`docs/deploy.md`, "Without a container", with light wording changes so the shared sections read
for both setups; and one test file, `tests/test_deploy_unit.py`, that reads the unit and starts
`cairn` the way it would, plus `systemd-analyze verify` where that exists. No code under `src/`
changes: `cairn serve --host --port` and the `CAIRN_*` settings already give the unit all it
needs. One phase.

## 2. Design

### The unit, `deploy/cairn.service`

A plain system unit, every line commented with what it does; the lines a site changes are marked
`site:` in their comment (the user, the install path in `ExecStart`, the environment file's path).

- `[Unit]`: `Description=`, `After=network.target`.
- `[Service]`:
  - `Type=exec`, so systemd reports a start failure when `cairn` can't be executed.
  - `User=cairn`, `Group=cairn`: a dedicated system user the site makes (no login, no home). Not
    `DynamicUser=`: the site's admin runs `cairn invite`, `backup` and `restore` as that same user
    against the same files, and a dynamic user has no name to run them as.
  - `StateDirectory=cairn`, `StateDirectoryMode=0750`: systemd makes `/var/lib/cairn`, owned by
    the user, and keeps it writable under `ProtectSystem=strict`.
  - `Environment=CAIRN_DATA=/var/lib/cairn`: the same path the state directory makes, written out
    so a reader sees where the data goes (it is also the default in `config.py`).
  - `EnvironmentFile=/etc/cairn/cairn.env`: the secret and the site's settings (`CAIRN_SECRET`,
    `CAIRN_BASE_URL`, and any of deploy.md section 2), one `VAR=value` per line.
  - `ExecStart=/opt/cairn/.venv/bin/cairn serve --host 127.0.0.1 --port 8000`: the bind is on the
    command line, so the unit says in one place where the proxy must connect.
  - `Restart=on-failure`, `RestartSec=5`.
  - Comments on their own lines only: systemd reads a trailing `# …` as part of the value.
  - The `ExecStart` comment says the environment's Python must live outside `/home` and `/root`
    (`ProtectHome=yes` hides them, and uv downloads an interpreter into the installing user's
    home unless `UV_PYTHON_INSTALL_DIR` points elsewhere, such as `/opt/cairn/python`).
  - Cheap hardening, each a line systemd ≥ 242 knows and Cairn doesn't need the opposite of:
    `NoNewPrivileges=yes`, `PrivateTmp=yes`, `PrivateDevices=yes`, `ProtectSystem=strict`,
    `ProtectHome=yes`, `ProtectKernelTunables=yes`, `ProtectKernelModules=yes`,
    `ProtectControlGroups=yes`, `RestrictSUIDSGID=yes`, `LockPersonality=yes`. Cairn writes only
    under `CAIRN_DATA` (the database, `backups/`, `files/`), which the state directory covers.
- `[Install]`: `WantedBy=multi-user.target`.
- A header comment: what Cairn is in one line, that it must run as exactly one process (the
  invariant `AGENTS.md` states, pointed to, not restated at length), and that `docs/deploy.md` →
  "Without a container" says what it assumes.

### The guide, `docs/deploy.md`

- **Intro:** from "Cairn is one container" to "Cairn is one Python process that owns one SQLite
  file", naming the two setups: the container (sections 1 and 3, as today) and **Without a
  container**; sections 2, 4, 5 and 6 apply to both.
- **New `## Without a container`**, after section 1, about 25 lines:
  - what the unit is and where it is (`deploy/cairn.service`), and that its comments mark what to
    change;
  - what it assumes, as a short list: Cairn installed with its own Python 3.14 environment at the
    `ExecStart` path, its interpreter outside `/home` and `/root` (one sentence: a checkout and
    `uv sync --locked --no-dev --no-editable` with `UV_COMPILE_BYTECODE=1` and
    `UV_PYTHON_INSTALL_DIR` under the install path; no walkthrough); a system user `cairn`;
    `/var/lib/cairn` on local disk, holding what the container's volume holds;
    `/etc/cairn/cairn.env` with section 2's settings as plain `VAR=value` lines (no quotes or
    spaces, which systemd and `sh` would read differently; section 2's secret recipe already makes
    such a value), readable by root and the `cairn` group only; `/etc/cairn.toml`, if present,
    read too (one clause); a reverse proxy on
    the same host that terminates TLS for `https://cairn.example.org`, passes requests to
    `127.0.0.1:8000` with `X-Forwarded-For`, and accepts bodies a little over `CAIRN_MAX_UPLOAD`;
    `CAIRN_TRUSTED_PROXIES` naming that proxy (`127.0.0.1`, the default, for a proxy on the same
    host, said in words: the default already is that address) and `CAIRN_CLIENT_IP_HEADER` unset
    unless a CDN is in front (section 3's case);
  - start and check: `systemctl enable --now cairn`, `curl` `/healthz` on `127.0.0.1:8000`,
    `journalctl -u cairn`;
  - running a `cairn` command where the shared sections say "the container's terminal": one shell
    function, defined once, that runs it as `cairn` with the environment file loaded, and sets
    `CAIRN_DATA` after loading it, from the caller's value or the unit's, so the restore drill's
    `CAIRN_DATA=/tmp/drill` lands in a scratch directory whatever the file says:

    ```sh
    cairn() { sudo -u cairn sh -ac '. /etc/cairn/cairn.env && CAIRN_DATA=$0 &&
      exec /opt/cairn/.venv/bin/cairn "$@"' "${CAIRN_DATA:-/var/lib/cairn}" "$@"; }
    ```

    The value travels as `sh`'s `$0`, an argument, so `sudo`'s environment reset can't drop it
    and no `sudoers` `SETENV` is needed; `sh -a` exports what the file and the assignment set.
  - the container-only steps, translated in one line each: a real restore stops the service
    (`systemctl stop cairn`), runs `cairn restore`, starts it again; backups to copy off are in
    `/var/lib/cairn/backups/`.
- **Section 2's** container-only sentences ("Keep it in Coolify's secrets", "Already set by the
  image") gain "or the environment file" / "(the container)" wording, no more.
- **"What CI checks"** gains one sentence: the suite starts Cairn the way the example unit does,
  and verifies the unit with `systemd-analyze` on CI's Linux runner.
- `AGENTS.md` → What this is: `docs/deploy.md` "the container and its operation" becomes "the
  container, the example systemd unit, and their operation". `README.md`'s deploy paragraph gets
  the same few words.

### The test, `tests/test_deploy_unit.py`

A module docstring saying why it exists (the unit is documentation a site copies; this is what
keeps it from drifting from the CLI). Two tests and one small parser:

- `directives(path) -> dict[tuple[str, str], list[str]]`: every `Key=value` line of the unit,
  keyed by (section, key), the value being everything after the first `=`, trimmed, the way
  systemd reads it (a trailing `# …` stays in the value, so it shows up as a wrong value here, not
  only under `systemd-analyze`). Lines starting with `#` or `;` are comments; a line ending in `\`
  fails an assertion (the unit has no continuation lines, and the parser shouldn't hide half a
  directive).
- **`test_unit_starts_cairn(tmp_path)`** (R1's bind and data, R3):
  1. Exactly one `ExecStart`, `User`, `Restart`, `EnvironmentFile` and `StateDirectory` in
     `[Service]` (so the value systemd uses is the one tested). `ExecStart`'s value starts with
     `/` and holds no `%` or `$` (systemd prefixes like `-`, `+`, `@` would change what a crash
     or the user means; specifiers and variables are expanded by systemd, not by `shlex`).
  2. `argv = shlex.split(ExecStart)`; `Path(argv[0]).name == "cairn"`, `argv[1] == "serve"`; the
     rest parsed by `cairn serve`'s own interface (`Serve.interface`), so an argument `serve`
     doesn't take fails here, and the **parsed** host is `127.0.0.1`.
  3. `Environment=` lines (`shlex.split`, then `KEY=value`; an empty `Environment=` is refused)
     set `CAIRN_DATA` to `/var/lib/` + `StateDirectory`, and nothing else beyond
     `PYTHONUNBUFFERED`: never a secret or a mode in the unit. `User` isn't `root`,
     `Restart=on-failure`, and `NoNewPrivileges=yes`, `PrivateTmp=yes`, `ProtectSystem=strict`.
  4. Run: `argv[0]` → the test environment's `cairn` (`Path(sys.executable).parent / "cairn"`),
     the parsed port → the first free port in 8941–8949 (bind-probe on 127.0.0.1; if all nine are
     taken the test fails, saying so). The environment is built from scratch, as systemd builds
     a service's: systemd's default `PATH`, the unit's `Environment=` with `CAIRN_DATA` →
     `tmp_path / "data"`, `CAIRN_SECRET` (a test value standing in for the environment file) and
     `CAIRN_CONFIG` → a path in `tmp_path` that doesn't exist. cwd is `/`, as a system service's
     is. Mode and the backup scheduler stay at their defaults (production; a backup is due at
     first start), as on a real host.
  5. `subprocess.Popen(…, start_new_session=True)`, log to `tmp_path`; poll `GET /healthz` for up
     to 20 s; assert the JSON has `status == "ok"` and an integer `schema`; then `SIGTERM` and
     assert it exits 0 within 10 s (systemd counts a clean stop as success, so `Restart=` stays
     quiet). In `finally`, `SIGKILL` the group if it is still there. A failure carries the log's
     tail.
- **`test_systemd_analyze_verify(tmp_path)`** (R4): when `shutil.which("systemd-analyze")` is
  None, skip with a reason, except on Linux under `CI`, where it fails (so a move of the CI job
  into a container can't turn the check into a silent skip). Otherwise write a copy named
  `cairn.service` into `tmp_path` with only `ExecStart`'s program replaced by the test
  environment's `cairn` (it must exist, or verify complains), run `systemd-analyze verify
  --man=no --recursive-errors=no <copy>` (timeout 60 s; `--recursive-errors=no` so a broken unit
  of the runner's own, pulled in through default dependencies, doesn't count), and assert exit 0
  and that no output line names `cairn.service`.

### Design fit

- **Seam:** `docs/deploy.md`'s shared sections, which already hold every setting the unit needs;
  `tests/` as the place an example is kept honest (as `tests/browser/step10.py` starts `cairn
  serve` today).
- **Adds:** one concept: an example deployment file under `deploy/`, kept true by a test that
  runs it.
- **Cost:** 0 production lines under `src/`. About 45 lines of unit, about 30 lines of docs
  (net), about 130 lines of test.
- **Case analyses:** none grown.
- **Deleted:** none.

### Requirement → design map

| R-ID | Design element(s) that satisfy it |
|------|-----------------------------------|
| R1 | `deploy/cairn.service` as above; its keys asserted in `test_unit_starts_cairn` step 2; comments graded by reading |
| R2 | `docs/deploy.md` → `## Without a container`, the intro and section 2 wording, the `cairn()` function |
| R3 | `test_unit_starts_cairn` steps 1, 3, 4 |
| R4 | `test_systemd_analyze_verify`; runs on CI's *Lint and tests* job (ubuntu-latest), skipped on macOS |
| R5 | `cairn.example.org` and `example.org` only; checked by reading and by a `git grep` in the phase gate for anything that looks like a host outside `example.org` in the new files |

## 3. Invariant gate (AGENTS.md constitution check)

Walked before design (gate #1) and again on this draft (gate #2). No high-blast-radius path is
touched, so research trigger 2 doesn't fire; trigger 3 does (the deliverable includes a test that
gates the example), so one adversarial review ran (§ 4).

- **One process is the design** (What this is; § 4 rate limits; § 3 one writer) — the unit runs
  one `cairn serve` (one uvicorn worker by construction) and its header says never to run two.
- **§ 4 Auth, the client's address** — the guide sets `CAIRN_TRUSTED_PROXIES` to the proxy and
  says `X-Forwarded-For` is what Cairn reads, matching `http.client_ip`; the unit binds
  127.0.0.1, so only something on the host can claim to be the proxy.
- **§ 5 Backups** — unchanged; backups land in `/var/lib/cairn/backups/`, inside the state
  directory, so `ProtectSystem=strict` doesn't block them. The guide's restore stops the service
  first, as `cairn restore` requires.
- **§ 6 Attachments** — the proxy's body limit sits a little over `CAIRN_MAX_UPLOAD` (Cairn's own
  `ENVELOPE` is 64 KB), so Cairn, not the proxy, refuses an oversized file while it streams.
- **§ 9 Tests** — the test's data directory is under `tmp_path`, every inherited `CAIRN_*` is
  dropped and `CAIRN_CONFIG` points at a missing file, so no real data or `cairn.toml` is
  touched; the server binds 127.0.0.1 only; nothing follows a link off it. Made-up names only.
- **§ Conventions** — the user-visible change updates `docs/deploy.md` and the README's deploy
  pointer in the same commit; no module is added under `src/`, so `docs/architecture.md` is
  unchanged; no spec ids in `tests/`; the public-repo rule (no hosts, people, home paths) is R5.

### Deviation justifications

| Deviation | Why needed | Simpler alternative rejected because |
|-----------|-----------|--------------------------------------|
| —         | —         | — |

## 4. Rabbit holes (resolved)

- **Does the unit need a code change?** → No. `cairn serve` takes `--host` and `--port`
  (`src/cairn/cli/serve.py`), and `CAIRN_DATA`, `CAIRN_TRUSTED_PROXIES` default to the values a
  same-host proxy needs (`src/cairn/config.py`).
- **Running admin commands as the service's user** → a static user, not `DynamicUser=`, and one
  shell function in the guide. The drill's `CAIRN_DATA=/tmp/drill` has to reach the command
  through `sudo`'s environment reset, which is why the function passes it with `env` and the
  environment file never sets `CAIRN_DATA`; otherwise the drill would restore into the live
  directory.
- **What forwarded headers Cairn reads** → only `X-Forwarded-For` (and `CAIRN_CLIENT_IP_HEADER`
  when set), from a trusted peer, taking the nearest untrusted entry (`http.client_ip`). Scheme
  and host come from `CAIRN_BASE_URL`, never from headers.
- **Adversarial review (trigger 3), one pass on the GOAL and this design** (a fresh subagent,
  2026-12-02). What it found, and what each changed:
  - *HIGH:* a uv-downloaded Python under the installer's home is hidden by `ProtectHome=yes` and
    unreadable by `cairn`; no gate here sees it → the unit's comment and the guide state the
    interpreter must live outside `/home` and `/root` (`UV_PYTHON_INSTALL_DIR`).
  - *HIGH:* `ExecStart` prefixes (`-`, `+`, `@`) and specifiers passed a `.name == "cairn"` check
    → the value must start with `/` and hold no `%` or `$`.
  - *HIGH:* the guide's function let an environment file that sets `CAIRN_DATA` send the restore
    drill into the live directory → the function sets `CAIRN_DATA` after loading the file, carried
    as `$0`.
  - *MEDIUM:* `systemd-analyze verify` (v250+) fails on errors in the runner's own units through
    default dependencies → `--recursive-errors=no`.
  - *MEDIUM:* parser rules: values keep everything after `=` (systemd has no trailing comments),
    keys are per section, single-valued keys appear once, an empty `Environment=` is refused.
  - *MEDIUM:* the test's environment came from `os.environ` and ran in `tmp_path` with backups
    off → built from scratch with systemd's default `PATH`, cwd `/`, default scheduler.
  - *MEDIUM:* nothing stopped the unit from setting a secret or development mode → its
    `Environment=` may set only `CAIRN_DATA` (and `PYTHONUNBUFFERED`).
  - *MEDIUM:* the bind check read text (a second `--host` or `--port=` slipped by) → the arguments
    are parsed by `cairn serve`'s own interface.
  - *MEDIUM:* the environment file has two readers (systemd, `sh`) → the guide asks for plain
    `VAR=value` lines.
  - *MEDIUM:* the CI skip could go silent → it fails instead on Linux under `CI`.
  - *LOW, taken:* a clean exit on `SIGTERM` is asserted; the version claim is corrected (§ 5);
    `UV_COMPILE_BYTECODE` and `/etc/cairn.toml` each get a clause in the guide.
  - *LOW, not taken:* `TimeoutStopSec=15` (the default is fine for one process; nothing measured
    says otherwise) and a note on relative paths given to the function (the guide's examples are
    absolute already).
  - Its read of `systemd-analyze verify` (moderate confidence, from source, not a run): no
    complaint about a missing `User=`, a missing `EnvironmentFile=`, or an `ExecStart` under
    `/home` with `ProtectHome=yes`; the runner's systemd 255 runs it unprivileged.

## 5. Risks & open questions

- **`systemd-analyze verify` is unproven here:** the development host is macOS and has no
  systemd, so CI's *Lint and tests* job (ubuntu-latest) is its first run, at publish. Known
  unknowns: whether verify complains about `User=cairn` not existing on the runner, or about an
  `ExecStart` under the runner's home while `ProtectHome=yes` is set (the adversarial reviewer
  expects neither, § 4). If it does, the fix is in the
  test's copy (the R4 wording already allows pointing `ExecStart` at the test environment), never
  a weaker unit; a complaint about a hardening key itself means dropping that key.
- **systemd versions:** `Type=exec` needs systemd 240 and `RestrictSUIDSGID=` 242 (2019); every
  other key is older.

## 6. Verification strategy

The phase gate: `uv run ruff check . && uv run ruff format --check . && uv run pytest -rs`, which
runs the new test file among the suite and names its skip on macOS; plus `grep` checks that the
section and the unit exist. No browser smoke: nothing in the interface changes (GOAL
Clarifications). Build shows the start test red on the base (no unit file) and fails it once by
mutation (an `ExecStart` argument `cairn serve` doesn't take).

What no gate can see, for a human at review:

- that the unit's comments and the new section read clearly to someone who runs systemd services
  but has never seen Cairn;
- that `systemd-analyze verify` passes on a Linux runner (CI at publish; see § 5);
- the sandbox itself: that the hardening leaves Cairn running under a real systemd, with its
  interpreter where `ProtectHome=` can't hide it (the test runs the process outside any sandbox);
- that the `cairn()` function works under a real `sudo` (it is not run here).
