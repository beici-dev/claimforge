# SPDX-License-Identifier: AGPL-3.0-or-later
"""forge: the research pipeline with claimforge as its exit gate.

The process is a 25-stage plan in nine groups, in the shape AutoPaperBot (MIT) describes: define,
find, synthesise, design, run, analyse, write, package, review. The gate is claimforge: a stage
cannot be marked done while the manuscript contains a decimal that no result file supports.

Nothing here calls a model. The agent does the work; this module decides whether a stage may close.
"""
from __future__ import annotations

import datetime
import json
import pathlib

from .audit import audit_numbers, load_allowlist
from .claims import audit_claims
from .manifest import Entry, load, scan

STAGES: list[tuple[str, str, list[tuple[str, bool]]]] = [
    ("A", "研究定义", [("TOPIC_INIT", False), ("PROBLEM_DECOMPOSE", False)]),
    ("B", "文献发现", [("SEARCH_STRATEGY", False), ("LITERATURE_COLLECT", False),
                    ("LITERATURE_SCREEN", False), ("KNOWLEDGE_EXTRACT", False)]),
    ("C", "知识综合", [("SYNTHESIS", False), ("HYPOTHESIS_GEN", False),
                    ("THEORETICAL_BOUNDS", False)]),
    ("D", "实验设计", [("EXPERIMENT_DESIGN", False), ("CODE_GENERATION", False),
                    ("RESOURCE_PLANNING", False)]),
    ("E", "实验执行", [("EXPERIMENT_RUN", False), ("ITERATIVE_REFINE", False)]),
    ("F", "分析与决策", [("RESULT_ANALYSIS", False), ("RESEARCH_DECISION", False)]),
    ("G", "论文撰写", [("PAPER_OUTLINE", True), ("PAPER_DRAFT", True),
                    ("PEER_REVIEW", True), ("PAPER_REVISION", True)]),
    ("H", "稿件", [("QUALITY_GATE", True), ("KNOWLEDGE_ARCHIVE", True),
                 ("EXPORT_PUBLISH", True), ("CITATION_VERIFY", True)]),
    ("I", "审核迭代", [("THIRD_PARTY_REVIEW", True), ("REBUTTAL", True)]),
]

GATED = {stage for _, _, group in STAGES for stage, gate in group if gate}

PIPELINE = """# 研究流水线（流程在内，闸门在外）

九个阶段组、二十六个阶段，形状取自 AutoPaperBot（MIT），闸门由 claimforge 提供。

| 组 | 阶段 | 是否过闸 |
|---|---|---|
{rows}

**过闸**：PAPER_OUTLINE 之后的阶段，必须先用 `claimforge forge check .` 得到 PASS 或 WARN，
才能 `claimforge forge stage . <阶段名>`。REJECT 时脚本拒绝推进——数字没有出处，阶段就没有完成。

## 目录

- `results/` 实验结果（`claimforge scan results -o manifest.json` 的来源）
- `paper/` 稿件（`main.tex` 或 `spec.md`，由 `check` 定位）
- `plans/` 每个阶段的计划与决定
- `docs/` 文献与构想
- `pipeline/verdict.json` 最近一次闸门结果

## 命令

    claimforge forge check .
    claimforge forge stage . TOPIC_INIT
    claimforge forge status .
"""


def stage_names() -> list[str]:
    return [name for _, _, group in STAGES for name, _ in group]


def _state_path(root: pathlib.Path) -> pathlib.Path:
    return root / "pipeline" / "state.json"


def _verdict_path(root: pathlib.Path) -> pathlib.Path:
    return root / "pipeline" / "verdict.json"


def _read(path: pathlib.Path, default: dict) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def manuscript_path(root: pathlib.Path) -> pathlib.Path | None:
    for candidate in (root / "paper" / "main.tex", root / "paper" / "mypaper" / "main.tex",
                      root / "spec.md"):
        if candidate.exists():
            return candidate
    return None


def init_project(root: str | pathlib.Path) -> pathlib.Path:
    folder = pathlib.Path(root)
    for name in ("plans", "results", "docs", "paper", "pipeline"):
        (folder / name).mkdir(parents=True, exist_ok=True)
    if not (folder / "manifest.json").exists():
        (folder / "manifest.json").write_text("{}\n", encoding="utf-8")
    if not (folder / "allowlist.txt").exists():
        (folder / "allowlist.txt").write_text(
            "# 正文中推导出来的数字，每行一个，理由写在 # 后面\n", encoding="utf-8")
    if not (folder / "spec.md").exists():
        (folder / "spec.md").write_text(
            "# 未命名论文\n\n> 每个数字都是槽位，绑定到 manifest 里的一条记录。\n\n## 摘要\n\n"
            "写下主张，数字放进槽位：{{results.auc:.3f}}。\n", encoding="utf-8")
    rows = []
    for group, title, stages in STAGES:
        rows.append(f"| {group} | {title} | " + "、".join(
            f"{name}{'（过闸）' if gate else ''}" for name, gate in stages) + " |")
    pipeline = folder / "PIPELINE.md"
    if not pipeline.exists():
        pipeline.write_text(PIPELINE.format(rows="\n".join(rows)), encoding="utf-8")
    state = _state_path(folder)
    if not state.exists():
        state.write_text(json.dumps({"done": [], "last_check": None}, indent=2) + "\n",
                         encoding="utf-8")
    return folder


def _entries(root: pathlib.Path, key: str | None) -> dict[str, Entry]:
    manifest = root / "manifest.json"
    try:
        if manifest.exists() and manifest.read_text(encoding="utf-8").strip() not in ("", "{}"):
            return load(manifest)
    except ValueError:
        pass
    results = root / "results"
    if not results.exists():
        raise ValueError("既没有 manifest.json，也没有 results/ 可供扫描")
    entries = scan(results, key=key)
    manifest.write_text(json.dumps(
        {name: {"value": e.value, "source": e.source} for name, e in entries.items()},
        indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return entries


def check(root: str | pathlib.Path, key: str | None = None) -> dict:
    folder = pathlib.Path(root)
    manuscript = manuscript_path(folder)
    if manuscript is None:
        raise ValueError("找不到稿件：paper/main.tex 或 spec.md")
    entries = _entries(folder, key)
    text = manuscript.read_text(encoding="utf-8", errors="replace")
    allowlist = folder / "allowlist.txt"
    number_issues, checked = audit_numbers(
        text, entries, load_allowlist(str(allowlist) if allowlist.exists() else None))
    claim_issues, claim_checks = audit_claims(text)
    issues = number_issues + claim_issues
    verdict = "REJECT" if any(i.severity == "REJECT" for i in issues) else (
        "WARN" if issues else "PASS")
    record = {
        "verdict": verdict,
        "manuscript": str(manuscript.relative_to(folder)),
        "numbers": {"checked": checked, "unexplained": len(number_issues)},
        "claims": {"checks": claim_checks, "triggered": len(claim_issues)},
        "issues": [{"rule": i.rule, "severity": i.severity, "line": i.line, "detail": i.detail}
                   for i in issues],
        "at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    _verdict_path(folder).write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n",
                                     encoding="utf-8")
    state = _read(_state_path(folder), {"done": [], "last_check": None})
    state["last_check"] = verdict
    _state_path(folder).write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    return record


class ForgeError(RuntimeError):
    pass


def advance(root: str | pathlib.Path, stage: str) -> dict:
    folder = pathlib.Path(root)
    known = stage_names()
    if stage not in known:
        raise ForgeError(f"未知阶段 {stage}；可用：{', '.join(known)}")
    state = _read(_state_path(folder), {"done": [], "last_check": None})
    if stage in GATED:
        last = state.get("last_check")
        if last != "PASS" and last != "WARN":
            raise ForgeError(
                f"{stage} 需要先过闸：运行 `claimforge forge check .` 并得到 PASS 或 WARN"
                f"（当前：{last or '未检查'}）")
    if stage not in state["done"]:
        state["done"].append(stage)
    state["updated"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    _state_path(folder).write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    return state


def status(root: str | pathlib.Path) -> dict:
    folder = pathlib.Path(root)
    state = _read(_state_path(folder), {"done": [], "last_check": None})
    done = set(state.get("done", []))
    remaining = [s for s in stage_names() if s not in done]
    return {"done": sorted(done), "next": remaining[0] if remaining else None,
            "remaining": len(remaining), "last_check": state.get("last_check")}
