"""PDF识内容批量改名 · 核心逻辑（纯标准库）。

取指定页（默认首页）文字的前 N 个有效字符当新文件名；
带重名序号、跳过空内容、可撤销日志。
"""
from __future__ import annotations

import re
from pathlib import Path

ILLEGAL = re.compile(r'[\\/:*?"<>|\r\n\t]')


def clean(text: str, n: int = 30) -> str:
    s = ILLEGAL.sub(" ", text or "")
    s = re.sub(r"\s+", " ", s).strip().strip(".")
    return s[:n].strip()


def page_text_extract(pages: list[str], page: int = 0, n: int = 30) -> str:
    """pages 是 PDF 各页文字（由可选 PyMuPDF 抽取），越界返回空串。"""
    if not pages or page < 0 or page >= len(pages):
        return ""
    return clean(pages[page], n)


def make_plan(files: list[str], pages_map: dict[str, list[str]],
              page: int = 0, n: int = 30):
    used = {Path(f).name.casefold() for f in files}
    plan, skipped = [], []
    for f in files:
        base = page_text_extract(pages_map.get(f, []), page, n)
        if not base:
            skipped.append(f)
            continue
        p = Path(f)
        used.discard(p.name.casefold())
        cand, i = base + p.suffix, 1
        while cand.casefold() in used:
            cand = f"{base}（{i}）{p.suffix}"
            i += 1
        plan.append((f, str(p.with_name(cand))))
        used.add(cand.casefold())
    return plan, skipped


def undo_log(plan) -> list[tuple[str, str]]:
    return [(b, a) for a, b in reversed(plan)]

