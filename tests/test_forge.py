# SPDX-License-Identifier: AGPL-3.0-or-later
"""forge：流程在内，闸门在外——写稿阶段没有 PASS 就不能推进。"""
from __future__ import annotations

import json

import pytest

from claimforge import forge


def make_project(tmp_path):
    root = forge.init_project(tmp_path / "paper")
    (root / "results" / "e.csv").write_text(
        "auc_random,auc_blocked\n0.917,0.877\n", encoding="utf-8")
    (root / "spec.md").write_text(
        "# T\n\nRandom AUC {{e.auc_random:.3f}}; grouped folds on 1-degree blocks give "
        "{{e.auc_blocked:.3f}}.\n", encoding="utf-8")
    return root


def test_init_lays_out_the_pipeline(tmp_path):
    root = forge.init_project(tmp_path / "paper")
    assert (root / "PIPELINE.md").exists()
    assert (root / "pipeline" / "state.json").exists()
    assert (root / "results").is_dir()
    assert (root / "paper").is_dir()


def test_a_traceable_manuscript_passes(tmp_path):
    root = make_project(tmp_path)
    record = forge.check(root)
    assert record["verdict"] == "PASS"
    assert record["numbers"]["unexplained"] == 0
    assert json.loads((root / "pipeline" / "verdict.json").read_text(encoding="utf-8"))["verdict"] == "PASS"


def test_a_typed_number_is_rejected(tmp_path):
    root = make_project(tmp_path)
    (root / "spec.md").write_text(
        "# T\n\nRandom AUC 0.917; grouped folds on 1-degree blocks give 0.913.\n",
        encoding="utf-8")
    record = forge.check(root)
    assert record["verdict"] == "REJECT"
    assert record["numbers"]["unexplained"] == 1


def test_a_gated_stage_needs_a_passing_check(tmp_path):
    root = make_project(tmp_path)
    with pytest.raises(forge.ForgeError):
        forge.advance(root, "PAPER_DRAFT")

    forge.check(root)
    state = forge.advance(root, "PAPER_DRAFT")
    assert "PAPER_DRAFT" in state["done"]


def test_an_ungated_stage_advances_without_a_check(tmp_path):
    root = make_project(tmp_path)
    state = forge.advance(root, "TOPIC_INIT")
    assert state["done"] == ["TOPIC_INIT"]


def test_a_rejected_manuscript_blocks_the_stage(tmp_path):
    root = make_project(tmp_path)
    (root / "spec.md").write_text("# T\n\nAUC 0.913.\n", encoding="utf-8")
    assert forge.check(root)["verdict"] == "REJECT"
    with pytest.raises(forge.ForgeError):
        forge.advance(root, "QUALITY_GATE")


def test_an_unknown_stage_is_named(tmp_path):
    root = forge.init_project(tmp_path / "paper")
    with pytest.raises(forge.ForgeError) as raised:
        forge.advance(root, "NOPE")
    assert "NOPE" in str(raised.value)


def test_status_reports_the_next_stage(tmp_path):
    root = make_project(tmp_path)
    forge.advance(root, "TOPIC_INIT")
    summary = forge.status(root)
    assert summary["next"] == "PROBLEM_DECOMPOSE"
    assert summary["remaining"] == len(forge.stage_names()) - 1
