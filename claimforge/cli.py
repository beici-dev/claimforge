# SPDX-License-Identifier: Apache-2.0
"""Command line: scan, build, audit."""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

from . import __version__, manifest as manifest_module
from .build import audit_text, build as build_paper
from .slots import MissingSlots


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="claimforge", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)

    scan = sub.add_parser("scan", help="build a manifest from numeric result files")
    scan.add_argument("results")
    scan.add_argument("-o", "--out", default="manifest.json")
    scan.add_argument("--key", help="column that names the rows of a multi-row CSV")

    build = sub.add_parser("build", help="compile a spec into a paper and a verdict")
    build.add_argument("spec")
    build.add_argument("-m", "--manifest", required=True)
    build.add_argument("-o", "--out", default="build")
    build.add_argument("--allowlist")
    build.add_argument("--no-docx", action="store_true")

    audit = sub.add_parser("audit", help="audit an already rendered text")
    audit.add_argument("text_file")
    audit.add_argument("-m", "--manifest", required=True)
    audit.add_argument("--allowlist")

    args = parser.parse_args(argv)

    try:
        if args.command == "scan":
            entries = manifest_module.scan(args.results, key=args.key)
            pathlib.Path(args.out).write_text(manifest_module.as_json(entries), encoding="utf-8")
            print(f"{args.out}: {len(entries)} slots from {args.results}")
            return 0

        if args.command == "build":
            record = build_paper(args.spec, args.manifest, args.out,
                                 allowlist=args.allowlist, docx=not args.no_docx)
            print(json.dumps({k: record[k] for k in ("verdict", "numbers", "claims")}, indent=2))
            for issue in record["issues"]:
                print(f"  [{issue['severity']}] {issue['rule']} line {issue['line']}: {issue['detail']}")
            print(f"-> {args.out}")
            return 0 if record["verdict"] != "REJECT" else 1

        record = audit_text(pathlib.Path(args.text_file).read_text(encoding="utf-8"),
                            args.manifest, allowlist=args.allowlist)
        print(json.dumps(record, indent=2))
        return 0 if record["verdict"] != "REJECT" else 1
    except MissingSlots as exc:
        print(f"missing slots: {', '.join(exc.names)}", file=sys.stderr)
        return 2
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
