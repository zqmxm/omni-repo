"""夸克PDF批量助手 · 核心逻辑（纯标准库）。

任务队列与参数校验全标准库；真正的 PDF 读写由可选 PyMuPDF 执行。
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

KINDS = {"合并", "拆分", "转图片", "压缩", "加密", "解密"}


@dataclass
class Task:
    kind: str
    inputs: list[str]
    output: str = ""
    password: str = ""
    pages: str = ""

    def validate(self) -> list[str]:
        errs = []
        if self.kind not in KINDS:
            errs.append("未知任务类型：" + self.kind)
        if not self.inputs:
            errs.append("没有选文件")
        if self.kind == "合并" and len(self.inputs) < 2:
            errs.append("合并至少要有 2 个 PDF")
        if self.kind in ("加密", "解密") and not self.password:
            errs.append("加密/解密需要填密码")
        for f in self.inputs:
            if Path(f).suffix.lower() != ".pdf":
                errs.append("不是 PDF：" + f)
        return errs


def parse_pages(spec: str, total: int) -> list[int]:
    """'1-3,5' → [0,1,2,4]（0 基页号），越界忽略。"""
    out = []
    for part in (spec or "").split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, _, b = part.partition("-")
            try:
                lo, hi = int(a), int(b)
            except ValueError:
                continue
            out += [p-1 for p in range(lo, hi+1) if 1 <= p <= total]
        elif part.isdigit():
            p = int(part)
            if 1 <= p <= total:
                out.append(p-1)
    return sorted(set(out))


def output_path(task: Task, index: int = 0) -> Path:
    """按任务类型生成不覆盖的输出名。"""
    first = Path(task.inputs[0]) if task.inputs else Path("output.pdf")
    base = task.output or first.parent
    stem = first.stem
    suffix = {"合并": "合并", "拆分": "拆分", "转图片": "图片",
              "压缩": "压缩", "加密": "已加密", "解密": "已解密"}.get(task.kind, "输出")
    name = f"{stem}_{suffix}{first.suffix}"
    p = Path(base) / name
    i = 1
    while p.exists():
        p = Path(base) / f"{stem}_{suffix}（{i}）{first.suffix}"
        i += 1
    return p


def build_queue(files: list[str], kind: str, **kw) -> list[Task]:
    if kind == "合并":
        return [Task("合并", list(files), **kw)]
    return [Task(kind, [f], **kw) for f in files]

