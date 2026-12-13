# SPDX-License-Identifier: Apache-2.0
"""设置与示例项目，测试不依赖窗口。"""
from __future__ import annotations

import pathlib

from claimforge.project import Project
from claimforge.settings import MAX_RECENT, Settings


def test_settings_round_trip(tmp_path):
    path = tmp_path / "settings.json"
    settings = Settings(font_size=13, autosave_seconds=10)
    settings.add_recent(tmp_path / "a")
    settings.save(path)

    loaded = Settings.load(path)
    assert loaded.font_size == 13
    assert loaded.autosave_seconds == 10
    assert loaded.recent == [str(tmp_path / "a")]


def test_recent_is_deduplicated_and_capped(tmp_path):
    settings = Settings()
    for i in range(MAX_RECENT + 4):
        settings.add_recent(tmp_path / f"p{i}")
    settings.add_recent(tmp_path / "p0")
    assert settings.recent[0] == str(tmp_path / "p0")
    assert len(settings.recent) == MAX_RECENT
    assert len(set(settings.recent)) == MAX_RECENT


def test_missing_settings_file_is_defaults(tmp_path):
    loaded = Settings.load(tmp_path / "nope.json")
    assert loaded.font_size == 11
    assert loaded.recent == []


def test_demo_project_is_valid_and_buildable(tmp_path):
    project = Project.create_demo(tmp_path / "demo")
    assert project.validate() == []
    assert "experiment.auc_blocked" in project.read_entries()
    assert (project.results / "experiment.csv").exists()
