# SPDX-License-Identifier: Apache-2.0
"""The compiler is only real if it refuses. Each test here fails a build that should not ship."""
from __future__ import annotations

import json
import pathlib

import pytest

from claimforge import audit, build, claims, manifest, slots

DEMO = pathlib.Path(__file__).resolve().parent.parent / "examples" / "demo"


def entries():
    return {
        "auc.random": manifest.Entry(0.917, "experiment.csv:auc_random"),
        "auc.blocked": manifest.Entry(0.877, "experiment.csv:auc_blocked"),
        "capture.in_region": manifest.Entry(0.627, "holdout.csv:capture"),
        "n": manifest.Entry(65008, "experiment.csv:n"),
        "block": manifest.Entry(1.0, "experiment.csv:block_degrees"),
    }


def test_slot_formatting_uses_the_same_rounding_as_the_audit():
    text, used = slots.render("AUC {{auc.blocked:.3f}}, n={{n}}, block {{block:.1f}}", entries())
    assert text == "AUC 0.877, n=65008, block 1.0"
    assert [u.name for u in used] == ["auc.blocked", "n", "block"]


def test_unknown_slot_fails_before_rendering():
    with pytest.raises(slots.MissingSlots) as raised:
        slots.render("{{does.not.exist}}", entries())
    assert raised.value.names == ["does.not.exist"]


def test_every_stored_value_is_known_at_every_precision_and_as_a_percentage():
    digits = audit.known_digits(entries())
    assert "0.917" in digits
    assert "0.9" in digits
    assert "91.7" in digits      # proportion written as a percentage
    assert "62.7" in digits


def test_an_invented_decimal_is_rejected():
    issues, checked = audit.audit_numbers("the score was 0.913.", entries())
    assert checked == 1
    assert [i.rule for i in issues] == ["unexplained_number"]
    assert issues[0].severity == "REJECT"


def test_an_allow_listed_derivation_passes_with_its_reason_on_file():
    issues, _ = audit.audit_numbers("a gap of 0.040.", entries(), {"0.040": "random minus blocked"})
    assert issues == []


def test_a_random_score_without_a_blocked_score_is_rejected():
    issues, _ = claims.audit_claims("A random 5-fold split gives AUC 0.917.")
    assert "unpaired_random_score" in {i.rule for i in issues}


def test_the_same_sentence_with_a_blocked_score_passes():
    issues, _ = claims.audit_claims(
        "A random split gives AUC 0.917; grouped folds on 1-degree blocks give 0.877.")
    assert issues == []


def test_a_gap_without_a_block_size_is_rejected():
    issues, _ = claims.audit_claims(
        "Random AUC 0.917 and blocked AUC 0.877: a gap of 0.04 across the two protocols.")
    assert "gap_without_block_size" in {i.rule for i in issues}


def test_locatability_without_the_grid_caveat_warns():
    issues, _ = claims.audit_claims(
        "Locatability is 22.5 times chance; blocked AUC is 0.877 on 1-degree blocks.")
    assert [i.severity for i in issues] == ["WARN"]


def test_the_demo_manifest_scans_from_one_row():
    entries = manifest.scan(DEMO / "results")
    assert entries["experiment.auc_blocked"].value == 0.877
    assert entries["experiment.auc_blocked"].source == "experiment.csv:auc_blocked"


def test_a_multi_row_csv_without_a_key_is_refused(tmp_path):
    (tmp_path / "runs.csv").write_text("seed,auc\n0,0.90\n1,0.91\n", encoding="utf-8")
    with pytest.raises(ValueError) as raised:
        manifest.scan(tmp_path)
    assert "needs --key" in str(raised.value)


def test_a_multi_row_csv_with_a_key_names_each_row(tmp_path):
    (tmp_path / "runs.csv").write_text("seed,auc\n0,0.90\n1,0.91\n", encoding="utf-8")
    entries = manifest.scan(tmp_path, key="seed")
    assert entries["runs.0.auc"].value == 0.90
    assert entries["runs.1.auc"].value == 0.91


def test_the_demo_paper_compiles_to_pass(tmp_path):
    record = build.build(DEMO / "spec.md", DEMO / "manifest.json", tmp_path,
                         allowlist=str(DEMO / "allowlist.txt"))
    assert record["verdict"] == "PASS", record["issues"]
    assert record["numbers"]["unexplained"] == 0
    assert (tmp_path / "paper.md").exists()
    assert (tmp_path / "paper.audit.json").exists()
    saved = json.loads((tmp_path / "paper.audit.json").read_text(encoding="utf-8"))
    assert saved["sources"] == sorted(saved["sources"])


def test_a_hand_edited_number_stops_the_build_and_no_paper_is_emitted(tmp_path):
    source = (DEMO / "spec.md").read_text(encoding="utf-8")
    tampered = source.replace("{{experiment.auc_blocked:.3f}}", "0.913")
    spec = tmp_path / "spec.md"
    spec.write_text(tampered, encoding="utf-8")

    record = build.build(spec, DEMO / "manifest.json", tmp_path / "out",
                         allowlist=str(DEMO / "allowlist.txt"))
    assert record["verdict"] == "REJECT"
    assert record["numbers"]["unexplained"] == 1
    assert not (tmp_path / "out" / "paper.md").exists()
    assert not (tmp_path / "out" / "paper.docx").exists()
    assert (tmp_path / "out" / "paper.rejected.md").exists()
