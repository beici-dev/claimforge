# SPDX-License-Identifier: Apache-2.0
"""The manifest is the only place a number may come from.

A manifest maps a slot name to a value and the file that value was read from. It is deliberately
dumb: it does not know what a result means, only where it lives. Deciding that a number is plausible
is the author's job; proving that it exists is this module's job.
"""
from __future__ import annotations

import csv
import json
import pathlib
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Entry:
    value: float
    source: str

    @property
    def is_integer(self) -> bool:
        return float(self.value).is_integer()


def load(path: str | pathlib.Path) -> dict[str, Entry]:
    """Read a manifest written by hand or by `claimforge scan`."""
    raw = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    entries: dict[str, Entry] = {}
    for name, item in raw.items():
        if isinstance(item, (int, float)) and not isinstance(item, bool):
            entries[name] = Entry(float(item), "inline")
            continue
        if not isinstance(item, dict) or "value" not in item:
            raise ValueError(f"{name}: expected a number or an object with a 'value'")
        entries[name] = Entry(float(item["value"]), str(item.get("source", "inline")))
    if not entries:
        raise ValueError(f"{path}: manifest is empty")
    return entries


def _slug(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "-", str(value).strip()).strip("-").lower()


def scan(results_dir: str | pathlib.Path, key: str | None = None) -> dict[str, Entry]:
    """Build a manifest from every numeric cell in the CSVs and JSON files under a directory.

    A one-row CSV is a summary table: a slot per column, named `<file stem>.<column>`.

    A CSV with several rows is not. Naming a slot after a column would keep only the last row and
    silently drop the rest, so a key column is required: slots become
    `<file stem>.<key value>.<column>`. Without one, the scan stops and names the files that need it.
    """
    root = pathlib.Path(results_dir)
    entries: dict[str, Entry] = {}
    ambiguous: list[str] = []

    for path in sorted(root.glob("*.csv")):
        with path.open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))
        if not rows:
            continue
        if len(rows) > 1 and key is None:
            ambiguous.append(path.name)
            continue
        if key is not None and len(rows) > 1 and key not in rows[0]:
            raise ValueError(f"{path.name}: no column {key!r} to key rows by")
        for row in rows:
            prefix = path.stem if len(rows) == 1 else f"{path.stem}.{_slug(row[key])}"
            for column, cell in row.items():
                if column is None or cell in (None, ""):
                    continue
                try:
                    value = float(cell)
                except ValueError:
                    continue
                entries[f"{prefix}.{column}"] = Entry(value, f"{path.name}:{column}")

    if ambiguous:
        raise ValueError("multi-row CSV needs --key: " + ", ".join(sorted(ambiguous)))

    for path in sorted(root.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            continue
        for name, value in data.items():
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                entries[f"{path.stem}.{name}"] = Entry(float(value), f"{path.name}:{name}")

    if not entries:
        raise ValueError(f"{results_dir}: no numeric values found")
    return entries


def as_json(entries: dict[str, Entry]) -> str:
    payload = {name: {"value": e.value, "source": e.source} for name, e in entries.items()}
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"
