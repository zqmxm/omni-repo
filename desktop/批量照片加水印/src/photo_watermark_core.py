"""批量照片加水印 · 核心逻辑（纯标准库）。

拍摄日期/自定义文字、四角位置、字号自适应、输出不覆盖；
Pillow 负责画字（可选），这里只算参数与名字。
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

CORNERS = ("左上", "右上", "左下", "右下")


@dataclass
class Options:
    text: str = "{date}"
    use_exif_date: bool = True
    corner: str = "右下"
    color: tuple = (255, 255, 255)
    opacity: float = 0.8
    font_ratio: float = 0.035

    def validate(self):
        errs = []
        if self.corner not in CORNERS:
            errs.append("位置只能是四个角之一")
        if not 0 <= self.opacity <= 1:
            errs.append("透明度 0~1")
        return errs


def date_text(src: str, fallback: str = "") -> str:
    """优先文件修改日期；EXIF 日期由可选 Pillow 读取后传入。"""
    p = Path(src)
    if p.exists():
        return datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d")
    return fallback or datetime.now().strftime("%Y-%m-%d")


def font_size(w: int, h: int, ratio: float = 0.035) -> int:
    return max(12, int(min(w, h) * ratio))


def corner_pos(corner: str, w: int, h: int, tw: int, th: int, margin: int = 12):
    x = margin if "左" in corner else w - tw - margin
    y = margin if "上" in corner else h - th - margin
    return (max(0, min(x, w - tw)), max(0, min(y, h - th)))


def watermark_text(opt: Options, src: str, exif_date: str = "") -> str:
    d = exif_date or (date_text(src) if opt.use_exif_date else "")
    return opt.text.replace("{date}", d).replace("{name}", Path(src).stem)


def output_path(src: str, out_dir: str) -> Path:
    p = Path(src)
    cand = Path(out_dir) / (p.stem + "_水印" + p.suffix)
    i = 1
    while cand.exists():
        cand = Path(out_dir) / f"{p.stem}_水印（{i}）{p.suffix}"
        i += 1
    return cand

