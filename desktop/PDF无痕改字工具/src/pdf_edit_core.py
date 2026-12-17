"""PDF无痕改字工具 · 核心逻辑（纯标准库）。

"无痕"的关键是替换后不撑破原版式：优先等长替换，长度不足时补空格，
长度超长时给出明确错误而不是硬塞。PDF 写回由可选 PyMuPDF 完成。
"""
from __future__ import annotations


def fit_text(old: str, new: str, pad: str = " ") -> str:
    """把 new 调整到与 old 等长；超长直接报错（会破坏版式）。"""
    if len(new) > len(old):
        raise ValueError(f"新文字比原文长 {len(new)-len(old)} 字，会撑破版式：{new!r}")
    return new + pad * (len(old) - len(new))


def compile_rules(pairs: list[tuple[str, str]], pad: str = " "):
    """把（原文, 新文）整理成可直接 apply 的（原文, 补齐后新文），长文优先。"""
    rules = []
    for old, new in pairs:
        if not old:
            continue
        rules.append((old, fit_text(old, new, pad)))
    return sorted(rules, key=lambda x: -len(x[0]))


def apply_text(text: str, rules, ignore_case: bool = False) -> tuple[str, int]:
    """顺序无重叠地替换，返回（新文本，替换次数）。"""
    count = 0
    out = text
    for old, new in rules:
        if ignore_case:
            low_out, low_old = out.casefold(), old.casefold()
            start, parts, i = 0, [], 0
            while True:
                j = low_out.find(low_old, i)
                if j < 0:
                    parts.append(out[i:]); break
                parts.append(out[i:j]); parts.append(new)
                i = j + len(old); count += 1
            out = "".join(parts)
        else:
            n = out.count(old)
            if n:
                out = out.replace(old, new)
                count += n
    return out, count


def check_length(text: str, replaced: str) -> bool:
    """版式护栏：替换前后文本长度必须一致。"""
    return len(text) == len(replaced)

