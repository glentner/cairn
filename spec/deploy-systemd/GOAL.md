# GOAL — Run Cairn without a container: an example systemd unit

> **Origin spec.** The *what* and *why*, the locked contract review grades against.
> The *how* lives in [`PLAN.md`](PLAN.md) and [`TECH.md`](TECH.md), written at the plan step.

- **slug:** deploy-systemd
- **kind:** docs
- **appetite:** small

## Problem

`docs/deploy.md` has one worked setup: the container under Coolify, behind Cloudflare. A site
that runs Cairn on a plain Linux host as a systemd service, behind its own reverse proxy, has
nothing to start from. The image already makes the choices such a host must make by hand: the
user that runs Cairn, where its data lives, how its settings arrive, that it binds where only the
proxy can reach it, and that it comes back after a crash. Without an example, each site works
those out again, and a unit written once by hand drifts from `cairn serve` with nothing to notice.

## Outcome / vision

The repo carries one generic, commented example unit, and `docs/deploy.md` a short section that
points at it and says what it assumes. Someone who already runs services under systemd can read
the unit, adjust the paths to their host, and follow the deploy guide's shared sections
(settings, the first admin, backups and the restore drill) unchanged. The details of any one site
(its proxy's configuration, its operating system's security policy, an install and upgrade
walkthrough) stay out of the public repo. A test keeps the example honest: if `cairn serve`
changes so that the unit would no longer start, the suite fails.

## Acceptance criteria (the contract)

- **R1** — `deploy/cairn.service` SHALL be a systemd unit that runs `cairn serve` as a dedicated
  system user, with `StateDirectory=cairn` (so the data lives in `/var/lib/cairn`), its secrets
  from an `EnvironmentFile=`, bound to `127.0.0.1`, with `Restart=on-failure`, and with at least
  `NoNewPrivileges=`, `PrivateTmp=` and `ProtectSystem=strict`. Its comments SHALL say what each
  part does, and which lines a site is expected to change.
- **R2** — `docs/deploy.md` SHALL have a short section, "Without a container", that points at
  `deploy/cairn.service` and says what it assumes: a reverse proxy in front that terminates TLS,
  `CAIRN_TRUSTED_PROXIES` set to that proxy's address, and that the guide's shared sections
  (environment variables, the first admin, backups and the restore drill) apply as written,
  including how to run a `cairn` command where those sections say to use the container's
  terminal.
- **R3** — The test suite SHALL start Cairn the way the unit does (the arguments of its
  `ExecStart` and the variables of its `Environment=` lines, with a test secret standing in for
  the environment file, and a free port in 8941–8949 standing in for the unit's) and SHALL fail
  unless `GET /healthz` answers `{"status": "ok", …}`.
- **R4** — WHERE `systemd-analyze` is on the `PATH` (CI's Linux runner), the test suite SHALL run
  `systemd-analyze verify` on the unit, with only its `ExecStart` program pointed at the test
  environment's `cairn`, and SHALL fail on a non-zero exit or any message about the unit. Where
  it isn't, the test SHALL be skipped, and say why.
- **R5** — The unit and the new section SHALL name no real host, institution or person; any
  domain is `cairn.example.org`.

## Non-goals (no-gos)

- **No change to Cairn's code.** `cairn serve --host --port` and the `CAIRN_*` settings already
  give the unit everything it needs.
- **No reverse-proxy sample** (nginx, Caddy, Apache), no TLS certificate set-up, and no firewall
  rules: the proxy is the site's.
- **No operating-system specifics:** no package names, no SELinux or AppArmor policy, no
  distribution's paths beyond what systemd itself defines.
- **No step-by-step install or upgrade walkthrough.** The unit's comments say where it expects
  Cairn installed; how a site gets it there is the site's.
- **No rewrite of the container path.** Its sections stay as they are, apart from the wording
  that makes the shared ones read for both setups.
- **No CI job that boots systemd**, and no packaging (RPM, deb).

## Clarifications

- **Q:** The seed is `unshaped`; who settles its scope? — **A:** The foreman, for this cycle:
  promote it in the shape commit as `issues/deploy-systemd.md` with
  `status: adopted:deploy-systemd`, with a ROADMAP entry in Part I right after "Space the project
  dialog's labels" (resolved 2026-12-02).
- **Q:** How much of a VM deployment goes in the repo? — **A:** An example unit and a short
  section only. The nginx sample, the SELinux note, the install and upgrade walkthrough and any
  operating-system assumptions are one site's details and are dropped; the seed was narrowed to
  match before promotion (foreman, 2026-12-02).
- **Q:** Does the cycle need the browser smoke? — **A:** No: nothing in the interface changes
  (foreman, 2026-12-02).

## Related materials

- Seed: [`issues/deploy-systemd.md`](../../issues/deploy-systemd.md)
- `docs/deploy.md` (the container setup and the shared sections), `Dockerfile` (the choices the
  image makes), `src/cairn/cli/serve.py` (`cairn serve`), `src/cairn/config.py` (the settings and
  their defaults), `.github/workflows/ci.yml` (the Linux runner R4 relies on).
