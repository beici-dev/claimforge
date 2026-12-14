# SPDX-License-Identifier: Apache-2.0
"""Terminal frontend for the harness. The logic lives in `claimforge.harness`."""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from claimforge.harness import run  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="print the scorecard as JSON")
    args = parser.parse_args(argv)

    rows, summary = run()

    if args.json:
        print(json.dumps({"rows": rows, "summary": summary}, indent=2))
    else:
        width = max(len(r["name"]) for r in rows) + 2
        print(f"{'case':<{width}}{'group':<12}{'expected':<14}{'actual':<14}status")
        for row in rows:
            actual = row["actual"].get("error") or row["actual"].get("verdict", "?")
            expected = row["expected"].get("error") or row["expected"].get("verdict", "?")
            print(f"{row['name']:<{width}}{row['group']:<12}{expected:<14}{actual:<14}{row['status']}")
        print()
        print(f"detection (reject cases caught): {summary['detected']}/{summary['reject']}")
        print(f"false rejects (accept cases):    {summary['false_rejects']}/{summary['accept']}")
        print(f"warnings handled (warn cases):   {summary['warn_ok']}/{summary['warn']}")
        print(f"known misses (recorded, not failures): {summary['known_misses']}")
        print(f"total: {summary['reject']} reject + {summary['accept']} accept + "
              f"{summary['warn']} warn + {summary['known_misses']} known-miss = {summary['cases']} cases")
        for row in rows:
            if row["status"] == "FAIL":
                print(f"  FAIL {row['name']}: expected {row['expected']}, got {row['actual']}")

    return 1 if summary["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
