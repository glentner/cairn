# Research 02 — a standard-library SigV4 client for the bucket

Question: can `src/cairn/bucket.py` sign S3 requests itself, on `http.client`, with no special
cases per provider? Yes. A 39-line signer reproduces AWS's four published S3 examples exactly and
agrees with botocore on every request shape Cairn sends. Lab run on Python 3.14 in a throwaway
directory outside the repo; no bucket or S3 endpoint was contacted.

## Published vectors (fetched 2026-12-02)

Source for the S3 examples: AWS S3 developer guide, "Signature Calculations for the Authorization
Header: Transferring Payload in a Single Chunk", § Examples
(<https://docs.aws.amazon.com/AmazonS3/latest/developerguide/sig-v4-header-based-auth.html>; the
`latest/API/` URL now redirects to the API reference's front page, so link the developer guide).
Shared inputs: key id `AKIAIOSFODNN7EXAMPLE`, secret `wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY`,
`x-amz-date` `20130524T000000Z`, region `us-east-1`, service `s3`, host
`examplebucket.s3.amazonaws.com` (virtual-hosted style). Empty-body hash `e3b0c442…7852b855`.

| Example | Method, path, query | Signed headers (besides host, x-amz-content-sha256, x-amz-date) | Payload hash | Expected signature | Lab |
|---|---|---|---|---|---|
| GET Object | `GET /test.txt` | `range:bytes=0-9` | empty | `f0e8bdb87c964420e857bd35b5d6ed310bd44f0170aba48dd91039c6036bdb41` | match |
| PUT Object | `PUT /test$file.text` (canonical `/test%24file.text`) | `date:Fri, 24 May 2013 00:00:00 GMT`, `x-amz-storage-class:REDUCED_REDUNDANCY` | `44ce7dd67c959e0d3524ffac1771dfbba87d2b6b4b4e99e42034a8b803f8b072` (sha256 of `Welcome to Amazon S3.`) | `98ad721746da40c64f1a55b78f14c238d841ea1380cd77a1b5971af0ece108bd` | match |
| GET Bucket Lifecycle | `GET /?lifecycle` (canonical `lifecycle=`) | none | empty | `fea454ca298b7da1c68078a5d1bdbfbbe0d65c699e0f91ac7a200a0136783543` | match |
| List Objects | `GET /?max-keys=2&prefix=J` | none | empty | `34b48302e7b5fa45bde8084f4b7868a86f0a534bc59db6670ed5711ef69dc6f7` | match |

Expected string-to-sign hashes (last line), in the same order: `7344ae5b…94946972`,
`9e0e90d9…8342019d`, `9766c798…c77395ca`, `df57d21d…7df1b9b7`. The lab checked more than the
signature: its canonical request, string to sign and whole `Authorization` header each appear
verbatim on the fetched page. Tests should copy the four rows above as constants, with the URL.

Generic suite, cheap extra (`aws-signing-test-suite/v4` in `awslabs/aws-c-auth`, raw files on
GitHub; key `AKIDEXAMPLE`, secret `wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY`, `20150830T123600Z`,
`us-east-1`, service `service`): `get-vanilla` `5fa00fa3…1d763fbf31`,
`get-vanilla-query-order-key-case` `b97d918c…94cdf2500`, `get-vanilla-query-unreserved`
`9c3e54bf…143a40197`, `get-vanilla-utf8-query` `2cdec8ee…27818dd04`. All four match, canonical
requests byte for byte. Skip the suite's path cases: non-S3 services normalise and double-encode
paths, and S3 does neither ("You do not normalize URI paths for requests to Amazon S3").

## Cross-check against botocore

botocore 1.44.18 `S3SigV4Auth`, with the clock fixed at `20261202T030000Z`, path-style on
`https://bucket.example.org/<bucket>/…`. Requests: PUT `files/ab/<sha>` (1 kB body), PUT
`backups/20261130T170000Z-daily.db`, GET and HEAD of a blob, ListObjectsV2
`list-type=2&prefix=files/` and `…&continuation-token=1/ab+cd==`, and a key with a space, colon,
`é`, `~` and `+`. **All seven signatures agree.** botocore puts `, ` between the parts of
`Authorization` and the lab puts `,`; S3 accepts both. botocore signs the payload too (https and
no `Content-MD5` → signed), so the comparison is like for like. Note: botocore reads the path off
the URL already encoded. Our signer takes the raw key and encodes it once, the encoding the URL
sent must use too.

## Choices

- **(a) Addressing: path-style.** It's the one form every listed provider takes with only an
  endpoint. AWS: "Currently, Amazon S3 supports both virtual-hosted-style and path-style URL
  access in all AWS Regions". The 2020 deprecation was "delayed" (Sep 23, 2020 update), with no
  new date (S3 user guide, VirtualHosting). B2 documents both forms, and Backblaze says it
  "supports only v4 signatures". MinIO and Ceph RGW need server-side DNS settings for
  virtual-hosted style (not re-checked this session; R2, Wasabi and Spaces likewise). Path-style
  also avoids the wildcard-certificate failure for bucket names with dots. On AWS the endpoint
  must be the region's (`https://s3.<region>.amazonaws.com`); docs say so.
- **(b) Payload: signed SHA-256.** With `x-amz-content-sha256` set to the body's hash, the server
  checks the body it receives against it ("If you do not want S3 to check against the hash … use
  `UNSIGNED-PAYLOAD`"). A corrupted or short upload is then refused, not stored. Blobs already
  carry the hash in their name (re-hash while reading if you want the check local too). A backup
  is hashed in one extra read pass, about a second per GB. That is plain SigV4, with no provider
  feature involved.
- **(c) HEAD: not needed.** List `files/` and `backups/` once per copy and upload the difference.
  Restore GETs directly, and a 404 (`NoSuchKey`) is "missing from the bucket" for R8. That's three
  operations: put, get, list.
- **(d) Never overwrite: the listing is enough. Don't send `If-None-Match: *`.** Blob keys are
  content addresses, and one site writes one bucket. AWS, R2 and MinIO honour `If-None-Match`,
  but Backblaze B2 rejects the header on PUT. Proxmox Backup Server added a per-provider
  `skip-if-none-match-header` quirk for it (pbs-devel, July 2025,
  <https://lists.proxmox.com/pipermail/pbs-devel/2025-July/014234.html>). That is exactly the
  special case the GOAL forbids. One gap to close: a backup name already in the listing is
  refused and logged, not re-sent. After a restore onto a new disk, local naming can't see the
  bucket's names.
- **(e) Streaming.** PUT: `conn.request("PUT", path, body=f, headers=…)` with an explicit
  `Content-Length`. Without it, `http.client` sends a file object `Transfer-Encoding: chunked`
  (`_get_content_length` returns `None` for files), and S3 expects a known length or its own `aws-chunked` framing (not re-checked this session).
  Pass `Host` explicitly, the same string you signed, port included when not default.
  `request()` then skips its own. Raise `HTTPSConnection(blocksize=…)` from the 8192 default to
  about 1 MiB. Use `ssl.create_default_context()` and a timeout. If the server answers early
  (403) while the body is still going out, the send fails. Catch that, then try
  `getresponse()` for the error body. GET: `shutil.copyfileobj(resp, f, 1 << 20)` into a
  `.partial` file. `http.client` raises `IncompleteRead` on a short body, and R8's hash check
  runs before the rename.
- **(f) ListObjectsV2.** Query `list-type=2&prefix=…[&continuation-token=…]`, and no
  `encoding-type`, so keys come back raw. Namespace `http://s3.amazonaws.com/doc/2006-03-01/`.
  Read it with `{*}` wildcards (`r.iterfind("{*}Contents")`, `findtext("{*}Key")`, `{*}Size`,
  `{*}IsTruncated` == `"true"`, `{*}NextContinuationToken`). That parses both with and without
  the namespace (checked in the lab). No `defusedxml`: the endpoint is the operator's own, over
  TLS, and Python 3.14's bundled expat 2.8.1 refused both a billion-laughs body ("limit on input
  amplification factor") and an external entity ("undefined entity") in the lab.
- **(g) Errors.** Report HTTP status plus the body's `Code` and `Message` (and `RequestId` if
  present), parsed the same way. Never the raw body or the request headers. A
  `SignatureDoesNotMatch` body carries `AWSAccessKeyId`, `StringToSign`, `CanonicalRequest`,
  `SignatureProvided` and their `…Bytes`, but never the secret, which no server ever has to
  send. Keep the secret out of `repr` (`field(repr=False)`) and out of exception arguments. It
  lives only in the HMAC key derivation.

## Lab signer (39 lines, 32 non-blank; core shown)

```python
def sign(method, path, query, headers, payload_hash, amz_date, region, key_id, secret, service="s3"):
    canon_query = "&".join(f"{k}={v}" for k, v in sorted((quote(k, safe=""), quote(v, safe="")) for k, v in query.items()))
    hdrs = sorted((k.lower(), " ".join(v.split())) for k, v in headers.items())
    signed = ";".join(k for k, _ in hdrs)
    canonical = "\n".join([method, quote(path, safe="/"), canon_query, "".join(f"{k}:{v}\n" for k, v in hdrs), signed, payload_hash])
    day = amz_date[:8]; scope = f"{day}/{region}/{service}/aws4_request"
    to_sign = "\n".join(["AWS4-HMAC-SHA256", amz_date, scope, sha256(canonical.encode()).hexdigest()])
    key = hmac_(("AWS4" + secret).encode(), day)
    for part in (region, service, "aws4_request"): key = hmac_(key, part)
    sig = hmac.new(key, to_sign.encode(), sha256).hexdigest()
    return f"AWS4-HMAC-SHA256 Credential={key_id}/{scope},SignedHeaders={signed},Signature={sig}"
```

`urllib.parse.quote` with `safe=""` (query) or `safe="/"` (path) is exactly AWS's `UriEncode`:
unreserved characters are `A-Za-z0-9-._~`, the hex is upper-case, the input is UTF-8 and a space
becomes `%20`.

## Implications for the plan

- **Size.** `bucket.py` comes to about 150–180 lines with docstrings, 110–130 without. That
  covers the signer (~35), a settings-holding `Bucket` with one `_request` helper for
  connection, signing, send and error mapping (~40), `put(key, path, sha256)` (~15),
  `get(key, dest)` (~20), the `list(prefix)` generator (~20) and the error type (~10). That is
  within the GOAL's "order of a hundred", and nothing calls for `minio`.
- **Operations:** put, get, list. Drop HEAD from the GOAL's four. Sign `host`,
  `x-amz-content-sha256` and `x-amz-date` only, and always send a signed payload hash (empty
  hash on GET and LIST).
- **Region default** `us-east-1`: R2 aliases it to `auto`, and MinIO and Ceph take it. AWS
  users set their bucket's region.
- **Tests:** the four AWS vectors plus `get-vanilla*` as unit tests of the signer, then a
  botocore-free fake in `tests/` that re-verifies signatures with the same function, or moto
  server mode as dev-only.
- **Copy order** (R3) rests on the listing: blobs missing from `files/`, then the backup. A
  backup name already present is refused (R6), and a `NoSuchKey` on restore is R8's "missing"
  message.
