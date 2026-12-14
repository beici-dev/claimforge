# SPDX-License-Identifier: Apache-2.0
"""Slot binding: a spec may only speak through the manifest.

A slot looks like `{{auc.blocked}}` or `{{capture.in_region:.1%}}`. Formatting is Python's own, so
the rendered digits and the audited digits are produced by the same code path and cannot drift.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .manifest import Entry

SLOT = re.compile(r"\{\{([A-Za-z0-9_.\-]+)(?::([^{}]+))?\}\}")


@dataclass(frozen=True)
class SlotUse:
    name: str
    line: int
    rendered: str
    start: int = 0
    end: int = 0


class MissingSlots(ValueError):
    def __init__(self, names: list[str]):
        self.names = names
        super().__init__("unknown slots: " + ", ".join(names))


def render(text: str, entries: dict[str, Entry]) -> tuple[str, list[SlotUse]]:
    """Replace every slot, and fail loudly if a name is not in the manifest.

    Positions are recorded so the audit can tell a number that came from a slot from one that was
    typed and merely happens to equal a stored value.
    """
    used: list[SlotUse] = []
    missing: list[str] = []
    out: list[str] = []
    cursor = 0
    length = 0

    for match in SLOT.finditer(text):
        literal = text[cursor:match.start()]
        out.append(literal)
        length += len(literal)
        name, spec = match.group(1), match.group(2)
        entry = entries.get(name)
        if entry is None:
            missing.append(name)
            out.append(match.group(0))
            length += len(match.group(0))
            cursor = match.end()
            continue
        value = entry.value
        if spec:
            if "d" in spec and not entry.is_integer:
                raise ValueError(f"{name}: '{spec}' wants an integer but the value is {value}")
            rendered = format(int(value) if entry.is_integer and "d" in spec else value, spec)
        elif entry.is_integer:
            rendered = str(int(value))
        else:
            rendered = str(value)
        out.append(rendered)
        used.append(SlotUse(name, text.count("\n", 0, match.start()) + 1, rendered,
                            length, length + len(rendered)))
        length += len(rendered)
        cursor = match.end()

    out.append(text[cursor:])
    rendered_text = "".join(out)
    if missing:
        raise MissingSlots(sorted(set(missing)))
    return rendered_text, used


def referenced(text: str) -> set[str]:
    return {m.group(1) for m in SLOT.finditer(text)}
