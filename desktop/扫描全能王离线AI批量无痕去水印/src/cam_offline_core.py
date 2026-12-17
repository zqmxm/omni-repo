"""扫描全能王离线AI批量无痕去水印 · 核心逻辑（纯标准库像素运算）。

掩码标记水印像素 → 用四周有效像素均值填充 → 边缘羽化，全程不联网。
Pillow 只负责图片编解码（可选），算法本身用列表即可自检。
"""
from __future__ import annotations


def clamp(v: int, lo: int = 0, hi: int = 255) -> int:
    return max(lo, min(hi, int(v)))


def neighbors(pixels, mask, x, y, radius: int = 2):
    """取 (x,y) 周围非掩码像素的均值，返回 RGB 三元组；找不到返回白。"""
    h, w = len(pixels), len(pixels[0]) if pixels else 0
    acc = [0, 0, 0]
    n = 0
    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            nx, ny = x + dx, y + dy
            if 0 <= nx < w and 0 <= ny < h and not mask[ny][nx]:
                p = pixels[ny][nx]
                for c in range(3):
                    acc[c] += p[c]
                n += 1
    if not n:
        return (255, 255, 255)
    return tuple(clamp(a // n) for a in acc)


def fill(pixels, mask, radius: int = 2) -> int:
    """就地填充所有掩码像素，返回填充数。"""
    h, w = len(pixels), len(pixels[0]) if pixels else 0
    n = 0
    for y in range(h):
        for x in range(w):
            if mask[y][x]:
                pixels[y][x] = neighbors(pixels, mask, x, y, radius)
                n += 1
    return n


def feather(pixels, mask, alpha: float = 0.5) -> int:
    """羽化：把掩码边缘一圈与邻域均值按比例混合，消除硬边。"""
    h, w = len(pixels), len(pixels[0]) if pixels else 0
    edge = []
    for y in range(h):
        for x in range(w):
            if mask[y][x]:
                continue
            for dx, dy in ((1,0),(-1,0),(0,1),(0,-1)):
                nx, ny = x+dx, y+dy
                if 0 <= nx < w and 0 <= ny < h and mask[ny][nx]:
                    edge.append((x, y)); break
    for x, y in edge:
        avg = neighbors(pixels, mask, x, y, 1)
        p = pixels[y][x]
        pixels[y][x] = tuple(clamp(p[c] * (1-alpha) + avg[c] * alpha) for c in range(3))
    return len(edge)


def inpaint(pixels, mask) -> int:
    return fill(pixels, mask) + feather(pixels, mask)

