# -*- coding: utf-8 -*-
"""批量照片加水印 · 核心逻辑（纯标准库）。

对应成品界面「批量照片水印」：打卡相机风格，水印是一块深色半透明底 +
多行「字段名：内容」，字段名/冒号/内容可增删可改；样式可调字号倍率、
底色深浅、位置（也可在预览里直接拖动水印块）；批量输出保留原文件名、
已存在自动跳过，可选 JPG/PNG 与质量。

本文件只做参数计算、行编辑、批量计划，不 import Pillow；
真正画字与存盘在 main.py 里延迟导入 Pillow 完成，故自检零依赖可跑。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff")
FORMATS = ("JPG", "PNG", "WEBP")
POSITIONS = ("左上", "上中", "右上", "左中", "中心", "右中", "左下", "下中", "右下")

ILLEGAL = re.compile(r'[\\/:*?"<>|\r\n\t]')


# ---------------------------------------------------------------- 水印内容行
@dataclass
class Row:
    """界面里的一行：字段名 / 冒号 / 内容，三段都可改。"""
    label: str = ""
    colon: str = "："
    value: str = ""

    def text(self) -> str:
        """拼出这一行显示出来的文字。"""
        return f"{self.label}{self.colon}{self.value}"

    def clean(self) -> "Row":
        return Row(self.label.strip(), self.colon or "：", self.value.strip())


def default_rows() -> list[Row]:
    """成品界面默认那 5 行（时间 / 地点 / 经纬度 / 备注 / 站址）。"""
    return [
        Row("时间", "：", "2026.08.24 11:46:21"),
        Row("地点", "：", "温州市·温州理工学院/滨海校区"),
        Row("经纬度", "：", "27.803992°N,120.784684°E"),
        Row("备注", "：", ""),
        Row("站址", "：", ""),
    ]


def add_row(rows: list[Row], label: str = "新字段", value: str = "") -> list[Row]:
    """「+ 添加一行」：最多 12 行，避免水印块高过图片。"""
    if len(rows) >= 12:
        raise ValueError("最多 12 行水印内容")
    return [*rows, Row(label, "：", value)]


def remove_row(rows: list[Row], index: int) -> list[Row]:
    """行尾 × 删除；删到空时保留 1 行空行，界面不至于塌掉。"""
    if not (0 <= index < len(rows)):
        raise IndexError("行号越界")
    out = [r for i, r in enumerate(rows) if i != index]
    return out or [Row()]


def edit_row(rows: list[Row], index: int, *, label=None, colon=None, value=None) -> list[Row]:
    """修改字段名 / 冒号 / 内容（截图说明「都可改」）。"""
    if not (0 <= index < len(rows)):
        raise IndexError("行号越界")
    out = list(rows)
    r = out[index]
    out[index] = Row(r.label if label is None else label,
                     r.colon if colon is None else colon,
                     r.value if value is None else value)
    return out


def visible_lines(rows: list[Row]) -> list[str]:
    """空行不画；其余按 clean 后拼成文字行。"""
    return [r.clean().text() for r in rows if r.clean().label or r.clean().value]


def watermark_text(rows: list[Row]) -> str:
    return "\n".join(visible_lines(rows))


def date_value(src: str, exif_date: str = "") -> str:
    """时间字段可改：优先 EXIF 拍摄时间，其次文件修改时间。"""
    if exif_date:
        return exif_date
    p = Path(src)
    ts = p.stat().st_mtime if p.exists() else datetime.now().timestamp()
    return datetime.fromtimestamp(ts).strftime("%Y.%m.%d %H:%M:%S")


def fill_time(rows: list[Row], src: str, exif_date: str = "") -> list[Row]:
    """把「时间」行内容填成该照片的拍摄/修改时间（内容本来也允许手改）。"""
    out = list(rows)
    for i, r in enumerate(out):
        if r.label.strip() == "时间" and not r.value.strip():
            out[i] = Row(r.label, r.colon, date_value(src, exif_date))
    return out


# ---------------------------------------------------------------- 样式参数
@dataclass
class Style:
    scale: float = 1.0          # 字号（越大越醒目），截图里 1.0x
    shade: float = 0.60         # 水印底色（越深越遮光），截图里 60%
    position: str = "右下"       # 水印位置下拉
    drag: tuple[float, float] | None = None  # 预览里拖动后的归一化位置 (0~1)
    badge: bool = True          # 「今日水印」标识
    fmt: str = "JPG"
    quality: int = 95

    def validate(self) -> list[str]:
        errs = []
        if not 0.5 <= self.scale <= 3.0:
            errs.append("字号倍率要在 0.5~3.0 之间")
        if not 0.0 <= self.shade <= 1.0:
            errs.append("底色深浅要在 0~100% 之间")
        if self.position not in POSITIONS:
            errs.append("位置只能是九宫格之一")
        if self.fmt.upper() not in FORMATS:
            errs.append("格式只支持 JPG / PNG / WEBP")
        if not 1 <= self.quality <= 100:
            errs.append("质量要在 1~100 之间")
        if self.drag is not None:
            x, y = self.drag
            if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
                errs.append("拖动位置超出预览范围")
        return errs

    def bg_alpha(self) -> int:
        """遮光% → 8 位 alpha。60% → 153。"""
        return int(round(max(0.0, min(1.0, self.shade)) * 255))

    def font_size(self, w: int, h: int) -> int:
        """基准字号按短边自适应，再乘界面上的倍率。"""
        base = max(12, int(min(w, h) * 0.022))
        return max(10, int(base * self.scale))


def block_size(lines: list[str], font_px: int, pad: int = 14,
               line_gap: float = 1.45) -> tuple[int, int]:
    """估算水印块宽高：最长行字符宽（中文按 1 字宽，ASCII 按 0.55）+ 内边距。"""
    def text_w(s: str) -> float:
        return sum(1.0 if ord(c) > 0x2e80 else 0.55 for c in s)

    widest = max((text_w(s) for s in lines), default=0.0)
    w = int(widest * font_px + pad * 2)
    h = int(len(lines) * font_px * line_gap + pad * 2)
    return max(w, pad * 2), max(h, pad * 2)


def anchor(style: Style, w: int, h: int, bw: int, bh: int,
           margin: int = 16) -> tuple[int, int]:
    """九宫格位置；若在预览里拖过水印块，拖动坐标优先。夹回画布内。"""
    if style.drag is not None:
        x = int(style.drag[0] * (w - bw))
        y = int(style.drag[1] * (h - bh))
        return (max(0, min(x, max(0, w - bw))), max(0, min(y, max(0, h - bh))))
    grid = {"左上": (0, 0), "上中": (1, 0), "右上": (2, 0),
            "左中": (0, 1), "中心": (1, 1), "右中": (2, 1),
            "左下": (0, 2), "下中": (1, 2), "右下": (2, 2)}
    c, r = grid.get(style.position, (2, 2))
    usable_w, usable_h = max(0, w - bw - 2 * margin), max(0, h - bh - 2 * margin)
    x = margin + c * usable_w // 2
    y = margin + r * usable_h // 2
    return (max(0, min(x, max(0, w - bw))), max(0, min(y, max(0, h - bh))))


def from_drag_px(px: int, py: int, w: int, h: int, bw: int, bh: int):
    """预览里鼠标拖动水印块 → 归一化 (0~1)，供 anchor 复用。"""
    dw, dh = max(1, w - bw), max(1, h - bh)
    return (max(0.0, min(1.0, px / dw)), max(0.0, min(1.0, py / dh)))


def badge_text(style: Style) -> str:
    return "「今日水印」标识" if style.badge else ""


# ---------------------------------------------------------------- 批量与输出
def is_image(path: str | Path) -> bool:
    return Path(path).suffix.lower() in IMAGE_EXTS


def output_ext(fmt: str) -> str:
    f = fmt.upper()
    return {"JPG": ".jpg", "JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}.get(f, ".jpg")


def output_path(src: str | Path, out_dir: str | Path, style: Style) -> Path:
    """截图规则「保留原文件名，已存在自动跳过」：输出名 = 原名 + 格式后缀。"""
    p = Path(src)
    return Path(out_dir) / (p.stem + output_ext(style.fmt))


def clean_filename(name: str) -> str:
    return ILLEGAL.sub("_", name) or "未命名"


def plan(files: list[str], out_dir: str, style: Style):
    """返回 (待处理列表, 跳过列表)。已存在的输出直接跳过，绝不覆盖。"""
    todo, skipped = [], []
    seen = set()
    for f in files:
        if not is_image(f) or f in seen:
            skipped.append(f)
            continue
        seen.add(f)
        dst = output_path(f, out_dir, style)
        key = str(dst).casefold()
        if dst.exists() or key in seen:
            skipped.append(f)
            continue
        seen.add(key)
        todo.append((f, str(dst)))
    return todo, skipped


def progress(done: int, total: int) -> int:
    """底部 0%~100% 进度条。"""
    return 0 if total <= 0 else min(100, int(done * 100 / total))


def save_kwargs(style: Style) -> dict:
    """Pillow 存盘参数：JPG/WEBP 带质量，PNG 不带（无质量概念）。"""
    kw = {}
    if style.fmt.upper() in ("JPG", "JPEG", "WEBP"):
        kw["quality"] = style.quality
        if style.fmt.upper() in ("JPG", "JPEG"):
            kw["subsampling"] = 0
    return kw
