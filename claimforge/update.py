# SPDX-License-Identifier: Apache-2.0
"""更新检查：只提示，不静默替换。

用 `/releases/latest` 的重定向判断版本，而不是 API：API 对未认证请求有每小时限额，重定向没有。
桌面软件的自更新还需要签名与回滚，这两样在没有证书时做不到，所以这里只回答"有没有新版本"。
"""
from __future__ import annotations

import re
import urllib.request

LATEST = "https://github.com/beici-dev/claimforge/releases/latest"
RELEASES = "https://github.com/beici-dev/claimforge/releases"
VERSION = re.compile(r"(\d+)\.(\d+)\.(\d+)")
TAG_IN_URL = re.compile(r"/releases/tag/([^/?#]+)")


def tag_from_url(url: str | None) -> str | None:
    match = TAG_IN_URL.search(url or "")
    return match.group(1) if match else None


def fetch_latest(timeout: float = 6.0) -> dict:
    request = urllib.request.Request(LATEST, headers={"User-Agent": "claimforge-studio"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        final = response.geturl()
    tag = tag_from_url(final)
    if not tag:
        raise RuntimeError(f"no release tag in {final}")
    return {"tag": tag, "url": final, "published": ""}


def parse_version(text: str | None) -> tuple[int, int, int] | None:
    match = VERSION.search(text or "")
    return tuple(int(part) for part in match.groups()) if match else None


def check(current: str, fetcher=fetch_latest) -> dict:
    try:
        release = fetcher()
    except Exception as exc:  # noqa: BLE001 - 网络问题就是一条状态
        return {"status": "error", "message": str(exc), "url": RELEASES}
    latest = parse_version(release.get("tag"))
    ours = parse_version(current)
    if latest is None or ours is None:
        return {"status": "unknown", "release": release}
    return {"status": "newer" if latest > ours else "current",
            "current": current, "latest": release.get("tag"), "url": release.get("url", "")}
