# SPDX-License-Identifier: Apache-2.0
"""Build: spec + manifest -> rendered paper + verdict, or nothing.

The build is all-or-nothing on REJECT. A WARN still produces a document, because a warning is a
judgement call for the author; a rejection is a number with no source, which no reader can check.
"""
from __future__ import annotations

import datetime
import json
import pathlib
import subprocess

from . import __version__
from .audit import Issue, audit_binding, audit_numbers, load_allowlist
from .claims import audit_claims
from .manifest import Entry, load
from .slots import SlotUse, render


def _git_commit() -> str:
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"],
                             capture_output=True, text=True, timeout=10)
        return out.stdout.strip() or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def _verdict(issues: list[Issue]) -> str:
    if any(issue.severity == "REJECT" for issue in issues):
        return "REJECT"
    return "WARN" if issues else "PASS"


def build(spec: str | pathlib.Path,
          manifest: str | pathlib.Path,
          out_dir: str | pathlib.Path,
          allowlist: str | None = None,
          docx: bool = True) -> dict:
    entries: dict[str, Entry] = load(manifest)
    source = pathlib.Path(spec).read_text(encoding="utf-8")
    text, used = render(source, entries)

    number_issues, checked = audit_numbers(text, entries, load_allowlist(allowlist))
    binding_issues, _ = audit_binding(text, [(u.start, u.end) for u in used],
                                       load_allowlist(allowlist))
    claim_issues, claim_checks = audit_claims(text)
    issues = number_issues + binding_issues + claim_issues
    verdict = _verdict(issues)

    out = pathlib.Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    stamp = (f"compiled by claimforge {__version__} · audited: {verdict} · "
             f"{checked} numbers, {len(number_issues)} unexplained · "
             f"{claim_checks} claim checks, {len(claim_issues)} triggered")
    if verdict == "REJECT":
        # The claim is that a rejected paper is not emitted. Keep the text for inspection, under a
        # name that cannot be mistaken for a build product.
        (out / "paper.rejected.md").write_text(text, encoding="utf-8")
    else:
        (out / "paper.md").write_text(text, encoding="utf-8")
        if docx:
            from . import render as renderer
            if renderer.available():
                renderer.to_docx(text, str(out / "paper.docx"), stamp,
                                 base=pathlib.Path(spec).resolve().parent)

    record = {
        "verdict": verdict,
        "numbers": {"checked": checked, "unexplained": len(number_issues)},
        "claims": {"checks": claim_checks, "triggered": len(claim_issues)},
        "issues": [{"rule": i.rule, "severity": i.severity, "line": i.line, "detail": i.detail}
                   for i in issues],
        "slots": [{"name": u.name, "line": u.line, "rendered": u.rendered} for u in used],
        "sources": sorted({entries[u.name].source for u in used}),
        "generator": {"name": "claimforge", "version": __version__, "commit": _git_commit()},
        "built": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "spec": str(spec),
        "manifest": str(manifest),
    }
    (out / "paper.audit.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return record


def audit_text(text: str, manifest: str | pathlib.Path, allowlist: str | None = None) -> dict:
    """Audit a paper that was rendered elsewhere (a journal build, a hand-edited draft)."""
    entries = load(manifest)
    number_issues, checked = audit_numbers(text, entries, load_allowlist(allowlist))
    claim_issues, claim_checks = audit_claims(text)
    issues = number_issues + claim_issues
    return {
        "verdict": _verdict(issues),
        "numbers": {"checked": checked, "unexplained": len(number_issues)},
        "claims": {"checks": claim_checks, "triggered": len(claim_issues)},
        "issues": [{"rule": i.rule, "severity": i.severity, "line": i.line, "detail": i.detail}
                   for i in issues],
    }
