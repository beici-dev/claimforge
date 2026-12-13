# SPDX-License-Identifier: Apache-2.0
"""A project on disk: spec, manifest, allow-list, results, build output.

The window is a view over this; everything here is testable without a display.
"""
from __future__ import annotations

import json
import pathlib
from dataclasses import dataclass

from .manifest import Entry, as_json, load, scan

DEMO_CSV = """auc_random,auc_blocked,block_degrees,n
0.917,0.877,1.0,65008
"""

DEMO_SPEC = """# 示例论文：三种留出

> 由 claimforge 生成的示例项目。每个数字都来自 results/experiment.csv。

## 摘要

在 {{experiment.n}} 个样本上，随机交叉验证的 AUC 为 {{experiment.auc_random:.3f}}；
按 {{experiment.block_degrees:.1f}} 度分块后的 AUC 为 {{experiment.auc_blocked:.3f}}。

## 方法

一个模型，三种评估。分块分数是头条，随机分数放在旁边，让读者看出划分方式值多少。
"""

SPEC_TEMPLATE = """# 未命名论文

> 每个数字都是槽位，绑定到 manifest 里的一条记录。

## 摘要

写下主张，数字放进槽位：{{results.auc:.3f}}。
"""

PROJECT_README = """# claimforge 项目

- `spec.md` —— 论文正文。数字写成槽位：`{{name}}` 或 `{{name:.3f}}`。
- `manifest.json` —— 数字的唯一来源；每条记录写明它出自哪个文件。
- `allowlist.txt` —— 正文中推导出来的数字，每行一个，`#` 后写理由。
- `results/` —— CSV 或 JSON 结果文件；「扫描结果」据此生成清单条目。
- `build/` —— 产物：`paper.md`、`paper.docx`、`paper.audit.json`。

用工作台构建，或命令行：

    claimforge build spec.md -m manifest.json -o build --allowlist allowlist.txt
"""


@dataclass
class Project:
    root: pathlib.Path

    def __post_init__(self) -> None:
        self.root = pathlib.Path(self.root)

    # -- paths ---------------------------------------------------------

    @property
    def spec(self) -> pathlib.Path:
        return self.root / "spec.md"

    @property
    def manifest(self) -> pathlib.Path:
        return self.root / "manifest.json"

    @property
    def allowlist(self) -> pathlib.Path:
        return self.root / "allowlist.txt"

    @property
    def results(self) -> pathlib.Path:
        return self.root / "results"

    @property
    def build_dir(self) -> pathlib.Path:
        return self.root / "build"

    @property
    def autosave(self) -> pathlib.Path:
        return self.root / "spec.autosave.md"

    @classmethod
    def create_demo(cls, root: str | pathlib.Path) -> "Project":
        project = cls.create(root)
        (project.results / "experiment.csv").write_text(DEMO_CSV, encoding="utf-8")
        project.write_entries(scan(project.results))
        project.write_spec(DEMO_SPEC)
        return project

    # -- lifecycle -----------------------------------------------------

    @classmethod
    def create(cls, root: str | pathlib.Path) -> "Project":
        project = cls(pathlib.Path(root))
        project.root.mkdir(parents=True, exist_ok=True)
        project.results.mkdir(exist_ok=True)
        if not project.spec.exists():
            project.spec.write_text(SPEC_TEMPLATE, encoding="utf-8")
        if not project.manifest.exists():
            project.manifest.write_text("{}\n", encoding="utf-8")
        if not project.allowlist.exists():
            project.allowlist.write_text("# derived numbers, one per line, reason after #\n",
                                         encoding="utf-8")
        readme = project.root / "README.md"
        if not readme.exists():
            readme.write_text(PROJECT_README, encoding="utf-8")
        return project

    # -- files ---------------------------------------------------------

    def read_spec(self) -> str:
        return self.spec.read_text(encoding="utf-8") if self.spec.exists() else ""

    def write_spec(self, text: str) -> None:
        self.spec.write_text(text, encoding="utf-8")

    def read_entries(self) -> dict[str, Entry]:
        if not self.manifest.exists():
            return {}
        text = self.manifest.read_text(encoding="utf-8").strip()
        if not text:
            return {}
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"manifest.json is not valid JSON: {exc}") from exc
        if not isinstance(data, dict) or not data:
            return {}
        return load(self.manifest)

    def write_entries(self, entries: dict[str, Entry]) -> None:
        self.manifest.write_text(as_json(entries), encoding="utf-8")

    def read_allowlist(self) -> str:
        return self.allowlist.read_text(encoding="utf-8") if self.allowlist.exists() else ""

    def write_allowlist(self, text: str) -> None:
        self.allowlist.write_text(text, encoding="utf-8")

    # -- checks --------------------------------------------------------

    def validate(self) -> list[str]:
        """Problems a person can fix, in the order they should be fixed."""
        problems: list[str] = []
        if not self.spec.exists():
            problems.append("spec.md is missing")
        elif not self.read_spec().strip():
            problems.append("spec.md is empty")
        try:
            entries = self.read_entries()
        except ValueError as exc:
            problems.append(str(exc))
            entries = {}
        if not entries:
            problems.append("manifest.json has no numbers; add entries or scan results/")
        for name, entry in entries.items():
            if ":" not in entry.source:
                continue
            filename = entry.source.split(":", 1)[0]
            if not filename.endswith((".csv", ".json")):
                continue
            if not any(self.results.rglob(filename)):
                problems.append(f"{name}: source file {filename} is not under results/")
        return problems
