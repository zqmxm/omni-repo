"""文件归档助手 · 核心逻辑（纯标准库）。

按扩展名或日期把文件归到目标文件夹，冲突加序号，日志可撤销。
"""
from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path

CATEGORY = {
    "图片": {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"},
    "文档": {".doc", ".docx", ".pdf", ".txt", ".xls", ".xlsx", ".ppt", ".pptx"},
    "视频": {".mp4", ".mkv", ".avi", ".mov", ".ts"},
    "音频": {".mp3", ".wav", ".flac", ".m4a"},
    "压缩包": {".zip", ".rar", ".7z", ".tar", ".gz"},
}


def category(path: str) -> str:
    ext = Path(path).suffix.lower()
    for k, exts in CATEGORY.items():
        if ext in exts:
            return k
    return "其它"


def target(path: str, out_dir: str, by: str = "类型") -> Path:
    p = Path(path)
    if by == "日期":
        d = datetime.fromtimestamp(p.stat().st_mtime) if p.exists() else datetime.now()
        sub = d.strftime("%Y-%m")
    else:
        sub = category(path)
    return Path(out_dir) / sub / p.name


def plan(files: list[str], out_dir: str, by: str = "类型"):
    used, pairs = set(), []
    for f in files:
        p = Path(f)
        if not p.is_file():
            continue
        cand = target(f, out_dir, by)
        j = 1
        while str(cand).casefold() in used or cand == p:
            cand = cand.with_name(f"{p.stem}（{j}）{p.suffix}")
            j += 1
        used.add(str(cand).casefold())
        pairs.append((str(p), str(cand)))
    return pairs


def execute(pairs) -> int:
    n = 0
    for src, dst in pairs:
        d = Path(dst)
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(src, d)
        n += 1
    return n


def undo(pairs) -> int:
    """按日志把文件搬回原位置（原目录已不存在则重建）。"""
    n = 0
    for src, dst in reversed(pairs):
        s, d = Path(src), Path(dst)
        if d.is_file():
            s.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(d), str(s))
            n += 1
    return n

