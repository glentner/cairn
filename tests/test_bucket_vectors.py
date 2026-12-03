"""The signer against AWS's published S3 examples (Signature Version 4, a payload in one chunk):
https://docs.aws.amazon.com/AmazonS3/latest/developerguide/sig-v4-header-based-auth.html

The examples are addressed virtual-hosted style; the signature doesn't care, since the host is
one more signed header. Inputs and signatures are copied from that page verbatim."""

from __future__ import annotations

from urllib.parse import quote

import pytest

from cairn.bucket import EMPTY, sign

KEY_ID, SECRET = "AKIAIOSFODNN7EXAMPLE", "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"
BASE = {"host": "examplebucket.s3.amazonaws.com", "x-amz-date": "20130524T000000Z"}
WELCOME = "44ce7dd67c959e0d3524ffac1771dfbba87d2b6b4b4e99e42034a8b803f8b072"


@pytest.mark.parametrize(
    ("method", "path", "query", "extra", "payload", "signature"),
    [
        ("GET", "/test.txt", "", {"range": "bytes=0-9"}, EMPTY,
         "f0e8bdb87c964420e857bd35b5d6ed310bd44f0170aba48dd91039c6036bdb41"),
        ("PUT", "/test$file.text", "",
         {"date": "Fri, 24 May 2013 00:00:00 GMT", "x-amz-storage-class": "REDUCED_REDUNDANCY"},
         WELCOME, "98ad721746da40c64f1a55b78f14c238d841ea1380cd77a1b5971af0ece108bd"),
        ("GET", "/", "lifecycle=", {}, EMPTY,
         "fea454ca298b7da1c68078a5d1bdbfbbe0d65c699e0f91ac7a200a0136783543"),
        ("GET", "/", "max-keys=2&prefix=J", {}, EMPTY,
         "34b48302e7b5fa45bde8084f4b7868a86f0a534bc59db6670ed5711ef69dc6f7"),
    ],
    ids=["get-object", "put-object", "get-lifecycle", "list-objects"],
)  # fmt: skip
def test_aws_examples(method, path, query, extra, payload, signature):
    headers = {**BASE, **extra, "x-amz-content-sha256": payload}
    header = sign(method, quote(path), query, headers, "us-east-1", KEY_ID, SECRET)
    assert header.startswith(f"AWS4-HMAC-SHA256 Credential={KEY_ID}/20130524/us-east-1/s3/")
    assert header.endswith(f"Signature={signature}")
