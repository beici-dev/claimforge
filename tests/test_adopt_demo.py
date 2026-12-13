# SPDX-License-Identifier: Apache-2.0
"""The content path: a generated draft becomes a paper that passes the gate."""
from __future__ import annotations

import pathlib

from claimforge.adopt import MATCHED, UNMATCHED, analyze, rewrite, summary
from claimforge.build import build
from claimforge.manifest import scan

DEMO = pathlib.Path(__file__).resolve().parent.parent / "examples" / "adopt-demo"


def test_the_report_becomes_a_spec_that_builds(tmp_path):
    entries = scan(DEMO / "results")
    draft = (DEMO / "report.md").read_text(encoding="utf-8")

    findings = analyze(draft, entries)
    counts = summary(findings)
    assert counts[MATCHED] == 4, counts
    assert counts[UNMATCHED] == 0, counts

    spec = rewrite(draft, findings)
    assert "{{experiment.auc_random:.3f}}" in spec
    assert "{{experiment.capture_in:.1%}}" in spec

    spec_path = tmp_path / "spec.md"
    spec_path.write_text(spec, encoding="utf-8")
    manifest_path = tmp_path / "manifest.json"
    (tmp_path / "manifest.json").write_text(
        __import__("json").dumps(
            {name: {"value": e.value, "source": e.source} for name, e in entries.items()}),
        encoding="utf-8")

    record = build(spec_path, manifest_path, tmp_path / "out")
    assert record["verdict"] == "PASS", record["issues"]
    assert record["numbers"]["unexplained"] == 0
