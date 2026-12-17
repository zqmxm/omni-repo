"""PDF去章 · 核心逻辑（纯标准库像素运算）。

先按"红色像素阈值"找出印章区域，再把这些区域白化；
真正的 PDF 渲染/写回由可选依赖 PyMuPDF + Pillow 完成，这里只处理像素数组，
所以自检不需要任何第三方库。
"""
from __future__ import annotations

from collections import deque

WHITE = (255, 255, 255)


def is_red(pixel: tuple[int, int, int], r_min: int = 90,
           dominance: int = 30) -> bool:
    """红章判定：R 足够大且明显强于 G/B（容忍偏暗、扫描发灰的印泥）。"""
    r, g, b = pixel[:3]
    return r >= r_min and r - g >= dominance and r - b >= dominance


def red_mask(pixels: list[list[tuple[int, int, int]]], **kw) -> list[list[bool]]:
    return [[is_red(p, **kw) for p in row] for row in pixels]


def regions(mask: list[list[bool]], min_pixels: int = 12) -> list[tuple[int, int, int, int]]:
    """四邻域连通域 → 外接矩形列表（x0,y0,x1,y1，右/下开区间）。"""
    if not mask or not mask[0]:
        return []
    h, w = len(mask), len(mask[0])
    seen = [[False] * w for _ in range(h)]
    out = []
    for y in range(h):
        for x in range(w):
            if not mask[y][x] or seen[y][x]:
                continue
            q = deque([(x, y)])
            seen[y][x] = True
            xs, ys, n = [], [], 0
            while q:
                cx, cy = q.popleft()
                xs.append(cx); ys.append(cy); n += 1
                for nx, ny in ((cx+1, cy), (cx-1, cy), (cx, cy+1), (cx, cy-1)):
                    if 0 <= nx < w and 0 <= ny < h and mask[ny][nx] and not seen[ny][nx]:
                        seen[ny][nx] = True
                        q.append((nx, ny))
            if n >= min_pixels:
                out.append((min(xs), min(ys), max(xs)+1, max(ys)+1))
    return out


def expand(box: tuple[int, int, int, int], pad: int, width: int, height: int):
    x0, y0, x1, y1 = box
    return (max(0, x0-pad), max(0, y0-pad), min(width, x1+pad), min(height, y1+pad))


def whiten(pixels: list[list[tuple[int, int, int]]],
           boxes: list[tuple[int, int, int, int]], fill=WHITE):
    """就地白化给定矩形区域，返回被改的像素数。"""
    h = len(pixels)
    n = 0
    for x0, y0, x1, y1 in boxes:
        for y in range(y0, min(y1, h)):
            row = pixels[y]
            for x in range(x0, min(x1, len(row))):
                row[x] = fill
                n += 1
    return n


def clean(pixels: list[list[tuple[int, int, int]]], pad: int = 3,
          min_pixels: int = 12) -> int:
    """一步到位：找红章区域 → 外扩 → 白化，返回改动像素数。"""
    h = len(pixels)
    w = len(pixels[0]) if h else 0
    boxes = [expand(b, pad, w, h) for b in regions(red_mask(pixels), min_pixels)]
    return whiten(pixels, boxes)

