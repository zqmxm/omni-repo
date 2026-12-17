"""PDFWord识内容批量改名 · 核心逻辑（纯标准库）。

PDF / Word 内容抽取成"段落列表"后，按标题启发式打分选名字；
扫描件无文字时可挂 OCR 兜底（可选依赖，不在自检里联网）。
"""
from __future__ import annotations

import re
from pathlib import Path

ILLEGAL = re.compile(r'[\\/:*?"<>|\r\n\t]')
NOISE = re.compile(r"(第\s*\d+\s*页|Page\s*\d+|www\.|http)", re.I)


def normalize(text: str) -> str:
    s = ILLEGAL.sub(" ", text or "")
    return re.sub(r"\s+", " ", s).strip().strip(".")


def title_score(s: str) -> float:
    """越像标题分越高：长度适中、无句末标点、无页码/网址噪声、含中文或字母数字。"""
    s = s.strip()
    if not (2 <= len(s) <= 60) or NOISE.search(s):
        return -1.0
    score = 10.0 - abs(len(s) - 14) * 0.15
    if s.endswith(("。", "；", "，", ".", ";")):
        score -= 3
    if re.search(r"[\u4e00-\u9fffA-Za-z0-9]", s):
        score += 2
    return score


def best_title(paragraphs: list[str], max_len: int = 60) -> str:
    best, top = "", 0.0
    for p in paragraphs[:80]:
        s = normalize(p)[:max_len]
        sc = title_score(s)
        if sc > top:
            best, top = s, sc
    return best.strip()


def dedup(files: list[str], names: dict[str, str]) -> list[tuple[str, str]]:
    used = {Path(f).name.casefold() for f in files}
    out = []
    for f in files:
        base = normalize(names.get(f, ""))
        if not base:
            continue
        p = Path(f)
        used.discard(p.name.casefold())
        cand, i = base + p.suffix, 1
        while cand.casefold() in used:
            cand = f"{base}（{i}）{p.suffix}"
            i += 1
        out.append((f, str(p.with_name(cand))))
        used.add(cand.casefold())
    return out

