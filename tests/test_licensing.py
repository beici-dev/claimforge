# SPDX-License-Identifier: Apache-2.0
"""许可：签名验证与试用状态，测试用一把临时小密钥，不碰发行者私钥。"""
from __future__ import annotations

import base64
import datetime
import hashlib
import json
import random

from claimforge import licensing
from claimforge.settings import Settings

E = 65537
DIGEST_INFO = bytes.fromhex("3031300d060960864801650304020105000420")


def _prime(bits=512):
    def probable(n, rounds=24):
        if n < 2:
            return False
        for p in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37):
            if n % p == 0:
                return n == p
        d, r = n - 1, 0
        while d % 2 == 0:
            d //= 2
            r += 1
        for _ in range(rounds):
            x = pow(random.randrange(2, n - 1), d, n)
            if x in (1, n - 1):
                continue
            for _ in range(r - 1):
                x = pow(x, 2, n)
                if x == n - 1:
                    break
            else:
                return False
        return True

    while True:
        candidate = random.getrandbits(bits) | (1 << (bits - 1)) | 1
        if probable(candidate):
            return candidate


def keypair():
    p, q = _prime(), _prime()
    while p == q:
        q = _prime()
    n = p * q
    d = pow(E, -1, (p - 1) * (q - 1))
    return n, d


def sign(payload: bytes, n: int, d: int) -> bytes:
    digest = DIGEST_INFO + hashlib.sha256(payload).digest()
    width = (n.bit_length() + 7) // 8
    block = b"\x00\x01" + b"\xff" * (width - 3 - len(digest)) + b"\x00" + digest
    return pow(int.from_bytes(block, "big"), d, n).to_bytes(width, "big")


def make_token(payload: dict, n: int, d: int) -> str:
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
    encode = lambda b: base64.urlsafe_b64encode(b).decode().rstrip("=")  # noqa: E731
    return f"CF1.{encode(raw)}.{encode(sign(raw, n, d))}"


def test_a_signed_key_verifies():
    n, d = keypair()
    token = make_token({"product": "claimforge", "tier": "personal", "email": "a@b"}, n, d)
    payload = licensing.verify(token, n=n, e=E)
    assert payload["email"] == "a@b"


def test_a_different_product_is_rejected():
    n, d = keypair()
    token = make_token({"product": "other", "tier": "personal"}, n, d)
    assert licensing.verify(token, n=n, e=E) is None


def test_a_tampered_payload_is_rejected():
    n, d = keypair()
    token = make_token({"product": "claimforge", "tier": "personal"}, n, d)
    head, payload, signature = token.split(".")
    raw = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    raw["tier"] = "studio"
    forged = base64.urlsafe_b64encode(
        json.dumps(raw, separators=(",", ":"), sort_keys=True).encode()).decode().rstrip("=")
    assert licensing.verify(f"{head}.{forged}.{signature}", n=n, e=E) is None


def test_garbage_never_raises():
    for token in (None, "", "CF1", "CF1.a.b", "nope.nope.nope", "CF1.!!!.???"):
        assert licensing.verify(token) is None


def test_trial_starts_at_fourteen_days():
    settings = Settings()
    day = datetime.date(2026, 12, 14)
    assert licensing.state(settings, now=day)["days_left"] == 14
    assert settings.first_run == "2026-12-14"


def test_trial_counts_down_and_expires():
    settings = Settings(first_run="2026-12-01")
    assert licensing.state(settings, now=datetime.date(2026, 12, 10))["state"] == "trial"
    assert licensing.state(settings, now=datetime.date(2026, 12, 15))["state"] == "expired"


def test_a_licensed_key_reports_licensed():
    n, d = keypair()
    token = make_token({"product": "claimforge", "tier": "personal", "email": "x@y"}, n, d)
    # verify() uses the production key; patch it for the test
    original = licensing.verify
    licensing.verify = lambda t, **_kw: original(t, n=n, e=E)
    try:
        settings = Settings(license_key=token, first_run="2020-01-01")
        assert licensing.state(settings)["state"] == "licensed"
    finally:
        licensing.verify = original


def test_clock_rollback_is_reported():
    settings = Settings(first_run="2026-12-01", last_seen="2026-12-20")
    result = licensing.state(settings, now=datetime.date(2026, 12, 14))
    assert result["rollback"] is True
