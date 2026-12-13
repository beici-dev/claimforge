# SPDX-License-Identifier: Apache-2.0
"""The project model, tested without a window."""
from __future__ import annotations

import pathlib

from claimforge.project import Project


def test_create_lays_out_a_project(tmp_path):
    project = Project.create(tmp_path / "paper")
    assert project.spec.exists()
    assert project.manifest.exists()
    assert project.allowlist.exists()
    assert (project.root / "results").is_dir()
    assert (project.root / "README.md").exists()


def test_spec_round_trips(tmp_path):
    project = Project.create(tmp_path)
    project.write_spec("# T\n\n{{a.b:.2f}}\n")
    assert project.read_spec() == "# T\n\n{{a.b:.2f}}\n"


def test_entries_round_trip(tmp_path):
    project = Project.create(tmp_path)
    project.write_entries({"auc": __import__("claimforge.manifest", fromlist=["Entry"]).Entry(0.9, "r.csv:auc")})
    entries = project.read_entries()
    assert entries["auc"].value == 0.9
    assert entries["auc"].source == "r.csv:auc"


def test_empty_manifest_is_a_reported_problem(tmp_path):
    project = Project.create(tmp_path)
    problems = project.validate()
    assert any("manifest.json has no numbers" in p for p in problems)


def test_missing_source_file_is_a_reported_problem(tmp_path):
    project = Project.create(tmp_path)
    from claimforge.manifest import Entry
    project.write_entries({"auc": Entry(0.9, "experiment.csv:auc_random")})
    problems = project.validate()
    assert any("experiment.csv" in p for p in problems)

    (project.results / "experiment.csv").write_text("auc_random\n0.9\n", encoding="utf-8")
    assert not any("experiment.csv" in p for p in project.validate())


def test_a_valid_project_has_no_problems(tmp_path):
    project = Project.create(tmp_path)
    from claimforge.manifest import Entry
    (project.results / "experiment.csv").write_text("auc_random\n0.9\n", encoding="utf-8")
    project.write_entries({"experiment.auc_random": Entry(0.9, "experiment.csv:auc_random")})
    project.write_spec("# T\n\nAUC {{experiment.auc_random:.3f}}.\n")
    assert project.validate() == []
