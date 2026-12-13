# SPDX-License-Identifier: Apache-2.0
"""The claim audit: a traced number can still be reported in a way that misleads.

`audit_numbers` answers "is this number in a file". This module answers "would a reader know which
number this is". On spatially autocorrelated data the same run supports several defensible scores
depending on how the split was drawn, so a bare score is ambiguous even when it is correct.

The rules here are a profile, not a general law: they fire on wording that is standard in spatial
prediction papers. Projects outside that domain can import `audit_numbers` on its own.
"""
from __future__ import annotations

import re

from .audit import Issue

AUC = re.compile(r"\b(?:AUC|auROC|AUROC)\b", re.IGNORECASE)
RANDOM = re.compile(r"\brandom(?:ly)?\b", re.IGNORECASE)
BLOCKED = re.compile(r"\b(?:blocks?|blocked|grouped|spatial(?:ly)?|contiguous)\b", re.IGNORECASE)
GAP = re.compile(r"\bgap\b", re.IGNORECASE)
SIZE = re.compile(r"\b\d+(?:\.\d+)?\s*[- ]?\s*(?:deg(?:ree)?s?|°|km)\b", re.IGNORECASE)
LOCATABILITY = re.compile(r"\blocatabilit\w*\b", re.IGNORECASE)
GRID = re.compile(r"\b(?:grid|binn(?:ed|ing)|resolution)\b", re.IGNORECASE)
INTERVAL = re.compile(r"\[\s*\d*\.?\d+\s*,\s*\d*\.?\d+\s*\]")


def _line(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def audit_claims(text: str) -> tuple[list[Issue], int]:
    issues: list[Issue] = []
    checks = 0

    # 1. A random-split score with no blocked score anywhere in the text.
    checks += 1
    if AUC.search(text) and RANDOM.search(text) and not BLOCKED.search(text):
        first = AUC.search(text)
        issues.append(Issue(
            "unpaired_random_score", "REJECT", _line(text, first.start()),
            "a random split is reported but no blocked/grouped score appears anywhere; "
            "the reader cannot tell which protocol produced the headline number"))

    # 2. Two scores and a gap, with no block size in degrees or kilometres.
    checks += 1
    if len(AUC.findall(text)) >= 2 and GAP.search(text) and not SIZE.search(text):
        issues.append(Issue(
            "gap_without_block_size", "REJECT", _line(text, GAP.search(text).start()),
            "a gap between two scores is reported without the block size in degrees or km"))

    # 3. Locatability quoted without the grid caveat, which makes it incomparable across studies.
    checks += 1
    if LOCATABILITY.search(text) and not GRID.search(text):
        issues.append(Issue(
            "locatability_without_grid", "WARN", _line(text, LOCATABILITY.search(text).start()),
            "locatability depends on the grid used to define a cell; say so or drop the index"))

    # 4. An interval written as a point estimate with a bare '±' invites a reader to treat it as
    #    symmetric, which bootstrap intervals on a bounded score usually are not. Scoped to scores:
    #    a measurement tolerance ("±0.02 °C") is not a claim about a metric.
    checks += 1
    if "±" in text:
        for match in re.finditer("±", text):
            window = text[max(0, match.start() - 60):match.start() + 30]
            if re.search(r"\b(?:AUC|auROC|accuracy|precision|recall|score)\b", window, re.IGNORECASE):
                issues.append(Issue(
                    "symmetric_interval", "WARN", _line(text, match.start()),
                    "use an explicit [low, high] interval for a bounded score"))
                break

    return issues, checks
