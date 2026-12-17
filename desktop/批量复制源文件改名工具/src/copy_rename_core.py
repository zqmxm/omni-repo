"""批量复制源文件改名工具 · 核心逻辑（纯标准库）。

按模板把源文件复制成新名字：{name} 原名、{index} 序号、{ext} 扩展名、
{date} 修改日期。不覆盖原件，冲突自动加序号。
"""
from __future__ import annotations

import re
import shutil
from datetime import datetime
from pathlib import Path

VARS = ("name", "index", "ext", "date")


def render(template: str, src: str | Path, index: int = 1) -> str:
    p = Path(src)
    mt = datetime.fromtimestamp(p.stat().st_mtime) if p.exists() else datetime.now()
    vals = {"name": p.stem, "index": str(index), "ext": p.suffix.lstrip("."),
            "date": mt.strftime("%Y%m%d")}
    out = template
    for k in VARS:
        out = out.replace("{" + k + "}", vals[k])
    return re.sub(r'[\\/:*?"<>|\r\n\t]', "_", out)


def plan(files: list[str], template: str, out_dir: str, start: int = 1):
    """生成 (源, 目标) 计划，目标名冲突自动加序号。"""
    o = Path(out_dir)
    used = set()
    pairs = []
    for i, f in enumerate(files, start):
        p = Path(f)
        base = render(template, p, i)
        cand = o / (base + p.suffix)
        j = 1
        while cand.name.casefold() in used or cand == p:
            cand = o / f"{base}（{j}）{p.suffix}"
            j += 1
        used.add(cand.name.casefold())
        pairs.append((str(p), str(cand)))
    return pairs


def execute(pairs) -> int:
    """复制并保留修改时间，返回成功数。"""
    n = 0
    for src, dst in pairs:
        d = Path(dst)
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, d)
        n += 1
    return n

