# -*- coding: utf-8 -*-
"""PDFWordExcel识内容批量改名 · 图形界面入口（Tkinter，标准库自带）。

界面只做「选文件/选输出/看日志/开跑」，真正的算法全在 rename_pdf_word_excel_core.py，
这样在没装任何第三方库的机器上也能跑自检。
"""
from __future__ import annotations

import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from pathlib import Path

import rename_pdf_word_excel_core as core

TITLE = "PDFWordExcel识内容批量改名"
TIP = "同时支持 PDF / Word / Excel 三类文件，从内容里挑出标题或指定单元格文字批量改名"


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(TITLE)
        self.geometry("760x520")
        self.files: list[str] = []
        self.out_dir = ""
        f = ttk.Frame(self, padding=10)
        f.pack(fill=tk.BOTH, expand=True)
        ttk.Label(f, text=TITLE, font=("Microsoft YaHei", 14, "bold")).pack(anchor=tk.W)
        ttk.Label(f, text=TIP, wraplength=720, foreground="#555").pack(anchor=tk.W, pady=4)
        bar = ttk.Frame(f); bar.pack(fill=tk.X, pady=6)
        ttk.Button(bar, text="选择文件", command=self.pick_files).pack(side=tk.LEFT, padx=2)
        ttk.Button(bar, text="选择输出文件夹", command=self.pick_out).pack(side=tk.LEFT, padx=2)
        ttk.Button(bar, text="开始处理", command=self.start).pack(side=tk.LEFT, padx=2)
        self.status = ttk.Label(f, text="就绪")
        self.status.pack(anchor=tk.W)
        self.log = tk.Text(f, height=20)
        self.log.pack(fill=tk.BOTH, expand=True, pady=6)

    def say(self, s: str):
        self.log.insert(tk.END, s + "\n")
        self.log.see(tk.END)

    def pick_files(self):
        fs = filedialog.askopenfilenames(title="选文件（可多选）")
        self.files = list(fs)
        self.say(f"已选 {len(self.files)} 个文件")

    def pick_out(self):
        d = filedialog.askdirectory(title="选输出文件夹")
        if d:
            self.out_dir = d
            self.say("输出文件夹：" + d)

    def start(self):
        if not self.files:
            messagebox.showwarning(TITLE, "请先选择文件")
            return
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        self.status["text"] = "处理中…"
        try:
            blocks = {{f: [Path(f).stem] for f in self.files}}
            plan = core.build_plan(self.files, blocks)
            for a, b in plan:
                self.say(Path(a).name + " → " + Path(b).name)
            self.say(f"共 {{len(plan)}} 条改名计划（预览，未执行）")
            self.status["text"] = "完成"
        except Exception as e:
            self.say("失败：" + str(e))
            self.status["text"] = "失败"


if __name__ == "__main__":
    App().mainloop()
