# SPDX-License-Identifier: Apache-2.0
"""claimforge harness, as a window.

A thin Tk frontend over `claimforge.harness`: run the corpus, list every case with its verdict,
and show the spec, the expected outcome and the issues for the selected one. No logic lives here.
"""
from __future__ import annotations

import datetime
import json
import os
import pathlib
import sys
import threading
import tkinter as tk
from tkinter import messagebox, ttk

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from claimforge.harness import CASES_PATH, load_cases, run  # noqa: E402

STATUS_COLOUR = {"ok": "#1a7f37", "FAIL": "#c62828", "known miss": "#9a6700"}
BG = "#101418"
FG = "#e6e6e6"
PANEL = "#171d24"


class HarnessWindow:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.cases = {c["name"]: c for c in load_cases()["cases"]}
        self.rows: list[dict] = []

        root.title("claimforge · harness")
        root.geometry("1180x720")
        root.minsize(900, 560)
        root.configure(bg=BG)

        header = tk.Frame(root, bg=BG)
        header.pack(fill="x", padx=16, pady=(14, 6))

        tk.Label(header, text="claimforge harness", bg=BG, fg=FG,
                 font=("Segoe UI", 16, "bold")).pack(side="left")
        self.run_button = tk.Button(header, text="Run all", command=self.refresh,
                                    font=("Segoe UI", 10), padx=14, pady=3)
        self.run_button.pack(side="left", padx=12)
        tk.Button(header, text="Open cases.json", command=self._open_cases,
                  font=("Segoe UI", 9)).pack(side="left")
        self.summary = tk.Label(header, text="not run yet", bg=BG, fg="#9aa4af",
                                font=("Consolas", 10))
        self.summary.pack(side="right")

        body = tk.PanedWindow(root, orient="horizontal", bg=BG, sashwidth=6)
        body.pack(fill="both", expand=True, padx=16, pady=6)

        left = tk.Frame(body, bg=PANEL)
        columns = ("group", "expected", "actual", "status")
        self.tree = ttk.Treeview(left, columns=columns, show="tree headings", height=24)
        self.tree.heading("#0", text="case")
        self.tree.column("#0", width=300, anchor="w")
        for column, width in zip(columns, (90, 110, 110, 100)):
            self.tree.heading(column, text=column)
            self.tree.column(column, width=width, anchor="w")
        self.tree.tag_configure("ok", foreground=STATUS_COLOUR["ok"])
        self.tree.tag_configure("FAIL", foreground=STATUS_COLOUR["FAIL"])
        self.tree.tag_configure("known miss", foreground=STATUS_COLOUR["known miss"])
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        body.add(left, minsize=560)

        right = tk.Frame(body, bg=PANEL)
        self.detail = tk.Text(right, wrap="word", bg=PANEL, fg=FG, insertbackground=FG,
                              font=("Consolas", 10), padx=12, pady=10, borderwidth=0)
        self.detail.pack(fill="both", expand=True)
        body.add(right, minsize=420)

        self.footer = tk.Label(root, text=str(CASES_PATH), bg=BG, fg="#6b7480",
                               font=("Consolas", 8), anchor="w")
        self.footer.pack(fill="x", padx=16, pady=(0, 10))

        self.refresh()

    # -- actions ---------------------------------------------------------

    def _open_cases(self) -> None:
        os.startfile(str(CASES_PATH))

    def refresh(self) -> None:
        self.run_button.config(state="disabled")
        self.summary.config(text="running…", fg="#9aa4af")
        threading.Thread(target=self._worker, daemon=True).start()

    def _worker(self) -> None:
        try:
            rows, summary = run()
        except Exception as exc:  # keep the window alive and say why
            self.root.after(0, lambda: self._failed(exc))
            return
        self.root.after(0, lambda: self._show(rows, summary))

    def _failed(self, exc: Exception) -> None:
        self.run_button.config(state="normal")
        self.summary.config(text="error", fg=STATUS_COLOUR["FAIL"])
        messagebox.showerror("harness failed", str(exc))

    def _show(self, rows: list[dict], summary: dict) -> None:
        self.rows = rows
        self.tree.delete(*self.tree.get_children())
        for row in rows:
            actual = row["actual"].get("error") or row["actual"].get("verdict", "?")
            expected = row["expected"].get("error") or row["expected"].get("verdict", "?")
            self.tree.insert("", "end", iid=row["name"], text=row["name"],
                             values=(row["group"], expected, actual, row["status"]),
                             tags=(row["status"],))
        first = self.tree.get_children()
        if first:
            self.tree.selection_set(first[0])

        colour = STATUS_COLOUR["ok"] if summary["verdict"] == "PASS" else STATUS_COLOUR["FAIL"]
        self.summary.config(
            text=(f"{summary['verdict']} · detection {summary['detected']}/{summary['reject']}"
                  f" · false rejects {summary['false_rejects']}/{summary['accept']}"
                  f" · known misses {summary['known_misses']}"),
            fg=colour)
        self.footer.config(text=f"{CASES_PATH} · {datetime.datetime.now():%Y-%m-%d %H:%M:%S}")
        self.run_button.config(state="normal")

    def _on_select(self, _event=None) -> None:
        selection = self.tree.selection()
        if not selection:
            return
        name = selection[0]
        row = next((r for r in self.rows if r["name"] == name), None)
        if row is None:
            return
        case = self.cases.get(name, {})
        issue_lines = []
        for issue in row["actual"].get("issues", []):
            issue_lines.append(f"  [{issue['severity']}] {issue['rule']} line {issue['line']}: {issue['detail']}")
        self.detail.delete("1.0", "end")
        self.detail.insert("end", f"case     {name}\n")
        self.detail.insert("end", f"group    {row['group']}\n")
        self.detail.insert("end", f"expected {json.dumps(row['expected'])}\n")
        self.detail.insert("end", f"actual   {json.dumps({k: v for k, v in row['actual'].items() if k != 'rendered'})}\n\n")
        self.detail.insert("end", "issues\n" + ("\n".join(issue_lines) if issue_lines else "  none") + "\n\n")
        self.detail.insert("end", "spec\n" + (case.get("spec") or "") + "\n")
        if row["actual"].get("rendered"):
            self.detail.insert("end", "\nrendered\n" + row["actual"]["rendered"])


def main() -> int:
    try:
        root = tk.Tk()
        style = ttk.Style(root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("Treeview", background=PANEL, fieldbackground=PANEL,
                        foreground=FG, rowheight=24, borderwidth=0)
        style.configure("Treeview.Heading", background="#222a33", foreground=FG)
        HarnessWindow(root)
        root.mainloop()
        return 0
    except Exception as exc:  # pythonw has no console; leave a breadcrumb
        log = pathlib.Path(os.environ.get("TEMP", ".")) / "claimforge-harness-error.txt"
        log.write_text(f"{datetime.datetime.now()}\n{exc!r}\n", encoding="utf-8")
        try:
            messagebox.showerror("claimforge harness", f"{exc}\n\nSee {log}")
        except Exception:
            pass
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
