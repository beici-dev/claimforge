# SPDX-License-Identifier: Apache-2.0
"""claimforge studio：论文工作台（桌面客户端）。

一个窗口覆盖整条链路：改正文、管数字、构建、看判决、预览论文、跑自检。
设置、最近项目、自动保存、日志都在这里；判定逻辑全部在 claimforge 包里。
"""
from __future__ import annotations

import datetime
import logging
import logging.handlers
import os
import pathlib
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from claimforge import __version__, manifest as manifest_module  # noqa: E402
from claimforge import licensing  # noqa: E402
from claimforge.adopt import AMBIGUOUS, MATCHED, UNMATCHED, analyze, rewrite, summary  # noqa: E402
from claimforge.audit import load_allowlist  # noqa: E402
from claimforge.build import build as build_paper  # noqa: E402
from claimforge.harness import run as run_harness  # noqa: E402
from claimforge.project import Project  # noqa: E402
from claimforge.settings import APP_DIR, LOG_FILE, Settings  # noqa: E402
from claimforge.slots import MissingSlots  # noqa: E402

APP_NAME = "claimforge 论文工作台"
LOG = logging.getLogger("claimforge.studio")

BG = "#101418"
PANEL = "#171d24"
FG = "#e6e6e6"
MUTED = "#9aa4af"
GREEN = "#2ea043"
RED = "#e5534b"
AMBER = "#d29922"

UI_FONT = ("Microsoft YaHei UI", 9)
UI_FONT_BOLD = ("Microsoft YaHei UI", 10, "bold")
MONO = "Consolas"

VERDICT_ZH = {"PASS": "通过", "WARN": "警告", "REJECT": "拒绝"}
STATUS_ZH = {"ok": "通过", "FAIL": "失败", "known miss": "已知漏检"}
GROUP_ZH = {"accept": "必须通过", "reject": "必须拦下", "warn": "必须警告",
            "known-miss": "已知漏检"}
RULE_ZH = {
    "unexplained_number": "数字无出处",
    "unpaired_random_score": "随机分数缺分块对照",
    "gap_without_block_size": "差距未写分块大小",
    "locatability_without_grid": "可定位性未说明网格",
    "symmetric_interval": "区间被写成 ±",
    "MissingSlots": "槽位缺失",
}
RULE_DETAIL_ZH = {
    "unexplained_number": "这个小数不在清单里，也没有列入允许清单",
    "unpaired_random_score": "报告了随机划分，但全文没有分块或分组分数，读者无法判断这是哪一种协议",
    "gap_without_block_size": "给出两个分数的差距，但没写分块大小（度或公里）",
    "locatability_without_grid": "引用了可定位性指数，但没说明它依赖的网格",
    "symmetric_interval": "有界分数用 ± 表示，应改写为 [下界, 上界]",
}
SEVERITY_ZH = {"REJECT": "拒绝", "WARN": "警告"}

_LOGGING_READY = False


def setup_logging() -> None:
    global _LOGGING_READY
    if _LOGGING_READY:
        return
    try:
        APP_DIR.mkdir(parents=True, exist_ok=True)
        handler = logging.handlers.RotatingFileHandler(
            LOG_FILE, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        LOG.addHandler(handler)
        LOG.setLevel(logging.INFO)
    except OSError:
        pass
    _LOGGING_READY = True


class Studio:
    def __init__(self, root: tk.Tk, project: Project | None = None) -> None:
        setup_logging()
        self.root = root
        self.project: Project | None = None
        self.entries: dict = {}
        self.dirty = False
        self.last_build: dict | None = None
        self.settings = Settings.load()
        self.license = licensing.state(self.settings)
        try:
            self.settings.save()
        except OSError:
            pass

        root.title(APP_NAME)
        root.geometry(self.settings.geometry or "1280x780")
        root.minsize(980, 620)
        root.configure(bg=BG)

        self._build_menu()
        self._build_toolbar()
        self._build_body()
        self._build_status()

        root.protocol("WM_DELETE_WINDOW", self._on_close)
        root.bind("<Control-s>", lambda _e: self.save_spec())
        root.bind("<Control-b>", lambda _e: self.build())
        root.bind("<Control-o>", lambda _e: self.choose_project())
        root.bind("<Control-n>", lambda _e: self.new_project())
        root.bind("<F1>", lambda _e: self.show_help())
        root.bind("<Control-plus>", lambda _e: self.change_font(+1))
        root.bind("<Control-equal>", lambda _e: self.change_font(+1))
        root.bind("<Control-minus>", lambda _e: self.change_font(-1))

        self._schedule_autosave()

        if project is not None:
            self.open_project(project)
        else:
            last = self.settings.last_project
            if last and pathlib.Path(last, "spec.md").exists():
                self.open_project(Project(last))
            else:
                self._set_empty_state()
        self._refresh_recent()

    # -- 菜单 ----------------------------------------------------------

    def _build_menu(self) -> None:
        menu = tk.Menu(self.root)
        self.file_menu = tk.Menu(menu, tearoff=0)
        self.file_menu.add_command(label="新建项目…", accelerator="Ctrl+N", command=self.new_project)
        self.file_menu.add_command(label="新建示例项目…", command=self.new_demo)
        self.file_menu.add_command(label="打开项目…", accelerator="Ctrl+O", command=self.choose_project)
        self.file_menu.add_command(label="导入草稿…", command=self.import_draft)
        self.recent_menu = tk.Menu(self.file_menu, tearoff=0)
        self.file_menu.add_cascade(label="最近项目", menu=self.recent_menu)
        self.file_menu.add_separator()
        self.file_menu.add_command(label="保存正文", accelerator="Ctrl+S", command=self.save_spec)
        self.file_menu.add_command(label="打开输出目录", command=self.open_output)
        self.file_menu.add_command(label="打开 paper.docx", command=self.open_docx)
        self.file_menu.add_separator()
        self.file_menu.add_command(label="打开日志", command=self.open_log)
        self.file_menu.add_separator()
        self.file_menu.add_command(label="退出", command=self._on_close)
        menu.add_cascade(label="文件", menu=self.file_menu)

        build_menu = tk.Menu(menu, tearoff=0)
        build_menu.add_command(label="构建论文", accelerator="Ctrl+B", command=self.build)
        build_menu.add_command(label="运行自检", command=self.run_harness)
        menu.add_cascade(label="构建", menu=build_menu)

        view_menu = tk.Menu(menu, tearoff=0)
        view_menu.add_command(label="增大字号  Ctrl++", command=lambda: self.change_font(+1))
        view_menu.add_command(label="减小字号  Ctrl+-", command=lambda: self.change_font(-1))
        view_menu.add_command(label="恢复默认字号", command=lambda: self.change_font(0))
        menu.add_cascade(label="视图", menu=view_menu)

        help_menu = tk.Menu(menu, tearoff=0)
        help_menu.add_command(label="快捷键", accelerator="F1", command=self.show_help)
        help_menu.add_command(label="激活许可证…", command=self.activate_license)
        help_menu.add_command(label="检查更新…", command=self.check_updates)
        help_menu.add_command(label="关于", command=self._about)
        menu.add_cascade(label="帮助", menu=help_menu)
        self.root.config(menu=menu)

    def _refresh_recent(self) -> None:
        self.recent_menu.delete(0, "end")
        existing = [p for p in self.settings.recent if pathlib.Path(p, "spec.md").exists()]
        if not existing:
            self.recent_menu.add_command(label="（无）", state="disabled")
            return
        for path in existing:
            self.recent_menu.add_command(
                label=path, command=lambda p=path: self.open_project(Project(p)))
        self.recent_menu.add_separator()
        self.recent_menu.add_command(label="清除记录", command=self.clear_recent)
    def clear_recent(self) -> None:
        self.settings.recent = []
        self.settings.save()
        self._refresh_recent()

    # -- 工具栏与主体 --------------------------------------------------

    def _build_toolbar(self) -> None:
        bar = tk.Frame(self.root, bg=BG)
        bar.pack(fill="x", padx=14, pady=(12, 4))
        for label, command in (("新建", self.new_project), ("打开", self.choose_project),
                               ("保存", self.save_spec)):
            tk.Button(bar, text=label, command=command, font=UI_FONT).pack(side="left", padx=(0, 6))
        tk.Frame(bar, bg=BG, width=12).pack(side="left")
        self.build_button = tk.Button(bar, text="构建论文", command=self.build,
                                      font=UI_FONT_BOLD, padx=14)
        self.build_button.pack(side="left")
        self.harness_button = tk.Button(bar, text="运行自检", command=self.run_harness,
                                        font=UI_FONT, padx=10)
        self.harness_button.pack(side="left", padx=8)
        self.verdict = tk.Label(bar, text="尚未构建", bg=BG, fg=MUTED, font=UI_FONT)
        self.verdict.pack(side="right")

        self.license_label = tk.Label(self.root, text="", bg=BG, fg=MUTED, anchor="w",
                                      font=("Microsoft YaHei UI", 8))
        self.license_label.pack(fill="x", padx=14)
        self._refresh_license()

    def _build_body(self) -> None:
        body = tk.PanedWindow(self.root, orient="horizontal", bg=BG, sashwidth=6)
        body.pack(fill="both", expand=True, padx=14, pady=6)

        left = tk.Frame(body, bg=PANEL)
        self.project_label = tk.Label(left, text="未打开项目", bg=PANEL, fg=FG,
                                      font=UI_FONT_BOLD, anchor="w", justify="left",
                                      wraplength=320)
        self.project_label.pack(fill="x", padx=10, pady=(10, 6))

        tk.Label(left, text="数字", bg=PANEL, fg=MUTED,
                 font=UI_FONT_BOLD, anchor="w").pack(fill="x", padx=10)
        table_frame = tk.Frame(left, bg=PANEL)
        table_frame.pack(fill="both", expand=True, padx=8, pady=4)
        self.numbers = ttk.Treeview(table_frame, columns=("value", "source"),
                                    show="tree headings", height=14)
        self.numbers.heading("#0", text="槽位")
        self.numbers.column("#0", width=150, anchor="w")
        self.numbers.heading("value", text="数值")
        self.numbers.column("value", width=70, anchor="e")
        self.numbers.heading("source", text="出处")
        self.numbers.column("source", width=120, anchor="w")
        self.numbers.pack(fill="both", expand=True)

        buttons = tk.Frame(left, bg=PANEL)
        buttons.pack(fill="x", padx=8, pady=(0, 10))
        for label, command in (("新增", self.add_entry), ("编辑", self.edit_entry),
                               ("删除", self.remove_entry), ("扫描结果…", self.scan_results)):
            tk.Button(buttons, text=label, command=command,
                      font=("Microsoft YaHei UI", 8)).pack(side="left", padx=(0, 4))

        body.add(left, minsize=340, width=360)

        right = tk.Frame(body, bg=PANEL)
        self.tabs = ttk.Notebook(right)
        self.tabs.pack(fill="both", expand=True)

        editor_font = (MONO, self.settings.font_size)
        self.editor = tk.Text(self.tabs, wrap="word", undo=True, bg=PANEL, fg=FG,
                              insertbackground=FG, font=editor_font, padx=12, pady=10,
                              borderwidth=0)
        self.editor.bind("<<Modified>>", self._on_modified)
        self.tabs.add(self.editor, text="正文")

        self.preview = tk.Text(self.tabs, wrap="word", bg=PANEL, fg=FG, font=editor_font,
                               padx=12, pady=10, borderwidth=0, state="disabled")
        self.tabs.add(self.preview, text="预览")

        self.issues = tk.Text(self.tabs, wrap="word", bg=PANEL, fg=FG, font=editor_font,
                              padx=12, pady=10, borderwidth=0, state="disabled")
        self.tabs.add(self.issues, text="问题")

        harness = tk.Frame(self.tabs, bg=PANEL)
        self.harness_summary = tk.Label(harness, text="尚未运行", bg=PANEL, fg=MUTED,
                                        font=UI_FONT, anchor="w")
        self.harness_summary.pack(fill="x", padx=10, pady=6)
        self.harness_tree = ttk.Treeview(harness, columns=("group", "expected", "actual", "status"),
                                         show="tree headings", height=20)
        self.harness_tree.heading("#0", text="案例")
        self.harness_tree.column("#0", width=300, anchor="w")
        for column, label, width in (("group", "分组", 90), ("expected", "期望", 100),
                                     ("actual", "实际", 100), ("status", "状态", 100)):
            self.harness_tree.heading(column, text=label)
            self.harness_tree.column(column, width=width, anchor="w")
        self.harness_tree.tag_configure("ok", foreground=GREEN)
        self.harness_tree.tag_configure("FAIL", foreground=RED)
        self.harness_tree.tag_configure("known miss", foreground=AMBER)
        self.harness_tree.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.tabs.add(harness, text="自检")

        body.add(right, minsize=620)

    def _build_status(self) -> None:
        self.status = tk.Label(self.root, text="", bg=BG, fg=MUTED, anchor="w", font=UI_FONT)
        self.status.pack(fill="x", padx=14, pady=(0, 8))

    # -- 字号与窗口 ----------------------------------------------------

    def change_font(self, delta: int) -> None:
        size = 11 if delta == 0 else max(8, min(22, self.settings.font_size + delta))
        self.settings.font_size = size
        font = (MONO, size)
        for widget in (self.editor, self.preview, self.issues):
            widget.configure(font=font)
        self.settings.save()
        self.set_status(f"字号 {size}")

    # -- 自动保存 ------------------------------------------------------

    def _schedule_autosave(self) -> None:
        seconds = max(5, int(self.settings.autosave_seconds))
        self.root.after(seconds * 1000, self._autosave_tick)

    def _autosave_tick(self) -> None:
        if self.project and self.dirty:
            try:
                self.project.autosave.write_text(self.editor.get("1.0", "end-1c"), encoding="utf-8")
                LOG.info("autosave %s", self.project.autosave)
                self.set_status("已自动保存草稿")
            except OSError:
                LOG.exception("autosave failed")
        self._schedule_autosave()

    # -- 项目 ----------------------------------------------------------

    def _set_empty_state(self) -> None:
        self.project = None
        self.project_label.config(text="未打开项目。\n请用「文件 → 新建项目…」")
        self.editor.config(state="normal")
        self.editor.delete("1.0", "end")
        self.editor.insert("end", "先新建或打开一个项目。\n")
        self.editor.config(state="disabled")
        self.build_button.config(state="disabled")
        self.verdict.config(text="无项目", fg=MUTED)
        self.status.config(text="")

    def new_project(self) -> None:
        folder = filedialog.askdirectory(title="选择一个空文件夹存放论文项目")
        if not folder:
            return
        root = pathlib.Path(folder)
        if any(root.iterdir()) and not messagebox.askyesno(
                "文件夹非空", "这个文件夹里已有文件，仍要在这里创建项目吗？"):
            return
        self.open_project(Project.create(root))

    def new_demo(self) -> None:
        folder = filedialog.askdirectory(title="选择文件夹存放示例项目")
        if folder:
            self.open_project(Project.create_demo(pathlib.Path(folder) / "示例论文"))

    def choose_project(self) -> None:
        folder = filedialog.askdirectory(title="打开 claimforge 项目")
        if folder:
            self.open_project(Project(folder))

    def import_draft(self) -> None:
        """把任意生成器写出的草稿接进来：能替换的替换成槽位，不能的点名。"""
        if not self.project:
            messagebox.showinfo("导入草稿", "先打开一个项目。")
            return
        source = filedialog.askopenfilename(
            title="选择草稿（markdown）", filetypes=[("Markdown", "*.md"), ("所有文件", "*.*")])
        if not source:
            return
        if not self.entries:
            messagebox.showinfo("导入草稿", "清单还是空的：先扫描结果目录或手工添加数字。")
            return
        draft = pathlib.Path(source).read_text(encoding="utf-8")
        findings = analyze(draft, self.entries, load_allowlist(str(self.project.allowlist)))
        counts = summary(findings)

        lines = []
        for finding in findings:
            if finding.kind == MATCHED:
                spec = f".{finding.places}{'%' if finding.form == 'percent' else 'f'}"
                lines.append(f"第 {finding.line} 行  {finding.token} → {{{{{finding.slot}:{spec}}}}}")
            elif finding.kind == AMBIGUOUS:
                lines.append(f"第 {finding.line} 行  {finding.token} 有歧义：{finding.reason}")
            elif finding.kind == UNMATCHED:
                lines.append(f"第 {finding.line} 行  {finding.token} 清单里没有")
        lines.append("")
        lines.append(f"可替换 {counts[MATCHED]} · 有歧义 {counts[AMBIGUOUS]} · 无出处 {counts[UNMATCHED]}")
        self.issues_set("\n".join(lines))
        self.tabs.select(2)

        if counts[MATCHED] == 0:
            messagebox.showinfo("导入草稿", "没有可以自动替换的数字，报告已写到「问题」页。")
            return
        if messagebox.askyesno(
                "导入草稿", f"把 {counts[MATCHED]} 个数字替换成槽位并保存为 spec.md？\n"
                            f"其余 {counts[UNMATCHED] + counts[AMBIGUOUS]} 个会保持原样等待处理。"):
            rewritten = rewrite(draft, findings)
            self.project.write_spec(rewritten)
            self.editor.config(state="normal")
            self.editor.delete("1.0", "end")
            self.editor.insert("end", rewritten)
            self.editor.edit_modified(False)
            self.dirty = False
            self.set_status(f"已导入草稿：替换 {counts[MATCHED]} 个数字")

    def open_project(self, project: Project) -> None:
        self.project = project
        self.settings.last_project = str(project.root)
        self.settings.add_recent(project.root)
        self.settings.save()
        self._refresh_recent()

        self.project_label.config(text=str(project.root))
        text = project.read_spec()
        draft = project.autosave
        if draft.exists() and project.spec.exists() and draft.stat().st_mtime > project.spec.stat().st_mtime:
            if messagebox.askyesno("恢复草稿", "发现比正文更新的自动保存草稿，要恢复吗？"):
                text = draft.read_text(encoding="utf-8")
                self.dirty = True
        self.editor.config(state="normal")
        self.editor.delete("1.0", "end")
        self.editor.insert("end", text)
        self.editor.edit_modified(False)
        try:
            self.entries = project.read_entries()
        except ValueError as exc:
            self.entries = {}
            messagebox.showerror("清单文件", str(exc))
        self.refresh_numbers()
        self._refresh_license()
        self.verdict.config(text="就绪", fg=MUTED)
        self.preview_set("")
        self.issues_set("")
        self.set_status(f"已打开 {project.root}")
        LOG.info("open project %s", project.root)

    def save_spec(self) -> None:
        if not self.project:
            return
        self.project.write_spec(self.editor.get("1.0", "end-1c"))
        self.dirty = False
        self.editor.edit_modified(False)
        if self.project.autosave.exists():
            try:
                self.project.autosave.unlink()
            except OSError:
                pass
        self.set_status("正文已保存")

    def _on_modified(self, _event=None) -> None:
        if self.editor.edit_modified():
            self.dirty = True
            self.set_status("有未保存的修改")
            self.editor.edit_modified(False)

    def _save_if_dirty(self) -> None:
        if self.dirty:
            self.save_spec()

    # -- 数字 ----------------------------------------------------------

    def refresh_numbers(self) -> None:
        self.numbers.delete(*self.numbers.get_children())
        for name in sorted(self.entries):
            entry = self.entries[name]
            self.numbers.insert("", "end", iid=name, text=name,
                                values=(f"{entry.value:g}", entry.source))

    def _selected_slot(self) -> str | None:
        selection = self.numbers.selection()
        return selection[0] if selection else None

    def add_entry(self) -> None:
        if not self.project:
            return
        result = self._entry_dialog("新增数字")
        if result:
            name, value, source = result
            self.entries[name] = manifest_module.Entry(value, source)
            self._persist_entries()

    def edit_entry(self) -> None:
        name = self._selected_slot()
        if not name:
            messagebox.showinfo("编辑", "请先选中一个槽位。")
            return
        entry = self.entries[name]
        result = self._entry_dialog("编辑数字", name, entry.value, entry.source)
        if result:
            new_name, value, source = result
            if new_name != name:
                del self.entries[name]
            self.entries[new_name] = manifest_module.Entry(value, source)
            self._persist_entries()

    def remove_entry(self) -> None:
        name = self._selected_slot()
        if not name:
            return
        if messagebox.askyesno("删除", f"删除 {name}？"):
            del self.entries[name]
            self._persist_entries()

    def scan_results(self) -> None:
        if not self.project:
            return
        folder = filedialog.askdirectory(title="扫描结果文件", initialdir=str(self.project.results))
        if not folder:
            return
        key = simpledialog.askstring(
            "扫描", "多行 CSV 用哪一列作为行名？（单行文件留空）", parent=self.root)
        try:
            found = manifest_module.scan(folder, key=key or None)
        except ValueError as exc:
            messagebox.showerror("扫描失败", str(exc))
            return
        collisions = [name for name in found if name in self.entries]
        if collisions and not messagebox.askyesno(
                "覆盖", f"已有 {len(collisions)} 个同名槽位，要覆盖吗？"):
            found = {k: v for k, v in found.items() if k not in self.entries}
        self.entries.update(found)
        self._persist_entries()
        self.set_status(f"从 {folder} 扫描到 {len(found)} 个槽位")

    def _persist_entries(self) -> None:
        self.project.write_entries(self.entries)
        self.refresh_numbers()

    def _entry_dialog(self, title: str, name: str = "", value: float = 0.0,
                      source: str = "") -> tuple[str, float, str] | None:
        dialog = tk.Toplevel(self.root)
        dialog.title(title)
        dialog.configure(bg=PANEL)
        dialog.transient(self.root)
        dialog.grab_set()

        fields = {}
        for row, (label, initial) in enumerate((("槽位名", name), ("数值", f"{value:g}"),
                                                ("出处", source))):
            tk.Label(dialog, text=label, bg=PANEL, fg=FG, anchor="w",
                     font=UI_FONT).grid(row=row, column=0, sticky="w", padx=10, pady=4)
            entry = tk.Entry(dialog, width=44, font=UI_FONT)
            entry.insert(0, initial)
            entry.grid(row=row, column=1, padx=10, pady=4)
            fields[label] = entry

        outcome: dict = {}

        def accept() -> None:
            try:
                parsed = float(fields["数值"].get())
            except ValueError:
                messagebox.showerror(title, "数值必须是数字", parent=dialog)
                return
            slot = fields["槽位名"].get().strip()
            if not slot:
                messagebox.showerror(title, "槽位名不能为空", parent=dialog)
                return
            outcome["result"] = (slot, parsed, fields["出处"].get().strip() or "inline")
            dialog.destroy()

        buttons = tk.Frame(dialog, bg=PANEL)
        buttons.grid(row=3, column=0, columnspan=2, pady=8)
        tk.Button(buttons, text="确定", command=accept, width=10,
                  font=UI_FONT).pack(side="left", padx=4)
        tk.Button(buttons, text="取消", command=dialog.destroy, width=10,
                  font=UI_FONT).pack(side="left")

        self.root.wait_window(dialog)
        return outcome.get("result")

    # -- 构建 ----------------------------------------------------------

    def build(self) -> None:
        if not self.project:
            return
        if self.license["state"] == "expired":
            messagebox.showwarning(
                "试用已结束",
                "构建功能在试用结束后停用。\n请通过「帮助 → 激活许可证…」输入许可证。")
            return
        self._save_if_dirty()
        self.build_button.config(state="disabled")
        self.verdict.config(text="正在构建…", fg=MUTED)
        LOG.info("build start %s", self.project.root)
        threading.Thread(target=self._build_worker, daemon=True).start()

    def _build_worker(self) -> None:
        project = self.project
        try:
            record = build_paper(project.spec, project.manifest, project.build_dir,
                                 allowlist=str(project.allowlist) if project.allowlist.exists() else None)
        except MissingSlots as exc:
            names = "、".join(exc.names)
            self.root.after(0, lambda: self._build_failed(f"正文里有清单中不存在的槽位：{names}"))
            return
        except Exception as exc:  # noqa: BLE001 - 直接展示给用户
            LOG.exception("build failed")
            self.root.after(0, lambda: self._build_failed(str(exc)))
            return
        preview_path = project.build_dir / "paper.md"
        if not preview_path.exists():
            preview_path = project.build_dir / "paper.rejected.md"
        preview = preview_path.read_text(encoding="utf-8") if preview_path.exists() else ""
        self.root.after(0, lambda: self._build_done(record, preview))

    def _build_failed(self, message: str) -> None:
        self.build_button.config(state="normal")
        self.verdict.config(text="构建失败", fg=RED)
        self.issues_set(message)
        self.tabs.select(2)
        messagebox.showerror("构建失败", message)

    def _build_done(self, record: dict, preview: str) -> None:
        self.last_build = record
        self.build_button.config(state="normal")
        verdict = record["verdict"]
        colour = {"PASS": GREEN, "WARN": AMBER, "REJECT": RED}[verdict]
        self.verdict.config(
            text=f"{VERDICT_ZH[verdict]} · 检查 {record['numbers']['checked']} 个数字，"
                 f"{record['numbers']['unexplained']} 个无出处", fg=colour)
        lines = []
        for issue in record["issues"]:
            rule = RULE_ZH.get(issue["rule"], issue["rule"])
            severity = SEVERITY_ZH.get(issue["severity"], issue["severity"])
            detail = RULE_DETAIL_ZH.get(issue["rule"], issue["detail"])
            lines.append(f"[{severity}] {rule}（第 {issue['line']} 行）\n    {detail}")
        if not lines:
            lines.append("没有触发任何规则。")
        lines.append("")
        lines.append("数字出处")
        for source in record["sources"]:
            lines.append(f"  {source}")
        self.issues_set("\n".join(lines))
        self.preview_set(preview)
        self.tabs.select(2 if verdict == "REJECT" else 1)
        self.set_status(f"构建于 {record['built']} · 生成器提交 {record['generator']['commit']}")
        LOG.info("build %s: %s", verdict, self.project.root)

    def open_output(self) -> None:
        if not self.project:
            return
        self.project.build_dir.mkdir(exist_ok=True)
        os.startfile(str(self.project.build_dir))

    def open_docx(self) -> None:
        if not self.project:
            return
        target = self.project.build_dir / "paper.docx"
        if target.exists():
            os.startfile(str(target))
        else:
            messagebox.showinfo("打开 docx", "还没有生成 paper.docx，先构建一次。")

    def open_log(self) -> None:
        setup_logging()
        if LOG_FILE.exists():
            os.startfile(str(LOG_FILE))
        else:
            messagebox.showinfo("日志", f"还没有日志：{LOG_FILE}")

    # -- 自检 ----------------------------------------------------------

    def run_harness(self) -> None:
        self.harness_button.config(state="disabled")
        self.harness_summary.config(text="正在运行…", fg=MUTED)
        threading.Thread(target=self._harness_worker, daemon=True).start()

    def _harness_worker(self) -> None:
        try:
            rows, summary = run_harness()
        except Exception as exc:  # noqa: BLE001
            LOG.exception("harness failed")
            self.root.after(0, lambda: messagebox.showerror("自检失败", str(exc)))
            self.root.after(0, lambda: self.harness_button.config(state="normal"))
            return
        self.root.after(0, lambda: self._harness_done(rows, summary))

    def _harness_done(self, rows: list[dict], summary: dict) -> None:
        self.harness_tree.delete(*self.harness_tree.get_children())
        for row in rows:
            actual = row["actual"].get("error") or row["actual"].get("verdict", "?")
            expected = row["expected"].get("error") or row["expected"].get("verdict", "?")
            self.harness_tree.insert(
                "", "end", text=row["name"],
                values=(GROUP_ZH.get(row["group"], row["group"]),
                        VERDICT_ZH.get(expected, expected),
                        VERDICT_ZH.get(actual, actual),
                        STATUS_ZH.get(row["status"], row["status"])),
                tags=(row["status"],))
        colour = GREEN if summary["verdict"] == "PASS" else RED
        self.harness_summary.config(
            text=(f"{VERDICT_ZH[summary['verdict']]} · 检出 {summary['detected']}/{summary['reject']}"
                  f" · 误杀 {summary['false_rejects']}/{summary['accept']}"
                  f" · 已知漏检 {summary['known_misses']}"), fg=colour)
        self.harness_button.config(state="normal")
        self.tabs.select(3)

    # -- 小工具 --------------------------------------------------------

    def preview_set(self, text: str) -> None:
        self.preview.config(state="normal")
        self.preview.delete("1.0", "end")
        self.preview.insert("end", text)
        self.preview.config(state="disabled")

    def issues_set(self, text: str) -> None:
        self.issues.config(state="normal")
        self.issues.delete("1.0", "end")
        self.issues.insert("end", text)
        self.issues.config(state="disabled")

    def set_status(self, text: str) -> None:
        self.status.config(text=f"{text}  ·  {datetime.datetime.now():%H:%M:%S}")

    # -- 更新 ----------------------------------------------------------

    def check_updates(self) -> None:
        self.set_status("正在检查更新…")
        threading.Thread(target=self._update_worker, daemon=True).start()

    def _update_worker(self) -> None:
        from claimforge.update import check
        result = check(__version__)
        self.root.after(0, lambda: self._update_done(result))

    def _update_done(self, result: dict) -> None:
        status = result.get("status")
        if status == "newer":
            if messagebox.askyesno(
                    "检查更新",
                    f"发现新版本 {result['latest']}（当前 {result['current']}）。\n打开下载页？"):
                import webbrowser
                webbrowser.open(result["url"])
        elif status == "current":
            messagebox.showinfo("检查更新", f"已是最新版本 {result['current']}。")
        elif status == "error":
            if messagebox.askyesno(
                    "检查更新",
                    f"无法连接更新服务：{result['message']}\n\n打开 releases 页面手动查看？"):
                import webbrowser
                webbrowser.open(result.get("url", "https://github.com/beici-dev/claimforge/releases"))
        else:
            messagebox.showinfo("检查更新", "无法确定版本。")
        self.set_status("更新检查完成")

    # -- 许可 ----------------------------------------------------------

    def _refresh_license(self) -> None:
        state = self.license
        if state["state"] == "licensed":
            text = f"已授权 · {state.get('tier', 'personal')}"
            if state.get("email"):
                text += f" · {state['email']}"
            colour, can_build = GREEN, True
        elif state["state"] == "trial":
            text = f"试用中 · 剩余 {state.get('days_left', 0)} 天"
            colour, can_build = AMBER, True
        else:
            text = "试用已结束 · 构建已停用（帮助 → 激活许可证…）"
            colour, can_build = RED, False
        if state.get("rollback"):
            text += " · 检测到系统时间回拨"
        if hasattr(self, "license_label"):
            self.license_label.config(text=text, fg=colour)
        if hasattr(self, "build_button"):
            self.build_button.config(state="normal" if can_build and self.project else "disabled")

    def activate_license(self) -> None:
        dialog = tk.Toplevel(self.root)
        dialog.title("激活许可证")
        dialog.configure(bg=PANEL)
        dialog.transient(self.root)
        dialog.grab_set()
        tk.Label(dialog, text="粘贴许可证串（CF1.…）：", bg=PANEL, fg=FG,
                 font=UI_FONT).pack(anchor="w", padx=12, pady=(12, 4))
        text = tk.Text(dialog, width=72, height=5, font=(MONO, 9), bg="#0d1117", fg=FG,
                       insertbackground=FG, wrap="char")
        text.pack(padx=12)
        outcome: dict = {}

        def accept() -> None:
            token = text.get("1.0", "end-1c").strip()
            info = licensing.verify(token)
            if not info:
                messagebox.showerror("激活许可证", "许可证无效或已损坏。", parent=dialog)
                return
            self.settings.license_key = token
            try:
                self.settings.save()
            except OSError as exc:
                messagebox.showerror("激活许可证", f"无法保存：{exc}", parent=dialog)
                return
            self.license = licensing.state(self.settings)
            outcome["ok"] = True
            dialog.destroy()

        buttons = tk.Frame(dialog, bg=PANEL)
        buttons.pack(pady=10)
        tk.Button(buttons, text="激活", command=accept, width=10,
                  font=UI_FONT).pack(side="left", padx=4)
        tk.Button(buttons, text="取消", command=dialog.destroy, width=10,
                  font=UI_FONT).pack(side="left")
        self.root.wait_window(dialog)
        if outcome.get("ok"):
            self._refresh_license()
            messagebox.showinfo("激活许可证", "已激活，感谢支持。")

    # -- 帮助 ----------------------------------------------------------

    def show_help(self) -> None:
        messagebox.showinfo(
            "快捷键",
            "Ctrl+N  新建项目\n"
            "Ctrl+O  打开项目\n"
            "Ctrl+S  保存正文\n"
            "Ctrl+B  构建论文\n"
            "Ctrl+ + / -  字号\n"
            "F1      本页\n\n"
            "正文里的数字写成槽位：{{名字}} 或 {{名字:.3f}}；\n"
            "数字只能来自左侧的清单，否则构建会拒绝出稿。")

    def _about(self) -> None:
        state = self.license
        if state["state"] == "licensed":
            licence = f"已授权（{state.get('tier', 'personal')}）"
        elif state["state"] == "trial":
            licence = f"试用，剩余 {state.get('days_left', 0)} 天"
        else:
            licence = "试用已结束"
        messagebox.showinfo(
            APP_NAME,
            f"{APP_NAME} {__version__}\n\n"
            "带闸门的论文编译器：每个小数都必须来自清单。\n"
            f"许可：{licence}\n"
            f"日志：{LOG_FILE}\n"
            f"设置：{APP_DIR}")

    def _on_close(self) -> None:
        if self.dirty:
            answer = messagebox.askyesnocancel("未保存的修改", "关闭前保存正文？")
            if answer is None:
                return
            if answer:
                self.save_spec()
        try:
            self.settings.geometry = self.root.geometry()
            self.settings.save()
        except OSError:
            pass
        LOG.info("close")
        self.root.destroy()


def main() -> int:
    try:
        root = tk.Tk()
        style = ttk.Style(root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("Treeview", background=PANEL, fieldbackground=PANEL,
                        foreground=FG, rowheight=24, borderwidth=0,
                        font=("Microsoft YaHei UI", 9))
        style.configure("Treeview.Heading", background="#222a33", foreground=FG,
                        font=("Microsoft YaHei UI", 9, "bold"))
        style.configure("TNotebook", background=BG, borderwidth=0)
        style.configure("TNotebook.Tab", padding=(16, 6), font=("Microsoft YaHei UI", 9))
        Studio(root)
        root.mainloop()
        return 0
    except Exception as exc:  # pythonw 没有控制台
        setup_logging()
        LOG.exception("studio crashed")
        log = APP_DIR / "studio-error.txt"
        try:
            log.write_text(f"{datetime.datetime.now()}\n{exc!r}\n", encoding="utf-8")
            messagebox.showerror(APP_NAME, f"{exc}\n\n详情见 {log}")
        except Exception:
            pass
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
