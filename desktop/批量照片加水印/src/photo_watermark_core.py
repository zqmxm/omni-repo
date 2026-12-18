# -*- coding: utf-8 -*-
"""批量照片加水印 · 核心算法（纯标准库，可独立自检）

按原版 v1.0.0（PyQt5 + 内置微软雅黑）行为对齐：
打卡相机风格多行水印、4 角锚点、拖动归一化、保留原文件名、
已存在自动跳过、EXIF 方向、命令行自检。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "批量照片水印"
TITLE = "批量照片水印"
SUBTITLE = "打卡相机风格 · 时间地点经纬度备注可改 · 批量自动处理"

# 原版归档内支持扩展名
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff")

# 原版常量：4 角位置（left_top / right_top / left_bottom / right_bottom）
POSITIONS = (
    ("左上角", "left_top"),
    ("右上角", "right_top"),
    ("左下角", "left_bottom"),
    ("右下角", "right_bottom"),
)
DEFAULT_POSITION = "right_bottom"

# 原版默认 5 行：字段名 / 分隔符 / 内容
DEFAULT_ROWS = (
    ("时 间", "：", "2026.08.24 11:46:21"),
    ("地 点", "：", "温州市 · 温州理工学院(滨海校区)"),
    ("经纬度", "：", "27.803992°N,120.784684°E"),
    ("备 注", "：", "金海海城丁山工业区一搬迁\n33030300000068"),
    ("站 址", "：", ""),
)
MAX_ROWS = 12
DEFAULT_SEP = "："

# 样式范围（原版滑块百分比 0~100、字号倍率）
SCALE_MIN, SCALE_MAX, SCALE_DEFAULT = 0.5, 3.0, 1.0
ALPHA_MIN, ALPHA_MAX, ALPHA_DEFAULT = 0, 90, 60
QUALITY_MIN, QUALITY_MAX, QUALITY_DEFAULT = 50, 100, 95
MARGIN_RATIO = 0.025  # 水印块距图片边缘比例

# 界面字号（原版 QSS 12px 偏小；默认放大到 20px，可 A-/A+ 调节并记忆）
UI_FS_MIN, UI_FS_MAX, UI_FS_DEFAULT = 12, 36, 20

OUTPUT_FORMATS = ("JPG", "PNG")


def settings_path() -> Path:
    """界面字号等偏好：放在用户主目录，不写死盘符。"""
    return Path.home() / f".{APP_NAME}" / "settings.json"


def normalize_rows(rows) -> list[tuple[str, str, str]]:
    """规范水印行：去控制字符、限制行数、分隔符缺省冒号。"""
    out = []
    for row in list(rows)[:MAX_ROWS]:
        if isinstance(row, dict):
            label = str(row.get("label", ""))
            sep = str(row.get("sep", DEFAULT_SEP))
            value = str(row.get("value", ""))
        else:
            label, sep, value = (list(row) + ["", "", ""])[:3]
            label, sep, value = str(label), str(sep), str(value)
        clean = lambda s: "".join(c for c in s if c == "\n" or ord(c) >= 32)
        out.append((clean(label), clean(sep) or DEFAULT_SEP, clean(value)))
    return out


def add_row(rows, label="新字段", sep=DEFAULT_SEP, value=""):
    """在末尾追加一行水印；超过 MAX_ROWS 不再追加。"""
    cur = normalize_rows(rows)
    if len(cur) >= MAX_ROWS:
        return cur
    return normalize_rows(cur + [(label, sep, value)])


def remove_row(rows, index: int):
    cur = normalize_rows(rows)
    if 0 <= index < len(cur):
        del cur[index]
    return cur


def build_lines(rows) -> list[str]:
    """行 -> 绘制文本（字段名 + 分隔符 + 内容，多行内容拆行）。"""
    lines = []
    for label, sep, value in normalize_rows(rows):
        parts = value.split("\n")
        lines.append(f"{label}{sep}{parts[0]}")
        lines.extend(parts[1:])
    return lines


def watermark_block_size(img_w: int, img_h: int, lines: list[str], scale: float) -> tuple[int, int]:
    """按图片短边与字号倍率估算水印块尺寸（原版：越大越醒目）。"""
    scale = max(SCALE_MIN, min(SCALE_MAX, float(scale)))
    base = max(12, int(min(img_w, img_h) * 0.042 * scale))
    line_h = int(base * 1.5)
    max_chars = max((len(x) for x in lines), default=4)
    w = int(base * (max_chars * 0.58 + 2.4))
    h = int(line_h * len(lines) + base * 1.2)
    return max(40, w), max(30, h)


def anchor_rect(img_w: int, img_h: int, bw: int, bh: int,
                anchor: str = DEFAULT_POSITION,
                drag: tuple[float, float] | None = None) -> tuple[int, int, int, int]:
    """4 角锚点；drag 为拖动后的归一化左上角 (0~1)，优先于 anchor。"""
    margin = int(min(img_w, img_h) * MARGIN_RATIO)
    if drag is not None:
        x = float(drag[0]) * img_w - bw / 2
        y = float(drag[1]) * img_h - bh / 2
    else:
        x = margin if anchor.endswith("left") or anchor.startswith("left") else img_w - bw - margin
        y = margin if anchor.endswith("top") else img_h - bh - margin
    x = max(0, min(img_w - bw, int(x)))
    y = max(0, min(img_h - bh, int(y)))
    return x, y, bw, bh


def clamp_drag(x: float, y: float) -> tuple[float, float]:
    """拖动落点归一化并限幅，避免水印块跑出画面。"""
    return max(0.0, min(1.0, float(x))), max(0.0, min(1.0, float(y)))


def output_name(src: str | Path, fmt: str = "JPG") -> str:
    """保留原文件名，只换扩展名。"""
    stem = Path(src).stem
    fmt = (fmt or "JPG").upper()
    return f"{stem}.jpg" if fmt == "JPG" else f"{stem}.png"


def should_skip(dst: str | Path) -> bool:
    """已存在自动跳过。"""
    return Path(dst).exists()


def is_image(path: str | Path) -> bool:
    return Path(path).suffix.lower() in IMAGE_EXTS


def collect_images(folder: str | Path) -> list[str]:
    """添加文件夹：递归收集支持格式。"""
    out = []
    for root, _dirs, files in os.walk(str(folder)):
        for f in files:
            if is_image(f):
                out.append(os.path.join(root, f))
    return sorted(out)


def font_path() -> Path:
    """内置字体路径：PyInstaller 解包目录优先，其次源码 assets。"""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "fonts" / "msyh.ttc" if getattr(sys, "_MEIPASS", None) else base / "assets" / "fonts" / "msyh.ttc"


def badge_asset_path() -> Path:
    """「今日水印」标识原件透明层（打包后位于 _MEIPASS 根目录）。"""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "badge_original.png" if getattr(sys, "_MEIPASS", None) else base / "assets" / "badge_original.png"


def font_bold_path() -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "fonts" / "msyhbd.ttc" if getattr(sys, "_MEIPASS", None) else base / "assets" / "fonts" / "msyhbd.ttc"


def font_exists() -> bool:
    return font_path().exists() and font_bold_path().exists()


def selftest_log_path() -> Path:
    return Path.cwd() / "wm_selftest.txt"


def read_ui_font_size() -> int:
    """读记忆的界面字号；文件坏/越界回退默认值。"""
    import json
    try:
        v = int(json.loads(settings_path().read_text(encoding="utf-8")).get("ui_font_size"))
        if UI_FS_MIN <= v <= UI_FS_MAX:
            return v
    except Exception:
        pass
    return UI_FS_DEFAULT


def write_ui_font_size(v: int) -> int:
    import json
    v = max(UI_FS_MIN, min(UI_FS_MAX, int(v)))
    try:
        p = settings_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"ui_font_size": v}, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    return v
