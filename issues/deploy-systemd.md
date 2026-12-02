---
status: adopted:deploy-systemd
kind: docs
appetite: small
lane: public
---

# An example systemd unit, for running Cairn without a container

> **Candidate, not a contract.** `code cairn feature` promotes it into `spec/{slug}/GOAL.md`,
> where appetite, non-goals and R-IDs are negotiated. Body sections mirror the GOAL template so
> promotion is a move-and-fill.

## Problem

`docs/deploy.md` has one worked setup: the container under Coolify, behind Cloudflare. A site
that runs Cairn on a plain Linux host as a systemd service, behind its own reverse proxy, has
nothing to start from. The container already fixes the choices such a host must make by hand: the
user that runs it, where the data lives, the environment, one worker, restarts.

## Outcome / vision

An example unit, `deploy/cairn.service`, generic and commented: a dedicated system user,
`StateDirectory=cairn` for `/var/lib/cairn`, an `EnvironmentFile=` for the secret, `cairn serve`
on `127.0.0.1`, `Restart=on-failure`, and the hardening systemd offers cheaply. A short section of
`docs/deploy.md`, "Without a container", points at it and says what it assumes: a reverse proxy in
front that terminates TLS, `CAIRN_TRUSTED_PROXIES` set to that proxy, and the shared sections
(environment variables, first admin, backups) applying as written.

## Sketch of the acceptance criteria

- **R1** — `deploy/cairn.service` SHALL exist, commented, with the settings above.
- **R2** — `docs/deploy.md` SHALL have a short "Without a container" section pointing at it.
- **R3** — A test SHALL start Cairn the way the unit does (its `ExecStart` and environment, on a
  free port) and get `{"status": "ok"}` from `/healthz`, so the sample can't drift from the CLI.
  `systemd-analyze verify` runs on the unit where systemd is available (CI's Linux runner).

## Notes

- Docs and one sample file; no change to Cairn's code is expected.
- One site's details (a proxy's configuration, an operating system's security policy, an install
  and upgrade walkthrough) stay out of the public repo.
- No host names, people or institutions: the guide's domain stays `cairn.example.org`.
