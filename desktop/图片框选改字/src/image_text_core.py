"""图片框选改字 · 核心逻辑（纯标准库）。

框选坐标归一化、区域填充、新文字居中排布；像素操作由可选 Pillow 完成，
坐标与排版计算全用标准库，便于自检。
"""
from __future__ import annotations


def clamp_box(box, w: int, h: int):
    """(x0,y0,x1,y1) 允许反向拖拽，统一成左上→右下并夹在画布内。"""
    x0, y0, x1, y1 = box
    x0, x1 = sorted((max(0, min(w, int(x0))), max(0, min(w, int(x1)))))
    y0, y1 = sorted((max(0, min(h, int(y0))), max(0, min(h, int(y1)))))
    return (x0, y0, x1, y1)


def valid_box(box, w: int, h: int, min_side: int = 2) -> bool:
    x0, y0, x1, y1 = clamp_box(box, w, h)
    return (x1 - x0) >= min_side and (y1 - y0) >= min_side


def text_pos(box, text_w: int, text_h: int, align: str = "center"):
    """把文字左上角放到框内指定位置，超出则夹回框内。"""
    x0, y0, x1, y1 = box
    bw, bh = x1 - x0, y1 - y0
    tw, th = min(text_w, bw), min(text_h, bh)
    if align == "left":
        x = x0
    elif align == "right":
        x = x1 - tw
    else:
        x = x0 + (bw - tw) // 2
    y = y0 + (bh - th) // 2
    return (max(x0, min(x, x1 - tw)), max(y0, min(y, y1 - th)))


def cover_count(box) -> int:
    x0, y0, x1, y1 = box
    return max(0, x1 - x0) * max(0, y1 - y0)


def batch_boxes(boxes, w: int, h: int):
    """同一区域批量套用到多张图片：返回合法且去重的框。"""
    seen, out = set(), []
    for b in boxes:
        c = clamp_box(b, w, h)
        if valid_box(c, w, h) and c not in seen:
            seen.add(c)
            out.append(c)
    return out

