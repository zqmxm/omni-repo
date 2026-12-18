# -*- coding: utf-8 -*-
"""批量照片水印 · 图形界面（Tkinter，标准库自带）。

布局对齐成品界面：左侧图片列表、中间实时预览、右侧「水印内容 / 样式 /
批量与输出」三块，底部进度条。真正的参数计算在 photo_watermark_core.py，
画字与存盘用可选依赖 Pillow（延迟导入，缺了给中文提示，不假装成功）。
"""
from __future__ import annotations

import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from pathlib import Path

import photo_watermark_core as core

TITLE = "批量照片水印"
TIP = "打卡相机风格 · 时间地点经纬度备注可改 · 批量自动处理"

# ---------------------------------------------------------------- 界面字体
# 注意：这里调的是「软件界面上的字」，不是水印块里的字（那个由样式区的字号滑杆管）。
# 旧版直接用 Tk 默认字体（约 9~10pt），在高分屏 / 大显示屏上偏小看不清；
# 现统一提到 12pt，并把大小记到用户目录，下次打开不会再莫名变小。
UI_FONT_MIN, UI_FONT_MAX = 9, 20
UI_FONT_DEFAULT = 12
SETTINGS_PATH = Path.home() / ".批量照片水印" / "settings.json"


def ui_family() -> str:
    """挑一个能显示中文的字体族，挑不到就用系统默认。"""
    try:
        fam = set(tk.font.families())
    except Exception:
        fam = set()
    for f in ("Microsoft YaHei", "微软雅黑", "Noto Sans CJK SC", "Noto Sans SC",
              "MiSans", "WenQuanYi Micro Hei", "PingFang SC", "SimHei", "DejaVu Sans"):
        if f in fam:
            return f
    return "TkDefaultFont"


def load_ui_font_size() -> int:
    """读上次存的界面字号；文件坏/值越界一律退回默认。"""
    try:
        import json
        v = int(json.loads(SETTINGS_PATH.read_text(encoding="utf-8")).get("ui_font_size", UI_FONT_DEFAULT))
        if UI_FONT_MIN <= v <= UI_FONT_MAX:
            return v
    except Exception:
        pass
    return UI_FONT_DEFAULT


def save_ui_font_size(size: int) -> None:
    """只存界面字号，不动其它设置；存不上也不影响使用。"""
    try:
        import json
        SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
        old = {}
        try:
            old = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
        old["ui_font_size"] = size
        SETTINGS_PATH.write_text(json.dumps(old, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def apply_ui_font(size: int) -> None:
    """把 Tk/ttk 的几套命名字体统一放大，已创建的控件会即时跟着变。"""
    family = ui_family()
    import tkinter.font as tkfont
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont",
                 "TkFixedFont", "TkIconFont", "TkTooltipFont"):
        try:
            tkfont.nametofont(name).configure(family=family, size=size)
        except Exception:
            pass
    try:
        ttk.Style().configure(".", font=(family, size))
    except Exception:
        pass


def find_font():
    """优先中文字体，找不到就用 Pillow 自带字体（英文数字正常，中文会缺字）。"""
    from PIL import ImageFont
    for p in (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf",
              "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
              "/usr/share/fonts/wenquanyi/wqy-microhei.ttc"):
        if Path(p).is_file():
            return p
    return None


def load_font(px: int):
    from PIL import ImageFont
    f = find_font()
    try:
        return ImageFont.truetype(f, px) if f else ImageFont.load_default(size=px)
    except Exception:
        return ImageFont.load_default(size=px)


def draw_watermark(src: str, rows: list[core.Row], style: core.Style,
                   exif_date: str = ""):
    """用 Pillow 在图片上画「深色半透明底 + 多行字段」水印块，返回 PIL.Image。"""
    from PIL import Image, ImageDraw

    im = Image.open(src).convert("RGB")
    w, h = im.size
    rs = core.fill_time(rows, src, exif_date)
    lines = core.visible_lines(rs)
    if not lines:
        return im
    px = style.font_size(w, h)
    bw, bh = core.block_size(lines, px)
    bw, bh = min(bw, w), min(bh, h)
    x, y = core.anchor(style, w, h, bw, bh)

    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    alpha = style.bg_alpha()
    d.rounded_rectangle([x, y, x + bw, y + bh], radius=max(4, px // 4),
                        fill=(18, 20, 24, alpha))
    font = load_font(px)
    pad, gap = 14, px * 1.45
    for i, line in enumerate(lines):
        d.text((x + pad, y + pad + i * gap), line, font=font,
               fill=(255, 255, 255, 255))
    if style.badge:
        bf = load_font(max(10, int(px * 0.72)))
        d.text((x + bw - int(px * 5.2), y + bh - int(px * 1.25)),
               "今日水印", font=bf, fill=(255, 210, 90, 235))
    return Image.alpha_composite(im.convert("RGBA"), overlay).convert("RGB")


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(TITLE)
        self.geometry("1240x800")
        self.ui_size = load_ui_font_size()
        apply_ui_font(self.ui_size)          # 必须在创建控件之前
        self.option_add("*Font", (ui_family(), self.ui_size))
        self.files: list[str] = []
        self.rows = core.default_rows()
        self.style = core.Style()
        self.stop_flag = threading.Event()
        self.preview_img = None
        self._drag_start = None

        head = ttk.Frame(self, padding=(12, 8))
        head.pack(fill=tk.X)
        titles = ttk.Frame(head); titles.pack(side=tk.LEFT)
        ttk.Label(titles, text=TITLE, font=(ui_family(), self.ui_size + 3, "bold")).pack(anchor=tk.W)
        ttk.Label(titles, text=TIP, foreground="#777").pack(anchor=tk.W)
        # 界面字体大小：A- / A+，点一下即时生效并记住，避免「不知道怎么又变小了」
        ctl = ttk.Frame(head); ctl.pack(side=tk.RIGHT)
        ttk.Label(ctl, text="界面字体").pack(side=tk.LEFT, padx=(0, 4))
        ttk.Button(ctl, text="A-", width=3, command=self.ui_font_down).pack(side=tk.LEFT)
        self.ui_lab = ttk.Label(ctl, text=f"{self.ui_size}pt", width=6, anchor=tk.CENTER)
        self.ui_lab.pack(side=tk.LEFT)
        ttk.Button(ctl, text="A+", width=3, command=self.ui_font_up).pack(side=tk.LEFT)

        body = ttk.Frame(self, padding=(12, 4))
        body.pack(fill=tk.BOTH, expand=True)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        # ---- 左：图片列表
        left = ttk.Frame(body, width=210)
        left.grid(row=0, column=0, sticky=tk.NS, padx=(0, 8))
        bar = ttk.Frame(left); bar.pack(fill=tk.X)
        ttk.Button(bar, text="添加图片", command=self.add_images).pack(side=tk.LEFT, padx=(0, 4))
        ttk.Button(bar, text="添加文件夹", command=self.add_folder).pack(side=tk.LEFT)
        self.lst = tk.Listbox(left, selectmode=tk.EXTENDED)
        self.lst.pack(fill=tk.BOTH, expand=True, pady=6)
        ttk.Button(left, text="移除选中", command=self.remove_selected).pack(fill=tk.X)
        self.count = ttk.Label(left, text="共 0 张")
        self.count.pack(anchor=tk.W, pady=4)

        # ---- 中：预览
        mid = ttk.Frame(body)
        mid.grid(row=0, column=1, sticky=tk.NSEW, padx=(0, 8))
        self.canvas = tk.Canvas(mid, bg="#1c1e22", highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.canvas.bind("<Configure>", lambda _e: self.refresh_preview())
        self.canvas.bind("<ButtonPress-1>", self.on_drag_start)
        self.canvas.bind("<B1-Motion>", self.on_drag_move)
        self.hint = ttk.Label(mid, text="导入图片后显示预览", foreground="#666")
        self.hint.pack(anchor=tk.W)

        # ---- 右：设置
        right = ttk.Frame(body, width=430)
        right.grid(row=0, column=2, sticky=tk.NS)
        self.build_content(right)
        self.build_style(right)
        self.build_output(right)

        # ---- 底：进度
        foot = ttk.Frame(self, padding=(12, 6))
        foot.pack(fill=tk.X)
        self.pbar = ttk.Progressbar(foot, maximum=100)
        self.pbar.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
        self.status = ttk.Label(foot, text="就绪", width=10)
        self.status.pack(side=tk.LEFT)
        ttk.Button(foot, text="停止", command=self.stop).pack(side=tk.LEFT, padx=(8, 0))
        ttk.Label(self, text="提示：修改内容/样式后预览实时更新；可直接用鼠标拖动预览中的水印块调整位置；支持拖拽导入图片",
                  foreground="#888", padding=(12, 2)).pack(anchor=tk.W)

    # ------------------------------------------------------------ 界面字体
    def set_ui_font(self, size):
        size = max(UI_FONT_MIN, min(UI_FONT_MAX, int(size)))
        self.ui_size = size
        apply_ui_font(size)
        self.ui_lab["text"] = f"{size}pt"
        save_ui_font_size(size)
        self.refresh_preview()

    def ui_font_up(self):
        self.set_ui_font(self.ui_size + 1)

    def ui_font_down(self):
        self.set_ui_font(self.ui_size - 1)

    # ------------------------------------------------------------ 水印内容
    def build_content(self, parent):
        g = ttk.LabelFrame(parent, text="水印内容（可增删行，字段名 / 冒号 / 内容都可改）", padding=8)
        g.pack(fill=tk.X, pady=(0, 8))
        self.row_frame = ttk.Frame(g); self.row_frame.pack(fill=tk.X)
        ttk.Button(g, text="+ 添加一行", command=self.add_row).pack(anchor=tk.E, pady=(4, 0))
        self.render_rows()

    def render_rows(self):
        for w in self.row_frame.winfo_children():
            w.destroy()
        for i, r in enumerate(self.rows):
            f = ttk.Frame(self.row_frame); f.pack(fill=tk.X, pady=1)
            lv = tk.StringVar(value=r.label)
            cv = tk.StringVar(value=r.colon)
            vv = tk.StringVar(value=r.value)
            ttk.Entry(f, textvariable=lv, width=8).pack(side=tk.LEFT, padx=(0, 2))
            ttk.Entry(f, textvariable=cv, width=3).pack(side=tk.LEFT, padx=(0, 2))
            e = ttk.Entry(f, textvariable=vv)
            e.pack(side=tk.LEFT, fill=tk.X, expand=True)
            ttk.Button(f, text="×", width=3,
                       command=lambda k=i: self.del_row(k)).pack(side=tk.LEFT, padx=(2, 0))
            def on_change(_e=None, k=i, a=lv, b=cv, c=vv):
                self.rows = core.edit_row(self.rows, k, label=a.get(), colon=b.get(), value=c.get())
                self.refresh_preview()
            for var in (lv, cv, vv):
                var.trace_add("write", lambda *_a, fn=on_change: fn())

    def add_row(self):
        try:
            self.rows = core.add_row(self.rows)
            self.render_rows(); self.refresh_preview()
        except ValueError as e:
            messagebox.showwarning(TITLE, str(e))

    def del_row(self, k):
        self.rows = core.remove_row(self.rows, k)
        self.render_rows(); self.refresh_preview()

    # ------------------------------------------------------------ 样式
    def build_style(self, parent):
        g = ttk.LabelFrame(parent, text="样式", padding=8)
        g.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(g, text="字号（越大越醒目）").pack(anchor=tk.W)
        self.scale_lab = ttk.Label(g, text="1.0x")
        self.scale_lab.pack(anchor=tk.E)
        s1 = ttk.Scale(g, from_=0.5, to=3.0, value=1.0,
                       command=self.on_scale)
        s1.pack(fill=tk.X)
        ttk.Label(g, text="水印底色（越深越遮光）").pack(anchor=tk.W)
        self.shade_lab = ttk.Label(g, text="60%")
        self.shade_lab.pack(anchor=tk.E)
        s2 = ttk.Scale(g, from_=0, to=1, value=0.6,
                       command=self.on_shade)
        s2.pack(fill=tk.X)
        ttk.Label(g, text="水印位置（也可在预览里直接拖动水印块）").pack(anchor=tk.W, pady=(6, 0))
        self.pos = tk.StringVar(value="右下")
        ttk.Combobox(g, textvariable=self.pos, values=core.POSITIONS,
                     state="readonly").pack(fill=tk.X)
        self.pos.trace_add("write", lambda *_a: (setattr(self.style, "position", self.pos.get()),
                                                 setattr(self.style, "drag", None),
                                                 self.refresh_preview()))
        self.badge = tk.BooleanVar(value=True)
        ttk.Checkbutton(g, text="显示右下角「今日水印」标识", variable=self.badge,
                        command=self.on_badge).pack(anchor=tk.W, pady=(6, 0))

    def on_scale(self, v):
        self.style.scale = float(v)
        self.scale_lab["text"] = f"{float(v):.1f}x"
        self.refresh_preview()

    def on_shade(self, v):
        self.style.shade = float(v)
        self.shade_lab["text"] = f"{int(float(v)*100)}%"
        self.refresh_preview()

    def on_badge(self):
        self.style.badge = self.badge.get()
        self.refresh_preview()

    # ------------------------------------------------------------ 批量与输出
    def build_output(self, parent):
        g = ttk.LabelFrame(parent, text="批量与输出", padding=8)
        g.pack(fill=tk.X)
        ttk.Label(g, text="输出目录（保留原文件名，已存在自动跳过）").pack(anchor=tk.W)
        f = ttk.Frame(g); f.pack(fill=tk.X)
        self.out = tk.StringVar(value=str(Path.home() / "Desktop" / "加水印结果"))
        ttk.Entry(f, textvariable=self.out).pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(f, text="...", width=3, command=self.pick_out).pack(side=tk.LEFT, padx=(2, 0))
        f2 = ttk.Frame(g); f2.pack(fill=tk.X, pady=6)
        ttk.Label(f2, text="格式").pack(side=tk.LEFT)
        self.fmt = tk.StringVar(value="JPG")
        ttk.Combobox(f2, textvariable=self.fmt, values=core.FORMATS,
                     state="readonly", width=8).pack(side=tk.LEFT, padx=(4, 12))
        self.fmt.trace_add("write", lambda *_a: setattr(self.style, "fmt", self.fmt.get()))
        ttk.Label(f2, text="质量").pack(side=tk.LEFT)
        self.quality = tk.IntVar(value=95)
        ttk.Spinbox(f2, from_=1, to=100, textvariable=self.quality, width=5,
                    command=self.on_quality).pack(side=tk.LEFT, padx=4)
        self.quality.trace_add("write", lambda *_a: self.on_quality())
        ttk.Button(g, text="批量添加水印", command=self.start).pack(fill=tk.X, ipady=4, pady=(4, 0))

    def on_quality(self):
        try:
            self.style.quality = int(self.quality.get())
        except Exception:
            pass

    # ------------------------------------------------------------ 文件与预览
    def add_images(self):
        fs = filedialog.askopenfilenames(title="添加图片",
                                         filetypes=[("图片", "*.jpg *.jpeg *.png *.bmp *.webp *.tif *.tiff")])
        self._add(fs)

    def add_folder(self):
        d = filedialog.askdirectory(title="添加文件夹")
        if d:
            self._add(str(p) for p in sorted(Path(d).iterdir()))

    def _add(self, paths):
        for p in paths:
            if core.is_image(p) and p not in self.files:
                self.files.append(p)
                self.lst.insert(tk.END, Path(p).name)
        self.count["text"] = f"共 {len(self.files)} 张"
        self.refresh_preview()

    def remove_selected(self):
        for i in reversed(self.lst.curselection()):
            self.lst.delete(i)
            del self.files[i]
        self.count["text"] = f"共 {len(self.files)} 张"
        self.refresh_preview()

    def pick_out(self):
        d = filedialog.askdirectory(title="选输出目录")
        if d:
            self.out.set(d)

    def on_drag_start(self, e):
        self._drag_start = (e.x, e.y)

    def on_drag_move(self, e):
        """在预览里拖动水印块 → 归一化位置，拖动优先于下拉框。"""
        if self._drag_start is None or not self.files:
            return
        cw, ch = self.canvas.winfo_width(), self.canvas.winfo_height()
        if cw < 10 or ch < 10:
            return
        dx, dy = e.x - self._drag_start[0], e.y - self._drag_start[1]
        w, h, bw, bh = self._preview_metrics()
        if w <= 0:
            return
        sx, sy = cw / w, ch / h
        self.style.drag = core.from_drag_px(int(e.x / sx - dx / sx), int(e.y / sy - dy / sy),
                                           w, h, bw, bh)
        self.refresh_preview()

    def _preview_metrics(self):
        if not self.files:
            return 0, 0, 0, 0
        try:
            from PIL import Image
            with Image.open(self.files[0]) as im:
                w, h = im.size
            px = self.style.font_size(w, h)
            bw, bh = core.block_size(core.visible_lines(self.rows), px)
            return w, h, min(bw, w), min(bh, h)
        except Exception:
            return 0, 0, 0, 0

    def refresh_preview(self):
        if not self.files:
            self.canvas.delete("all")
            self.hint["text"] = "导入图片后显示预览"
            return
        try:
            from PIL import Image, ImageTk
            im = draw_watermark(self.files[0], self.rows, self.style)
            cw, ch = max(1, self.canvas.winfo_width()), max(1, self.canvas.winfo_height())
            im.thumbnail((cw, ch))
            self.preview_img = ImageTk.PhotoImage(im.convert("RGB"))
            self.canvas.delete("all")
            self.canvas.create_image(cw // 2, ch // 2, image=self.preview_img)
            self.hint["text"] = "修改内容/样式后预览实时更新；可直接拖动水印块调整位置"
        except ImportError:
            self.hint["text"] = "预览需要 Pillow：pip install -r requirements.txt"
        except Exception as e:
            self.hint["text"] = "预览失败：" + str(e)

    # ------------------------------------------------------------ 批量跑
    def stop(self):
        self.stop_flag.set()

    def start(self):
        errs = self.style.validate()
        if errs:
            messagebox.showwarning(TITLE, "；".join(errs)); return
        if not self.files:
            messagebox.showwarning(TITLE, "请先添加图片"); return
        todo, skipped = core.plan(self.files, self.out.get(), self.style)
        if not todo:
            messagebox.showinfo(TITLE, f"没有要处理的文件（已存在自动跳过 {len(skipped)} 个）")
            return
        self.stop_flag.clear()
        threading.Thread(target=self.run, args=(todo, skipped), daemon=True).start()

    def run(self, todo, skipped):
        outdir = Path(self.out.get())
        outdir.mkdir(parents=True, exist_ok=True)
        done = 0
        for src, dst in todo:
            if self.stop_flag.is_set():
                break
            try:
                im = draw_watermark(src, self.rows, self.style)
                im.save(dst, **core.save_kwargs(self.style))
                done += 1
                self.status["text"] = f"{core.progress(done, len(todo))}%"
                self.pbar["value"] = core.progress(done, len(todo))
            except ImportError:
                self.status["text"] = "缺 Pillow"
                break
            except Exception as e:
                self.status["text"] = "出错"
                print("失败：", src, e)
        self.status["text"] = "完成" if not self.stop_flag.is_set() else "已停止"
        print(f"完成 {done}/{len(todo)}，跳过 {len(skipped)}")


if __name__ == "__main__":
    App().mainloop()
