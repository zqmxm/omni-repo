"""文件复制到平级文件夹 · 核心逻辑（纯标准库）。

每个文件 → 同级同名（去扩展名）文件夹里放一份；已在目标夹的跳过，
重名加序号，可预览可撤销。
"""
from __future__ import annotations

import shutil
from pathlib import Path


def plan(files: list[str]) -> tuple[list[tuple[str, str]], list[str]]:
    """返回 (复制计划, 跳过的文件)。"""
    pairs, skipped = [], []
    for f in files:
        p = Path(f)
        if not p.is_file():
            skipped.append(f)
            continue
        folder = p.parent / p.stem
        dst = folder / p.name
        if dst.resolve() == p.resolve() or (folder.is_dir() and dst.exists()):
            skipped.append(f)
            continue
        cand, i = dst, 1
        while cand.exists():
            cand = folder / f"{p.stem}（{i}）{p.suffix}"
            i += 1
        pairs.append((str(p), str(cand)))
    return pairs, skipped


def execute(pairs) -> int:
    n = 0
    for src, dst in pairs:
        d = Path(dst)
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, d)
        n += 1
    return n


def undo(pairs) -> int:
    """只删这次复制出来的文件，空文件夹顺手收掉，不动原件。"""
    n = 0
    for _src, dst in reversed(pairs):
        d = Path(dst)
        if d.is_file():
            d.unlink(); n += 1
            try:
                d.parent.rmdir()
            except OSError:
                pass
    return n

