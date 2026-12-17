"""文件夹顺序排列工具 · 核心逻辑（纯标准库）。

数字前缀生成/剥离、按名称或给定顺序重排、位数自适应、一键恢复原名。
"""
from __future__ import annotations

import re
from pathlib import Path

PREFIX = re.compile(r"^(\d+)[._\-\s]+")


def width(n: int) -> int:
    return max(2, len(str(max(1, n))))


def strip_prefix(name: str) -> tuple[int | None, str]:
    m = PREFIX.match(name)
    if not m:
        return None, name
    return int(m.group(1)), name[m.end():].strip() or name


def prefix(index: int, n: int) -> str:
    return str(index).zfill(width(n))


def order(names: list[str], by: str = "name") -> list[str]:
    """by=name 按去掉前缀后的名字排序；given 保持传入顺序。"""
    plain = [strip_prefix(x)[1] for x in names]
    idx = sorted(range(len(names)), key=lambda i: plain[i]) if by == "name" else list(range(len(names)))
    return [names[i] for i in idx]


def plan(names: list[str], by: str = "name") -> list[tuple[str, str]]:
    ordered = order(names, by)
    n, w = len(ordered), width(len(ordered))
    out = []
    for i, name in enumerate(ordered, 1):
        _old, plain = strip_prefix(name)
        out.append((name, f"{prefix(i, n)} {plain}"))
    return out


def restore(names: list[str]) -> list[tuple[str, str]]:
    return [(x, strip_prefix(x)[1]) for x in names if strip_prefix(x)[0] is not None]

