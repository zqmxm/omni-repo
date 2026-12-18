"""一键自动抠图算法（不依赖界面，方便单测）。

移植自本仓库 android/自动抠图/app/src/main/java/com/zqmxm/autocut/CutCore.java，
保持同一套思路与同一组边界约定，方便两个端的算法行为一致：

1. 取图片最外圈一圈像素投票，估计「背景参考色」；
2. 把和背景色接近的像素标成「疑似背景」，再从四条边出发做洪水填充，
   只有能一路连到图片边缘的疑似背景才真的擦掉——主体内部哪怕有
   一块颜色和背景一样，也不会被误挖出一个洞；
3. 按颜色距离算软边透明度，再做一次 3x3 均值模糊，让边缘不发锯齿。

对纯色 / 近纯色背景（证件照、白底商品图、截图）效果最好；复杂背景、
发丝级人像需要端侧分割模型。本模块不引入任何第三方依赖。
"""
from __future__ import annotations

import math
import struct

from PySide6.QtGui import QImage

#: ARGB32 内存布局为小端 BGRA，一个像素 4 字节
_PIXEL = struct.Struct("<I")

#: 默认抠图力度（与安卓端 SeekBar 默认 progress=45 对应 tolerance=70）
DEFAULT_TOLERANCE = 70


def _to_argb32(image: QImage) -> QImage:
    if image.isNull():
        raise ValueError("图片为空或格式不受支持")
    if image.format() == QImage.Format.Format_ARGB32:
        return image
    return image.convertToFormat(QImage.Format.Format_ARGB32)


def _read_pixels(image: QImage) -> list[int]:
    """把 ARGB32 图像读成一维列表，每项为 0xAARRGGBB。"""
    width, height = image.width(), image.height()
    pixels = [0] * (width * height)
    for y in range(height):
        scanline = memoryview(image.scanLine(y))
        base = y * width
        for x in range(width):
            pixels[base + x] = _PIXEL.unpack_from(scanline, x * 4)[0]
    return pixels


def _estimate_background(pixels: list[int], width: int, height: int) -> tuple[int, int, int, int]:
    """估计背景色：边框像素按每通道 16 级量化后投票，返回 (红, 绿, 蓝, 纯度)。"""
    border = max(2, min(width, height) // 40)
    bins = 16 * 16 * 16
    count = [0] * bins
    sum_r = [0] * bins
    sum_g = [0] * bins
    sum_b = [0] * bins
    total = 0

    for y in range(height):
        edge_y = y < border or y >= height - border
        base = y * width
        for x in range(width):
            if not edge_y and border <= x < width - border:
                continue
            value = pixels[base + x]
            r = (value >> 16) & 0xFF
            g = (value >> 8) & 0xFF
            b = value & 0xFF
            key = ((r >> 4) << 8) | ((g >> 4) << 4) | (b >> 4)
            count[key] += 1
            sum_r[key] += r
            sum_g[key] += g
            sum_b[key] += b
            total += 1

    best = 0
    for i in range(1, bins):
        if count[i] > count[best]:
            best = i
    if total == 0 or count[best] == 0:
        return 255, 255, 255, 0

    purity = count[best] * 100 // total
    return sum_r[best] // count[best], sum_g[best] // count[best], sum_b[best] // count[best], purity


def border_purity(image: QImage) -> int:
    """背景「纯不纯」，返回 0~100。数值低说明四边颜色很杂，自动抠图效果可能一般。"""
    source = _to_argb32(image)
    return _estimate_background(_read_pixels(source), source.width(), source.height())[3]


def _flood_fill_from_border(maybe_bg: bytearray, width: int, height: int) -> bytearray:
    """从四条边出发做四邻域洪水填充，标记「和边缘连通」的疑似背景。"""
    n = width * height
    seen = bytearray(n)
    queue = [0] * n
    head = 0
    tail = 0

    for x in range(width):
        top = x
        bottom = (height - 1) * width + x
        if maybe_bg[top] and not seen[top]:
            seen[top] = 1
            queue[tail] = top
            tail += 1
        if maybe_bg[bottom] and not seen[bottom]:
            seen[bottom] = 1
            queue[tail] = bottom
            tail += 1
    for y in range(height):
        left = y * width
        right = y * width + width - 1
        if maybe_bg[left] and not seen[left]:
            seen[left] = 1
            queue[tail] = left
            tail += 1
        if maybe_bg[right] and not seen[right]:
            seen[right] = 1
            queue[tail] = right
            tail += 1

    while head < tail:
        p = queue[head]
        head += 1
        x = p % width
        y = p // width
        if x > 0:
            q = p - 1
            if maybe_bg[q] and not seen[q]:
                seen[q] = 1
                queue[tail] = q
                tail += 1
        if x < width - 1:
            q = p + 1
            if maybe_bg[q] and not seen[q]:
                seen[q] = 1
                queue[tail] = q
                tail += 1
        if y > 0:
            q = p - width
            if maybe_bg[q] and not seen[q]:
                seen[q] = 1
                queue[tail] = q
                tail += 1
        if y < height - 1:
            q = p + width
            if maybe_bg[q] and not seen[q]:
                seen[q] = 1
                queue[tail] = q
                tail += 1
    return seen


def _blur_alpha(alpha: bytearray, width: int, height: int) -> bytearray:
    """3x3 均值模糊透明度数组，让抠图边缘更自然。"""
    out = bytearray(len(alpha))
    for y in range(height):
        y0 = y - 1 if y > 0 else 0
        y1 = y + 1 if y < height - 1 else height - 1
        for x in range(width):
            x0 = x - 1 if x > 0 else 0
            x1 = x + 1 if x < width - 1 else width - 1
            total = 0
            count = 0
            for yy in range(y0, y1 + 1):
                base = yy * width
                for xx in range(x0, x1 + 1):
                    total += alpha[base + xx]
                    count += 1
            out[y * width + x] = total // count
    return out


def auto_cut(image: QImage, tolerance: int = DEFAULT_TOLERANCE) -> QImage:
    """一键自动抠图。

    :param image: 原始图片（任意格式；内部转成 ARGB32）
    :param tolerance: 抠图力度，越大擦得越多，建议 25~125
    :return: 新的 ARGB32 图片，被判定为背景的区域 alpha 变低/为 0

    说明：结果会与图片原有的 alpha 相乘，所以用户之前手动擦掉的区域
    在自动抠图后依然保持透明，不会被「补回来」。
    """
    source = _to_argb32(image)
    width, height = source.width(), source.height()
    n = width * height
    if n == 0:
        raise ValueError("图片尺寸为空")

    pixels = _read_pixels(source)
    br, bg, bb, _purity = _estimate_background(pixels, width, height)

    tol = max(10, min(160, tolerance))
    t0 = int(tol * 0.45)  # 距离小于它：肯定是背景，直接透明
    t1 = tol             # 距离大于它：肯定是主体，保留
    t1_sq = t1 * t1
    denom = max(1, t1 - t0)

    maybe_bg = bytearray(n)
    dist_sq = [0] * n
    for i in range(n):
        value = pixels[i]
        dr = ((value >> 16) & 0xFF) - br
        dg = ((value >> 8) & 0xFF) - bg
        db = (value & 0xFF) - bb
        # 按人眼亮度权重（约 0.30 / 0.59 / 0.11）算加权平方距离
        distance = (30 * dr * dr + 59 * dg * dg + 11 * db * db) // 100
        dist_sq[i] = distance
        maybe_bg[i] = 1 if distance <= t1_sq else 0

    reachable = _flood_fill_from_border(maybe_bg, width, height)

    alpha = bytearray(n)
    for i in range(n):
        if maybe_bg[i] and reachable[i]:
            d = math.sqrt(dist_sq[i])
            a = int((d - t0) / denom * 255.0)
            alpha[i] = 0 if a < 0 else (255 if a > 255 else a)
        else:
            alpha[i] = 255
    alpha = _blur_alpha(alpha, width, height)

    result = QImage(width, height, QImage.Format.Format_ARGB32)
    for y in range(height):
        src_line = memoryview(source.scanLine(y))
        dst_line = memoryview(result.scanLine(y))
        base = y * width
        for x in range(width):
            value = pixels[base + x]
            old_alpha = (value >> 24) & 0xFF
            new_alpha = alpha[base + x]
            # 与原有 alpha 相乘：之前手动擦掉的地方保持透明
            combined = old_alpha * new_alpha // 255
            _PIXEL.pack_into(dst_line, x * 4, (combined << 24) | (value & 0x00FFFFFF))
    return result
