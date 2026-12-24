"""图片模板捕获。

主方式：截图后按 Ctrl+V 粘贴到输入框，自动弹出框选窗口，
在图片上框选的区域保存为运行时要查找并点击的模板；
框内单击可指定精确点击点（默认框中心）。

保留 capture_template()：实时全屏截屏框选（兼容旧调用）。
"""
from __future__ import annotations

import base64
import io
import time
from pathlib import Path

import tkinter as tk
from tkinter import messagebox
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageGrab, ImageTk

from model import context_pad


def _draw_mark_full(img: Image.Image, box: tuple, click: tuple) -> Image.Image:
    """在粘贴的完整原图上画红框（框选区域）+ 红色十字/黄点（实际点击位置）。"""
    out = img.convert("RGB").copy()
    d = ImageDraw.Draw(out)
    w, h = out.size
    lw = max(4, int(min(w, h) * 0.006))
    x0, y0, x1, y1 = [int(round(v)) for v in box]
    d.rectangle((max(0, x0), max(0, y0), min(w - 1, x1), min(h - 1, y1)),
                outline=(255, 0, 0), width=lw + 2)
    cx, cy = int(round(click[0])), int(round(click[1]))
    arm = max(24, int(min(w, h) * 0.05))
    d.line((cx - arm, cy, cx + arm, cy), fill=(255, 0, 0), width=lw)
    d.line((cx, cy - arm, cx, cy + arm), fill=(255, 0, 0), width=lw)
    r = max(10, lw * 2)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 200, 0),
              outline=(255, 0, 0), width=max(2, lw // 2))
    return out


def _clipboard_image() -> Image.Image | None:
    """读取剪贴板中的图片；没有图片返回 None。"""
    try:
        clip = ImageGrab.grabclipboard()
    except Exception:
        return None
    if isinstance(clip, Image.Image):
        return clip.convert("RGB")
    if isinstance(clip, (list, tuple)) and clip:
        p = Path(clip[0])
        if p.exists() and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".bmp", ".gif"):
            try:
                return Image.open(p).convert("RGB")
            except Exception:
                return None
    return None


def capture_template_from_clipboard(
    task_dir: Path,
    suggested_name: str = "step",
    title: str = "粘贴截图并框选点击位置",
    img: Image.Image | None = None,
    evidence_cb=None,
) -> dict | None:
    """从剪贴板读取截图并弹出框选窗口。

    返回 {"path": Path, "rx": float, "ry": float, "box": tuple, "image_size": tuple}；
    没有图片或取消返回 None。evidence_cb 在确认框选时回调，用于保存原始截图证据。
    """
    if img is None:
        img = _clipboard_image()
    if img is None:
        messagebox.showinfo(
            "剪贴板里没有图片",
            "请先截图（例如 Win + Shift + S 或微信截图），再点输入框按 Ctrl+V 粘贴。",
        )
        return None
    return _select_from_image(task_dir, suggested_name, img, title, evidence_cb=evidence_cb)


def capture_template_from_image(
    task_dir: Path,
    suggested_name: str = "step",
    image_path: str | None = None,
) -> dict | None:
    """兼容旧接口：从指定图片文件框选（未传路径时读剪贴板）。"""
    if image_path and Path(image_path).exists():
        img = Image.open(image_path).convert("RGB")
        return _select_from_image(task_dir, suggested_name, img, "粘贴截图并框选点击位置")
    return capture_template_from_clipboard(task_dir, suggested_name)


def _select_from_image(
    task_dir: Path,
    suggested_name: str,
    img: Image.Image,
    title: str,
    evidence_cb=None,
) -> dict | None:
    """在给定图片上框选点击区域。

    返回 {"path": Path, "rx": float, "ry": float}：
      - path：保存的模板图片路径（框选区域裁剪图）
      - rx / ry：点击点相对于框选区域的横向/纵向比例（0~1，0.5 表示中心）
    取消返回 None。
    """
    task_dir = Path(task_dir)
    templates_dir = task_dir / "templates"
    templates_dir.mkdir(parents=True, exist_ok=True)

    iw, ih = img.size
    top = tk.Toplevel()
    top.title(title)
    top.geometry("1160x780")
    top.transient()
    top.grab_set()

    tip = tk.Label(
        top,
        text="① 拖拽框选鼠标要点击的按钮/区域　② 在框内单击可设置精确点击点（默认框中心）　③ 点「确认保存」",
        font=("Microsoft YaHei", 10), fg="white", bg="#c0392b", pady=6,
    )
    tip.pack(fill=tk.X)

    # 画布 + 滚动条（支持放大后拖动画布）
    canvas_frame = tk.Frame(top)
    canvas_frame.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)
    canvas = tk.Canvas(canvas_frame, cursor="crosshair", bg="#dddddd")
    vbar = tk.Scrollbar(canvas_frame, orient=tk.VERTICAL, command=canvas.yview)
    hbar = tk.Scrollbar(canvas_frame, orient=tk.HORIZONTAL, command=canvas.xview)
    canvas.config(yscrollcommand=vbar.set, xscrollcommand=hbar.set)
    canvas.grid(row=0, column=0, sticky="nsew")
    vbar.grid(row=0, column=1, sticky="ns")
    hbar.grid(row=1, column=0, sticky="ew")
    canvas_frame.rowconfigure(0, weight=1)
    canvas_frame.columnconfigure(0, weight=1)

    state = {
        "scale": min(1.0, 1100 / iw, 700 / ih),
        "photo": None,
        "press": None,        # 按下时的图片坐标
        "moved": False,
        "box": None,          # (x0, y0, x1, y1) 图片坐标
        "click": None,        # (cx, cy) 图片坐标
        "rect_id": None,
        "mark_id": None,
    }
    result = {"value": None}

    def to_canvas(ix: float, iy: float):
        return ix * state["scale"], iy * state["scale"]

    def to_image(cx: float, cy: float):
        return cx / state["scale"], cy / state["scale"]

    def redraw():
        if state["rect_id"]:
            canvas.delete(state["rect_id"])
            state["rect_id"] = None
        if state["mark_id"]:
            canvas.delete(state["mark_id"])
            state["mark_id"] = None
        box = state["box"]
        if box:
            cx0, cy0 = to_canvas(box[0], box[1])
            cx1, cy1 = to_canvas(box[2], box[3])
            state["rect_id"] = canvas.create_rectangle(
                cx0, cy0, cx1, cy1, outline="#ff0033", width=3)
        click = state["click"]
        if click:
            mx, my = to_canvas(click[0], click[1])
            state["mark_id"] = canvas.create_oval(
                mx - 6, my - 6, mx + 6, my + 6, outline="#ffcc00", width=3, fill="#ffcc00")
        info = "尚未框选"
        if box:
            rx = 0.5 if click is None else min(1.0, max(0.0, (click[0] - box[0]) / max(1, box[2] - box[0])))
            ry = 0.5 if click is None else min(1.0, max(0.0, (click[1] - box[1]) / max(1, box[3] - box[1])))
            info = f"框选区域 {int(box[2]-box[0])}×{int(box[3]-box[1])} 像素｜点击点 横向{int(rx*100)}% 纵向{int(ry*100)}%"
        info_var.set(info)

    def render_image():
        scale = state["scale"]
        dw, dh = max(1, int(iw * scale)), max(1, int(ih * scale))
        photo = ImageTk.PhotoImage(img.resize((dw, dh), Image.Resampling.LANCZOS))
        state["photo"] = photo  # 保持引用，防止被回收
        canvas.delete("all")
        state["rect_id"] = None
        state["mark_id"] = None
        canvas.create_image(0, 0, image=photo, anchor="nw")
        canvas.config(scrollregion=(0, 0, dw, dh))

    def zoom(delta: float):
        state["scale"] = min(3.0, max(0.15, state["scale"] * delta))
        render_image()
        redraw()

    def on_press(e):
        ix, iy = to_image(canvas.canvasx(e.x), canvas.canvasy(e.y))
        state["press"] = (ix, iy)
        state["moved"] = False
        # 临时框
        if state["rect_id"]:
            canvas.delete(state["rect_id"])
        cx, cy = to_canvas(ix, iy)
        state["rect_id"] = canvas.create_rectangle(cx, cy, cx, cy, outline="#ff0033", width=3)

    def on_drag(e):
        if not state["press"]:
            return
        ix, iy = to_image(canvas.canvasx(e.x), canvas.canvasy(e.y))
        px, py = state["press"]
        if abs(ix - px) + abs(iy - py) > 3 / state["scale"]:
            state["moved"] = True
        cx, cy = to_canvas(ix, iy)
        sx, sy = to_canvas(px, py)
        if state["rect_id"]:
            canvas.coords(state["rect_id"], sx, sy, cx, cy)

    def on_release(e):
        if not state["press"]:
            return
        ix, iy = to_image(canvas.canvasx(e.x), canvas.canvasy(e.y))
        px, py = state["press"]
        state["press"] = None
        if state["moved"]:
            x0, x1 = min(px, ix), max(px, ix)
            y0, y1 = min(py, iy), max(py, iy)
            if x1 - x0 < 5 or y1 - y0 < 5:
                state["box"] = None
                state["click"] = None
            else:
                state["box"] = (x0, y0, x1, y1)
                state["click"] = ((x0 + x1) / 2, (y0 + y1) / 2)
        else:
            # 未拖动：若点在已有框内，则更新精确点击点
            box = state["box"]
            if box and box[0] <= ix <= box[2] and box[1] <= iy <= box[3]:
                state["click"] = (ix, iy)
        redraw()

    def confirm():
        box = state["box"]
        if not box:
            messagebox.showwarning("尚未框选", "请先在图片上拖拽框选一个区域")
            return
        try:
            # 从 state["box"] 解包并取整；拖拽可能超出画布边界，需裁到原图范围内
            x0, y0, x1, y1 = [int(round(v)) for v in box]
            x0, x1 = max(0, min(x0, x1)), min(iw, max(x0, x1))
            y0, y1 = max(0, min(y0, y1)), min(ih, max(y0, y1))
            if x1 - x0 < 5 or y1 - y0 < 5:
                messagebox.showwarning("框选区域过小", "请重新拖拽框选至少 5×5 像素的区域")
                return
            crop = img.crop((x0, y0, x1, y1))
            out = templates_dir / f"{suggested_name}_{int(time.time() * 1000)}.png"
            crop.save(out)
            # 额外保存「框选区域 + 周围一圈」上下文图，供运行时识图复核：
            # 区分长得相似的相邻图标/按钮（如「新建文件夹」与旁边「新建文本文档」）。
            # 文件名与主模板一一对应：<主模板名>.ctx.png；边缘用复制填充保证尺寸固定。
            pad = context_pad(crop.size)
            arr = np.array(img.convert("RGB"))
            padded = cv2.copyMakeBorder(arr, pad, pad, pad, pad, cv2.BORDER_REPLICATE)
            ctx = padded[y0:y1 + 2 * pad, x0:x1 + 2 * pad]
            ctx_out = out.with_name(out.stem + ".ctx.png")
            Image.fromarray(ctx).save(ctx_out)
            raw_click = state["click"] or ((x0 + x1) / 2, (y0 + y1) / 2)
            click = (min(x1, max(x0, float(raw_click[0]))),
                     min(y1, max(y0, float(raw_click[1]))))
            rx = min(1.0, max(0.0, (click[0] - x0) / max(1, x1 - x0)))
            ry = min(1.0, max(0.0, (click[1] - y0) / max(1, y1 - y0)))
            # 保存「粘贴的完整原图」与「带红框 + 红十字/黄点标注的全图」，
            # 随步骤一起持久化，重启软件/导入任务后点「👁 查看」始终能看到全图和落点。
            full_out = out.with_name(out.stem + ".full.png")
            img.convert("RGB").save(full_out)
            full_marked_out = out.with_name(out.stem + ".full_marked.png")
            _draw_mark_full(img, (x0, y0, x1, y1), click).save(full_marked_out)
            result["value"] = {
                "path": out, "rx": rx, "ry": ry, "context_path": ctx_out, "context_pad": pad,
                "full_path": full_out, "full_marked_path": full_marked_out,
                "box": (x0, y0, x1, y1), "image_size": (iw, ih),
            }
            if evidence_cb is not None:
                try:
                    evidence_cb(img, result["value"]["box"], click)
                except Exception:
                    pass
        except Exception as exc:
            messagebox.showerror("保存框选失败", f"保存框选区域时出错：{exc}")
            return
        top.destroy()

    def cancel():
        result["value"] = None
        top.destroy()

    info_var = tk.StringVar(value="尚未框选")
    info_lbl = tk.Label(top, textvariable=info_var, font=("Microsoft YaHei", 9),
                        fg="#2c3e50", anchor="w")
    info_lbl.pack(fill=tk.X, padx=10)

    btn_bar = tk.Frame(top)
    btn_bar.pack(fill=tk.X, padx=10, pady=8)
    tk.Button(btn_bar, text="＋ 放大", command=lambda: zoom(1.25),
              font=("Microsoft YaHei", 9)).pack(side=tk.LEFT, padx=3)
    tk.Button(btn_bar, text="－ 缩小", command=lambda: zoom(0.8),
              font=("Microsoft YaHei", 9)).pack(side=tk.LEFT, padx=3)
    tk.Button(btn_bar, text="重置框选", command=lambda: (
        state.update(box=None, click=None), redraw()),
              font=("Microsoft YaHei", 9)).pack(side=tk.LEFT, padx=3)
    tk.Button(btn_bar, text="取消", command=cancel,
              font=("Microsoft YaHei", 9)).pack(side=tk.RIGHT, padx=3)
    tk.Button(btn_bar, text="确认保存", command=confirm, fg="white", bg="#27ae60",
              font=("Microsoft YaHei", 10, "bold")).pack(side=tk.RIGHT, padx=3)

    canvas.bind("<ButtonPress-1>", on_press)
    canvas.bind("<B1-Motion>", on_drag)
    canvas.bind("<ButtonRelease-1>", on_release)
    top.bind("<Escape>", lambda e: cancel())

    render_image()
    top.wait_window()
    return result["value"]


# ---------------------------------------------------------------------------
# 旧方式：实时全屏截屏框选（保留兼容）
# ---------------------------------------------------------------------------
def grab_fullscreen() -> "Image.Image":  # type: ignore[name-defined]
    return ImageGrab.grab(all_screens=True)


def capture_template(task_dir: Path, suggested_name: str = "step") -> Path | None:
    """弹出全屏半透明遮罩，让用户拖拽框选按钮区域，保存为模板图。"""
    task_dir = Path(task_dir)
    templates_dir = task_dir / "templates"
    templates_dir.mkdir(parents=True, exist_ok=True)

    screen = ImageGrab.grab(all_screens=True)
    sw, sh = screen.size

    root = tk.Toplevel()
    root.attributes("-fullscreen", True)
    root.attributes("-topmost", True)
    root.configure(cursor="crosshair")
    canvas = tk.Canvas(root, highlightthickness=0)
    canvas.pack(fill="both", expand=True)
    bg = tk.PhotoImage(data=_make_bg(sw, sh))
    canvas.create_image(0, 0, image=bg, anchor="nw")

    tip = tk.Label(
        root,
        text="拖拽框选要匹配的按钮本身（不要截整块区域）｜松开鼠标完成｜Esc 取消",
        font=("Microsoft YaHei", 14), fg="white", bg="#c0392b", pady=8,
    )
    tip.place(x=0, y=0, relwidth=1)

    state = {"x0": 0, "y0": 0, "rect": None}

    def on_press(e):
        state["x0"], state["y0"] = e.x, e.y
        if state["rect"]:
            canvas.delete(state["rect"])
        state["rect"] = canvas.create_rectangle(e.x, e.y, e.x, e.y, outline="red", width=2)

    def on_drag(e):
        if state["rect"]:
            canvas.coords(state["rect"], state["x0"], state["y0"], e.x, e.y)

    def on_release(e):
        x1, y1 = min(state["x0"], e.x), min(state["y0"], e.y)
        x2, y2 = max(state["x0"], e.x), max(state["y0"], e.y)
        root.destroy()
        if x2 - x1 < 5 or y2 - y1 < 5:
            return None
        crop = screen.crop((x1, y1, x2, y2))
        out = templates_dir / f"{suggested_name}_{int(time.time())}.png"
        crop.save(out)
        return out

    result = {"path": None}

    def release_wrapper(e):
        result["path"] = on_release(e)

    def on_esc(e):
        root.destroy()

    canvas.bind("<ButtonPress-1>", on_press)
    canvas.bind("<B1-Motion>", on_drag)
    canvas.bind("<ButtonRelease-1>", release_wrapper)
    root.bind("<Escape>", on_esc)

    root.grab_set()
    root.wait_window()
    return result["path"]


def _make_bg(w: int, h: int) -> str:
    """生成半透明遮罩的 base64 PNG（tk 用 PhotoImage data 显示）。"""
    img = Image.new("RGBA", (w, h), (0, 0, 0, 120))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")
