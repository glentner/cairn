# Research 03 — the tests' S3 stand-in, the CA bundle, CI

Checked 2026-12-02 against moto 5.2.6 (resolved for Python 3.14), the official image's
`3.14/slim-trixie` Dockerfile, Debian trixie's package lists, and this tree's `deploy/` and CI.

## 1. A small fake in `tests/` vs `moto`

**Fake.** `ThreadingHTTPServer(("127.0.0.1", 0))` in a daemon thread, a fixture that yields it
and shuts it down. It holds a dict of key → bytes and a list of every request (method, key,
headers). It answers PUT, GET, HEAD and `GET ?list-type=2` (prefix, `max-keys`,
`continuation-token`, `IsTruncated`, `NextContinuationToken`), and anything else with 405.
Faults are attributes a test sets: `refuse = True` answers 403 with an S3 error body; `cut_after =
n` reads n body bytes and closes the socket; "unreachable" is a port nothing listens on (a stopped
fake). Estimate: 120–160 lines, about half of it the handler, a quarter the listing XML. A reader
needs `http.server` and the four S3 calls Cairn makes, nothing else.

**moto in server mode.** `ThreadedMotoServer(ip_address="127.0.0.1", port=0)` works with a
stdlib client (probed in a lab: start under 1 s cold). `moto[s3]` alone is not enough: its
in-process mock patches botocore and `requests`, not `http.client`, and the server needs Flask,
which only `moto[server]` brings. A reader must learn moto's server, that a bucket is created first
(name ≥ 3 characters) and its auth model:

- **Signatures are not checked by default.** `INITIAL_NO_AUTH_ACTION_COUNT` defaults to infinity;
  in the lab a request with a made-up key id and signature `deadbeef` got its object back. An
  unsigned request to a private bucket gets 403, so "has an Authorization header" is all it checks.
- **With IAM auth on** (`INITIAL_NO_AUTH_ACTION_COUNT=0`, `set_initial_no_auth_action_count`, or
  `enable_iam_authentication()`, all process-global), moto looks the key id up in its IAM backend
  (unknown → 403 `InvalidAccessKeyId`), recomputes the SigV4 signature with botocore's signer over
  the received method, path, headers and body, and checks the policy. A test must first create an
  IAM user, access key and policy through moto's IAM API.
- **Faults are not built in.** 403 comes from auth mode with a wrong key; a cut-short upload needs
  a small TCP proxy in front of moto; "never overwritten" needs bucket versioning plus
  `ListObjectVersions`, because moto overwrites silently. So the fault half of a fake gets written
  anyway.

**Weight.** `moto[server]==5.2.6` resolves to 60 packages on 3.14, **36 of them new** to `uv.lock`
(about 160 MB installed): `moto`, `boto3`, `botocore`, `s3transfer`, `jmespath`,
`python-dateutil`, `urllib3`, `requests`, `responses`, `werkzeug`, `flask`, `flask-cors`,
`blinker`, `itsdangerous`, `xmltodict`, `py-partiql-parser`, `cfn-lint`, `aws-xray-sdk`, `docker`,
`sympy`, `mpmath`, `networkx`, `regex`, `pyparsing`, `jsonpatch`, `jsonpointer`, `jsonpath-ng`,
`openapi-schema-validator`, `openapi-spec-validator`, `rfc3339-validator`, `lazy-object-proxy`,
`graphql-core`, `antlr4-python3-runtime`, `wrapt`, `six`, `charset-normalizer`. That is the very
`boto3` closure GOAL rejected at runtime, plus a CloudFormation linter and Docker's SDK.

**What each catches that the other doesn't.**

| | Fake | moto |
|---|---|---|
| Real S3 XML and error shapes, bucket-name rules | as written by us | yes, closer to AWS |
| Signature over the actual request bytes, by a second implementation | no | only in IAM mode, after IAM setup |
| 403, cut-short upload, unreachable | one attribute each | 403 via IAM; cut needs a proxy |
| Write-once (R6): every PUT recorded, no DELETE ever sent | direct assertion | versioning workaround |
| `x-amz-content-sha256` matches the bytes received | two lines in the handler | not checked |
| No request at all while no bucket is set (R1) | count is zero | not visible |

The fake's blind spot is a request real S3 would reject that the fake accepts. Two anchors cover
most of it: the signer against AWS's published SigV4 vectors (a separate test), and the fake
checking each request's shape — `Authorization` names the configured key id and region,
`X-Amz-Date` present, `x-amz-content-sha256` equal to the body's hash. Cairn's keys are
`backups/<timestamp>.db` and `files/<aa>/<sha256>`, unreserved characters only, so URI-encoding
edge cases (where moto's second signer would earn its keep) don't arise.

## 2. The container's CA bundle and the VM

- **Image.** `python:3.14-slim` is `3.14/slim-trixie` (`library/python`, tags `3.14-slim`). Its
  Dockerfile installs `ca-certificates`, `netbase` and `tzdata` as runtime dependencies in a
  layer before the build, so the build's `apt-mark showmanual` keeps them through the purge.
  Debian's `ca-certificates` depends on `openssl`, which ships `/usr/lib/ssl/cert.pem` and
  `/usr/lib/ssl/certs` (links to `/etc/ssl/certs/ca-certificates.crt` and `/etc/ssl/certs`).
  CPython there links Debian's libssl, whose OpenSSL directory is `/usr/lib/ssl`, so
  `ssl.create_default_context()` loads the bundle. Cairn's final stage is `FROM
  python:3.14-slim` with no apt changes, so it inherits all of it. Nothing to add to the
  `Dockerfile`.
- **VM.** Debian, Ubuntu and RHEL install a CA bundle by default (RHEL's `openssl-libs` requires
  `ca-certificates`). The caveat is the interpreter: Debian 13 and RHEL ship older Pythons, so a
  VM there likely runs a uv-managed standalone build, whose OpenSSL is built with
  `--openssldir=/etc/ssl` (default `cafile=/etc/ssl/cert.pem`, `capath=/etc/ssl/certs`). On
  Debian/Ubuntu the hashed `capath` works. On RHEL-family hosts `/etc/ssl/certs` holds the bundle
  file but no hashed links and `/etc/ssl/cert.pem` may be absent — not verified here; there,
  `SSL_CERT_FILE=/etc/pki/tls/certs/ca-bundle.crt` in the environment file fixes it. The drill
  in `docs/deploy.md` exercises this anyway.
- **`deploy/cairn.service`.** `ProtectSystem=strict` makes the filesystem read-only, not hidden:
  `/etc/ssl` and `/usr/lib/ssl` stay readable. `ProtectHome`, `PrivateTmp` and `PrivateDevices`
  don't touch them. No `IPAddressDeny`, `IPAddressAllow`, `RestrictAddressFamilies` or
  `PrivateNetwork`: outbound HTTPS and DNS are open. The unit orders `After=network.target`,
  which doesn't wait for a route; a copy at the first scheduled backup right after boot could
  fail, and R4 already covers that (the next good backup copies what's missing). Adding
  `Wants=`/`After=network-online.target` is optional.

## 3. CI

- *Lint and tests* runs pytest directly on `ubuntu-latest`; a server on 127.0.0.1 port 0 works
  there (`tests/test_deploy_unit.py` already starts `cairn serve` on 127.0.0.1).
- *Container image* can check the bundle offline in one step. Printing
  `ssl.get_default_verify_paths()` proves nothing (it prints paths whether or not they exist);
  `cert_store_stats()` does — in the lab it read 123 CAs normally and 0 with `SSL_CERT_FILE`
  pointed at a missing file:

  ```sh
  docker run --rm cairn:ci python -c \
    "import ssl; assert ssl.create_default_context().cert_store_stats()['x509_ca'] > 0"
  ```

  Recommended: one step, about a second, guarding a silent base-image change.

## Recommendation

A small fake in `tests/` (one helper module plus a fixture, 120–160 lines). It is simpler to
read than moto: one file, standard library only, and every fault the criteria name (403, a cut
upload, unreachable, write-once, no request while unset) is an attribute or an assertion, where
moto needs IAM setup, a proxy and versioning to say the same. moto's one real advantage — a second
SigV4 implementation checking real requests — is mostly bought by the AWS test vectors, and costs
36 locked packages including the `boto3` closure GOAL turned down. No new dev dependency.

## Implications for the plan

- New `tests/s3fake.py` (or a fixture in `tests/conftest.py`): `ThreadingHTTPServer` on
  127.0.0.1:0, objects dict, request log, `refuse` and `cut_after` switches, 405 for any other
  method, ListObjectsV2 with a small page size so pagination is exercised.
- The fake checks each request's shape (key id, region, `X-Amz-Date`, payload hash); the signer
  is tested separately against AWS's SigV4 vectors.
- R6 tests assert from the request log: no key PUT twice, no DELETE. The secret test greps
  caplog, pages and exception text for the secret after a refused and a cut upload.
- No `Dockerfile` change. Add the one-line CA check to the *Container image* job.
- `docs/deploy.md`: one line for RHEL-family hosts (`SSL_CERT_FILE`) if the plan confirms it;
  optional `network-online.target` in the unit.

Lab: a `mktemp -d` under `$TMPDIR` (moto venv, compiles, probe), left there for the OS to clear.
