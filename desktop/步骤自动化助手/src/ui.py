"""tkinter 主界面：步骤列表 + 步骤编辑 + 操作栏 + 日志区。

每一步都是通用步骤：粘贴截图框选位置（左键单击、左键双击、右键单击、
仅移动不点击） / 输入文字 / 上传文件夹 / 按键 / 等待，全部平铺在编辑区，
填了就执行、留空就跳过。没有「步骤类型」选择。
运行日志自动写文件，可导出排查包发给助手定位问题。
"""
from __future__ import annotations

import ctypes
import json
import sys
import threading
import time
import traceback
from ctypes import wintypes
from pathlib import Path

from PIL import Image, ImageDraw, ImageTk
from tkinter import (
    Tk, Toplevel, Frame, Listbox, Label, Entry, Button, Text, Scrollbar, StringVar,
    IntVar, DoubleVar, BooleanVar, END, messagebox,
    filedialog, ttk, SINGLE, N, S, E, W, NW, LEFT, RIGHT, TOP, BOTTOM, BOTH, X, Y,
    DISABLED, NORMAL, Canvas, VERTICAL,
)

from structured_task import (
    DEFAULT_LEDGER, DEFAULT_SRC_COL, DEFAULT_DST_COL,
    preview_fill, apply_fill,
)

from model import (
    new_step, new_task, step_summary,
    load_task, validate_task, friendly_error,
    get_click_action, CLICK_ACTION_UI, DRAG_ACTIONS, WHEEL_ACTIONS, context_pad,
)
from executor import Executor
from capture import _clipboard_image, capture_template_from_clipboard
from taskio import export_task, import_task
from runlog import RunLogger, desktop_dir
from recorder import (
    ScreenRecorder, win32_window_rect, WH_KEYBOARD_LL, WM_KEYDOWN,
    KBDLLHOOKSTRUCT, HOOKPROC, MSG, PM_REMOVE, _setup_u32,
)
import input_sheet as input_sheet_mod

APP_TITLE = "步骤自动化助手 v1.2.47"
TIPS = (
    "使用提示：\n"
    "1. 每步填好后点「💾 保存并下一步」：自动保存当前步骤，并直接新增/跳到下一步，无需反复点「＋ 添加步骤」；自动新增的空白步骤运行时自动跳过。\n"
    "2. 鼠标动作：截图 → 点「点击位置图片」按 Ctrl+V 粘贴并框选落点，点旁边「👁 查看」可看粘贴的完整原图、红框框选区域和红色十字/黄点落点（拖动动作还画绿色箭头指向终点）；可选左键单击 / 左键双击 / 右键单击 / 中键单击 / 仅移动不点击 / 按住左键拖动 / 按住左键拖滚动条 / 滚轮上滚 / 滚轮下滚（双击会等新窗口就绪）。\n"
    "3. 识图复核默认开启：同时比对框选区域、周围一圈内容和落点局部，确认是同一目标才点击，防止点错相邻图标。\n"
    "4. 输入内容用剪贴板直接粘贴（非模拟键盘），支持中文、符号和换行。\n"
    "5. 上传文件夹：选好文件夹后，鼠标点击弹出「选择文件」窗口时自动接入本步文件夹（无需手动选文件）；不勾 = 每轮按序传 1 个，勾「一次上传全部」= 一次全选全传；循环次数 0 = 无限循环。\n"
    "6. 运行时自动最小化自身窗口避免遮挡，适配不同分辨率/DPI 缩放；运行中随时可按 F12 立即停止（窗口最小化时同样有效），或点主界面「停止(F12)」；点「导出日志/排查包」直接生成桌面 zip，包内首位附「诊断摘要_先看我.txt」自动写明失败原因与处理建议，发助手即可秒定位。\n"
    "7. 🎥 录制生成步骤：点「录制生成步骤」后像平时一样操作电脑，后台录像并同步按毫秒时间线完整记录每一次键盘按下/松开（含全部按键、组合键、复制 Ctrl+C）、鼠标左/右/中键按下与松开、按住左键不放拖动到哪（含拖选文字、拖界面滚动条、拖文件）和滚轮方向格数（左上角录制浮窗不进画面、不生成步骤，不挡窗口右上角关闭按钮）；点「⏹ 停止录制」或按 F10 自动生成按原顺序排列、可逐条修改的步骤，点「🕒 查看录制原始动作时间线」可核对当时几点几分按了什么。回放时录制步骤只在原落点附近识图，拖动距离按屏幕大小等比缩放。视频保存在 tasks/recordings/。\n"
    "8. 每轮不同输入：无需先填默认输入，直接点「📄 生成输入表格」导出 xlsx（按循环次数 × 步骤列好每轮该输入什么），照着填好保存后点「📥 导入输入表格」或直接点「运行」；运行时第 N 轮自动采用表格里第 N 行的输入内容，留空 = 沿用该步骤默认输入（默认也空则该步不输入）。\n"
    "9. 每轮不同点击位置：在「① 鼠标动作位置」点「➕ 添加第 N 次循环位置」，按循环次数分别截图框选（第 1 次点哪里、第 2 次点哪里…）；设置了 N 个位置后，第 N+1 次循环自动回到第 1 个位置依次循环。\n"
    "10. 逐行复制 / 逐行粘贴：在步骤「① 鼠标动作位置」框选第一行首格（如 A1 或 G1），在「④ 按键」勾选「逐行复制」或「逐行粘贴」，按键留空会自动补 ctrl+c / ctrl+v；第 1 轮处理第 1 行，第 2 轮自动下移 1 行处理第 2 行，第 3 轮第 3 行……不用逐行框选。\n"
    "11. 逐轮追加到上一轮后面：勾选「追加到上轮后面」（输入区与按键区均可勾，作用相同），每轮不清空目标、先把光标移到末尾再输入/粘贴；例如第 1 轮「哈哈」、第 2 轮「方法」、第 3 轮「试试」，记事本里依次变成「哈哈」→「哈哈方法」→「哈哈方法试试」。\n"
    "12. 每行复制→搜索→回填（例：Excel 每行名称去系统查编码再填回同行）：① 在复制那步勾「逐行复制」；② 若搜索输入步录制时填的是第一行名称，第 2 轮起会自动改用「最近复制的内容」，也可手动勾选该选项；③ 在回填那步「① 鼠标动作位置」框选目标起始格（如 K1），勾「逐行粘贴」。若沿用了录制的「右键单击 + 点菜单『复制』/『匹配目标格式』」，软件会完整保留该菜单操作：按表格行高把鼠标移到本轮目标格后做真实鼠标右键单击，由下一步点击原菜单项，保证第 1 轮 K1、第 2 轮 K2……且粘贴格式与录制一致。\n"
    "13. 步骤失败自动跳过：左下角「＋ 添加步骤」右侧勾选后，任一步骤失败不再弹「是/否」确认窗口，直接跳过该步并继续运行下一步；不勾时仍按原方式弹窗询问。该设置会记住，导出/导入任务也会一起带上。\n"
    "14. ⚡ 站点编码回填（推荐替代第 12 条的录制回放）：如果任务只是「按站点名称查站点编码并填回同一行」，直接点底部「⚡ 站点编码回填」，选待回填表格与本地台账即可精确查表回填；全程不读屏幕、不点鼠标，不受菜单翻转/视图滚动影响，有歧义或未命中一律拒绝写入，并逐行读回校验。回填前请先关闭正在编辑的该表格。\n"
)


def _build_key_choices() -> list[str]:
    """按键下拉选项：常用快捷键 + 全键盘单键（均兼容 pyautogui.hotkey / press）。"""
    raw = (
        [""]
        + [f"ctrl+{k}" for k in (
            "a", "c", "v", "x", "z", "y", "s", "o", "n", "p", "f", "h", "r", "w",
            "enter", "backspace", "home", "end", "left", "right", "space",
        )]
        + ["ctrl+shift+esc", "ctrl+alt+delete", "ctrl+alt+tab"]
        + [f"alt+{k}" for k in ("f4", "tab", "enter", "left", "right", "space", "f")]
        + [f"win+{k}" for k in ("d", "e", "r", "l", "s", "tab", "up", "down", "left", "right")]
        + ["win+shift+s"]
        + [f"shift+{k}" for k in ("delete", "tab", "enter", "home", "end")]
        + [
            "enter", "esc", "tab", "space", "backspace", "delete", "insert",
            "home", "end", "pageup", "pagedown", "up", "down", "left", "right",
            "capslock", "numlock", "scrolllock", "printscreen", "pause", "apps",
            "shift", "ctrl", "alt", "win",
        ]
        + [f"f{i}" for i in range(1, 25)]
        + [chr(c) for c in range(ord("a"), ord("z") + 1)]
        + [str(i) for i in range(10)]
        + ["`", "-", "=", "[", "]", "\\", ";", "'", ",", ".", "/"]
        + [f"num{i}" for i in range(10)]
        + ["add", "subtract", "multiply", "divide", "decimal"]
        + [
            "volumemute", "volumedown", "volumeup", "playpause", "nexttrack", "prevtrack",
            "browserback", "browserforward", "browserrefresh", "browserhome",
            "browsersearch", "launchmail", "sleep",
        ]
    )
    seen: set[str] = set()
    return [k for k in raw if not (k in seen or seen.add(k))]


KEY_CHOICES = _build_key_choices()


class App:
    def __init__(self, root: Tk):
        self.root = root
        self.root.title(APP_TITLE)
        # 按屏幕工作区 + Windows DPI 缩放自适应窗口：
        # Tk 用物理像素，200% 缩放下固定 1150x800 实际只有 575x400 逻辑像素，
        # 字体按点放大后会把底部操作栏和编辑区下半截挤出窗口。
        try:
            dpi_scale = max(1.0, root.winfo_fpixels("1i") / 96.0)
        except Exception:
            dpi_scale = 1.0
        self.dpi_scale = dpi_scale
        sw = root.winfo_screenwidth()
        sh = root.winfo_screenheight()
        win_w = min(int(1180 * dpi_scale), sw - int(40 * dpi_scale))
        win_h = min(int(820 * dpi_scale), sh - int(120 * dpi_scale))
        self.root.geometry(f"{max(int(900 * dpi_scale), win_w)}x{max(int(560 * dpi_scale), win_h)}")
        self.root.minsize(int(900 * dpi_scale), int(560 * dpi_scale))
        self.tips_expanded = False
        self.task = new_task("我的任务")
        # 打包后 __file__ 指向临时解压目录，任务/截图必须放到 exe 同级目录
        if getattr(sys, "frozen", False):
            base = Path(sys.executable).resolve().parent
        else:
            base = Path(__file__).resolve().parent.parent
        self.task_dir = base / "tasks"
        self.task_dir.mkdir(parents=True, exist_ok=True)
        # 「步骤失败自动跳过」为全局运行偏好，重启后仍保持（与任务导出格式同步）
        self.settings_file = self.task_dir / "settings.json"
        self.auto_skip_var = BooleanVar(value=False)
        try:
            if self.settings_file.is_file():
                cfg = json.loads(self.settings_file.read_text(encoding="utf-8"))
                self.auto_skip_var.set(bool(cfg.get("auto_skip_on_fail", False)))
        except Exception:
            pass
        self.task["auto_skip_on_fail"] = bool(self.auto_skip_var.get())
        self.current_index: int | None = None
        self.running = False
        self.recording = False
        self.recorder = None
        self.rec_bar = None
        self.rec_status_lbl = None
        self.rec_stop_btn = None
        self.stop_flag = False
        self._stop_hotkey_evt: threading.Event | None = None
        self._stop_hook_handles: list[int] = []
        self._stop_hook_procs: list = []
        self._editor_vars: dict = {}
        self._selecting = False
        self._capture_evidence = None
        self._pending_loop_paste = None  # 等待 Ctrl+V 的多轮点击位置轮次
        self.input_sheet_path = ""
        self.input_overrides: dict[int, dict[int, str]] = {}
        self.input_sheet_lbl = None
        self.runlog = RunLogger()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.bind_all("<Control-v>", self._on_paste)

        self._build_ui()
        self._refresh_list()
        self._show_editor(None)
        self._log_ui("INFO", f"软件已启动。点「＋ 添加步骤」开始配置。日志文件：{self.runlog.session_file.name}")

    # ---------- 界面构建 ----------
    def _build_ui(self):
        # 顶部提示默认折叠成一行，点开才显示完整说明，给操作区腾出高度
        tips_bar = Frame(self.root, bg="#fff3cd")
        tips_bar.pack(side=TOP, fill=X)
        self.tip_btn = Button(tips_bar, text="▸ 使用提示（点击展开）", command=self._toggle_tips,
                              bg="#fff3cd", fg="#856404", relief="flat",
                              font=("Microsoft YaHei", 9), padx=8, pady=2)
        self.tip_btn.pack(side=LEFT)
        self.tip_lbl = Label(tips_bar, text=TIPS, justify=LEFT, anchor=W,
                             wraplength=int(1400 * self.dpi_scale),
                             bg="#fff3cd", fg="#856404", padx=10, pady=4,
                             font=("Microsoft YaHei", 8))

        name_frame = Frame(self.root)
        name_frame.pack(side=TOP, fill=X, padx=10, pady=6)
        Label(name_frame, text="任务名称：", font=("Microsoft YaHei", 10)).pack(side=LEFT)
        self.var_name = StringVar(value=self.task["name"])
        Entry(name_frame, textvariable=self.var_name, width=24, font=("Microsoft YaHei", 10)).pack(side=LEFT, padx=4)
        self.var_loops = IntVar(value=1)
        Label(name_frame, text="循环次数(0=无限)：", font=("Microsoft YaHei", 10)).pack(side=LEFT, padx=(20, 0))
        ttk.Spinbox(name_frame, from_=0, to=999, textvariable=self.var_loops, width=6).pack(side=LEFT)

        # 底部操作栏 + 日志区：先于中间区 pack，任何窗口高度下都固定可见
        bottom = Frame(self.root)
        bottom.pack(side=BOTTOM, fill=X, padx=10, pady=6)
        ops = Frame(bottom)
        ops.pack(fill=X, pady=4)
        for text, cmd in [
            ("导出任务(zip)", self.export_task),
            ("导入任务", self.import_task), ("🎥 录制生成步骤", self.start_recording),
            ("⏹ 停止录制", self.stop_recording),
            ("运行", self.run_task), ("停止(F12)", self.stop_task),
            ("⚡ 站点编码回填", self.open_structured_fill),
        ]:
            color = ("#27ae60" if text == "运行" else
                     "#c0392b" if text.startswith("停止(") else
                     "#8e44ad" if text == "🎥 录制生成步骤" else
                     "#e67e22" if text == "⏹ 停止录制" else
                     "#16a085" if text.startswith("⚡") else "#3498db")
            btn = Button(ops, text=text, command=cmd, fg="white", bg=color,
                         font=("Microsoft YaHei", 10), padx=10)
            btn.pack(side=LEFT, padx=4)
            if text == "🎥 录制生成步骤":
                self.btn_record = btn
            elif text == "⏹ 停止录制":
                self.btn_stop_record = btn
                btn.config(state=DISABLED)

        log_header = Frame(bottom)
        log_header.pack(fill=X, pady=(2, 0))
        Label(log_header, text="日志（自动保存在 exe 同级 logs 目录）",
              font=("Microsoft YaHei", 10, "bold")).pack(side=LEFT)
        Button(log_header, text="导出日志/排查包", command=self.export_diagnostic_bundle,
               fg="white", bg="#e67e22", font=("Microsoft YaHei", 9, "bold")).pack(side=RIGHT, padx=2)

        log_frame = Frame(bottom)
        log_frame.pack(fill=X)
        self.log_text = Text(log_frame, height=5, font=("Consolas", 9))
        self.log_text.pack(side=LEFT, fill=BOTH, expand=True)
        log_sb = Scrollbar(log_frame)
        log_sb.pack(side=RIGHT, fill=Y)
        self.log_text.config(yscrollcommand=log_sb.set)
        log_sb.config(command=self.log_text.yview)

        mid = Frame(self.root)
        mid.pack(side=TOP, fill=BOTH, expand=True, padx=10, pady=4)

        left = Frame(mid, width=430)
        left.pack(side=LEFT, fill=BOTH, expand=True, padx=(0, 6))
        Label(left, text="步骤列表（按顺序执行）", font=("Microsoft YaHei", 10, "bold")).pack(anchor=W)

        list_frame = Frame(left)
        list_frame.pack(fill=BOTH, expand=True, pady=4)
        self.listbox = Listbox(list_frame, selectmode=SINGLE, font=("Microsoft YaHei", 10))
        self.listbox.pack(side=LEFT, fill=BOTH, expand=True)
        sb = Scrollbar(list_frame)
        sb.pack(side=RIGHT, fill=Y)
        self.listbox.config(yscrollcommand=sb.set)
        sb.config(command=self.listbox.yview)
        self.listbox.bind("<<ListboxSelect>>", self.on_select)

        ops1 = Frame(left)
        ops1.pack(fill=X, pady=2)
        for text, cmd in [("↑ 上移", self.move_up), ("↓ 下移", self.move_down), ("删除", self.delete_step)]:
            Button(ops1, text=text, command=cmd, font=("Microsoft YaHei", 9)).pack(side=LEFT, padx=2)
        ops2 = Frame(left)
        ops2.pack(fill=X, pady=4)
        self.btn_add = Button(ops2, text="＋ 添加步骤", command=self.add_step,
                              fg="white", bg="#27ae60", font=("Microsoft YaHei", 10, "bold"))
        self.btn_add.pack(side=LEFT, padx=2)
        ttk.Checkbutton(
            ops2, variable=self.auto_skip_var, command=self._on_auto_skip_change,
            text="步骤失败自动跳过（不弹「是/否」窗口，跳过并继续运行下一步）",
        ).pack(side=LEFT, padx=(10, 2))

        # 右：步骤编辑（Canvas + 滚动条，内容再长也能上下滚动到，不再被窗口裁掉）
        right = Frame(mid, width=600)
        right.pack(side=LEFT, fill=BOTH, expand=True, padx=(6, 0))
        ed_header = Frame(right)
        ed_header.pack(fill=X)
        Label(ed_header, text="步骤编辑（按下方顺序执行，留空即跳过；可上下滚动）",
              font=("Microsoft YaHei", 10, "bold")).pack(side=LEFT, anchor=W)
        b = Button(ed_header, text="💾 保存并下一步", command=self.save_and_next_step,
                   fg="white", bg="#2980b9", font=("Microsoft YaHei", 9, "bold"))
        b.pack(side=RIGHT, padx=2)
        self.step_save_btns = [b]
        ed_box = Frame(right, relief="groove", bd=1)
        ed_box.pack(fill=BOTH, expand=True, pady=4)
        self.editor_canvas = Canvas(ed_box, highlightthickness=0, bd=0)
        ed_sb = Scrollbar(ed_box, orient=VERTICAL, command=self.editor_canvas.yview)
        ed_sb.pack(side=RIGHT, fill=Y)
        self.editor_canvas.pack(side=LEFT, fill=BOTH, expand=True)
        self.editor_canvas.config(yscrollcommand=ed_sb.set)
        self.editor = Frame(self.editor_canvas)
        self._editor_win = self.editor_canvas.create_window((0, 0), window=self.editor, anchor=NW)
        self.editor.bind("<Configure>", lambda e: self._sync_editor_scroll())
        self.editor_canvas.bind("<Configure>", self._on_editor_canvas_configure)

    # ---------- 自适应与滚动辅助 ----------
    def _toggle_tips(self):
        self.tips_expanded = not self.tips_expanded
        if self.tips_expanded:
            self.tip_lbl.pack(fill=X)
            self.tip_btn.config(text="▾ 收起使用提示")
        else:
            self.tip_lbl.pack_forget()
            self.tip_btn.config(text="▸ 使用提示（点击展开）")

    def _on_editor_canvas_configure(self, event):
        self.editor_canvas.itemconfig(self._editor_win, width=event.width)
        self._sync_editor_scroll()

    def _sync_editor_scroll(self):
        canvas = getattr(self, "editor_canvas", None)
        if canvas is None:
            return
        canvas.configure(scrollregion=canvas.bbox("all"))
        self._bind_mousewheel(self.editor)

    def _bind_mousewheel(self, widget):
        widget.bind("<MouseWheel>", self._on_editor_wheel)
        for child in widget.winfo_children():
            self._bind_mousewheel(child)

    def _on_editor_wheel(self, event):
        steps = -1 if event.delta > 0 else 1
        self.editor_canvas.yview_scroll(steps * 3, "units")

    # ---------- 步骤列表 ----------
    def _refresh_list(self):
        self.listbox.delete(0, END)
        for i, step in enumerate(self.task["steps"], start=1):
            self.listbox.insert(END, f"{i}. {step_summary(step)}")

    def on_select(self, event):
        sel = self.listbox.curselection()
        if not sel:
            return
        target = sel[0]
        if target == self.current_index:
            return
        self._commit_editor()  # 切换步骤前先保存当前编辑区，避免勾选/输入丢失
        # _commit_editor 会重建列表并把蓝色高亮设回旧步骤，这里必须恢复到用户实际点击的步骤，
        # 否则第一次点击时右侧编辑区已切换、左侧蓝色条却仍停在原处，需要点第二次才移过来
        self.current_index = target
        self.listbox.selection_clear(0, END)
        self.listbox.selection_set(target)
        self.listbox.see(target)
        self._show_editor(self.task["steps"][target])

    def add_step(self, commit: bool = True):
        if commit:
            self._commit_editor()
        step = new_step("general")
        self.task["steps"].append(step)
        self._refresh_list()
        idx = len(self.task["steps"]) - 1
        self.listbox.selection_clear(0, END)
        self.listbox.selection_set(idx)
        self.listbox.see(idx)
        self.current_index = idx
        self._show_editor(step)
        self._event("ui_add_step", f"已添加第 {idx + 1} 步（通用步骤）", extra={"step": idx + 1})

    def save_and_next_step(self):
        """保存当前步骤后自动跳到下一步；已是最后一步则自动新增一步并跳过去。"""
        if getattr(self, "running", False) or getattr(self, "recording", False):
            messagebox.showinfo("提示", "任务正在运行或录制中，请先停止后再编辑步骤")
            return
        self._commit_editor()
        idx = self.current_index
        if idx is None:
            self.add_step(commit=False)
            return
        if idx >= len(self.task["steps"]) - 1:
            prev = idx + 1
            self.add_step(commit=False)
            self._event("ui_save_next_step",
                        f"第 {prev} 步已保存，自动新增并进入第 {prev + 1} 步",
                        extra={"saved_step": prev, "next_step": prev + 1, "created": True},
                        level="OK")
            return
        nxt = idx + 1
        self.listbox.selection_clear(0, END)
        self.listbox.selection_set(nxt)
        self.listbox.see(nxt)
        self.current_index = nxt
        self._show_editor(self.task["steps"][nxt])
        self._event("ui_save_next_step",
                    f"第 {idx + 1} 步已保存，自动进入第 {nxt + 1} 步",
                    extra={"saved_step": idx + 1, "next_step": nxt + 1, "created": False},
                    level="OK")

    def delete_step(self):
        self._commit_editor()
        if self.current_index is None:
            messagebox.showinfo("提示", "请先选中一个步骤")
            return
        step = self.task["steps"][self.current_index]
        if messagebox.askyesno("确认", f"删除步骤「{step_summary(step)}」？"):
            del self.task["steps"][self.current_index]
            self.current_index = None
            self._refresh_list()
            self._show_editor(None)
            self._event("ui_delete_step", f"已删除步骤：{step_summary(step)}")

    def move_up(self):
        self._commit_editor()
        i = self.current_index
        if i is None or i <= 0:
            return
        steps = self.task["steps"]
        steps[i - 1], steps[i] = steps[i], steps[i - 1]
        self.current_index = i - 1
        self._refresh_list()
        self.listbox.selection_set(self.current_index)
        self._event("ui_move_step", f"第 {i + 1} 步已上移到第 {i} 步")

    def move_down(self):
        self._commit_editor()
        i = self.current_index
        if i is None or i >= len(self.task["steps"]) - 1:
            return
        steps = self.task["steps"]
        steps[i + 1], steps[i] = steps[i], steps[i + 1]
        self.current_index = i + 1
        self._refresh_list()
        self.listbox.selection_set(self.current_index)
        self._event("ui_move_step", f"第 {i + 1} 步已下移到第 {i + 2} 步")

    # ---------- 步骤编辑区 ----------
    def _clear_editor(self):
        for w in list(self.editor.winfo_children()):
            w.destroy()
        self._editor_vars = {}
        self._sync_editor_scroll()
        self.editor_canvas.yview_moveto(0)

    def _row(self, label, widget, parent=None):
        """把标签和控件放在同一行框架内。

        widget 可以是控件实例，也可以是接收 parent 的工厂函数（推荐）。
        控件必须以 f 为父级创建，否则会跑到整个编辑区导致错位。
        """
        f = Frame(parent or self.editor)
        f.pack(fill=X, padx=10, pady=3)
        Label(f, text=label, width=16, anchor=W, font=("Microsoft YaHei", 9)).pack(side=LEFT)
        if callable(widget):
            widget = widget(f)
        widget.pack(side=LEFT, fill=X, expand=True)
        return widget

    def _section(self, text):
        Label(self.editor, text=text, font=("Microsoft YaHei", 10, "bold"),
              fg="#2980b9").pack(anchor=W, padx=10, pady=(8, 2))

    def _show_editor(self, step: dict | None):
        self._clear_editor()
        if step is None:
            Label(self.editor, text="请先在左侧点「＋ 添加步骤」",
                  fg="#999", font=("Microsoft YaHei", 10)).pack(pady=30)
            self._sync_editor_scroll()
            return

        # ===== 1. 粘贴截图框选鼠标动作位置 =====
        self._section("① 鼠标动作位置（截图后按 Ctrl+V 粘贴，填了才执行）")
        tpl = StringVar(value=step.get("template", ""))

        def _template_row(parent):
            f = Frame(parent)
            Entry(f, textvariable=tpl, font=("Microsoft YaHei", 9)).pack(
                side=LEFT, fill=X, expand=True)
            Button(f, text="👁 查看", command=self._view_click_position,
                   fg="white", bg="#2980b9", font=("Microsoft YaHei", 9, "bold")
                   ).pack(side=LEFT, padx=(6, 0))
            return f

        self._row("点击位置图片：", _template_row)
        Label(self.editor, text="　先截图（Win+Shift+S / 微信截图），点上方输入框按 Ctrl+V 粘贴，再框选落点；点「👁 查看」可看粘贴的完整原图、红框框选区域和红色十字/黄点落点",
              wraplength=560, justify=LEFT, font=("Microsoft YaHei", 8), fg="#7f8c8d").pack(padx=16, pady=0, anchor=W)
        self._editor_vars["template"] = tpl

        # 落点提示（在图片上框内单击可调整）
        self._editor_vars["click_rx"] = DoubleVar(value=float(step.get("click_rx", 0.5) or 0.5))
        self._editor_vars["click_ry"] = DoubleVar(value=float(step.get("click_ry", 0.5) or 0.5))
        self._editor_vars["capture_marked"] = StringVar(value=str(step.get("capture_marked", "") or ""))
        self._editor_vars["capture_orig"] = StringVar(value=str(step.get("capture_orig", "") or ""))
        pv = StringVar(value="")
        self._editor_vars["click_point_label"] = pv
        lbl = Label(self.editor, textvariable=pv, font=("Microsoft YaHei", 9), fg="#7f8c8d")
        lbl.pack(padx=16, pady=2, anchor=W)
        Button(self.editor, text="重置为框中心", command=self._reset_click_point,
               font=("Microsoft YaHei", 8)).pack(padx=16, pady=1, anchor=W)
        self._update_click_point_label()

        # 多轮不同点击位置：和下面的多轮输入表格一样，按循环次数分别设置
        pos_box = Frame(self.editor)
        pos_box.pack(padx=16, pady=(4, 0), anchor=W, fill=X)
        Label(pos_box, text="　按循环次数分别设置点击位置（第 1 次点哪里、第 2 次点哪里…；设 N 个后第 N+1 次回到第 1 个）",
              font=("Microsoft YaHei", 8, "bold"), fg="#16a085").pack(anchor=W)
        self.btn_add_loop_pos = Button(
            pos_box, text="➕ 添加第 1 次循环位置", command=self._add_loop_position,
            fg="white", bg="#16a085", font=("Microsoft YaHei", 9, "bold"), padx=8)
        self.btn_add_loop_pos.pack(anchor=W, pady=(3, 2))
        self.loop_pos_frame = Frame(pos_box)
        self.loop_pos_frame.pack(anchor=W, fill=X)
        self._render_loop_positions(step)
        Label(pos_box,
              text="　设置 N 个位置后第 1~N 轮依次使用，第 N+1 轮自动回到第 1 个位置循环（和输入表格一致）；"
                   "尚未设置时沿用上方默认点击位置。每轮位置先截图（Win+Shift+S）再按 Ctrl+V 框选，"
                   "鼠标动作和识图复核仍按本步统一设置。",
              wraplength=540, justify=LEFT, font=("Microsoft YaHei", 8), fg="#7f8c8d").pack(
            anchor=W, pady=(0, 2))

        ca = StringVar(value=get_click_action(step))

        def _mouse_action_group(parent):
            box = Frame(parent)
            for i, (key, text) in enumerate(CLICK_ACTION_UI.items()):
                ttk.Radiobutton(box, variable=ca, value=key, text=text,
                                command=self._commit_editor).grid(
                    row=i // 2, column=i % 2, sticky=W, padx=(0, 10), pady=2)
            return box

        self._row("鼠标动作：", _mouse_action_group)
        Label(self.editor,
              text="　「仅移动到此位置」= 只移动不点；「按住左键拖动 / 拖滚动条」= 到落点按住左键不放拖到下方设定的终点再松开；"
                   "「滚轮」= 到落点后按设定格数滚动。录制生成时会自动填好这些参数。",
              wraplength=540, justify=LEFT, font=("Microsoft YaHei", 8), fg="#7f8c8d").pack(
            padx=16, pady=0, anchor=W)
        self._editor_vars["click_action"] = ca

        # 拖动 / 滚轮的复原参数（录制生成或手工修改都在这里调整）
        drag_box = Frame(self.editor)
        drag_box.pack(padx=16, pady=(4, 0), anchor=W, fill=X)
        Label(drag_box, text="　拖动 / 滚轮复原参数",
              font=("Microsoft YaHei", 8, "bold"), fg="#16a085").pack(anchor=W)
        drow = Frame(drag_box)
        drow.pack(anchor=W, pady=(2, 0))
        Label(drow, text="拖动水平位移(px)：", font=("Microsoft YaHei", 9)).pack(side=LEFT)
        ddx = IntVar(value=int(float(step.get("drag_dx", 0) or 0)))
        ttk.Spinbox(drow, from_=-4000, to=4000, increment=10, textvariable=ddx,
                    width=8).pack(side=LEFT, padx=(2, 10))
        Label(drow, text="垂直位移(px)：", font=("Microsoft YaHei", 9)).pack(side=LEFT)
        ddy = IntVar(value=int(float(step.get("drag_dy", 0) or 0)))
        ttk.Spinbox(drow, from_=-4000, to=4000, increment=10, textvariable=ddy,
                    width=8).pack(side=LEFT, padx=(2, 10))
        Label(drow, text="按住时长(秒)：", font=("Microsoft YaHei", 9)).pack(side=LEFT)
        ddur = DoubleVar(value=float(step.get("drag_duration", 0.5) or 0.5))
        ttk.Spinbox(drow, from_=0.1, to=10.0, increment=0.1, textvariable=ddur,
                    width=6).pack(side=LEFT, padx=(2, 0))
        self._editor_vars["drag_dx"] = ddx
        self._editor_vars["drag_dy"] = ddy
        self._editor_vars["drag_duration"] = ddur

        wrow = Frame(drag_box)
        wrow.pack(anchor=W, pady=(3, 0))
        Label(wrow, text="滚轮格数：", font=("Microsoft YaHei", 9)).pack(side=LEFT)
        wclk = IntVar(value=max(1, abs(int(step.get("wheel_clicks", 0) or 0))))
        ttk.Spinbox(wrow, from_=1, to=60, increment=1, textvariable=wclk,
                    width=6).pack(side=LEFT, padx=(2, 8))
        Button(wrow, text="🕒 查看录制原始动作时间线", command=self._view_recorded_trace,
               fg="white", bg="#8e44ad", font=("Microsoft YaHei", 8, "bold"),
               padx=6).pack(side=LEFT)
        self._editor_vars["wheel_clicks"] = wclk
        Label(drag_box,
              text="　录制时的位移按当时屏幕分辨率保存，回放会按屏幕大小等比缩放；"
                   "「👁 查看」里绿色箭头 = 拖动终点。拖动滚动条、拖选文字后按 Ctrl+C 复制、"
                   "按住拖文件都会按原始先后顺序分别生成步骤。",
              wraplength=540, justify=LEFT, font=("Microsoft YaHei", 8), fg="#7f8c8d").pack(
            anchor=W, pady=(2, 2))

        # ===== 2. 输入文字 =====
        self._section("② 输入文字（填了才输入）")
        txt = StringVar(value=step.get("text", ""))
        self._row("输入内容：", lambda p: Entry(p, textvariable=txt, font=("Microsoft YaHei", 9)))
        Label(self.editor, text="　直接粘贴到当前光标处（剪贴板 Ctrl+V，非模拟键盘），支持中文、符号、换行",
              font=("Microsoft YaHei", 8), fg="#7f8c8d").pack(padx=16, pady=0, anchor=W)
        self._editor_vars["text"] = txt
        ic = BooleanVar(value=bool(step.get("input_from_clipboard", False)))
        self._row("用最近复制的内容：", lambda p: ttk.Checkbutton(
            p, variable=ic,
            text="勾选 = 不输入上方固定文字，直接粘贴前面「逐行复制 / Ctrl+C」复制到的内容",
            command=self._commit_editor))
        self._editor_vars["input_from_clipboard"] = ic
        Label(self.editor,
              text="　配合「逐行复制」：每轮先复制表格当前行，到搜索框这步勾此项，就会把该行内容粘进搜索框；不改写剪贴板，后面仍可粘贴查询结果。",
              wraplength=540, justify=LEFT, font=("Microsoft YaHei", 8), fg="#7f8c8d").pack(
            padx=16, pady=0, anchor=W)
        clear = BooleanVar(value=bool(step.get("clear_first", True) and not step.get("append_prev", False)))
        self._row("输入前先清空：", lambda p: ttk.Checkbutton(
            p, variable=clear,
            command=lambda: (ap.set(False) if clear.get() else None, self._commit_editor())))
        self._editor_vars["clear_first"] = clear
        ap = BooleanVar(value=bool(step.get("append_prev", False)))
        self._row("逐轮追加：", lambda p: ttk.Checkbutton(
            p, variable=ap,
            text="勾选 = 接在上一轮内容后面（不清空、光标移到末尾再输入；与「④ 按键」区追加同步）",
            command=lambda: (clear.set(False) if ap.get() else None, self._commit_editor())))
        self._editor_vars["append_prev"] = ap

        # 每轮不同输入：由软件生成 xlsx，填好后导入
        sheet_btns = Frame(self.editor)
        sheet_btns.pack(padx=16, pady=(4, 1), anchor=W)
        Button(sheet_btns, text="📄 生成输入表格(xlsx)", command=self.generate_input_sheet,
               fg="white", bg="#16a085", font=("Microsoft YaHei", 9, "bold"), padx=8).pack(side=LEFT, padx=(0, 6))
        Button(sheet_btns, text="📥 导入输入表格(xlsx)", command=self.import_input_sheet,
               fg="white", bg="#2980b9", font=("Microsoft YaHei", 9, "bold"), padx=8).pack(side=LEFT)
        self.input_sheet_lbl = Label(self.editor, text="", font=("Microsoft YaHei", 8),
                                     fg="#16a085", anchor=W, justify=LEFT)
        self.input_sheet_lbl.pack(padx=16, pady=1, anchor=W)
        self._refresh_input_sheet_status()
        Label(self.editor,
              text="　每次循环不同输入：无需先填默认输入，直接点「生成输入表格」导出 xlsx，"
                   "照表填写第几次循环分别输入什么；保存后点「导入输入表格」或直接运行均生效；"
                   "留空 = 沿用本步默认输入内容（默认也空则不输入）。",
              wraplength=540, justify=LEFT, font=("Microsoft YaHei", 8), fg="#7f8c8d").pack(padx=16, pady=0, anchor=W)

        # ===== 3. 上传文件夹 =====
        self._section("③ 上传文件夹（填了则弹出「选择文件」时自动接入）")
        fp = StringVar(value=step.get("file_path", ""))
        self._row("文件夹路径：", lambda p: Entry(p, textvariable=fp, font=("Microsoft YaHei", 9)))
        Button(self.editor, text="📂 浏览选择要上传的文件夹",
               command=lambda: self._browse_folder(fp),
               fg="white", bg="#16a085", font=("Microsoft YaHei", 9)).pack(padx=16, pady=2, anchor=W)
        self._editor_vars["file_path"] = fp
        ua = BooleanVar(value=bool(step.get("upload_all", False)))
        self._row("一次上传全部：", lambda p: ttk.Checkbutton(p, variable=ua,
                                                      text="勾选 = 一次全选文件夹所有文件；不勾 = 每轮按顺序传 1 个",
                                                      command=self._commit_editor))
        self._editor_vars["upload_all"] = ua
        Label(self.editor,
              text="　不勾时：只有 1 个文件则每轮都传它；多个文件按序第 1 轮传第 1 个、第 2 轮传第 2 个……传完最后一个回到第 1 个。",
              wraplength=440, justify=LEFT, font=("Microsoft YaHei", 8), fg="#7f8c8d").pack(padx=16, pady=0, anchor=W)

        # ===== 4. 按键 =====
        self._section("④ 按键（选了才按）")
        kv = StringVar(value=step.get("key", ""))
        self._row("按键名：", lambda p: ttk.Combobox(p, textvariable=kv, values=KEY_CHOICES,
                                                font=("Microsoft YaHei", 10)))
        Label(self.editor,
              text="　下拉可选全部常用键与快捷键；也可直接输入组合键（用 + 连接，如 ctrl+v、alt+f4、win+r）。",
              wraplength=440, justify=LEFT, font=("Microsoft YaHei", 8), fg="#7f8c8d").pack(
                  padx=16, pady=0, anchor=W)
        self._editor_vars["key"] = kv

        pra = BooleanVar(value=bool(step.get("paste_row_auto", False)))
        cra = BooleanVar(value=bool(step.get("copy_row_auto", False)))

        def _on_row_mode(which):
            if which == "paste" and pra.get():
                cra.set(False)
            elif which == "copy" and cra.get():
                pra.set(False)
            self._commit_editor()

        self._row("逐行复制：", lambda p: ttk.Checkbutton(
            p, variable=cra, text="勾选 = 按循环次数自动下移行再复制该行（按键留空自动 ctrl+c）",
            command=lambda: _on_row_mode("copy")))
        self._editor_vars["copy_row_auto"] = cra
        self._row("逐行粘贴：", lambda p: ttk.Checkbutton(
            p, variable=pra, text="勾选 = 按循环次数自动下移行再粘贴（按键留空自动 ctrl+v）",
            command=lambda: _on_row_mode("paste")))
        self._editor_vars["paste_row_auto"] = pra
        prs = IntVar(value=max(1, int(step.get("paste_row_stride", 1) or 1)))
        self._row("每轮下移行数：", lambda p: ttk.Spinbox(
            p, from_=1, to=1000, increment=1, textvariable=prs, width=6))
        self._editor_vars["paste_row_stride"] = prs
        self._row("追加到上轮后面：", lambda p: ttk.Checkbutton(
            p, variable=ap, text="勾选 = 光标移到末尾再输入/粘贴，接在上一轮内容后面（不覆盖）",
            command=self._commit_editor))
        Label(self.editor,
              text="　逐行用法：本步「① 鼠标动作位置」先框选第一行首格（如 A1 或 G1），勾选「逐行粘贴」或「逐行复制」，"
                   "按键留空会自动补 ctrl+v / ctrl+c；第 1 轮第 1 行，第 2 轮下移 1 行到第 2 行，第 3 轮第 3 行……"
                   "下移行数填 2 则第 1、3、5 行。追加用法：勾选「追加到上轮后面」后，第 1 轮「哈哈」、"
                   "第 2 轮「方法」、第 3 轮「试试」会依次接成「哈哈方法试试」。",
              wraplength=440, justify=LEFT, font=("Microsoft YaHei", 8), fg="#7f8c8d").pack(
                  padx=16, pady=0, anchor=W)

        # ===== 5. 等待 =====
        self._section("⑤ 等待（大于 0 才等待）")
        sv = DoubleVar(value=float(step.get("seconds", 0) or 0))
        self._row("等待秒数：", lambda p: ttk.Spinbox(p, from_=0, to=300, increment=0.5,
                                                textvariable=sv, width=8))
        self._editor_vars["seconds"] = sv
        Label(self.editor,
              text="　本步其他动作（鼠标/输入/上传/按键）全部完成后再暂停的秒数，用来等页面或窗口加载；0 = 不等待。",
              wraplength=440, justify=LEFT, font=("Microsoft YaHei", 8), fg="#7f8c8d").pack(padx=16, pady=0, anchor=W)

        # 通用参数
        self._section("识图复核与匹配参数")
        iv = BooleanVar(value=bool(step.get("image_verify", True)))
        self._row("识图复核：", lambda p: ttk.Checkbutton(
            p, variable=iv, text="勾选 = 核对框选区域+周围环境+落点特征，确认是同一目标才点击",
            command=self._commit_editor))
        self._editor_vars["image_verify"] = iv
        Label(self.editor,
              text="　识图复核会同时比对框选区域、周围一圈内容和落点局部，避免相似图标/按钮点错到旁边。",
              wraplength=440, justify=LEFT, font=("Microsoft YaHei", 8), fg="#7f8c8d").pack(padx=16, pady=0, anchor=W)

        conf = DoubleVar(value=float(step.get("confidence", 0.8) or 0.8))
        self._row("置信度(0.5-1)：", lambda p: ttk.Scale(p, from_=0.5, to=1.0, variable=conf))
        self._editor_vars["confidence"] = conf

        retries = IntVar(value=int(step.get("retries", 3) or 3))
        self._row("找不到时重试：", lambda p: ttk.Spinbox(p, from_=0, to=10, textvariable=retries, width=6))
        self._editor_vars["retries"] = retries

        wait_after = DoubleVar(value=float(step.get("wait_after", 1) or 0))
        self._row("动作后等待(秒)：", lambda p: ttk.Spinbox(p, from_=0, to=60, increment=0.5,
                                                      textvariable=wait_after, width=6))
        self._editor_vars["wait_after"] = wait_after
        Label(self.editor,
              text="　仅「鼠标动作」完成后生效（默认 1 秒），等新窗口、文件对话框或页面响应；本步没有鼠标动作则不等待。",
              wraplength=440, justify=LEFT, font=("Microsoft YaHei", 8), fg="#7f8c8d").pack(padx=16, pady=0, anchor=W)

        self._sync_editor_scroll()
        self.editor_canvas.yview_moveto(0)

    def _update_click_point_label(self):
        """刷新界面上显示的点击点位置。"""
        if "click_point_label" not in self._editor_vars:
            return
        rx = float(self._editor_vars["click_rx"].get())
        ry = float(self._editor_vars["click_ry"].get())
        if abs(rx - 0.5) < 0.02 and abs(ry - 0.5) < 0.02:
            text = "鼠标落点：框内中心"
        else:
            text = f"鼠标落点：框内 横向{int(rx*100)}% / 纵向{int(ry*100)}%"
        self._editor_vars["click_point_label"].set(text)

    def _reset_click_point(self):
        self._editor_vars["click_rx"].set(0.5)
        self._editor_vars["click_ry"].set(0.5)
        self._update_click_point_label()
        self._log("INFO", "鼠标点击点已重置为框选区域中心")

    @staticmethod
    def _marked_preview(img: Image.Image, cx: float, cy: float,
                        box: tuple | None = None,
                        end_xy: tuple[float, float] | None = None) -> Image.Image:
        """在图片副本上画红框 + 红色十字 + 黄色圆点，拖动动作另画绿色箭头与终点。"""
        out = img.convert("RGB").copy()
        d = ImageDraw.Draw(out)
        w, h = out.size
        lw = max(2, int(min(w, h) * 0.008))
        if box:
            d.rectangle((max(0, int(box[0])), max(0, int(box[1])),
                         min(w - 1, int(box[2])), min(h - 1, int(box[3]))),
                        outline=(255, 0, 0), width=lw + 1)
        x, y = int(round(cx)), int(round(cy))
        arm = max(12, int(min(w, h) * 0.08))
        d.line((x - arm, y, x + arm, y), fill=(255, 0, 0), width=lw)
        d.line((x, y - arm, x, y + arm), fill=(255, 0, 0), width=lw)
        r = max(4, lw * 2)
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 200, 0),
                  outline=(255, 0, 0), width=max(1, lw // 2))
        if end_xy is not None:
            ex, ey = int(round(end_xy[0])), int(round(end_xy[1]))
            ex, ey = min(max(0, ex), w - 1), min(max(0, ey), h - 1)
            d.line((x, y, ex, ey), fill=(0, 180, 60), width=max(2, lw))
            er = max(5, r)
            d.ellipse((ex - er, ey - er, ex + er, ey + er), fill=(0, 220, 80),
                      outline=(0, 120, 40), width=max(1, lw // 2))
        return out

    @staticmethod
    def _resolve_view_image(rel, bases):
        """在任务目录 / 日志目录下解析图片相对路径，找不到返回 None。"""
        if not rel:
            return None
        p = Path(str(rel))
        if p.is_absolute():
            return p if p.is_file() else None
        for base in bases:
            cand = Path(base) / p
            if cand.is_file():
                return cand
        return None

    # ---------- 按循环次数分别设置点击位置 ----------
    def _current_step(self):
        if self.current_index is None or not (0 <= self.current_index < len(self.task["steps"])):
            return None
        return self.task["steps"][self.current_index]

    def _next_loop_position_no(self, step):
        positions = step.get("loop_positions") if isinstance(step.get("loop_positions"), dict) else {}
        nums = {int(k) for k in positions if str(k).isdigit() and int(k) > 0}
        if not nums:
            return 1
        for n in range(1, max(nums) + 2):
            if n not in nums:
                return n
        return max(nums) + 1

    def _render_loop_positions(self, step=None):
        frame = getattr(self, "loop_pos_frame", None)
        add_btn = getattr(self, "btn_add_loop_pos", None)
        if frame is None:
            return
        try:
            for w in list(frame.winfo_children()):
                w.destroy()
        except Exception:
            return
        step = step if step is not None else self._current_step()
        if step is None:
            return
        positions = step.get("loop_positions")
        if not isinstance(positions, dict):
            positions = {}
        nums = sorted(int(k) for k in positions if str(k).isdigit() and int(k) > 0)
        if add_btn is not None:
            add_btn.config(text=f"➕ 添加第 {self._next_loop_position_no(step)} 次循环位置")
        for n in nums:
            pos = positions.get(str(n)) or {}
            row = Frame(frame)
            row.pack(anchor=W, fill=X, pady=2)
            Label(row, text=f"第 {n} 次循环：", font=("Microsoft YaHei", 9, "bold"),
                  fg="#2980b9").pack(side=LEFT)
            tpl_name = Path(str(pos.get("template") or "")).name or "未设置"
            Label(row, text=tpl_name, font=("Microsoft YaHei", 8), fg="#7f8c8d",
                  width=28, anchor=W).pack(side=LEFT, padx=(2, 4))
            Button(row, text="📷 框选", command=lambda k=n: self._pick_loop_position(k),
                   font=("Microsoft YaHei", 8), padx=5).pack(side=LEFT, padx=(0, 3))
            Button(row, text="👁 查看", command=lambda k=n: self._view_loop_position(k),
                   font=("Microsoft YaHei", 8), padx=5).pack(side=LEFT, padx=(0, 3))
            Button(row, text="✕ 删除", command=lambda k=n: self._remove_loop_position(k),
                   font=("Microsoft YaHei", 8), fg="#c0392b", padx=5).pack(side=LEFT)

    def _add_loop_position(self):
        self._commit_editor()
        step = self._current_step()
        if step is None:
            return
        n = self._next_loop_position_no(step)
        positions = step.get("loop_positions")
        if not isinstance(positions, dict):
            positions = {}
            step["loop_positions"] = positions
        positions[str(n)] = {"template": "", "click_rx": 0.5, "click_ry": 0.5}
        self._render_loop_positions(step)
        self._refresh_list()
        self._event("ui_add_loop_position", f"已添加「第 {n} 次循环」点击位置，等待截图框选",
                    extra={"loop_no": n}, level="INFO")
        img = _clipboard_image()
        if img is not None:
            var = StringVar(value="")
            self._paste_and_select(f"template_loop{n}", var, img=img, loop_no=n)
        else:
            self._pending_loop_paste = n
            messagebox.showinfo(
                "请截图并按 Ctrl+V",
                f"已添加「第 {n} 次循环」的点击位置。\n\n"
                "请先截图（Win+Shift+S / 微信截图），然后回到本窗口按 Ctrl+V 粘贴并框选落点。\n"
                "（也可以先截好图，再点这一行的「📷 框选」）")

    def _pick_loop_position(self, loop_no):
        self._commit_editor()
        step = self._current_step()
        if step is None:
            return
        img = _clipboard_image()
        if img is None:
            self._pending_loop_paste = loop_no
            messagebox.showinfo(
                "请截图并按 Ctrl+V",
                f"请先截图（Win+Shift+S），再回到本窗口按 Ctrl+V 为第 {loop_no} 次循环框选点击位置。")
            return
        pos = (step.get("loop_positions") or {}).get(str(loop_no)) or {}
        var = StringVar(value=str(pos.get("template", "") or ""))
        self._paste_and_select(f"template_loop{loop_no}", var, img=img, loop_no=loop_no)

    def _remove_loop_position(self, loop_no):
        self._commit_editor()
        step = self._current_step()
        if step is None:
            return
        positions = step.get("loop_positions")
        if isinstance(positions, dict):
            positions.pop(str(loop_no), None)
        self._render_loop_positions(step)
        self._refresh_list()
        self._event("ui_remove_loop_position",
                    f"已删除「第 {loop_no} 次循环」专属点击位置（该轮沿用默认位置）",
                    extra={"loop_no": loop_no}, level="INFO")

    def _view_loop_position(self, loop_no):
        self._view_click_position(loop_no=loop_no)

    def _view_click_position(self, loop_no=None):
        """查看当前步骤：首项固定展示「粘贴的完整原图 + 红框框选区域 + 红十字/黄点落点」。"""
        pos = {}
        if loop_no is not None:
            pos = ((self._current_step() or {}).get("loop_positions") or {}).get(str(loop_no)) or {}
            rel = str(pos.get("template", "") or "").strip()
            if not rel:
                messagebox.showwarning("没有可查看的图片",
                                       f"第 {loop_no} 次循环还没设置点击位置，请先截图后按 Ctrl+V 框选")
                return
        else:
            rel = str(self._editor_vars["template"].get()).strip() if "template" in self._editor_vars else ""
        if not rel:
            messagebox.showwarning("没有可查看的图片", "请先截图后按 Ctrl+V 粘贴并框选点击位置")
            return
        p = Path(rel)
        if not p.is_absolute():
            p = self.task_dir / p
        if not p.is_file():
            messagebox.showwarning("图片不存在", f"找不到点击位置图片：\n{p}")
            return
        try:
            if loop_no is not None:
                rx = float(pos.get("click_rx", 0.5) or 0.5)
                ry = float(pos.get("click_ry", 0.5) or 0.5)
            else:
                rx = float(self._editor_vars["click_rx"].get()) if "click_rx" in self._editor_vars else 0.5
                ry = float(self._editor_vars["click_ry"].get()) if "click_ry" in self._editor_vars else 0.5
            tpl = Image.open(p)
            tw, th = tpl.size
            cx, cy = tw * rx, th * ry
            rl = getattr(self, "runlog", None)
            bases = [self.task_dir]
            if rl is not None:
                bases += [rl.dir, rl.shots_dir]
            if loop_no is not None:
                step = dict(pos)
            else:
                step = {}
                if self.current_index is not None and 0 <= self.current_index < len(self.task["steps"]):
                    step = dict(self.task["steps"][self.current_index])

                def _ev(key):
                    v = self._editor_vars.get(key)
                    return v.get() if hasattr(v, "get") else v

                for k in ("capture_marked", "capture_full", "capture_orig",
                          "capture_box", "capture_image_size"):
                    if k in self._editor_vars:
                        step[k] = _ev(k)
            box = step.get("capture_box")
            orig_size = step.get("capture_image_size")
            act_key = get_click_action(step)
            rec_screen = step.get("recorded_screen") or []
            drag_dx = float(step.get("drag_dx", 0) or 0)
            drag_dy = float(step.get("drag_dy", 0) or 0)
            items = []

            # 1) 粘贴过来的完整原图（全图、不裁切）+ 红框框选区域 + 红色十字/黄点落点
            full_path = self._resolve_view_image(step.get("capture_marked"), bases)
            draw_mark = False
            if full_path is None:
                full_path = self._resolve_view_image(step.get("capture_full"), bases)
                draw_mark = full_path is not None
            if full_path is None:
                full_path = self._resolve_view_image(step.get("capture_orig"), bases)
                draw_mark = full_path is not None
            if full_path is None and rl is not None and rl.shots_dir.exists():
                cands = sorted(rl.shots_dir.glob("*_框选标注.jpg"),
                               key=lambda f: f.stat().st_mtime, reverse=True)
                if cands:
                    full_path = cands[0]
            if full_path is None and rl is not None and rl.shots_dir.exists():
                cands = sorted(rl.shots_dir.glob("*_原始粘贴截图.jpg"),
                               key=lambda f: f.stat().st_mtime, reverse=True)
                if cands:
                    full_path, draw_mark = cands[0], True

            if full_path is not None:
                full_img = Image.open(full_path).convert("RGB")
                if draw_mark:
                    scaled_box = None
                    if (box and len(box) == 4 and orig_size
                            and float(orig_size[0]) > 0 and float(orig_size[1]) > 0):
                        sx = full_img.width / float(orig_size[0])
                        sy = full_img.height / float(orig_size[1])
                        scaled_box = (box[0] * sx, box[1] * sy,
                                      box[2] * sx, box[3] * sy)
                        fcx = scaled_box[0] + (scaled_box[2] - scaled_box[0]) * rx
                        fcy = scaled_box[1] + (scaled_box[3] - scaled_box[1]) * ry
                    else:
                        fcx, fcy = full_img.width * rx, full_img.height * ry
                    end_xy = None
                    if act_key in DRAG_ACTIONS:
                        if len(rec_screen) >= 2 and float(rec_screen[0]) > 0 and float(rec_screen[1]) > 0:
                            end_xy = (fcx + drag_dx * full_img.width / float(rec_screen[0]),
                                      fcy + drag_dy * full_img.height / float(rec_screen[1]))
                        else:
                            end_xy = (fcx + drag_dx, fcy + drag_dy)
                    full_img = self._marked_preview(full_img, fcx, fcy, scaled_box, end_xy=end_xy)
                rec_note = "｜左上角纯色块 = 录制浮窗遮除区" if full_path.name.startswith("rec_") else ""
                drag_note = (f"｜绿色箭头 = 按住拖动到 ({int(round(drag_dx)):+d},{int(round(drag_dy)):+d})"
                             if act_key in DRAG_ACTIONS else "")
                items.append((
                    "① 粘贴的完整截图（全图；红框 = 框选区域，红色十字 + 黄点 = 起点，绿色箭头 = 拖动终点）",
                    full_img,
                    f"完整原图 {full_img.width}×{full_img.height} 像素｜"
                    f"框内落点：横向{int(rx*100)}% / 纵向{int(ry*100)}%｜{full_path.name}{rec_note}{drag_note}",
                ))
            else:
                items.append((
                    "① 粘贴的完整截图（未找到，请重新截图后 Ctrl+V 框选一次）",
                    self._marked_preview(tpl, cx, cy),
                    "旧步骤没有保留完整原图，重新粘贴并框选后即可在此看到全图与点击位置",
                ))

            # 2) 框选模板放大图 + 落点十字
            zoom = min(4.0, max(1.0, 320 / max(1, tw)))
            big = (tpl.resize((max(1, int(tw * zoom)), max(1, int(th * zoom))),
                              Image.Resampling.LANCZOS) if zoom > 1 else tpl)
            items.append((f"② 框选模板图（{tw}×{th} 像素；红色十字/黄点 = 实际点击位置）",
                          self._marked_preview(big, big.width * rx, big.height * ry),
                          f"点击点：横向{int(rx*100)}% / 纵向{int(ry*100)}%｜{p.name}"))

            # 3) 周围上下文图（带红框与落点）
            ctx_path = p.with_name(p.stem + ".ctx.png")
            if ctx_path.is_file():
                ctx = Image.open(ctx_path)
                pad = context_pad((tw, th))
                items.append(("③ 框选区域及周围环境（红框 = 匹配范围，黄点 = 点击位置）",
                              self._marked_preview(ctx, pad + cx, pad + cy,
                                                   (pad, pad, pad + tw, pad + th)),
                              f"运行时识图复核会比对这块周围环境，确认点的是同一个目标｜{ctx_path.name}"))
        except Exception as e:
            messagebox.showerror("查看失败", f"读取点击位置图片失败：{friendly_error(e)}")
            return

        top = Toplevel(self.root)
        top.title("查看点击位置")
        dpi = getattr(self, "dpi_scale", 1.0)
        sw, sh = top.winfo_screenwidth(), top.winfo_screenheight()
        top.geometry(f"{max(int(640*dpi), min(int(980*dpi), sw-int(60*dpi)))}x"
                     f"{max(int(460*dpi), min(int(780*dpi), sh-int(100*dpi)))}")
        top.transient(self.root)
        top.grab_set()

        Label(top, text=(f"第 {loop_no} 次循环 · " if loop_no else "")
              + "点击位置预览：① 为粘贴的完整原图；红框 = 框选区域，红色十字 + 黄点 = 起点，绿色箭头 = 拖动终点",
              fg="white", bg="#c0392b", font=("Microsoft YaHei", 10), pady=6).pack(fill=X)

        container = Frame(top)
        container.pack(fill=BOTH, expand=True)
        cv = Canvas(container, bg="#f4f6f7", highlightthickness=0)
        sb = Scrollbar(container, orient=VERTICAL, command=cv.yview)
        cv.config(yscrollcommand=sb.set)
        cv.pack(side=LEFT, fill=BOTH, expand=True)
        sb.pack(side=RIGHT, fill=Y)
        inner = Frame(cv, bg="#f4f6f7")
        win_id = cv.create_window(0, 0, window=inner, anchor="nw")

        photos = []
        top._preview_photos = photos  # 窗口存活期间一直持有 PhotoImage 引用，防止被回收变白框
        max_w = max(320, min(int(880 * dpi), int(sw * 0.72)))
        max_h = max(240, int(sh * 0.62))
        for item_i, (title, im, note) in enumerate(items):
            Label(inner, text=title, font=("Microsoft YaHei", 10, "bold"),
                  fg="#2980b9", bg="#f4f6f7", anchor=W, justify=LEFT
                  ).pack(fill=X, padx=14, pady=(12, 4))
            scale = min(1.0, max_w / max(1, im.width))
            if item_i == 0:
                # 首项完整原图：同时受高度限制，保证一张图 + 落点在一屏内完整可见
                scale = min(scale, max_h / max(1, im.height))
            elif im.width < 220 and im.height < 220:
                scale = min(3.0, 320 / max(1, im.width))
            if abs(scale - 1.0) > 0.01:
                disp = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))),
                                 Image.Resampling.LANCZOS)
            else:
                disp = im
            ph = ImageTk.PhotoImage(disp)
            photos.append(ph)
            pic_lbl = Label(inner, image=ph, bg="white", bd=1, relief="solid")
            pic_lbl.image = ph  # Tkinter 只保存图像名，必须再绑一份 Python 引用
            pic_lbl.pack(padx=14, pady=2)
            Label(inner, text=note, font=("Microsoft YaHei", 8), fg="#7f8c8d",
                  bg="#f4f6f7", anchor=W, justify=LEFT
                  ).pack(fill=X, padx=14, pady=(0, 6))

        def _on_configure(_e=None):
            cv.update_idletasks()
            cv.itemconfigure(win_id, width=cv.winfo_width())
            cv.config(scrollregion=(0, 0, max(1, cv.winfo_width()),
                                    max(1, inner.winfo_height())))

        inner.bind("<Configure>", _on_configure)
        top.bind("<Configure>", _on_configure)
        cv.bind("<MouseWheel>", lambda e: cv.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        top.bind("<Escape>", lambda e: top.destroy())
        Button(top, text="关闭", command=top.destroy, fg="white", bg="#2980b9",
               font=("Microsoft YaHei", 10, "bold")).pack(pady=8)
        top.after(50, lambda: (_on_configure(), cv.yview_moveto(0)))

    def _view_recorded_trace(self):
        """查看录制时的毫秒级原始键鼠时间线：什么时候按了什么键、鼠标哪键按下/松开/拖动/滚轮。"""
        trace = []
        title = "录制原始动作时间线"
        step = (self.task["steps"][self.current_index]
                if self.current_index is not None
                and 0 <= self.current_index < len(self.task["steps"]) else {})
        if step.get("recorded_trace"):
            trace = list(step["recorded_trace"])
            title = f"第 {self.current_index + 1} 步 · 录制原始动作时间线"
        else:
            rl = getattr(self, "runlog", None)
            ef = getattr(rl, "events_file", None)
            if ef is not None and Path(ef).is_file():
                try:
                    for line in reversed(Path(ef).read_text("utf-8", errors="replace").splitlines()):
                        if not line.strip():
                            continue
                        ev = json.loads(line)
                        if ev.get("kind") == "ui_record_events" and \
                                (ev.get("extra") or {}).get("raw_timeline"):
                            trace = list(ev["extra"]["raw_timeline"])
                            title = "本次录制完整原始动作时间线"
                            break
                except Exception:
                    pass
        top = Toplevel(self.root)
        top.title(title)
        dpi = getattr(self, "dpi_scale", 1.0)
        top.geometry(f"{int(780 * dpi)}x{int(560 * dpi)}")
        top.transient(self.root)
        Label(top, text=title + "（相对录制开始的秒数，精确到毫秒）",
              fg="white", bg="#8e44ad", font=("Microsoft YaHei", 10, "bold"), pady=6).pack(fill=X)
        box = Frame(top)
        box.pack(fill=BOTH, expand=True, padx=8, pady=6)
        txt = Text(box, wrap="word", font=("Consolas", 9), bg="#fbfbfb")
        sb = Scrollbar(box, orient=VERTICAL, command=txt.yview)
        txt.config(yscrollcommand=sb.set)
        txt.pack(side=LEFT, fill=BOTH, expand=True)
        sb.pack(side=RIGHT, fill=Y)
        if not trace:
            txt.insert(END, "暂无录制原始时间线。\n\n"
                       "点「🎥 录制生成步骤」录一次操作后，这里会列出每一次键盘按下/松开、"
                       "鼠标按键按下/松开、滚动、拖动轨迹的精确时间，方便核对是否需要修改步骤。\n")
        else:
            lines = []
            for r in trace:
                t = float(r.get("t", 0))
                k = str(r.get("kind", ""))
                stamp = f"[{int(t // 60):02d}:{t % 60:06.3f}]"
                if k in ("key_down", "key_up"):
                    act = "按下" if k == "key_down" else "松开"
                    mods = "+".join(r.get("mods") or [])
                    name = str(r.get("name") or f"键码{r.get('vk', '?')}")
                    lines.append(f"{stamp} 键盘{act}：{mods + '+' if mods else ''}{name}")
                elif k in ("mouse_down", "mouse_up"):
                    act = "按下" if k == "mouse_down" else "松开"
                    btn = {"left": "左键", "right": "右键", "middle": "中键"}.get(
                        str(r.get("button")), str(r.get("button")))
                    lines.append(f"{stamp} 鼠标{btn}{act}：({r.get('x')}, {r.get('y')})")
                elif k == "wheel":
                    direction = "向上" if int(r.get("delta", 0)) > 0 else "向下"
                    lines.append(f"{stamp} 鼠标滚轮{direction} {abs(int(r.get('clicks', 0) or 0))} 格："
                                 f"({r.get('x')}, {r.get('y')})，增量 {r.get('delta')}")
                else:
                    lines.append(f"{stamp} {k}" + (f"：{r.get('text', '')}" if r.get("text") else ""))
            txt.insert(END, "\n".join(lines) + "\n")
        txt.config(state="disabled")
        Button(top, text="关闭", command=top.destroy, fg="white", bg="#8e44ad",
               font=("Microsoft YaHei", 10, "bold")).pack(pady=8)

    def _on_paste(self, event=None):
        """全局 Ctrl+V：剪贴板是图片时，自动弹出框选窗口，不再走上传文件。"""
        if self._selecting:
            return "break"
        img = _clipboard_image()
        if img is None:
            return  # 普通文字，放行默认粘贴
        if self.current_index is None:
            return "break"
        loop_no = getattr(self, "_pending_loop_paste", None)
        if loop_no is not None:
            self._pending_loop_paste = None
            step = self.task["steps"][self.current_index]
            pos = (step.get("loop_positions") or {}).get(str(loop_no)) or {}
            var = StringVar(value=str(pos.get("template", "") or ""))
            self._paste_and_select(f"template_loop{loop_no}", var, img=img, loop_no=loop_no)
            return "break"
        self._paste_and_select("template", self._editor_vars["template"], img=img)
        return "break"  # 阻止把图片路径当文字粘贴进输入框

    def _on_capture_evidence(self, img, box, click):
        """框选确认时保存原始粘贴截图与框选标注图，供排查包复盘。"""
        orig, marked = self.runlog.save_pasted_image(img, box, click)
        self._capture_evidence = {
            "orig": orig, "marked": marked, "box": box,
            "click": [round(float(click[0]), 1), round(float(click[1]), 1)],
            "image_size": list(img.size),
        }

    def _paste_and_select(self, key: str, var: StringVar, img=None, loop_no=None):
        """把粘贴的截图弹出框选，框选区域保存为运行时要找的模板。

        loop_no 不为空时，结果存入当前步骤「第 loop_no 次循环」的专属点击位置。
        """
        title = f"粘贴截图并框选第 {loop_no} 次循环点击位置" if loop_no else "粘贴截图并框选点击位置"
        self._capture_evidence = None
        self._selecting = True
        try:
            result = capture_template_from_clipboard(
                self.task_dir, key, title=title, img=img,
                evidence_cb=self._on_capture_evidence,
            )
        except Exception as e:
            self._log("ERROR", f"粘贴截图框选失败：{friendly_error(e)}")
            return
        finally:
            self._selecting = False
        if not result:
            return
        ev = self._capture_evidence or {}
        path = result["path"]
        rel = str(path.relative_to(self.task_dir)).replace("\\", "/")
        var.set(rel)
        if loop_no is not None:
            self._apply_loop_position_result(loop_no, result, rel, ev)
            self._render_loop_positions()
        elif key == "template":
            self._editor_vars["click_rx"].set(result["rx"])
            self._editor_vars["click_ry"].set(result["ry"])
            full_p = result.get("full_path")
            marked_p = result.get("full_marked_path")
            self._editor_vars["capture_full"] = StringVar(
                value=str(full_p.relative_to(self.task_dir)).replace("\\", "/")
                if full_p and full_p.is_relative_to(self.task_dir) else "")
            self._editor_vars["capture_marked"] = StringVar(
                value=str(marked_p.relative_to(self.task_dir)).replace("\\", "/")
                if marked_p and marked_p.is_relative_to(self.task_dir)
                else str(ev.get("marked") or ""))
            self._editor_vars["capture_orig"] = StringVar(value=str(ev.get("orig") or ""))
            self._editor_vars["capture_box"] = list(result.get("box") or [])
            self._editor_vars["capture_image_size"] = list(result.get("image_size") or [])
            self._update_click_point_label()
        self._commit_editor()
        self._event(
            "ui_paste_capture",
            (f"第 {loop_no} 次循环 · " if loop_no else "")
            + f"粘贴截图并框选：{rel}，原图 {result.get('image_size')}，"
            f"框选区域 {result.get('box')}，点击点比例 ({result['rx']:.2f}, {result['ry']:.2f})",
            extra={"template": rel, "rx": result["rx"], "ry": result["ry"],
                   "loop_no": loop_no,
                   "box": result.get("box"), "image_size": result.get("image_size"),
                   "click_in_image": ev.get("click"), "original_screenshot": ev.get("orig"),
                   "full_image": self._editor_vars.get("capture_full")
                   and self._editor_vars["capture_full"].get()},
            screenshot=ev.get("marked"), level="OK",
        )

    def _apply_loop_position_result(self, loop_no: int, result: dict, rel: str, ev: dict):
        """把框选结果写入当前步骤「第 loop_no 次循环」的专属点击位置。"""
        if self.current_index is None:
            return
        step = self.task["steps"][self.current_index]
        positions = step.get("loop_positions")
        if not isinstance(positions, dict):
            positions = {}
            step["loop_positions"] = positions
        pos = dict(positions.get(str(loop_no)) or {})
        pos["template"] = rel
        pos["click_rx"] = result["rx"]
        pos["click_ry"] = result["ry"]
        full_p = result.get("full_path")
        marked_p = result.get("full_marked_path")
        if full_p and full_p.is_relative_to(self.task_dir):
            pos["capture_full"] = str(full_p.relative_to(self.task_dir)).replace("\\", "/")
        if marked_p and marked_p.is_relative_to(self.task_dir):
            pos["capture_marked"] = str(marked_p.relative_to(self.task_dir)).replace("\\", "/")
        elif ev.get("marked"):
            pos["capture_marked"] = str(ev["marked"])
        if ev.get("orig"):
            pos["capture_orig"] = str(ev["orig"])
        if result.get("box"):
            pos["capture_box"] = list(result["box"])
        if result.get("image_size"):
            pos["capture_image_size"] = list(result["image_size"])
        positions[str(loop_no)] = pos

    def _browse_folder(self, var: StringVar):
        path = filedialog.askdirectory(title="选择要上传的文件夹")
        if path:
            var.set(path.replace("\\", "/"))
            self._commit_editor()
            self._event("ui_choose_folder", f"已选择上传文件夹：{path}", extra={"folder": path}, level="OK")

    def _browse_file(self, var: StringVar):
        """兼容旧调用：如需单文件路径时仍可选择文件。"""
        path = filedialog.askopenfilename(title="选择要上传的文件")
        if path:
            var.set(path.replace("\\", "/"))
            self._commit_editor()
            self._event("ui_choose_file", f"已选择上传文件：{path}", extra={"file_path": path}, level="OK")

    def _on_auto_skip_change(self):
        """左下角「步骤失败自动跳过」勾选变化：任务级生效并持久化，运行不再弹是/否窗口。"""
        val = bool(self.auto_skip_var.get())
        self.task["auto_skip_on_fail"] = val
        try:
            self.settings_file.write_text(
                json.dumps({"auto_skip_on_fail": val}, ensure_ascii=False, indent=2),
                encoding="utf-8")
        except Exception:
            pass
        self._event("ui_auto_skip_change",
                    ("已勾选「步骤失败自动跳过」：某步失败时自动跳过并继续下一步，不再弹确认窗口"
                     if val else "已取消「步骤失败自动跳过」：某步失败时仍会弹窗询问跳过或停止"),
                    extra={"auto_skip_on_fail": val})

    def _commit_editor(self):
        if self.current_index is None or getattr(self, "_committing", False):
            return
        self._committing = True
        try:
            self._commit_editor_inner()
        finally:
            self._committing = False

    def _commit_editor_inner(self):
        step = self.task["steps"][self.current_index]
        try:
            # 所有动作字段统一保存
            step["template"] = self._editor_vars["template"].get().strip()
            step["click_rx"] = float(self._editor_vars["click_rx"].get())
            step["click_ry"] = float(self._editor_vars["click_ry"].get())
            for ek in ("capture_full", "capture_marked", "capture_orig"):
                if ek in self._editor_vars:
                    step[ek] = self._editor_vars[ek].get()
            for ek in ("capture_box", "capture_image_size"):
                if ek in self._editor_vars:
                    step[ek] = self._editor_vars[ek]
            step["click_action"] = str(self._editor_vars["click_action"].get())
            for ek, conv in (("drag_dx", int), ("drag_dy", int),
                             ("drag_duration", float), ("wheel_clicks", int)):
                if ek in self._editor_vars:
                    step[ek] = conv(self._editor_vars[ek].get())
            # 同步旧字段，便于老版本任务文件/排查包识别
            step["double_click"] = step["click_action"] == "double_click"
            step["text"] = self._editor_vars["text"].get()
            if "input_from_clipboard" in self._editor_vars:
                step["input_from_clipboard"] = bool(self._editor_vars["input_from_clipboard"].get())
            step["clear_first"] = bool(self._editor_vars["clear_first"].get())
            step["file_path"] = self._editor_vars["file_path"].get().strip()
            step["upload_all"] = bool(self._editor_vars["upload_all"].get())
            step["key"] = self._editor_vars["key"].get().strip().lower()
            if "paste_row_auto" in self._editor_vars:
                step["paste_row_auto"] = bool(self._editor_vars["paste_row_auto"].get())
            if "copy_row_auto" in self._editor_vars:
                step["copy_row_auto"] = bool(self._editor_vars["copy_row_auto"].get())
            if "paste_row_stride" in self._editor_vars:
                step["paste_row_stride"] = max(1, int(self._editor_vars["paste_row_stride"].get()))
            if "append_prev" in self._editor_vars:
                step["append_prev"] = bool(self._editor_vars["append_prev"].get())
                if step["append_prev"]:
                    step["clear_first"] = False
            step["seconds"] = float(self._editor_vars["seconds"].get())
            step["confidence"] = float(self._editor_vars["confidence"].get())
            step["image_verify"] = bool(self._editor_vars["image_verify"].get())
            step["retries"] = int(self._editor_vars["retries"].get())
            step["wait_after"] = float(self._editor_vars["wait_after"].get())
            self._update_click_point_label()
        except Exception as e:
            messagebox.showwarning("输入错误", friendly_error(e))
            return
        self._refresh_list()
        if self.current_index is not None:
            self.listbox.selection_set(self.current_index)
        self._event("ui_save_step", f"第 {self.current_index + 1} 步配置已保存：{step_summary(step)}",
                    extra={"step": self.current_index + 1, "config": dict(step)})

    # ---------- 任务操作 ----------
    def export_task(self):
        if not self.task["steps"]:
            messagebox.showinfo("提示", "任务还没有步骤")
            return
        self.task["name"] = self.var_name.get().strip() or "我的任务"
        path = filedialog.asksaveasfilename(
            defaultextension=".zip", initialdir=self.task_dir,
            filetypes=[("任务压缩包", "*.zip")], title="导出任务")
        if not path:
            return
        self.task["input_sheet"] = self.input_sheet_path
        self.task["auto_skip_on_fail"] = bool(self.auto_skip_var.get())
        export_task(self.task, self.task_dir, path)
        self._event("ui_export_task", f"任务已导出：{path}", extra={"path": path}, level="OK")

    def import_task(self):
        path = filedialog.askopenfilename(
            initialdir=self.task_dir,
            filetypes=[("任务文件", "*.zip *.json"), ("所有文件", "*.*")], title="导入任务")
        if not path:
            return
        try:
            self.task = import_task(path, self.task_dir)
            if "auto_skip_on_fail" in self.task:
                self.auto_skip_var.set(bool(self.task["auto_skip_on_fail"]))
                self._on_auto_skip_change()
            self.var_name.set(self.task.get("name", "导入的任务"))
            self.current_index = None
            self.input_overrides = {}
            self.input_sheet_path = ""
            self._refresh_list()
            self._show_editor(None)
            sheet_rel = self.task.get("input_sheet", "")
            if sheet_rel:
                sheet_path = Path(sheet_rel)
                if not sheet_path.is_absolute():
                    sheet_path = self.task_dir / sheet_path
                if sheet_path.is_file():
                    try:
                        self._load_input_sheet(sheet_path)
                    except Exception as e:
                        self._log("WARN", f"任务附带的输入表格读取失败：{friendly_error(e)}")
            self._event("ui_import_task", f"任务已导入：{path}（{len(self.task['steps'])} 步）",
                        extra={"path": path, "task": self.task}, level="OK")
        except Exception as e:
            messagebox.showerror("导入失败", friendly_error(e))
            self._log("ERROR", f"导入失败：{friendly_error(e)}")

    # ---------- 每轮不同输入内容（xlsx 表格） ----------
    def _refresh_input_sheet_status(self):
        lbl = getattr(self, "input_sheet_lbl", None)
        if lbl is None:
            return
        try:
            if not lbl.winfo_exists():
                return
        except Exception:
            return
        if not self.input_overrides:
            if self.input_sheet_path and Path(self.input_sheet_path).is_file():
                lbl.config(text=f"当前：已生成并关联 {Path(self.input_sheet_path).name}｜"
                                "尚未填写输入内容，照表填好保存后点「导入输入表格」或直接「运行」",
                           fg="#856404")
            else:
                lbl.config(text="当前：未导入输入表格（每轮使用步骤默认输入）", fg="#7f8c8d")
        else:
            name = Path(self.input_sheet_path).name if self.input_sheet_path else "已导入表格"
            lbl.config(text=f"当前：已导入 {name}｜{input_sheet_mod.summarize_overrides(self.input_overrides)}",
                       fg="#16a085")

    def _load_input_sheet(self, path: str | Path, allow_empty: bool = False, quiet: bool = False):
        overrides = input_sheet_mod.read_input_sheet(path, allow_empty=allow_empty)
        self.input_overrides = overrides
        self.input_sheet_path = str(Path(path).resolve())
        self.task["input_sheet"] = self.input_sheet_path
        summary = input_sheet_mod.summarize_overrides(overrides)
        self._refresh_input_sheet_status()
        if not quiet:
            self._event("ui_import_input_sheet", f"已导入输入内容表格：{path}（{summary}）",
                        extra={"path": str(path), "overrides": overrides}, level="OK")
            self._log("INFO", f"已导入多轮输入内容表格：{Path(path).name}（{summary}）")

    def _sync_input_sheet(self):
        """运行时重新读取已关联表格，用户填好保存后不必再手动点「导入」。"""
        path = self.input_sheet_path or self.task.get("input_sheet", "")
        if not path:
            return
        p = Path(path)
        if not p.is_absolute():
            p = self.task_dir / p
        if not p.is_file():
            return
        try:
            self._load_input_sheet(p, allow_empty=True, quiet=True)
        except Exception as e:
            self._log("WARN", f"关联的输入表格读取失败，沿用当前设置：{friendly_error(e)}")

    def generate_input_sheet(self):
        if self.running or self.recording:
            messagebox.showinfo("提示", "请先停止运行或录制后再操作输入表格")
            return
        self._commit_editor()
        loops = max(0, int(self.var_loops.get()))
        safe_name = "".join(ch for ch in (self.var_name.get().strip() or "我的任务")
                            if ch not in '\\/:*?"<>|') or "我的任务"
        default = self.task_dir / f"{safe_name}_输入内容.xlsx"
        path = filedialog.asksaveasfilename(
            defaultextension=".xlsx", initialdir=self.task_dir,
            initialfile=default.name, filetypes=[("Excel 表格", "*.xlsx")],
            title="生成并导出多轮输入内容表格")
        if not path:
            return
        try:
            p = input_sheet_mod.generate_input_sheet(self.task, path, loops=loops)
            self._load_input_sheet(p, allow_empty=True, quiet=True)
            self._event("ui_generate_input_sheet", f"已生成并关联输入内容表格：{p}",
                        extra={"path": str(p), "loops": loops}, level="OK")
            self._log("INFO", f"已生成多轮输入内容表格：{p.name}（直接照表填写即可，无需先在软件里填默认输入）")
            messagebox.showinfo(
                "输入表格已生成",
                f"已生成并自动关联：{p.name}\n\n"
                "表格已列出任务里的全部步骤：每行对应 1 次循环，每列对应第 N 步。\n"
                "照着表格填写「第几次循环、这一步分别输入什么」，保存后点"
                "「📥 导入输入表格(xlsx)」刷新，也可以直接点「运行」，本软件会自动读取表格按行分轮输入。\n"
                "留空 = 沿用该步骤默认输入内容（默认也空则该步不输入）。")
        except Exception as e:
            messagebox.showerror("生成表格失败", friendly_error(e))
            self._log("ERROR", f"生成输入表格失败：{friendly_error(e)}")

    def import_input_sheet(self):
        if self.running or self.recording:
            messagebox.showinfo("提示", "请先停止运行或录制后再导入输入表格")
            return
        path = filedialog.askopenfilename(
            initialdir=self.task_dir, filetypes=[("Excel 表格", "*.xlsx"), ("所有文件", "*.*")],
            title="导入多轮输入内容表格")
        if not path:
            return
        try:
            self._load_input_sheet(path)
            messagebox.showinfo("导入成功",
                                f"已导入：{Path(path).name}\n{input_sheet_mod.summarize_overrides(self.input_overrides)}\n\n"
                                "运行时第 N 轮将自动使用表格中第 N 行的输入内容。")
        except Exception as e:
            messagebox.showerror("导入表格失败", friendly_error(e))
            self._log("ERROR", f"导入输入表格失败：{friendly_error(e)}")

    # ---------- 录制操作 → 自动生成可编辑步骤 ----------
    def start_recording(self):
        self._commit_editor()
        if self.running:
            messagebox.showinfo("提示", "任务正在运行，请先停止后再录制")
            return
        if self.recording:
            messagebox.showinfo("提示", "正在录制中，点「⏹ 停止录制」或按 F10 结束")
            return
        ok = messagebox.askyesno(
            "录制生成步骤",
            "点「是」后本软件会自动最小化，请像平时一样操作电脑：\n"
            "· 后台录制屏幕视频，并按毫秒时间线完整记录每一次键盘按下/松开、按了什么键、"
            "鼠标左/右/中键按下与松开、按住左键拖动到哪（含拖界面滚动条、拖选文字复制）、"
            "滚轮方向和格数、输入文字与上传文件夹；\n"
            "· 操作完成后，点屏幕左上角红色「⏹ 停止并生成步骤」，或按 F10；\n"
            "· 自动生成的步骤按原始先后顺序排列，与手工配置完全一致，可逐条修改、增删、调整顺序；"
            "在鼠标动作区点「🕒 查看录制原始动作时间线」可核对当时每一下操作。\n\n"
            "现在开始录制吗？",
        )
        if not ok:
            return
        self.recording = True
        self._set_buttons_recording(True)
        self.root.iconify()
        self._event("ui_record_start", "开始录制操作，已自动最小化窗口避免遮挡", level="OK")

        rec = ScreenRecorder(
            self.task_dir,
            status_cb=lambda count: self._update_rec_bar(count=count),
            stop_hotkey_cb=lambda: self.root.after(0, self.stop_recording),
        )
        self.recorder = rec
        self._start_t = time.perf_counter()
        self.root.after(120, self._begin_rec_capture)
        self._show_rec_bar()
        # 录制浮窗位置告知录制器：画面中遮除、浮窗内的点击不生成步骤
        rect = getattr(self, "rec_bar_rect", None)
        if rect:
            rec.exclude_rects = [rect]
            self._log("DEBUG", f"录制浮窗排除区域：{rect}（抓屏帧遮除 + 浮窗内点击过滤）")

    def _begin_rec_capture(self):
        rec = getattr(self, "recorder", None)
        if rec is None or not self.recording:
            return
        try:
            rec.start()
        except Exception as e:
            self.recording = False
            self._set_buttons_recording(False)
            self._destroy_rec_bar()
            self._restore_window()
            messagebox.showerror("录制失败", friendly_error(e))
            self._log("ERROR", f"录制启动失败：{friendly_error(e)}", detail=traceback.format_exc())

    def _show_rec_bar(self):
        self._destroy_rec_bar()
        bar = Toplevel(self.root)
        bar.title("录制中")
        bar.attributes("-topmost", True)
        bar.configure(bg="#c0392b")
        lbl = Label(bar, text="● 录制中 00:00｜已捕获 0 个动作",
                    fg="white", bg="#c0392b", font=("Microsoft YaHei", 10, "bold"),
                    padx=12, pady=8)
        lbl.pack(side=LEFT)
        stop = Button(bar, text="⏹ 停止并生成步骤", command=self.stop_recording,
                      fg="#c0392b", bg="white", font=("Microsoft YaHei", 9, "bold"),
                      padx=8, pady=6)
        stop.pack(side=LEFT, padx=10, pady=6)
        bar.update_idletasks()
        # 放到屏幕左上角：绝不遮挡 Windows 窗口右上角的最小化/最大化/关闭按钮，
        # 录制时点右上角 X 关闭浏览器等操作可以正常被记录成步骤。
        sw = max(1, self.root.winfo_screenwidth())
        bx = 8
        bar.geometry(f"+{bx}+0")
        bar.update_idletasks()
        try:
            bar.update()
            time.sleep(0.05)
        except Exception:
            pass
        # 关键：Tk 的 winfo_rooty 在 200% 缩放下与真实物理坐标有偏差，
        # 会漏掉 Windows 标题栏导致误录浮窗按钮。
        # 直接用 Win32 GetWindowRect 取真实窗口矩形并外扩；强制贴齐屏幕左上角 x0/y0=0。
        native = win32_window_rect(bar.winfo_id())
        pad = 16
        x0 = 0
        y0 = 0
        if native and native[2] > native[0] and native[3] > native[1]:
            x1 = min(sw, native[2] + pad)
            y1 = max(native[3] + pad, 180)
        else:
            x1 = min(sw, bx + bar.winfo_width() + pad)
            y1 = max(180, bar.winfo_rooty() + bar.winfo_height() + pad)
        self.rec_bar_rect = (x0, y0, x1, y1)
        self.rec_bar, self.rec_status_lbl, self.rec_stop_btn = bar, lbl, stop
        self._tick_rec_bar()

    def _tick_rec_bar(self):
        if not self.recording or not getattr(self, "rec_bar", None):
            return
        try:
            sec = int(time.perf_counter() - getattr(self, "_start_t", time.perf_counter()))
            count = len(getattr(self.recorder, "_events", [])) if self.recorder else 0
            if self.rec_status_lbl and self.rec_status_lbl.winfo_exists():
                self.rec_status_lbl.config(
                    text=f"● 录制中 {sec // 60:02d}:{sec % 60:02d}｜已捕获 {count} 个动作")
            self.root.after(500, self._tick_rec_bar)
        except Exception:
            pass

    def _update_rec_bar(self, count: int | None = None):
        if not self.recording or not getattr(self, "rec_status_lbl", None):
            return
        try:
            if self.rec_status_lbl.winfo_exists():
                sec = int(time.perf_counter() - getattr(self, "_start_t", time.perf_counter()))
                c = count if count is not None else (
                    len(self.recorder._events) if self.recorder else 0)
                self.rec_status_lbl.config(
                    text=f"● 录制中 {sec // 60:02d}:{sec % 60:02d}｜已捕获 {c} 个动作")
        except Exception:
            pass

    def _destroy_rec_bar(self):
        bar = getattr(self, "rec_bar", None)
        if bar is not None:
            try:
                bar.destroy()
            except Exception:
                pass
        self.rec_bar = None
        self.rec_status_lbl = None
        self.rec_stop_btn = None
        self.rec_bar_rect = None

    def stop_recording(self):
        if not self.recording:
            return
        self.recording = False
        if self.rec_stop_btn is not None:
            try:
                self.rec_stop_btn.config(state=DISABLED, text="正在生成步骤…")
            except Exception:
                pass
        if self.rec_status_lbl is not None:
            try:
                self.rec_status_lbl.config(text="● 正在生成可编辑步骤，请稍候…")
            except Exception:
                pass
        rec = self.recorder
        self._set_buttons_recording(False)

        def worker():
            steps, video_path = ([], None)
            try:
                if rec is not None:
                    steps, video_path = rec.stop()
            except Exception as e:
                self.root.after(0, lambda: self._log(
                    "ERROR", f"录制收尾异常：{friendly_error(e)}", detail=traceback.format_exc()))
            if rec is not None:
                def _record_events_summary(r):
                    brief = []
                    for e in list(r._events)[:120]:
                        item = {"t": round(float(e.get("t", 0)), 2), "kind": e.get("kind")}
                        for k in ("x", "y", "x1", "y1", "dx", "dy", "duration", "button",
                                  "path", "delta", "clicks", "text", "key", "source",
                                  "folder", "copied_text", "t_up", "screen"):
                            if e.get(k) not in (None, "", []):
                                item[k] = e[k]
                        brief.append(item)
                    self._event(
                        "ui_record_events",
                        f"录制原始动作明细：捕获 {len(r._events)} 条，"
                        f"毫秒键鼠时间线 {len(getattr(r, '_raw_timeline', []))} 条，"
                        f"浮窗/自身点击忽略 {len(r._ignored_clicks)} 次",
                        extra={"events": brief,
                               "raw_timeline": list(getattr(r, "_raw_timeline", []))[:600],
                               "ignored": list(r._ignored_clicks)[:30]},
                        level="DEBUG")
                self.root.after(0, lambda r=rec: _record_events_summary(r))
            if rec is not None:
                self.root.after(0, lambda r=rec: self._event(
                    "ui_record_capture_stat",
                    f"录制抓屏统计：共 {r._frame_seq} 帧，抓屏异常 {r._grab_errors} 次，"
                    f"视频写入异常 {r._video_errors} 次",
                    extra={"frames": r._frame_seq, "grab_errors": r._grab_errors,
                           "video_errors": r._video_errors},
                    level="DEBUG" if r._capture_errors == 0 else "WARN"))
            self.root.after(0, lambda: self._on_recording_done(steps, video_path,
                                                               rec.error if rec else ""))

        threading.Thread(target=worker, daemon=True).start()

    def _on_recording_done(self, steps: list[dict], video_path, error: str):
        self._destroy_rec_bar()
        self._restore_window()
        self.recorder = None
        if error:
            messagebox.showwarning("录制提示", error)
            self._log("WARN", error)
        if not steps:
            messagebox.showinfo("录制结束", "没有捕获到可生成的动作（点击、输入、按键或上传）。\n"
                                "如果刚才是先打开了「选择文件」窗口，请重新录制并点一下上传按钮。")
            self._event("ui_record_done", "录制结束，但未捕获到可生成的动作", level="WARN")
            return
        append = messagebox.askyesno(
            "录制完成",
            f"已生成 {len(steps)} 个可编辑步骤（已自动配好点击位置图片/动作/文字/文件夹）。\n\n"
            "选「是」= 追加到当前任务末尾（推荐）；\n"
            "选「否」= 清空当前步骤，只保留本次生成。\n\n"
            + (f"录制视频：{video_path}\n" if video_path else ""),
        )
        self._commit_editor()
        if not append:
            self.task["steps"] = []
        start_idx = len(self.task["steps"])
        self.task["steps"].extend(steps)
        self.current_index = start_idx
        self._refresh_list()
        self.listbox.selection_clear(0, END)
        self.listbox.selection_set(start_idx)
        self.listbox.see(start_idx)
        self._show_editor(self.task["steps"][start_idx])
        self._event("ui_record_done",
                    f"录制完成：生成 {len(steps)} 个可编辑步骤（{'追加' if append else '替换'}），"
                    f"视频：{video_path or '未保存'}",
                    extra={"count": len(steps), "append": append,
                           "video": str(video_path) if video_path else "",
                           "steps": steps},
                    level="OK")
        messagebox.showinfo("生成成功",
                            f"已按当时操作顺序生成 {len(steps)} 个步骤并选中第 {start_idx + 1} 步。\n"
                            "键盘按键、鼠标按住拖动（含拖滚动条/拖选复制）、滚轮均已复原为可编辑步骤；"
                            "可在右侧逐条修改动作、拖动位移、文字、上传文件夹、等待时间等，"
                            "也可点「🕒 查看录制原始动作时间线」核对当时每一下操作。\n\n"
                            f"录制视频保存在：{video_path}")

    def _set_buttons_recording(self, recording: bool):
        """录制中锁定主界面操作按钮，浮动条负责停止。"""
        self.btn_add.config(state=DISABLED if recording else NORMAL)
        self.btn_record.config(state=DISABLED if recording else NORMAL)
        self.btn_stop_record.config(state=NORMAL if recording else DISABLED)
        for b in getattr(self, "step_save_btns", []):
            try:
                b.config(state=DISABLED if recording else NORMAL)
            except Exception:
                continue

    # ---------- 运行控制 ----------
    def run_task(self):
        # 关键：运行前先提交当前编辑区，避免刚切换「鼠标动作」却没点「保存此步骤修改」导致仍按旧动作执行
        self._commit_editor()
        # 已生成/关联的输入表格：重新读取最新填写内容，填完保存直接运行即可生效
        self._sync_input_sheet()
        if self.running:
            messagebox.showinfo("提示", "任务正在运行")
            return
        if not self.task["steps"]:
            messagebox.showinfo("提示", "任务还没有步骤")
            return
        ok, err = validate_task(self.task)
        if not ok:
            messagebox.showwarning("任务无效", err)
            return
        if not messagebox.askyesno(
            "运行前确认",
            "请确认：\n"
            "1. 目标窗口/桌面图标已打开且未被其他窗口遮挡；\n"
            "2. 粘贴截图框选的目标按钮仍在原位。\n\n"
            "点「是」后本软件会自动最小化，避免挡住目标，\n"
            "然后按步骤在屏幕上找到框选区域并执行所选鼠标动作。\n"
            "运行中随时可按 F12 立即停止（窗口最小化时同样有效）。"
            + (f"\n\n已导入多轮输入表格（{input_sheet_mod.summarize_overrides(self.input_overrides)}），"
               "将按每轮对应行输入不同内容。" if self.input_overrides else ""),
        ):
            return

        self.task["name"] = self.var_name.get().strip() or "我的任务"
        self.task["auto_skip_on_fail"] = bool(self.auto_skip_var.get())
        loops = max(0, int(self.var_loops.get()))  # 必须在主线程读取；0 = 无限循环
        self.running = True
        self.stop_flag = False
        self._install_stop_hotkey()
        self._set_buttons_running(True)
        # 关键：运行时最小化自身窗口，避免遮住桌面图标/目标窗口导致图片匹配失败
        self.root.iconify()
        loop_text = "无限循环" if loops <= 0 else f"循环 {loops} 次"
        self._event("ui_run_click",
                    f"用户点击「运行」（{len(self.task['steps'])} 步，{loop_text}），已自动最小化窗口避免遮挡",
                    extra={"loops": loops, "steps": len(self.task["steps"]), "task": self.task})

        def on_failure(idx, step, error):
            result = {"choice": "stop"}
            event = threading.Event()

            def ask():
                self.root.deiconify()
                self.root.lift()
                result["choice"] = "skip" if messagebox.askyesno(
                    "第 %d 步失败" % idx,
                    f"第 {idx} 步执行失败：\n{error}\n\n"
                    "常见原因：目标被别的窗口遮挡、页面还没加载或已改版。\n"
                    "点「是」跳过此步继续执行（会再次最小化本窗口）；点「否」停止任务。",
                ) else "stop"
                self._event("ui_failure_choice",
                            f"第 {idx} 步失败，用户选择「{'跳过继续' if result['choice'] == 'skip' else '停止任务'}」",
                            extra={"step": idx, "choice": result["choice"], "error": error},
                            level="WARN")
                if result["choice"] == "skip":
                    self.root.iconify()
                event.set()

            self.root.after(0, ask)
            event.wait()
            return result["choice"]

        exec_obj = Executor(
            self.task_dir,
            log_cb=lambda level, msg, detail=None: self.root.after(
                0, lambda: self._log_ui(level, msg, detail)),
            stop_cb=lambda: self.stop_flag,
            on_failure=on_failure,
            logger=self.runlog,
            input_overrides=self.input_overrides,
            auto_skip_on_fail=bool(self.auto_skip_var.get()),
        )

        def worker():
            try:
                stats = exec_obj.run(self.task, loops=loops)
                self.root.after(0, lambda: self._on_run_done(stats))
            except Exception as e:
                detail = traceback.format_exc()
                self.root.after(0, lambda: self._log(
                    "ERROR", f"运行异常：{friendly_error(e)}（可导出排查包发给助手）", detail))
                self.root.after(0, self._on_run_done_failed)

        threading.Thread(target=worker, daemon=True).start()

    def stop_task(self, by_hotkey: bool = False):
        if not self.running:
            return
        self.stop_flag = True
        self._event("ui_stop_click",
                    "用户按 F12 停止热键，等待当前步骤结束…" if by_hotkey
                    else "用户点击「停止」，等待当前步骤结束…", level="WARN")

    def _install_stop_hotkey(self):
        """运行期间注册全局 F12 停止热键：主窗口已最小化也能立即停止。"""
        if self._stop_hotkey_evt is not None and not self._stop_hotkey_evt.is_set():
            return
        self._uninstall_stop_hotkey()
        evt = threading.Event()
        self._stop_hotkey_evt = evt
        self._stop_hook_handles = []
        self._stop_hook_procs = []

        def hook_thread():
            try:
                u32 = ctypes.windll.user32
                _setup_u32()

                def proc(code, wparam, lparam):
                    if code >= 0 and wparam == WM_KEYDOWN:
                        data = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                        if int(data.vkCode) == 0x7B:  # VK_F12
                            self.root.after(0, lambda: self.stop_task(by_hotkey=True))
                            return 1
                    return u32.CallNextHookEx(0, code, wparam, lparam)

                cb = HOOKPROC(proc)
                self._stop_hook_procs = [cb]
                h = u32.SetWindowsHookExW(WH_KEYBOARD_LL, cb, 0, 0)
                if h:
                    self._stop_hook_handles = [int(h)]
                else:
                    self.root.after(0, lambda: self._log(
                        "WARN", "F12 停止热键注册失败，仍可点主界面「停止」按钮"))
                msg = MSG()
                while not evt.is_set():
                    if u32.PeekMessageW(ctypes.byref(msg), 0, 0, 0, PM_REMOVE):
                        u32.TranslateMessage(ctypes.byref(msg))
                        u32.DispatchMessageW(ctypes.byref(msg))
                    else:
                        time.sleep(0.01)
            except Exception as e:
                self.root.after(0, lambda: self._log(
                    "WARN", f"F12 停止热键异常：{e}"))
            finally:
                for h in self._stop_hook_handles:
                    try:
                        if h:
                            ctypes.windll.user32.UnhookWindowsHookEx(h)
                    except Exception:
                        pass
                self._stop_hook_handles = []
                self._stop_hook_procs = []

        threading.Thread(target=hook_thread, daemon=True).start()

    def _uninstall_stop_hotkey(self):
        if self._stop_hotkey_evt is not None:
            self._stop_hotkey_evt.set()
            self._stop_hotkey_evt = None

    def _restore_window(self):
        self.root.deiconify()
        self.root.lift()

    def _on_run_done(self, stats):
        self.running = False
        self._uninstall_stop_hotkey()
        self._set_buttons_running(False)
        self._restore_window()
        summary = (
            f"运行完成：共执行 {stats.get('loops', 0)} 轮、"
            f"{stats.get('steps', 0)} 步，"
            f"成功 {stats.get('ok', 0)} 步、"
            f"失败 {stats.get('failed', 0)} 步、"
            f"跳过 {stats.get('skipped', 0)} 步"
        )
        self._log("OK", summary)

    def _on_run_done_failed(self):
        self.running = False
        self._uninstall_stop_hotkey()
        self._set_buttons_running(False)
        self._restore_window()

    def _set_buttons_running(self, running: bool):
        self.btn_add.config(state=DISABLED if running else NORMAL)
        self.btn_record.config(state=DISABLED if (running or self.recording) else NORMAL)
        for b in getattr(self, "step_save_btns", []):
            try:
                b.config(state=DISABLED if running else NORMAL)
            except Exception:
                continue

    # ---------- 日志与排查包 ----------
    def _log_ui(self, level: str, msg: str, detail: str | None = None):
        """只更新界面日志区（执行引擎的日志由 Executor 的 logger 写文件，避免重复）。"""
        ts = time.strftime("%H:%M:%S")
        tag = {"OK": "[成功]", "ERROR": "[错误]", "WARN": "[警告]",
               "INFO": "[信息]", "DEBUG": "[明细]"}.get(level, "[信息]")
        self.log_text.insert(END, f"{ts} {tag} {msg}\n")
        if detail:
            for line in str(detail).rstrip().splitlines():
                self.log_text.insert(END, f"    {line}\n")
        self.log_text.see(END)

    def _log(self, level: str, msg: str, detail: str | None = None):
        """界面操作日志：写界面 + 详细日志 + 事件时间线。"""
        self._log_ui(level, msg, detail)
        logger = getattr(self, "runlog", None)
        if logger is not None:
            logger.event("ui_info", msg, extra={"level": level} if level != "INFO" else None)
            if detail:
                logger.write(level, detail)

    def _event(self, kind: str, msg: str, extra: dict | None = None,
               screenshot: str | None = None, level: str = "INFO"):
        """记录带语义的事件（写入时间线、events.jsonl、详细日志，并显示在界面）。"""
        self._log_ui(level, msg)
        logger = getattr(self, "runlog", None)
        if logger is not None:
            logger.event(kind, msg, extra=extra, screenshot=screenshot)

    # ---------- 结构化任务：站点编码批量回填（确定性、零坐标） ----------
    def open_structured_fill(self):
        """按本地台账精确查表回填站点编码，完全不依赖截图坐标与鼠标点击。"""
        top = Toplevel(self.root)
        top.title("站点编码批量回填（结构化，无需录制）")
        top.geometry(f"{int(860 * self.dpi_scale)}x{int(580 * self.dpi_scale)}")
        top.transient(self.root)
        top.grab_set()

        default_src = desktop_dir() / "9999.xlsx"
        var_src = StringVar(value=str(default_src) if default_src.exists() else "")
        var_ledger = StringVar(value=str(DEFAULT_LEDGER) if DEFAULT_LEDGER.exists() else "")
        var_scol = StringVar(value=DEFAULT_SRC_COL)
        var_dcol = StringVar(value=DEFAULT_DST_COL)

        def row_input(parent, label, var, browse=False, title="选择文件"):
            f = Frame(parent)
            f.pack(fill=X, pady=3)
            Label(f, text=label, font=("Microsoft YaHei", 9), width=12, anchor=W).pack(side=LEFT)
            Entry(f, textvariable=var, font=("Microsoft YaHei", 9)).pack(
                side=LEFT, fill=X, expand=True, padx=4)
            if browse:
                def _pick():
                    p = filedialog.askopenfilename(
                        title=title, filetypes=[("Excel 表格", "*.xlsx *.xlsm"), ("所有文件", "*.*")])
                    if p:
                        var.set(p)
                Button(f, text="浏览…", command=_pick, font=("Microsoft YaHei", 9)).pack(side=LEFT)

        head = Frame(top)
        head.pack(fill=X, padx=12, pady=(10, 4))
        Label(head, text="直接读取单元格文本 → 在本地台账精确查表 → 写回目标列并逐行读回校验。\n"
                         "不占屏幕、不点鼠标、不受菜单翻转/视图滚动影响；有歧义或未命中一律拒绝写入。",
              justify=LEFT, anchor=W, fg="#1f618d", font=("Microsoft YaHei", 9)).pack(anchor=W)

        form = Frame(top)
        form.pack(fill=X, padx=12, pady=4)
        row_input(form, "待回填表格", var_src, browse=True, title="选择待回填表格")
        row_input(form, "台账文件", var_ledger, browse=True, title="选择站点名称-编码台账")
        cols = Frame(form)
        cols.pack(fill=X, pady=3)
        Label(cols, text="站点名称列", font=("Microsoft YaHei", 9), width=12, anchor=W).pack(side=LEFT)
        Entry(cols, textvariable=var_scol, width=6, font=("Microsoft YaHei", 9)).pack(side=LEFT, padx=4)
        Label(cols, text="编码写入列", font=("Microsoft YaHei", 9), width=12, anchor=W).pack(side=LEFT, padx=(16, 0))
        Entry(cols, textvariable=var_dcol, width=6, font=("Microsoft YaHei", 9)).pack(side=LEFT, padx=4)

        out = Frame(top)
        out.pack(fill=BOTH, expand=True, padx=12, pady=6)
        txt = Text(out, font=("Consolas", 9), wrap="none")
        txt.pack(side=LEFT, fill=BOTH, expand=True)
        sb = Scrollbar(out)
        sb.pack(side=RIGHT, fill=Y)
        txt.config(yscrollcommand=sb.set)
        sb.config(command=txt.yview)

        def show_report(rep):
            txt.delete("1.0", END)
            txt.insert(END, rep.summary() + "\n")
            if rep.error:
                txt.insert(END, "\n" + rep.error + "\n")
                return
            txt.insert(END, f"\n台账索引 {rep.index_size} 个站点｜行号  站点名称  →  站点编码  来源\n")
            txt.insert(END, "-" * 88 + "\n")
            for r in rep.rows:
                mark = {"unique": "待写", "already_ok": "一致", "ambiguous": "歧义", "missing": "缺失"}.get(r.status, r.status)
                code = r.code or " / ".join(r.sources[:3])
                src = r.sources[0] if r.code and r.sources else ""
                txt.insert(END, f"{r.row:>4}  [{mark}]  {r.name}  →  {code}  {src}\n")

        def do_fill(apply: bool):
            if not var_src.get().strip() or not Path(var_src.get().strip()).exists():
                messagebox.showwarning("提示", "请选择存在的待回填表格", parent=top)
                return
            try:
                rep = (apply_fill if apply else preview_fill)(
                    var_src.get().strip(), var_scol.get().strip(),
                    var_dcol.get().strip(), var_ledger.get().strip() or DEFAULT_LEDGER)
            except Exception as exc:
                messagebox.showerror("失败", friendly_error(exc), parent=top)
                return
            show_report(rep)
            if apply:
                if rep.error:
                    self._event("structured_fill_fail", rep.error, level="ERROR")
                    messagebox.showwarning("未写入", rep.error, parent=top)
                else:
                    self._event("structured_fill", rep.summary(), extra={
                        "src": rep.src, "dst_col": rep.dst_col,
                        "total": rep.total, "changed": rep.changed,
                        "ambiguous": rep.ambiguous, "missing": rep.missing})
                    messagebox.showinfo("回填完成", rep.summary(), parent=top)
            else:
                self._log_ui("INFO", rep.summary())

        bar = Frame(top)
        bar.pack(fill=X, padx=12, pady=(0, 10))
        Button(bar, text="预览对照", command=lambda: do_fill(False),
               font=("Microsoft YaHei", 9), bg="#3498db", fg="white", padx=12).pack(side=LEFT, padx=4)
        Button(bar, text="确认回填", command=lambda: do_fill(True),
               font=("Microsoft YaHei", 9, "bold"), bg="#16a085", fg="white", padx=12).pack(side=LEFT, padx=4)
        Button(bar, text="关闭", command=top.destroy,
               font=("Microsoft YaHei", 9), padx=12).pack(side=RIGHT, padx=4)

    def export_diagnostic_bundle(self):
        """一键导出到桌面：包内首位自带「诊断摘要_先看我.txt」，无需另存为。"""
        self._commit_editor()
        self.task["name"] = self.var_name.get().strip() or "我的任务"
        self.task["auto_skip_on_fail"] = bool(self.auto_skip_var.get())
        desktop = desktop_dir()
        stamp = time.strftime("%Y%m%d_%H%M%S")
        path = desktop / f"排查包_{stamp}.zip"
        n = 2
        while path.exists():
            path = desktop / f"排查包_{stamp}_{n}.zip"
            n += 1
        try:
            self.runlog.export_bundle(self.task, self.task_dir, path)
            diag = getattr(self.runlog, "last_diagnosis", None) or {}
            conclusion = diag.get("title") or "已完成自动诊断"
            self._event("ui_export_bundle",
                        f"排查包已导出到桌面：{path}｜自动诊断：{conclusion}",
                        extra={"path": str(path), "diagnosis_tag": diag.get("tag")}, level="OK")
            messagebox.showinfo(
                "排查包已导出到桌面",
                f"文件：{path}\n\n"
                f"【自动诊断】{conclusion}\n\n"
                "包内第一个文件「诊断摘要_先看我.txt」已写明最可能原因、关键分数、"
                "处理建议和证据截图；把整个 zip 发给助手即可立刻看到同样的结论。\n"
                "注意：可能含输入文字、文件路径或屏幕内容，发送前请确认不涉及隐私。",
            )
        except Exception as e:
            messagebox.showerror("导出失败", friendly_error(e))
            self._log("ERROR", f"导出日志/排查包失败：{friendly_error(e)}", detail=traceback.format_exc())

    def _on_close(self):
        try:
            rec = getattr(self, "recorder", None)
            if rec is not None and rec.recording:
                try:
                    rec.stop()
                except Exception:
                    pass
            self._destroy_rec_bar()
            self.runlog.event("session_end", "软件已关闭")
            self.runlog.close()
        finally:
            self.root.destroy()


def main():
    root = Tk()
    app = App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
