# SPDX-License-Identifier: Apache-2.0
"""离线许可：14 天试用 + RSA 签名的许可证串。

这是"官方构建"的商用闸门，不是源码闸门：源码仍是 Apache-2.0，任何人可以自行构建。许可证卖的
是打包、更新与支持。私钥只存在于发行者本机，公钥写在这里。

许可证格式：``CF1.<base64url(payload)>.<base64url(signature)>``
payload 是 JSON：``{"product":"claimforge","tier":"personal","email":"...","issued":"..."}``
签名是 RSASSA-PKCS1-v1_5 + SHA-256。
"""
from __future__ import annotations

import base64
import datetime
import hashlib
import json

TRIAL_DAYS = 14

# 发行者公钥（RSA-2048）。私钥不在仓库里。
PUBLIC_N = int(
    "9A3FE80FCB056328BBD55D145E4857B999C18FAF356EABFC58BD2D430B20E373"
    "1476496D0E225F6666A1AF6B3DFC8F073F580BA984FF070557ED6F389842BCBC"
    "13FFD12D8696D7B6589C80406F77D53EBF9D4F5975DA09EAAAB03993BFB84F0C"
    "9021376C723C8A86EA94E583DBA68CFD6779B5AB7F9F2B51044E4C5F4CEB949D"
    "58CF6F9CF10E5F93E7156A3860B442D28562AB68C298D4B34E1B1DCA44606486"
    "F0DD17CA7744FBB62B062EFCBADC3FDD9121EB4B7FC8512D2F194472A30E73F2"
    "2FE9FB6F715AF8AC04DF2E3DB3EC3E9B35018BF7C8D8E179E788560DB9A0AEAE"
    "560B427DA5BFC98D909EE644F5C782C13EF0E31F5143954D5336803332C6BD79",
    16,
)
PUBLIC_E = 65537

_DIGEST_INFO = bytes.fromhex("3031300d060960864801650304020105000420")


def _b64d(text: str) -> bytes:
    padded = text + "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(padded.encode("ascii"))


def verify(token: str | None, n: int = PUBLIC_N, e: int = PUBLIC_E) -> dict | None:
    """Return the payload of a valid key, or None. Never raises on malformed input."""
    if not token:
        return None
    parts = token.strip().split(".")
    if len(parts) != 3 or parts[0] != "CF1":
        return None
    try:
        payload = _b64d(parts[1])
        signature = int.from_bytes(_b64d(parts[2]), "big")
    except (ValueError, TypeError):
        return None
    if signature >= n:
        return None
    width = (n.bit_length() + 7) // 8
    try:
        block = pow(signature, e, n).to_bytes(width, "big")
    except OverflowError:
        return None
    if not block.startswith(b"\x00\x01"):
        return None
    separator = block.find(b"\x00", 2)
    if separator < 0:
        return None
    digest = block[separator + 1:]
    if not digest.startswith(_DIGEST_INFO):
        return None
    if digest[len(_DIGEST_INFO):] != hashlib.sha256(payload).digest():
        return None
    try:
        data = json.loads(payload)
    except ValueError:
        return None
    if not isinstance(data, dict) or data.get("product") != "claimforge":
        return None
    return data


def state(settings, now: datetime.date | None = None) -> dict:
    """One of: licensed / trial / expired. Also reports clock rollback."""
    today = now or datetime.date.today()
    info = verify(getattr(settings, "license_key", None))
    if info:
        return {"state": "licensed", "tier": info.get("tier", "personal"),
                "email": info.get("email", ""), "days_left": None}

    if not settings.first_run:
        settings.first_run = today.isoformat()
    try:
        first = datetime.date.fromisoformat(settings.first_run)
    except ValueError:
        first = today
        settings.first_run = today.isoformat()

    rollback = False
    if settings.last_seen:
        try:
            rollback = today < datetime.date.fromisoformat(settings.last_seen)
        except ValueError:
            pass
    settings.last_seen = today.isoformat()

    left = TRIAL_DAYS - (today - first).days
    if left <= 0:
        return {"state": "expired", "days_left": 0, "rollback": rollback}
    return {"state": "trial", "days_left": left, "rollback": rollback}
