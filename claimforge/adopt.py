# SPDX-License-Identifier: Apache-2.0
"""adopt: take a draft written by any generator and turn it into a spec.

STORM, GPT-Researcher, PaperQA and AI-Scientist all stop at a markdown report with numbers typed
into it. This module is the bridge: it finds every decimal, says which manifest entry it could have
come from, and rewrites the unambiguous ones into slots. Nothing is invented and nothing is guessed
twice — ambiguous numbers are left in place and named.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .audit import DECIMAL, strip_non_results
from .manifest import Entry

MATCHED = "matched"
AMBIGUOUS = "ambiguous"
UNMATCHED = "unmatched"
ALLOWED = "allowed"


@dataclass(frozen=True)
class Finding:
    line: int
    token: str
    places: int
    kind: str
    slot: str | None = None
    form: str | None = None      # "proportion" | "percent"
    start: int = 0
    end: int = 0
    reason: str = ""


def _candidates(token: str, places: int, entries: dict[str, Entry]) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for name, entry in entries.items():
        if format(entry.value, f".{places}f") == token:
            found.append((name, "proportion"))
        elif format(entry.value * 100.0, f".{places}f") == token:
            found.append((name, "percent"))
    return found


def analyze(draft: str, entries: dict[str, Entry],
            allowlist: dict[str, str] | None = None) -> list[Finding]:
    """Every decimal in the draft, classified against the manifest."""
    allowlist = allowlist or {}
    stripped = strip_non_results(draft)
    findings: list[Finding] = []
    for match in DECIMAL.finditer(stripped):
        token = match.group(1)
        places = len(token.split(".")[1])
        line = draft.count("\n", 0, match.start()) + 1
        candidates = _candidates(token, places, entries)
        if token in allowlist:
            findings.append(Finding(line, token, places, ALLOWED, start=match.start(),
                                    end=match.end(), reason=allowlist[token]))
        elif len(candidates) == 1:
            name, form = candidates[0]
            findings.append(Finding(line, token, places, MATCHED, name, form,
                                    match.start(), match.end()))
        elif candidates:
            findings.append(Finding(line, token, places, AMBIGUOUS,
                                    start=match.start(), end=match.end(),
                                    reason="、".join(name for name, _ in candidates)))
        else:
            findings.append(Finding(line, token, places, UNMATCHED,
                                    start=match.start(), end=match.end()))
    return findings


def rewrite(draft: str, findings: list[Finding]) -> str:
    """Replace matched numbers with slots, honouring a trailing percent sign."""
    out = draft
    for finding in sorted((f for f in findings if f.kind == MATCHED),
                          key=lambda f: f.start, reverse=True):
        spec = f".{finding.places}%" if finding.form == "percent" else f".{finding.places}f"
        end = finding.end
        if finding.form == "percent" and end < len(out) and out[end] == "%":
            end += 1
        out = out[:finding.start] + "{{" + finding.slot + ":" + spec + "}}" + out[end:]
    return out


def summary(findings: list[Finding]) -> dict:
    counts = {kind: 0 for kind in (MATCHED, AMBIGUOUS, UNMATCHED, ALLOWED)}
    for finding in findings:
        counts[finding.kind] += 1
    return counts
