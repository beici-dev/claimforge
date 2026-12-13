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


class MissingSlots(ValueError):
    def __init__(self, names: list[str]):
        self.names = names
        super().__init__("unknown slots: " + ", ".join(names))


def render(text: str, entries: dict[str, Entry]) -> tuple[str, list[SlotUse]]:
    """Replace every slot, and fail loudly if a name is not in the manifest."""
    used: list[SlotUse] = []
    missing: list[str] = []

    def substitute(match: re.Match[str]) -> str:
        name, spec = match.group(1), match.group(2)
        entry = entries.get(name)
        if entry is None:
            missing.append(name)
            return match.group(0)
        value = entry.value
        if spec:
            if "d" in spec and not entry.is_integer:
                raise ValueError(f"{name}: '{spec}' wants an integer but the value is {value}")
            rendered = format(int(value) if entry.is_integer and "d" in spec else value, spec)
        elif entry.is_integer:
            rendered = str(int(value))
        else:
            rendered = str(value)
        used.append(SlotUse(name, text.count("\n", 0, match.start()) + 1, rendered))
        return rendered

    rendered = SLOT.sub(substitute, text)
    if missing:
        raise MissingSlots(sorted(set(missing)))
    return rendered, used


def referenced(text: str) -> set[str]:
    return {m.group(1) for m in SLOT.finditer(text)}
