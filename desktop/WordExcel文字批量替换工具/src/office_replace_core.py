"""WordExcel文字批量替换工具 · 核心逻辑（纯标准库）。

规则引擎只处理字符串/表格行，python-docx / openpyxl 做实际文件读写（延迟导入），
于是自检不装 Office 依赖也能跑。
"""
from __future__ import annotations

import re
from pathlib import Path


def compile_rules(pairs: list[tuple[str, str]], ignore_case: bool = False,
                  whole_word: bool = False):
    """把 (原文, 新文) 编译成 (正则, 新文)，长文优先避免嵌套替换。"""
    out = []
    flags = re.I if ignore_case else 0
    for old, new in pairs:
        if not old:
            continue
        pat = re.escape(old)
        if whole_word:
            pat = r"(?<![\w\u4e00-\u9fff])" + pat + r"(?![\w\u4e00-\u9fff])"
        out.append((re.compile(pat, flags), new))
    return sorted(out, key=lambda x: -len(x[0].pattern))


def replace_text(s: str, rules) -> tuple[str, int]:
    n = 0
    for pat, new in rules:
        s, k = pat.subn(lambda _m, v=new: v, s)
        n += k
    return s, n


def replace_rows(rows: list[list], rules) -> tuple[list[list], int]:
    """表格行：只替换字符串/数字转字符串，保留其它类型。"""
    total = 0
    out = []
    for row in rows:
        nr = []
        for c in row:
            if isinstance(c, str):
                v, k = replace_text(c, rules)
                total += k
                nr.append(v)
            else:
                nr.append(c)
        out.append(nr)
    return out, total


def output_path(src: str | Path, suffix: str = "_已替换") -> Path:
    """另存不覆盖：a.docx → a_已替换.docx；已存在则加序号。"""
    p = Path(src)
    cand = p.with_name(p.stem + suffix + p.suffix)
    i = 1
    while cand.exists():
        cand = p.with_name(f"{p.stem}{suffix}（{i}）{p.suffix}")
        i += 1
    return cand

