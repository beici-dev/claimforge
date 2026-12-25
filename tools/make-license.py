# SPDX-License-Identifier: Apache-2.0
"""发行者工具：为一份许可签发 license key。

私钥不在仓库里。默认读取 %LOCALAPPDATA%\\claimforge-keys\\private.pem，
用 openssl 做 RSASSA-PKCS1-v1_5(SHA-256) 签名。

    python tools/make-license.py --email buyer@example.com --tier personal
"""
from __future__ import annotations

import argparse
import base64
import datetime
import json
import os
import pathlib
import shutil
import subprocess
import tempfile

DEFAULT_KEY = pathlib.Path(os.environ.get("LOCALAPPDATA", "")) / "claimforge-keys" / "private.pem"
OPENSSL = pathlib.Path(os.environ.get("OPENSSL") or shutil.which("openssl") or "openssl")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--email", required=True)
    parser.add_argument("--tier", default="personal")
    parser.add_argument("--key", default=str(DEFAULT_KEY))
    parser.add_argument("--openssl", default=str(OPENSSL))
    parser.add_argument("--issued", default=datetime.date.today().isoformat())
    parser.add_argument("--out")
    args = parser.parse_args()

    payload = json.dumps({"product": "claimforge", "tier": args.tier, "email": args.email,
                          "issued": args.issued}, separators=(",", ":"), sort_keys=True).encode()
    encode = lambda b: base64.urlsafe_b64encode(b).decode().rstrip("=")  # noqa: E731

    with tempfile.TemporaryDirectory() as raw:
        tmp = pathlib.Path(raw)
        (tmp / "payload").write_bytes(payload)
        result = subprocess.run(
            [args.openssl, "dgst", "-sha256", "-sign", args.key,
             "-out", str(tmp / "sig"), str(tmp / "payload")],
            capture_output=True)
        if result.returncode != 0:
            print(result.stderr.decode("utf-8", "replace"))
            return 1
        token = f"CF1.{encode(payload)}.{encode((tmp / 'sig').read_bytes())}"

    if args.out:
        pathlib.Path(args.out).write_text(token + "\n", encoding="utf-8")
        print(f"-> {args.out}")
    print(token)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
