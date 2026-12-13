# SPDX-License-Identifier: Apache-2.0
"""Evaluation harness for claimforge.

The unit tests prove the parts work. This harness asks a different question: given a corpus of
papers that are good, edited, or ambiguous, does the gate sort them correctly, and does it name the
right reason?

Shape borrowed from MIT-licensed harnesses (lm-evaluation-harness, SWE-bench, promptfoo): a case
corpus with expected outcomes, a runner that reports per-case results, an aggregate, and a CI gate.
The cases live in `eval/cases.json`; adding one never requires touching this file.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from claimforge.build import build  # noqa: E402
from claimforge.slots import MissingSlots  # noqa: E402

CASES = pathlib.Path(__file__).parent / "cases.json"


def run_case(case: dict, manifest: dict) -> dict:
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
            return {"error": "MissingSlots", "slots": exc.names}
        return {"verdict": record["verdict"],
                "rules": sorted({issue["rule"] for issue in record["issues"]})}


def judge(case: dict, actual: dict) -> bool:
    expected = case["expect"]
    if "error" in expected:
        return actual.get("error") == expected["error"]
    if actual.get("error"):
        return False
    if actual["verdict"] != expected["verdict"]:
        return False
    return set(expected["rules"]) <= set(actual["rules"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="print the scorecard as JSON")
    args = parser.parse_args(argv)

    corpus = json.loads(CASES.read_text(encoding="utf-8"))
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
                     "expected": case["expect"], "actual": actual})

    errors = [r for r in rows if r["status"] == "FAIL"]
    known = [r for r in rows if r["status"] == "known miss"]
    reject = [r for r in rows if r["group"] == "reject"]
    accept = [r for r in rows if r["group"] == "accept"]
    detected = [r for r in reject if r["status"] == "ok"]
    false_rejects = [r for r in accept if r["status"] != "ok"]

    if args.json:
        print(json.dumps({"rows": rows, "failed": len(errors), "known_misses": len(known),
                          "detection": f"{len(detected)}/{len(reject)}",
                          "false_rejects": f"{len(false_rejects)}/{len(accept)}"}, indent=2))
    else:
        width = max(len(r["name"]) for r in rows) + 2
        print(f"{'case':<{width}}{'group':<12}{'expected':<14}{'actual':<14}status")
        for row in rows:
            actual = row["actual"].get("error") or row["actual"].get("verdict", "?")
            expected = row["expected"].get("error") or row["expected"].get("verdict", "?")
            print(f"{row['name']:<{width}}{row['group']:<12}{expected:<14}{actual:<14}{row['status']}")
        print()
        print(f"detection (reject cases caught): {len(detected)}/{len(reject)}")
        print(f"false rejects (accept cases):    {len(false_rejects)}/{len(accept)}")
        print(f"known misses (recorded, not failures): {len(known)}")
        for row in errors:
            print(f"  FAIL {row['name']}: expected {row['expected']}, got {row['actual']}")

    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
