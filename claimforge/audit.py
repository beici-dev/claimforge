# SPDX-License-Identifier: Apache-2.0
"""The number audit: every decimal in the rendered paper must exist in the manifest.

The comparison is by formatted string, not by float equality, because the renderer uses `format`
and the audit must judge exactly the digits a reader will see.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .manifest import Entry

DECIMAL = re.compile(r"(?<![\d.])(\d+\.\d{1,4})(?![\d])")
PRECISIONS = (1, 2, 3, 4)

# Not results: a DOI is a decimal with an opinion, and "Section 4.12" is a cross-reference.
_NON_RESULT = (
    re.compile(r"https?://\S+"),
    re.compile(r"10\.\d{4,}/\S+"),
    re.compile(r"\bSection \d+(?:\.\d+)*"),
    re.compile(r"\b(?:Table|Figure) \d+"),
    # Markdown heading numbers ("### 3.3 ...") are section labels, not measurements.
    re.compile(r"(?m)^[ \t]*#{1,6}[ \t]*\d+(?:\.\d+)*"),
    # Cross-references in prose: "见 5.6 节", "§4.12".
    re.compile(r"\d+(?:\.\d+)+(?=[ \t]*节)"),
    re.compile(r"§\s*\d+(?:\.\d+)*"),
)


def strip_non_results(text: str) -> str:
    """Blank out the decimals that are not measurements, preserving offsets and line numbers."""
    for pattern in _NON_RESULT:
        text = pattern.sub(lambda m: " " * len(m.group(0)), text)
    return text


@dataclass(frozen=True)
class Issue:
    rule: str
    severity: str  # REJECT | WARN
    line: int
    detail: str


def known_digits(entries: dict[str, Entry]) -> set[str]:
    """Every string a stored value can legitimately print as, at one to four decimals.

    A result stored as a proportion and written as a percentage is the same number, so both forms
    are registered; without that, every percentage in a paper would look unexplained.
    """
    digits: set[str] = set()
    for entry in entries.values():
        for places in PRECISIONS:
            digits.add(format(entry.value, f".{places}f"))
            digits.add(format(entry.value * 100.0, f".{places}f"))
    return digits


def load_allowlist(path: str | None) -> dict[str, str]:
    """Numbers derived in prose, with the reason they are exempt."""
    if not path:
        return {}
    allowed: dict[str, str] = {}
    for line in open(path, encoding="utf-8"):
        body = line.split("#", 1)[0].strip()
        if body:
            allowed[body] = line.split("#", 1)[1].strip() if "#" in line else ""
    return allowed


def audit_binding(text: str, spans: list[tuple[int, int]],
                  allowlist: dict[str, str] | None = None) -> tuple[list[Issue], int]:
    """Every decimal must sit inside text a slot produced.

    The value audit answers "does this number exist in a result file". That is weaker than it looks:
    an unrelated column can hold the same number by coincidence. This audit answers the question that
    matters — "did a named slot render this, and which one".
    """
    allowlist = allowlist or {}
    stripped = strip_non_results(text)
    issues: list[Issue] = []
    checked = 0
    for match in DECIMAL.finditer(stripped):
        token = match.group(1)
        checked += 1
        if token in allowlist:
            continue
        if any(start <= match.start() and match.end() <= end for start, end in spans):
            continue
        line = text.count("\n", 0, match.start()) + 1
        issues.append(Issue("unbound_number", "REJECT", line,
                            f"{token} is not rendered by any slot; a coincidental match elsewhere "
                            "is not provenance"))
    return issues, checked


def audit_numbers(text: str, entries: dict[str, Entry], allowlist: dict[str, str] | None = None) -> tuple[list[Issue], int]:
    allowlist = allowlist or {}
    digits = known_digits(entries)
    text = strip_non_results(text)
    issues: list[Issue] = []
    checked = 0
    for match in DECIMAL.finditer(text):
        token = match.group(1)
        checked += 1
        if token in digits or token.lstrip("0") in digits or token in allowlist:
            continue
        line = text.count("\n", 0, match.start()) + 1
        issues.append(Issue("unexplained_number", "REJECT", line,
                            f"{token} is not in the manifest and not allow-listed"))
    return issues, checked
