# SPDX-License-Identifier: Apache-2.0
"""Harness core: run a corpus of papers through the gate and score the outcomes.

One implementation, two frontends: `eval/run.py` prints a table in a terminal, `app/harness_app.py`
draws the same rows in a window. Neither owns the logic.
"""
from __future__ import annotations

import json
import pathlib
import tempfile

from .build import build
from .slots import MissingSlots

CASES_PATH = pathlib.Path(__file__).resolve().parent.parent / "eval" / "cases.json"


def _cases_path() -> pathlib.Path:
    """In a frozen build the corpus travels beside the executable, not beside the package."""
    import sys
    if getattr(sys, "frozen", False):
        base = pathlib.Path(getattr(sys, "_MEIPASS", pathlib.Path(sys.executable).parent))
        return base / "eval" / "cases.json"
    return CASES_PATH


CASES_PATH = _cases_path()


def load_cases(path: str | pathlib.Path | None = None) -> dict:
    return json.loads(pathlib.Path(path or CASES_PATH).read_text(encoding="utf-8"))


def run_case(case: dict, manifest: dict) -> dict:
    """Build one case in a scratch directory and return what the gate said."""
    with tempfile.TemporaryDirectory() as raw:
        tmp = pathlib.Path(raw)
        (tmp / "spec.md").write_text(case["spec"], encoding="utf-8")
        (tmp / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        allowlist = None
        if case.get("allowlist"):
            allowlist = tmp / "allowlist.txt"
            allowlist.write_text(case["allowlist"], encoding="utf-8")
        try:
            record = build(tmp / "spec.md", tmp / "manifest.json", tmp / "out",
                           allowlist=str(allowlist) if allowlist else None, docx=False)
        except MissingSlots as exc:
            return {"error": "MissingSlots", "slots": exc.names, "issues": [], "rendered": ""}

        rendered = ""
        for name in ("paper.md", "paper.rejected.md"):
            candidate = tmp / "out" / name
            if candidate.exists():
                rendered = candidate.read_text(encoding="utf-8")
                break
        return {
            "verdict": record["verdict"],
            "rules": sorted({issue["rule"] for issue in record["issues"]}),
            "issues": record["issues"],
            "rendered": rendered,
        }


def judge(case: dict, actual: dict) -> bool:
    expected = case["expect"]
    if "error" in expected:
        return actual.get("error") == expected["error"]
    if actual.get("error"):
        return False
    if actual["verdict"] != expected["verdict"]:
        return False
    return set(expected["rules"]) <= set(actual["rules"])


def run(corpus: dict | None = None) -> tuple[list[dict], dict]:
    """Run every case. Returns the rows and the summary a caller can show."""
    corpus = corpus or load_cases()
    manifest = corpus["manifest"]
    rows = []
    for case in corpus["cases"]:
        actual = run_case(case, manifest)
        ok = judge(case, actual)
        if not ok:
            status = "FAIL"
        elif case["group"] == "known-miss":
            status = "known miss"
        else:
            status = "ok"
        rows.append({"name": case["name"], "group": case["group"], "status": status,
                     "expected": case["expect"], "actual": actual, "spec": case["spec"]})

    reject = [r for r in rows if r["group"] == "reject"]
    accept = [r for r in rows if r["group"] == "accept"]
    warn = [r for r in rows if r["group"] == "warn"]
    known = [r for r in rows if r["status"] == "known miss"]
    summary = {
        "cases": len(rows),
        "failed": sum(1 for r in rows if r["status"] == "FAIL"),
        "detected": sum(1 for r in reject if r["status"] == "ok"),
        "reject": len(reject),
        "false_rejects": sum(1 for r in accept if r["status"] != "ok"),
        "accept": len(accept),
        "warn_ok": sum(1 for r in warn if r["status"] == "ok"),
        "warn": len(warn),
        "known_misses": len(known),
        "verdict": "PASS" if all(r["status"] != "FAIL" for r in rows) else "FAIL",
    }
    return rows, summary
