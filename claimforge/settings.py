# SPDX-License-Identifier: Apache-2.0
"""用户设置：窗口、字号、自动保存、最近项目。全部是可测试的字典操作。"""
from __future__ import annotations

import json
import os
import pathlib
from dataclasses import asdict, dataclass, field

APP_DIR = pathlib.Path(os.environ.get("APPDATA", pathlib.Path.home())) / "claimforge-studio"
SETTINGS_FILE = APP_DIR / "settings.json"
LOG_FILE = APP_DIR / "studio.log"

MAX_RECENT = 8


@dataclass
class Settings:
    last_project: str | None = None
    recent: list[str] = field(default_factory=list)
    font_size: int = 11
    autosave_seconds: int = 30
    geometry: str | None = None
    first_run: str | None = None
    last_seen: str | None = None
    license_key: str | None = None

    def add_recent(self, path: str | pathlib.Path) -> None:
        value = str(pathlib.Path(path))
        self.recent = [p for p in self.recent if pathlib.Path(p) != pathlib.Path(value)]
        self.recent.insert(0, value)
        del self.recent[MAX_RECENT:]

    def forget(self, path: str | pathlib.Path) -> None:
        value = pathlib.Path(path)
        self.recent = [p for p in self.recent if pathlib.Path(p) != value]
        if self.last_project and pathlib.Path(self.last_project) == value:
            self.last_project = None

    @classmethod
    def load(cls, path: str | pathlib.Path | None = None) -> "Settings":
        target = pathlib.Path(path or SETTINGS_FILE)
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        if not isinstance(data, dict):
            return cls()
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in data.items() if k in known})

    def save(self, path: str | pathlib.Path | None = None) -> None:
        target = pathlib.Path(path or SETTINGS_FILE)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")
