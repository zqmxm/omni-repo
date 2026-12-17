"""文件归档助手强 · 核心逻辑（纯标准库）。

多条正则规则按顺序匹配（先命中先用），支持排除名单、dry-run 预览
与 JSON 撤销日志。
"""
from __future__ import annotations

import json
import re
import shutil
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Rule:
    pattern: str
    folder: str

    def compiled(self):
        return re.compile(self.pattern, re.I)


def match(rules: list[Rule], name: str) -> str | None:
    for r in rules:
        if r.compiled().search(name):
            return r.folder
    return None


def excluded(name: str, excludes: list[str]) -> bool:
    return any(re.search(p, name, re.I) for p in excludes)


def plan(files: list[str], out_dir: str, rules: list[Rule],
         excludes: list[str] | None = None):
    excludes = excludes or []
    used, pairs, skipped = set(), [], []
    for f in files:
        p = Path(f)
        if not p.is_file() or excluded(p.name, excludes):
            skipped.append(f)
            continue
        folder = match(rules, p.name) or "未分类"
        cand = Path(out_dir) / folder / p.name
        j = 1
        while str(cand).casefold() in used or cand == p:
            cand = Path(out_dir) / folder / f"{p.stem}（{j}）{p.suffix}"
            j += 1
        used.add(str(cand).casefold())
        pairs.append((str(p), str(cand)))
    return pairs, skipped


def execute(pairs) -> int:
    n = 0
    for src, dst in pairs:
        d = Path(dst)
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(src, d)
        n += 1
    return n


def save_log(pairs, path: str) -> None:
    Path(path).write_text(json.dumps(pairs, ensure_ascii=False, indent=2), encoding="utf-8")


def undo(log_path: str) -> int:
    pairs = json.loads(Path(log_path).read_text(encoding="utf-8"))
    n = 0
    for src, dst in reversed(pairs):
        s, d = Path(src), Path(dst)
        if d.is_file():
            s.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(d), str(s))
            n += 1
    return n

