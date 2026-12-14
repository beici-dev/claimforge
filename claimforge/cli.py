# SPDX-License-Identifier: Apache-2.0
"""Command line: scan, build, audit."""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

from . import __version__, manifest as manifest_module
from .adopt import AMBIGUOUS, MATCHED, UNMATCHED, analyze, rewrite, summary
from .audit import load_allowlist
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

    adopt = sub.add_parser("adopt", help="turn a draft from any generator into a spec")
    adopt.add_argument("draft")
    adopt.add_argument("-m", "--manifest", required=True)
    adopt.add_argument("--allowlist")
    adopt.add_argument("--emit", help="write the rewritten spec here")
    adopt.add_argument("--json", action="store_true")

    forge = sub.add_parser("forge", help="research pipeline with the gate at every writing stage")
    forge_sub = forge.add_subparsers(dest="forge_command", required=True)
    forge_init = forge_sub.add_parser("init", help="lay out the project")
    forge_init.add_argument("directory")
    forge_check = forge_sub.add_parser("check", help="run the gate on the manuscript")
    forge_check.add_argument("directory", nargs="?", default=".")
    forge_check.add_argument("--key", help="column that names the rows of a multi-row CSV")
    forge_stage = forge_sub.add_parser("stage", help="mark a stage done (gated stages need a pass)")
    forge_stage.add_argument("directory")
    forge_stage.add_argument("stage")
    forge_status = forge_sub.add_parser("status", help="where the pipeline stands")
    forge_status.add_argument("directory", nargs="?", default=".")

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

        if args.command == "adopt":
            draft = pathlib.Path(args.draft).read_text(encoding="utf-8")
            entries = manifest_module.load(args.manifest)
            findings = analyze(draft, entries, load_allowlist(args.allowlist))
            counts = summary(findings)
            if args.json:
                print(json.dumps({"counts": counts,
                                  "findings": [f.__dict__ for f in findings]},
                                 ensure_ascii=False, indent=2))
            else:
                for finding in findings:
                    if finding.kind == MATCHED:
                        spec = f".{finding.places}{'%' if finding.form == 'percent' else 'f'}"
                        print(f"  第 {finding.line:>3} 行  {finding.token:>10}  →  "
                              f"{{{{{finding.slot}:{spec}}}}}")
                    elif finding.kind == AMBIGUOUS:
                        print(f"  第 {finding.line:>3} 行  {finding.token:>10}  ~  "
                              f"多个候选：{finding.reason}")
                    elif finding.kind == UNMATCHED:
                        print(f"  第 {finding.line:>3} 行  {finding.token:>10}  ✗  清单里没有")
                print()
                print(f"可替换 {counts[MATCHED]} · 有歧义 {counts[AMBIGUOUS]} · "
                      f"无出处 {counts[UNMATCHED]}")
                print("注意：匹配按数值，不按语义；emit 前逐条确认槽位是否指同一件事。")
            if args.emit:
                pathlib.Path(args.emit).write_text(rewrite(draft, findings), encoding="utf-8")
                print(f"-> {args.emit}")
            return 0 if counts[UNMATCHED] == 0 else 1

        if args.command == "forge":
            from . import forge as forge_module
            if args.forge_command == "init":
                path = forge_module.init_project(args.directory)
                print(f"-> {path}（26 个阶段，见 PIPELINE.md）")
                return 0
            if args.forge_command == "check":
                record = forge_module.check(args.directory, key=args.key)
                print(json.dumps({k: record[k] for k in ("verdict", "numbers", "claims")},
                                 ensure_ascii=False, indent=2))
                for issue in record["issues"]:
                    print(f"  [{issue['severity']}] {issue['rule']} 第 {issue['line']} 行：{issue['detail']}")
                return 0 if record["verdict"] != "REJECT" else 1
            if args.forge_command == "stage":
                try:
                    state = forge_module.advance(args.directory, args.stage)
                except forge_module.ForgeError as exc:
                    print(str(exc), file=sys.stderr)
                    return 1
                print(f"{args.stage} 已记录（共 {len(state['done'])} 个阶段）")
                return 0
            summary = forge_module.status(args.directory)
            print(json.dumps(summary, ensure_ascii=False, indent=2))
            return 0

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
