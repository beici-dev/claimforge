# SPDX-License-Identifier: Apache-2.0
"""adopt: a draft from any generator becomes a spec, or a list of what to fix."""
from __future__ import annotations

import json
import pathlib
import sys

from .adopt import ALLOWED, AMBIGUOUS, MATCHED, UNMATCHED, analyze, rewrite, summary
from .audit import load_allowlist
from .manifest import load


def main(argv: list[str] | None = None, parser=None) -> int:
    args = parser.parse_args(argv)
    draft = pathlib.Path(args.draft).read_text(encoding="utf-8")
    entries = load(args.manifest)
    findings = analyze(draft, entries, load_allowlist(args.allowlist))
    counts = summary(findings)

    if args.json:
        print(json.dumps({"counts": counts,
                          "findings": [f.__dict__ for f in findings]}, ensure_ascii=False, indent=2))
    else:
        for finding in findings:
            if finding.kind == MATCHED:
                print(f"  第 {finding.line:>3} 行  {finding.token:>10}  →  {{{{{finding.slot}:"
                      f"{finding.places}{'%' if finding.form == 'percent' else 'f'}}}}}")
            elif finding.kind == AMBIGUOUS:
                print(f"  第 {finding.line:>3} 行  {finding.token:>10}  ~  多个候选：{finding.reason}")
            elif finding.kind == UNMATCHED:
                print(f"  第 {finding.line:>3} 行  {finding.token:>10}  ✗  清单里没有")
        print()
        print(f"可替换 {counts[MATCHED]} · 有歧义 {counts[AMBIGUOUS]} · 无出处 {counts[UNMATCHED]}"
              f" · 已允许 {counts[ALLOWED]}")

    if args.emit:
        pathlib.Path(args.emit).write_text(rewrite(draft, findings), encoding="utf-8")
        print(f"-> {args.emit}")

    return 0 if counts[UNMATCHED] == 0 else 1
