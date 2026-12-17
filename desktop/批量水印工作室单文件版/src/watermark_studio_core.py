"""批量水印工作室单文件版 · 核心逻辑（纯标准库）。

九宫格/平铺位置、透明度、旋转参数、模板变量与输出命名；
像素合成由可选 Pillow 执行。
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

POSITIONS = ("左上", "上中", "右上", "左中", "中心", "右中", "左下", "下中", "右下")


@dataclass
class Options:
    text: str = ""
    position: str = "右下"
    opacity: float = 0.6
    rotation: int = 0
    tile: bool = False
    margin: int = 16
    font_ratio: float = 0.04

    def validate(self) -> list[str]:
        errs = []
        if not 0.0 <= self.opacity <= 1.0:
            errs.append("透明度要在 0~1 之间")
        if not -180 <= self.rotation <= 180:
            errs.append("旋转角度要在 -180~180 之间")
        if not self.tile and self.position not in POSITIONS:
            errs.append("位置只能是九宫格之一")
        if self.margin < 0:
            errs.append("边距不能为负")
        return errs


def anchor(pos: str, w: int, h: int, ww: int, wh: int, margin: int = 16):
    """按九宫格算水印左上角，超出画布夹回边界。"""
    grid = {"左上": (0,0), "上中": (1,0), "右上": (2,0),
            "左中": (0,1), "中心": (1,1), "右中": (2,1),
            "左下": (0,2), "下中": (1,2), "右下": (2,2)}
    c, r = grid.get(pos, (2, 2))
    x = margin + c * (w - ww - 2 * margin) // 2
    y = margin + r * (h - wh - 2 * margin) // 2
    return (max(0, min(x, w - ww)), max(0, min(y, h - wh)))


def tile_positions(w: int, h: int, ww: int, wh: int, gap: int = 40):
    step_x, step_y = ww + gap, wh + gap
    if step_x <= 0 or step_y <= 0:
        return []
    return [(x, y) for y in range(0, max(1, h - wh + 1), step_y)
                    for x in range(0, max(1, w - ww + 1), step_x)]


def render_text(template: str, src: str, index: int = 1) -> str:
    p = Path(src)
    return (template.replace("{name}", p.stem).replace("{index}", str(index))
                    .replace("{ext}", p.suffix.lstrip(".")))


def output_path(src: str, out_dir: str) -> Path:
    p = Path(src)
    cand = Path(out_dir) / (p.stem + "_已加水印" + p.suffix)
    i = 1
    while cand.exists():
        cand = Path(out_dir) / f"{p.stem}_已加水印（{i}）{p.suffix}"
        i += 1
    return cand

