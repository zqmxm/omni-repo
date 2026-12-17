"""PDFExcel识内容批量改名 · 核心逻辑（纯标准库）。

从"内容抽取结果"里挑出可作文件名的文字，清洗 Windows 非法字符、限长、
重名加（1），最后生成可预览/可撤销的改名计划。文件解析由可选依赖完成。
"""
from __future__ import annotations

import re
from pathlib import Path

ILLEGAL = re.compile(r'[\\/:*?"<>|\r\n\t]')


def clean_name(text: str, max_len: int = 60) -> str:
    """洗成能当 Windows 文件名的文字；为空时返回空串（调用方跳过）。"""
    s = ILLEGAL.sub(" ", text or "")
    s = re.sub(r"\s+", " ", s).strip().strip(".")
    return s[:max_len].strip()


def first_nonempty(rows: list[list], max_rows: int = 20) -> str:
    """Excel 单元格矩阵里取第一个非空且够长的字符串。"""
    for row in rows[:max_rows]:
        for cell in row:
            s = clean_name(str(cell) if cell is not None else "")
            if len(s) >= 2:
                return s
    return ""


def unique_name(base: str, used: set[str], ext: str = "") -> str:
    """重名时追加（1）（2）…；used 会被就地更新。"""
    cand = base + ext
    i = 1
    while cand.casefold() in used:
        cand = f"{base}（{i}）{ext}"
        i += 1
    used.add(cand.casefold())
    return cand


def plan(files: list[str], extracted: dict[str, str]) -> list[tuple[str, str]]:
    """生成 (原名, 新名) 计划；抽不到内容的跳过，扩展名保持不变。"""
    used = {Path(f).name.casefold() for f in files}
    out = []
    for f in files:
        base = clean_name(extracted.get(f, ""))
        if not base:
            continue
        p = Path(f)
        used.discard(p.name.casefold())
        new = unique_name(base, used, p.suffix)
        if new != p.name:
            out.append((f, str(p.with_name(new))))
        used.add(p.name.casefold())
    return out


def undo(plan_pairs: list[tuple[str, str]]) -> list[tuple[str, str]]:
    return [(b, a) for a, b in reversed(plan_pairs)]

