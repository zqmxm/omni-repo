"""PDFWordExcel识内容批量改名 · 核心逻辑（纯标准库）。

三类文件统一成"文本块列表"，再按标题行 / 首个非空单元格 / 指定页码策略
挑名字；改名计划支持预览与撤销。具体解析由可选依赖完成。
"""
from __future__ import annotations

import re
from pathlib import Path

ILLEGAL = re.compile(r'[\\/:*?"<>|\r\n\t]')
EXTS = {".pdf", ".doc", ".docx", ".xls", ".xlsx"}


def clean(text: str, max_len: int = 60) -> str:
    s = ILLEGAL.sub(" ", text or "")
    return re.sub(r"\s+", " ", s).strip().strip(".")[:max_len].strip()


def pick(blocks: list[str], strategy: str = "auto", cell: str | None = None) -> str:
    """blocks 是解析好的文本块（PDF 页文字 / Word 段落 / Excel 单元格值）。"""
    if strategy == "cell":
        return clean(cell or "")
    candidates = [clean(b) for b in blocks]
    candidates = [c for c in candidates if len(c) >= 2]
    if not candidates:
        return ""
    if strategy == "first":
        return candidates[0]
    # auto：短且不含大量标点的一行最像标题
    return min(candidates[:20], key=lambda c: (c.count("，") + c.count(","), len(c)))


def supported(path: str) -> bool:
    return Path(path).suffix.lower() in EXTS


def build_plan(files: list[str], blocks_map: dict[str, list[str]],
               strategy: str = "auto", cell_map: dict[str, str] | None = None):
    used = {Path(f).name.casefold() for f in files}
    pairs = []
    for f in files:
        if not supported(f):
            continue
        name = pick(blocks_map.get(f, []), strategy,
                    (cell_map or {}).get(f))
        if not name:
            continue
        p = Path(f)
        used.discard(p.name.casefold())
        cand, i = name + p.suffix, 1
        while cand.casefold() in used:
            cand = f"{name}（{i}）{p.suffix}"
            i += 1
        if cand != p.name:
            pairs.append((f, str(p.with_name(cand))))
        used.add(cand.casefold())
    return pairs

