# SPDX-License-Identifier: AGPL-3.0-or-later
"""claimforge 论文工作台：面向科研作者的桌面客户端。

设计取向与 OpenCode 一致：近黑、无边框、一个主操作、命令面板（Ctrl+K）、底部状态行。
判决用作者能直接行动的话说——"可以提交" / "先别提交"，而不是 PASS/REJECT。
"""
from __future__ import annotations

import datetime
import logging
import logging.handlers
import os
import pathlib
import re
import subprocess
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

# OpenCode 风格的调色：近黑底、一档灰阶、一个强调色
BG = "#0d1117"
PANEL = "#11161d"
RAISED = "#1b232c"
BORDER = "#232a33"
FG = "#e6edf3"
MUTED = "#8b949e"
FAINT = "#6e7681"
ACCENT = "#58a6ff"
ACCENT_BG = "#1f6feb"
GREEN = "#3fb950"
AMBER = "#d29922"
RED = "#f85149"

UI = ("Microsoft YaHei UI", 9)
UI_SMALL = ("Microsoft YaHei UI", 8)
UI_BOLD = ("Microsoft YaHei UI", 9, "bold")
MONO = "Consolas"

VERDICT_ZH = {"PASS": "通过", "WARN": "警告", "REJECT": "拒绝"}
STATUS_ZH = {"ok": "通过", "FAIL": "失败", "known miss": "已知漏检"}
GROUP_ZH = {"accept": "必须通过", "reject": "必须拦下", "warn": "必须警告",
            "known-miss": "已知漏检"}
RULE_ZH = {
    "unexplained_number": "数字没有出处",
    "unpaired_random_score": "随机分数缺分块对照",
    "gap_without_block_size": "差距没写分块大小",
    "locatability_without_grid": "可定位性没说明网格",
    "symmetric_interval": "区间写成了 ±",
    "MissingSlots": "槽位缺失",
}
RULE_DETAIL_ZH = {
    "unexplained_number": "这个小数不在数字清单里，也没有列入允许清单",
    "unpaired_random_score": "报告了随机划分，但全文找不到分块或分组分数",
    "gap_without_block_size": "给了两个分数的差距，却没写分块大小（度或公里）",
    "locatability_without_grid": "引用了可定位性指数，但没说它依赖的网格",
    "symmetric_interval": "有界分数用了 ±，读者会当成对称区间；写成 [下界, 上界]",
}
SEVERITY_ZH = {"REJECT": "必须修", "WARN": "建议改"}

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
        root.geometry(self._initial_geometry())
        root.minsize(960, 600)
        root.configure(bg=BG)

        self._build_ui()
        self._bind_keys()

        if project is not None:
            self.open_project(project)
        else:
            last = self.settings.last_project
            if last and pathlib.Path(last, "spec.md").exists():
                self.open_project(Project(last))
            else:
                self._welcome()

    # -- 布局 ----------------------------------------------------------

    def _initial_geometry(self) -> str:
        import re
        screen_w, screen_h = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        max_w, max_h = screen_w - 80, screen_h - 140
        stored = self.settings.geometry
        if stored:
            match = re.match(r"(\d+)x(\d+)", stored)
            if match and int(match.group(1)) <= max_w and int(match.group(2)) <= max_h:
                return stored
        return f"{min(1280, max_w)}x{min(800, max_h)}"

    def _build_ui(self) -> None:
        self._topbar()
        self._statusbar()
        self._body()
        self._refresh_license()
        self._schedule_autosave()

    def _flat(self, parent, text, command, accent=False, small=False):
        bg = ACCENT_BG if accent else PANEL
        fg = "#ffffff" if accent else FG
        label = tk.Label(parent, text=text, bg=bg, fg=fg,
                         font=UI_SMALL if small else UI, padx=10, pady=4,
                         cursor="hand2")
        label.bind("<Button-1>", lambda _e: command())
        if not accent:
            label.bind("<Enter>", lambda _e: label.config(bg=RAISED))
            label.bind("<Leave>", lambda _e: label.config(bg=PANEL))
        return label

    def _topbar(self) -> None:
        bar = tk.Frame(self.root, bg=BG)
        bar.pack(fill="x", padx=16, pady=(12, 6))

        tk.Label(bar, text="claimforge", bg=BG, fg=FG,
                 font=("Microsoft YaHei UI", 11, "bold")).pack(side="left")
        self.project_name = tk.Label(bar, text="未打开项目", bg=BG, fg=MUTED, font=UI)
        self.project_name.pack(side="left", padx=10)

        self.build_button = self._flat(bar, "构建  Ctrl+B", self.build, accent=True)
        self.build_button.pack(side="right", padx=(8, 0))
        self._flat(bar, "命令  Ctrl+K", self.palette).pack(side="right")
        self._flat(bar, "自检", self.run_harness).pack(side="right", padx=(0, 4))

    def _body(self) -> None:
        body = tk.Frame(self.root, bg=BG)
        body.pack(fill="both", expand=True, padx=16, pady=4)

        self.paned = tk.PanedWindow(body, orient="horizontal", bg=BG, sashwidth=8,
                                    bd=0, relief="flat")
        self.paned.pack(fill="both", expand=True)

        main = tk.Frame(self.paned, bg=BG)
        self.tabs = tk.Frame(main, bg=BG)
        self.tabs.pack(fill="x")
        self.content = tk.Frame(main, bg=PANEL)
        self.content.pack(fill="both", expand=True)
        self.tab_buttons: dict[str, tk.Label] = {}
        self.tab_frames: dict[str, tk.Frame] = {}
        for name in ("正文", "审查", "自检"):
            label = tk.Label(self.tabs, text=name, bg=BG, fg=MUTED, font=UI,
                             padx=14, pady=6, cursor="hand2")
            label.pack(side="left")
            label.bind("<Button-1>", lambda _e, n=name: self._select_tab(n))
            self.tab_buttons[name] = label
        tk.Frame(main, bg=BORDER, height=1).pack(fill="x")

        editor_frame = tk.Frame(self.content, bg=PANEL)
        self.tab_frames["正文"] = editor_frame
        self.editor = tk.Text(editor_frame, wrap="word", undo=True, bg=PANEL, fg=FG,
                              insertbackground=ACCENT, font=(MONO, self.settings.font_size),
                              padx=18, pady=14, borderwidth=0, highlightthickness=0,
                              selectbackground="#264f78")
        self.editor.bind("<<Modified>>", self._on_modified)
        self.editor.bind("<Button-1>", self._on_editor_click)
        self.editor.pack(fill="both", expand=True)

        review = tk.Frame(self.content, bg=PANEL)
        self.tab_frames["审查"] = review
        self.verdict_label = tk.Label(review, text="还没有构建", bg=PANEL, fg=MUTED,
                                      font=("Microsoft YaHei UI", 11, "bold"), anchor="w",
                                      justify="left", padx=16, pady=10)
        self.verdict_label.pack(fill="x")
        review_split = tk.PanedWindow(review, orient="vertical", bg=PANEL, sashwidth=6, bd=0)
        review_split.pack(fill="both", expand=True)
        self.issues = tk.Text(review_split, wrap="word", bg=PANEL, fg=FG, font=(MONO, 10),
                              padx=16, pady=8, borderwidth=0, highlightthickness=0,
                              state="disabled")
        review_split.add(self.issues, minsize=120, height=220)
        self.preview = tk.Text(review_split, wrap="word", bg="#0f141b", fg=MUTED,
                               font=(MONO, 9), padx=16, pady=10, borderwidth=0,
                               highlightthickness=0, state="disabled")
        review_split.add(self.preview, minsize=140)

        harness = tk.Frame(self.content, bg=PANEL)
        self.tab_frames["自检"] = harness
        self.harness_summary = tk.Label(harness, text="尚未运行", bg=PANEL, fg=MUTED,
                                        font=UI, anchor="w", padx=16, pady=8)
        self.harness_summary.pack(fill="x")
        self.harness_list = tk.Listbox(harness, bg=PANEL, fg=FG, selectbackground="#264f78",
                                       selectforeground=FG, relief="flat", borderwidth=0,
                                       highlightthickness=0, font=(MONO, 9),
                                       activestyle="none", exportselection=False)
        self.harness_list.pack(fill="both", expand=True, padx=12, pady=(0, 10))

        self._select_tab("正文")
        self.paned.add(main, minsize=560)
        self._numbers_panel()

    def _select_tab(self, name: str) -> None:
        for frame in self.tab_frames.values():
            frame.pack_forget()
        self.tab_frames[name].pack(fill="both", expand=True)
        for label_name, label in self.tab_buttons.items():
            selected = label_name == name
            label.config(fg=FG if selected else MUTED, bg=BG)
        self.current_tab = name

    def _numbers_panel(self) -> None:
        numbers = tk.Frame(self.paned, bg=PANEL, width=320)
        head = tk.Frame(numbers, bg=PANEL)
        head.pack(fill="x", padx=12, pady=(12, 6))
        self.numbers_title = tk.Label(head, text="数字 0", bg=PANEL, fg=FG, font=UI_BOLD)
        self.numbers_title.pack(side="left")
        self._flat(head, "＋", self.add_entry, small=True).pack(side="right")
        self._flat(head, "扫描", self.scan_results, small=True).pack(side="right", padx=(0, 4))

        self.search = tk.Entry(numbers, bg=RAISED, fg=FAINT, insertbackground=ACCENT,
                               relief="flat", font=UI_SMALL)
        self.search.pack(fill="x", padx=12, pady=(0, 6), ipady=4)
        self.search.insert(0, "搜索槽位或出处")
        self.search.bind("<FocusIn>", self._search_focus)
        self.search.bind("<FocusOut>", self._search_blur)
        self.search.bind("<KeyRelease>", lambda _e: self.refresh_numbers())

        tree_wrap = tk.Frame(numbers, bg=PANEL)
        tree_wrap.pack(fill="both", expand=True, padx=8, pady=(0, 4))
        self.numbers = tk.Listbox(tree_wrap, bg=PANEL, fg=FG, selectbackground="#264f78",
                                  selectforeground=FG, relief="flat", borderwidth=0,
                                  highlightthickness=0, font=(MONO, 9), activestyle="none",
                                  exportselection=False)
        self.numbers.pack(fill="both", expand=True)
        self._row_slots: list[str] = []
        self.numbers.bind("<Double-1>", lambda _e: self.insert_slot())
        self.numbers.bind("<<ListboxSelect>>", self._show_source)

        foot = tk.Frame(numbers, bg=PANEL)
        foot.pack(fill="x", padx=8, pady=(0, 10))
        self._flat(foot, "插入", self.insert_slot, small=True).pack(side="left")
        self._flat(foot, "编辑", self.edit_entry, small=True).pack(side="left", padx=4)
        self._flat(foot, "删除", self.remove_entry, small=True).pack(side="left")

        self.paned.add(numbers, minsize=300, width=330)

    def _statusbar(self) -> None:
        bar = tk.Frame(self.root, bg=PANEL)
        bar.pack(fill="x", side="bottom")
        self.status_left = tk.Label(bar, text="", bg=PANEL, fg=MUTED, font=UI_SMALL,
                                    padx=16, pady=4, anchor="w")
        self.status_left.pack(side="left")
        self.status_right = tk.Label(bar, text="", bg=PANEL, fg=FAINT, font=UI_SMALL,
                                     padx=16, pady=4, anchor="e")
        self.status_right.pack(side="right")

    def _bind_keys(self) -> None:
        r = self.root
        r.bind("<Control-k>", lambda _e: self.palette())
        r.bind("<Control-s>", lambda _e: self.save_spec())
        r.bind("<Control-b>", lambda _e: self.build())
        r.bind("<Control-o>", lambda _e: self.choose_project())
        r.bind("<Control-n>", lambda _e: self.new_project())
        r.bind("<F1>", lambda _e: self.show_help())
        r.bind("<Control-plus>", lambda _e: self.change_font(+1))
        r.bind("<Control-equal>", lambda _e: self.change_font(+1))
        r.bind("<Control-minus>", lambda _e: self.change_font(-1))

    # -- 命令面板 ------------------------------------------------------

    def palette(self) -> None:
        actions = [
            ("构建论文", self.build),
            ("保存正文", self.save_spec),
            ("打开项目…", self.choose_project),
            ("新建项目…", self.new_project),
            ("新建示例项目…", self.new_demo),
            ("导入草稿…", self.import_draft),
            ("运行自检", self.run_harness),
            ("打开输出目录", self.open_output),
            ("打开 paper.docx", self.open_docx),
            ("检查更新…", self.check_updates),
            ("激活许可证…", self.activate_license),
            ("打开日志", self.open_log),
            ("增大字号", lambda: self.change_font(+1)),
            ("减小字号", lambda: self.change_font(-1)),
            ("快捷键", self.show_help),
        ]
        win = tk.Toplevel(self.root, bg=BORDER)
        win.overrideredirect(True)
        win.geometry("520x360+%d+%d" % (
            self.root.winfo_rootx() + 120, self.root.winfo_rooty() + 90))
        frame = tk.Frame(win, bg=PANEL)
        frame.pack(fill="both", expand=True, padx=1, pady=1)
        entry = tk.Entry(frame, bg=PANEL, fg=FG, insertbackground=ACCENT, relief="flat",
                         font=("Microsoft YaHei UI", 11))
        entry.pack(fill="x", padx=12, pady=10, ipady=4)
        listing = tk.Listbox(frame, bg=PANEL, fg=FG, selectbackground="#264f78",
                             selectforeground=FG, relief="flat", font=UI,
                             highlightthickness=0, activestyle="none")
        listing.pack(fill="both", expand=True, padx=8, pady=(0, 8))

        def refill(query: str = "") -> None:
            listing.delete(0, "end")
            q = query.strip().lower()
            for label, _cmd in actions:
                if q in label.lower():
                    listing.insert("end", "  " + label)

        def run(_event=None) -> None:
            selection = listing.curselection()
            if not selection:
                return
            label = listing.get(selection[0]).strip()
            win.destroy()
            for name, command in actions:
                if name == label:
                    command()
                    return

        refill()
        listing.selection_set(0)
        entry.bind("<KeyRelease>", lambda _e: (refill(entry.get()), listing.selection_set(0)))
        entry.bind("<Return>", run)
        listing.bind("<Double-1>", run)
        win.bind("<Escape>", lambda _e: win.destroy())
        entry.focus_set()
        win.grab_set()

    # -- 项目 ----------------------------------------------------------

    def _welcome(self) -> None:
        self.project = None
        self.project_name.config(text="未打开项目")
        self.editor.config(state="normal")
        self.editor.delete("1.0", "end")
        self.editor.insert("end",
                           "从一份结果文件开始。\n\n"
                           "  Ctrl+K  打开命令面板\n"
                           "  Ctrl+N  新建项目\n"
                           "  Ctrl+O  打开项目\n\n"
                           "正文里的每个小数都要能落到数字清单，否则构建会拒绝出稿。\n")
        self.editor.config(state="disabled")
        self.build_button.config(fg=FAINT)
        self.set_verdict(None)

    def new_project(self) -> None:
        folder = filedialog.askdirectory(title="选择一个空文件夹")
        if not folder:
            return
        root = pathlib.Path(folder)
        if any(root.iterdir()) and not messagebox.askyesno(
                "文件夹非空", "这里已有文件，仍要创建项目吗？"):
            return
        self.open_project(Project.create(root))

    def new_demo(self) -> None:
        folder = filedialog.askdirectory(title="选择文件夹存放示例项目")
        if folder:
            self.open_project(Project.create_demo(pathlib.Path(folder) / "示例论文"))

    def choose_project(self) -> None:
        folder = filedialog.askdirectory(title="打开项目")
        if folder:
            self.open_project(Project(folder))

    def open_project(self, project: Project) -> None:
        self.project = project
        self.settings.last_project = str(project.root)
        self.settings.add_recent(project.root)
        self.settings.save()
        self.project_name.config(text=project.root.name or str(project.root))

        text = project.read_spec()
        draft = project.autosave
        if draft.exists() and project.spec.exists() and draft.stat().st_mtime > project.spec.stat().st_mtime:
            if messagebox.askyesno("恢复草稿", "有一份比正文更新的自动保存草稿，恢复吗？"):
                text = draft.read_text(encoding="utf-8")
                self.dirty = True
        self.editor.config(state="normal")
        self.editor.delete("1.0", "end")
        self.editor.insert("end", text)
        self.editor.edit_modified(False)
        self._tag_slots()
        try:
            self.entries = project.read_entries()
        except ValueError as exc:
            self.entries = {}
            messagebox.showerror("数字清单", str(exc))
        self.refresh_numbers()
        self._refresh_license()
        self.set_verdict(None)
        self.set_status(f"已打开 {project.root}")
        LOG.info("open %s", project.root)

    def save_spec(self) -> None:
        if not self.project:
            return
        self.project.write_spec(self.editor.get("1.0", "end-1c"))
        self.dirty = False
        self.editor.edit_modified(False)
        self._tag_slots()
        if self.project.autosave.exists():
            try:
                self.project.autosave.unlink()
            except OSError:
                pass
        self.set_status("已保存")

    def _on_modified(self, _event=None) -> None:
        if self.editor.edit_modified():
            self.dirty = True
            self.set_status("未保存")
            self.editor.edit_modified(False)

    def _save_if_dirty(self) -> None:
        if self.dirty:
            self.save_spec()

    # -- 数字 ----------------------------------------------------------

    SLOT = re.compile(r"\{\{([A-Za-z0-9_.-]+)(?::[^{}]+)?\}\}")

    def _tag_slots(self) -> None:
        """每个槽位是一个可点的对象：点正文里的槽位，右侧就选中它。"""
        for tag in self.editor.tag_names():
            if tag.startswith("slot:"):
                self.editor.tag_delete(tag)
        text = self.editor.get("1.0", "end-1c")
        for match in self.SLOT.finditer(text):
            tag = "slot:" + match.group(1)
            self.editor.tag_add(tag, f"1.0+{match.start()}c", f"1.0+{match.end()}c")
            self.editor.tag_configure(tag, foreground="#79c0ff")

    def _on_editor_click(self, event) -> None:
        index = self.editor.index(f"@{event.x},{event.y}")
        for tag in self.editor.tag_names(index):
            if tag.startswith("slot:"):
                name = tag[5:]
                if name in self._row_slots:
                    position = self._row_slots.index(name)
                    self.numbers.selection_clear(0, "end")
                    self.numbers.selection_set(position)
                    self.numbers.see(position)
                    self._show_source()
                    self.set_status(f"{name} · 来自清单")
                break

    def insert_slot(self) -> None:
        name = self._selected_slot()
        if not name:
            self.set_status("先在右侧选一个数字")
            return
        self.editor.insert("insert", "{{" + name + "}}")
        self.editor.focus_set()
        self._tag_slots()
        self.set_status("已插入 " + "{{" + name + "}}")

    def _search_focus(self, _event=None) -> None:
        if self.search.get() == "搜索槽位或出处":
            self.search.delete(0, "end")
            self.search.config(fg=FG)

    def _search_blur(self, _event=None) -> None:
        if not self.search.get():
            self.search.insert(0, "搜索槽位或出处")
            self.search.config(fg=FAINT)

    def refresh_numbers(self) -> None:
        query = ""
        if hasattr(self, "search"):
            text = self.search.get().strip()
            if text != "搜索槽位或出处":
                query = text.lower()
        self.numbers.delete(0, "end")
        self._row_slots = []
        for name in sorted(self.entries):
            entry = self.entries[name]
            if query and query not in name.lower() and query not in entry.source.lower():
                continue
            self.numbers.insert("end", f"{name:<26}{entry.value:>10g}")
            self._row_slots.append(name)
        total = len(self.entries)
        shown = len(self._row_slots)
        self.numbers_title.config(text=f"数字 {shown}" + (f" / {total}" if shown != total else ""))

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
            self.set_status("先选一个槽位")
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
        del self.entries[name]
        self._persist_entries()
        self.set_status(f"已删除 {name}")

    def _selected_slot(self) -> str | None:
        selection = self.numbers.curselection()
        if not selection:
            return None
        index = selection[0]
        return self._row_slots[index] if 0 <= index < len(self._row_slots) else None

    def _show_source(self, _event=None) -> None:
        name = self._selected_slot()
        if not name:
            return
        entry = self.entries[name]
        self.status_right.config(text=f"{name} · {entry.value:g} · 来源 {entry.source}")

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
        self.entries.update(found)
        self._persist_entries()
        self.set_status(f"扫描到 {len(found)} 个数字")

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
            tk.Label(dialog, text=label, bg=PANEL, fg=MUTED, anchor="w",
                     font=UI_SMALL).grid(row=row, column=0, sticky="w", padx=12, pady=5)
            entry = tk.Entry(dialog, width=42, bg=RAISED, fg=FG, relief="flat",
                             insertbackground=ACCENT, font=UI)
            entry.insert(0, initial)
            entry.grid(row=row, column=1, padx=12, pady=5, ipady=3)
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
        buttons.grid(row=3, column=0, columnspan=2, pady=10)
        tk.Button(buttons, text="确定", command=accept, width=9, relief="flat",
                  bg=ACCENT_BG, fg="#ffffff", activebackground=ACCENT_BG, font=UI).pack(side="left", padx=4)
        tk.Button(buttons, text="取消", command=dialog.destroy, width=9, relief="flat",
                  bg=RAISED, fg=FG, activebackground=RAISED, font=UI).pack(side="left")
        self.root.wait_window(dialog)
        return outcome.get("result")

    # -- 导入草稿 ------------------------------------------------------

    def import_draft(self) -> None:
        if not self.project:
            self.set_status("先打开项目")
            return
        source = filedialog.askopenfilename(
            title="导入草稿", filetypes=[("Markdown", "*.md"), ("所有文件", "*.*")])
        if not source:
            return
        if not self.entries:
            messagebox.showinfo("导入草稿", "数字清单是空的：先扫描结果目录或手工添加。")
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
        self._select_tab("审查")
        if counts[MATCHED] and messagebox.askyesno(
                "导入草稿", f"替换 {counts[MATCHED]} 个数字并保存为正文？"):
            rewritten = rewrite(draft, findings)
            self.project.write_spec(rewritten)
            self.editor.config(state="normal")
            self.editor.delete("1.0", "end")
            self.editor.insert("end", rewritten)
            self.editor.edit_modified(False)
            self._tag_slots()
            self.dirty = False
            self.set_status(f"已导入：{counts[MATCHED]} 个数字变成槽位")

    # -- 构建 ----------------------------------------------------------

    def build(self) -> None:
        if not self.project:
            self.set_status("先打开项目")
            return
        if self.license["state"] == "expired":
            messagebox.showwarning("试用已结束",
                                   "构建在试用结束后停用。\n菜单：帮助 → 激活许可证…")
            return
        self._save_if_dirty()
        self.build_button.config(fg=FAINT)
        self.set_verdict("building")
        LOG.info("build %s", self.project.root)
        threading.Thread(target=self._build_worker, daemon=True).start()

    def _build_worker(self) -> None:
        project = self.project
        try:
            record = build_paper(project.spec, project.manifest, project.build_dir,
                                 allowlist=str(project.allowlist) if project.allowlist.exists() else None)
        except MissingSlots as exc:
            names = "、".join(exc.names)
            self.root.after(0, lambda: self._failed(f"正文里有清单中不存在的槽位：{names}"))
            return
        except Exception as exc:  # noqa: BLE001
            LOG.exception("build failed")
            self.root.after(0, lambda: self._failed(str(exc)))
            return
        preview_path = project.build_dir / "paper.md"
        if not preview_path.exists():
            preview_path = project.build_dir / "paper.rejected.md"
        preview = preview_path.read_text(encoding="utf-8") if preview_path.exists() else ""
        self.root.after(0, lambda: self._built(record, preview))

    def _failed(self, message: str) -> None:
        self.build_button.config(fg=FG)
        self.set_verdict("error", message)
        self._select_tab("审查")
        messagebox.showerror("构建失败", message)

    def _built(self, record: dict, preview: str) -> None:
        self.last_build = record
        self.build_button.config(fg=FG)
        verdict = record["verdict"]
        checked = record["numbers"]["checked"]
        missing = record["numbers"]["unexplained"]
        if verdict == "PASS":
            headline = f"可以提交 · {checked} 个数字全部有出处"
            colour = GREEN
        elif verdict == "WARN":
            headline = f"可以提交，但有 {len(record['issues'])} 处表述建议改"
            colour = AMBER
        else:
            headline = f"先别提交 · {missing} 个数字找不到出处"
            colour = RED
        self.set_verdict(verdict, headline, colour)

        lines = []
        for issue in record["issues"]:
            tag = SEVERITY_ZH.get(issue["severity"], issue["severity"])
            rule = RULE_ZH.get(issue["rule"], issue["rule"])
            detail = RULE_DETAIL_ZH.get(issue["rule"], issue["detail"])
            lines.append(f"{tag}  {rule}（第 {issue['line']} 行）\n      {detail}")
        if not lines:
            lines.append("没有发现问题。点击「预览」下方可看渲染后的正文。")
        lines.append("")
        lines.append("数字出处")
        for source in record["sources"]:
            lines.append(f"  {source}")
        self.issues_set("\n".join(lines))
        self.preview_set(preview)
        self._select_tab("审查")
        self.set_status(f"构建完成 · {record['built']}")

    def set_verdict(self, state: str | None, text: str = "", colour: str = MUTED) -> None:
        if state is None:
            self.verdict_label.config(text="还没有构建", fg=MUTED)
        elif state == "building":
            self.verdict_label.config(text="正在构建…", fg=MUTED)
        elif state == "error":
            self.verdict_label.config(text="构建失败", fg=RED)
        else:
            self.verdict_label.config(text=text, fg=colour)

    # -- 自检 ----------------------------------------------------------

    def run_harness(self) -> None:
        self.harness_summary.config(text="正在运行…", fg=MUTED)
        threading.Thread(target=self._harness_worker, daemon=True).start()

    def _harness_worker(self) -> None:
        try:
            rows, summary_ = run_harness()
        except Exception as exc:  # noqa: BLE001
            LOG.exception("harness failed")
            self.root.after(0, lambda: messagebox.showerror("自检失败", str(exc)))
            return
        self.root.after(0, lambda: self._harness_done(rows, summary_))

    def _harness_done(self, rows: list[dict], summary_: dict) -> None:
        self.harness_list.delete(0, "end")
        colours = {"ok": GREEN, "FAIL": RED, "known miss": AMBER}
        for row in rows:
            actual = row["actual"].get("error") or row["actual"].get("verdict", "?")
            expected = row["expected"].get("error") or row["expected"].get("verdict", "?")
            line = (f"{STATUS_ZH.get(row['status'], row['status']):<4} "
                    f"{GROUP_ZH.get(row['group'], row['group']):<5} "
                    f"{row['name']:<38} "
                    f"{VERDICT_ZH.get(expected, expected)}→{VERDICT_ZH.get(actual, actual)}")
            self.harness_list.insert("end", line)
            self.harness_list.itemconfig(self.harness_list.size() - 1,
                                         foreground=colours.get(row["status"], FG))
        colour = GREEN if summary_["verdict"] == "PASS" else RED
        self.harness_summary.config(
            text=(f"{VERDICT_ZH[summary_['verdict']]} · 检出 {summary_['detected']}/{summary_['reject']}"
                  f" · 误杀 {summary_['false_rejects']}/{summary_['accept']}"
                  f" · 已知漏检 {summary_['known_misses']}"), fg=colour)
        self._select_tab("自检")

    # -- 许可 ----------------------------------------------------------

    def _refresh_license(self) -> None:
        state = self.license
        if state["state"] == "licensed":
            text = f"已授权 · {state.get('tier', 'personal')}"
            colour = GREEN
            can_build = True
        elif state["state"] == "trial":
            text = f"试用 · 剩 {state.get('days_left', 0)} 天"
            colour = AMBER
            can_build = True
        else:
            text = "试用结束 · 构建停用"
            colour = RED
            can_build = False
        if state.get("rollback"):
            text += " · 时间回拨"
        if hasattr(self, "status_left"):
            self.status_left.config(text=text, fg=colour)
        if hasattr(self, "build_button"):
            self.build_button.config(fg=FG if can_build else FAINT)

    def activate_license(self) -> None:
        dialog = tk.Toplevel(self.root)
        dialog.title("激活许可证")
        dialog.configure(bg=PANEL)
        dialog.transient(self.root)
        dialog.grab_set()
        tk.Label(dialog, text="粘贴许可证串（CF1.…）", bg=PANEL, fg=MUTED,
                 font=UI_SMALL).pack(anchor="w", padx=14, pady=(14, 4))
        box = tk.Text(dialog, width=72, height=5, font=(MONO, 9), bg="#0f141b", fg=FG,
                      insertbackground=ACCENT, wrap="char", borderwidth=0)
        box.pack(padx=14)
        outcome: dict = {}

        def accept() -> None:
            token = box.get("1.0", "end-1c").strip()
            if not licensing.verify(token):
                messagebox.showerror("激活", "许可证无效或已损坏。", parent=dialog)
                return
            self.settings.license_key = token
            try:
                self.settings.save()
            except OSError as exc:
                messagebox.showerror("激活", f"无法保存：{exc}", parent=dialog)
                return
            self.license = licensing.state(self.settings)
            outcome["ok"] = True
            dialog.destroy()

        buttons = tk.Frame(dialog, bg=PANEL)
        buttons.pack(pady=12)
        tk.Button(buttons, text="激活", command=accept, width=9, relief="flat",
                  bg=ACCENT_BG, fg="#ffffff", activebackground=ACCENT_BG, font=UI).pack(side="left", padx=4)
        tk.Button(buttons, text="取消", command=dialog.destroy, width=9, relief="flat",
                  bg=RAISED, fg=FG, activebackground=RAISED, font=UI).pack(side="left")
        self.root.wait_window(dialog)
        if outcome.get("ok"):
            self._refresh_license()
            self.set_status("已激活")

    # -- 帮助与输出 ----------------------------------------------------

    def open_output(self) -> None:
        if self.project:
            self.project.build_dir.mkdir(exist_ok=True)
            os.startfile(str(self.project.build_dir))

    def open_docx(self) -> None:
        if not self.project:
            return
        target = self.project.build_dir / "paper.docx"
        if target.exists():
            os.startfile(str(target))
        else:
            self.set_status("还没有 paper.docx，先构建")

    def open_log(self) -> None:
        setup_logging()
        if LOG_FILE.exists():
            os.startfile(str(LOG_FILE))
        else:
            self.set_status(f"还没有日志：{LOG_FILE}")

    def show_help(self) -> None:
        messagebox.showinfo(
            "快捷键",
            "Ctrl+K  命令面板\n"
            "Ctrl+N  新建项目\n"
            "Ctrl+O  打开项目\n"
            "Ctrl+S  保存正文\n"
            "Ctrl+B  构建论文\n"
            "Ctrl+ +/-  字号\n"
            "F1      本页\n\n"
            "数字写成槽位：{{名字}} 或 {{名字:.3f}}。\n"
            "数字只能来自右侧清单，否则不会出稿。")

    def _about(self) -> None:
        state = self.license
        if state["state"] == "licensed":
            licence = f"已授权（{state.get('tier', 'personal')}）"
        elif state["state"] == "trial":
            licence = f"试用，剩 {state.get('days_left', 0)} 天"
        else:
            licence = "试用已结束"
        messagebox.showinfo(
            APP_NAME,
            f"{APP_NAME} {__version__}\n\n"
            "论文编译器：每个小数都必须来自数字清单。\n"
            f"许可：{licence}\n"
            f"日志：{LOG_FILE}\n"
            f"设置：{APP_DIR}")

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
            if messagebox.askyesno("检查更新",
                                   f"发现 {result['latest']}（当前 {result['current']}）。\n打开下载页？"):
                import webbrowser
                webbrowser.open(result["url"])
        elif status == "current":
            messagebox.showinfo("检查更新", f"已是最新 {result['current']}。")
        elif status == "error":
            if messagebox.askyesno("检查更新",
                                   f"连不上更新服务：{result['message']}\n\n打开下载页？"):
                import webbrowser
                webbrowser.open(result.get("url", "https://github.com/beici-dev/claimforge/releases"))
        else:
            messagebox.showinfo("检查更新", "无法确定版本。")
        self.set_status("")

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
        self.status_right.config(text=text)

    def change_font(self, delta: int) -> None:
        size = 11 if delta == 0 else max(8, min(22, self.settings.font_size + delta))
        self.settings.font_size = size
        self.editor.configure(font=(MONO, size))
        self.settings.save()
        self.set_status(f"字号 {size}")

    def _schedule_autosave(self) -> None:
        seconds = max(5, int(self.settings.autosave_seconds))
        self.root.after(seconds * 1000, self._autosave_tick)

    def _autosave_tick(self) -> None:
        if self.project and self.dirty:
            try:
                self.project.autosave.write_text(self.editor.get("1.0", "end-1c"),
                                                 encoding="utf-8")
                self.set_status("草稿已自动保存")
            except OSError:
                LOG.exception("autosave failed")
        self._schedule_autosave()

    def _on_close(self) -> None:
        if self.dirty:
            answer = messagebox.askyesnocancel("未保存", "关闭前保存正文？")
            if answer is None:
                return
            if answer:
                self.save_spec()
        try:
            self.settings.geometry = self.root.geometry()
            self.settings.save()
        except OSError:
            pass
        self.root.destroy()


def _single_instance() -> bool:
    """Windows named mutex: a second launch explains itself instead of showing two windows."""
    try:
        import ctypes
        handle = ctypes.windll.kernel32.CreateMutexW(None, False, "Global\\claimforge-studio")
        if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            return False
        return bool(handle)
    except Exception:  # noqa: BLE001 - non-Windows or no ctypes
        return True


def _enable_dpi_awareness() -> None:
    """Tk 默认不声明 DPI 感知，Windows 会整体放大导致发虚；先声明再建窗口。"""
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)  # system DPI aware
        except Exception:  # noqa: BLE001
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:  # noqa: BLE001
        pass


def main() -> int:
    _enable_dpi_awareness()
    if not _single_instance():
        try:
            root = tk.Tk()
            root.withdraw()
            messagebox.showinfo(APP_NAME, "工作台已经开着，请切到已有窗口。")
            root.destroy()
        except Exception:
            pass
        return 0
    try:
        root = tk.Tk()
        style = ttk.Style(root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=FG,
                        rowheight=24, borderwidth=0, relief="flat", font=UI_SMALL)
        style.configure("Treeview.Heading", background=PANEL, foreground=MUTED,
                        borderwidth=0, relief="flat", font=UI_SMALL)
        style.map("Treeview", background=[("selected", "#264f78")],
                  fieldbackground=[("!disabled", PANEL)])
        style.configure("Vertical.TScrollbar", background=RAISED, troughcolor=PANEL,
                        bordercolor=PANEL, arrowcolor=MUTED, darkcolor=RAISED,
                        lightcolor=RAISED, gripcount=0)
        style.configure("TNotebook", background=BG, borderwidth=0, tabmargins=(0, 0, 0, 0),
                        bordercolor=BG, lightcolor=BG, darkcolor=BG)
        style.layout("TNotebook", [("TNotebook.client", {"sticky": "nswe"})])
        style.configure("TNotebook.Tab", background=BG, foreground=MUTED,
                        padding=(14, 6), font=UI, borderwidth=0)
        style.map("TNotebook.Tab", foreground=[("selected", FG)],
                  background=[("selected", PANEL)],
                  expand=[("selected", (0, 0, 0, 0))])
        Studio(root)
        root.mainloop()
        return 0
    except Exception as exc:  # pythonw 无控制台
        setup_logging()
        LOG.exception("studio crashed")
        try:
            messagebox.showerror(APP_NAME, f"{exc}\n\n详情见 {LOG_FILE}")
        except Exception:
            pass
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
