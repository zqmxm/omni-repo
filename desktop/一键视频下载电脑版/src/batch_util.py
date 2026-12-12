"""批量下载相关的纯工具函数（不依赖 GUI，便于单测）。"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path


def parse_urls(text: str) -> tuple[list[str], list[str]]:
    """把多行文本解析为网址列表，返回 (有效网址, 无效行)。"""
    valid: list[str] = []
    invalid: list[str] = []
    for line in text.splitlines():
        url = line.strip()
        if not url:
            continue
        if url.lower().startswith(("http://", "https://")):
            valid.append(url)
        else:
            invalid.append(url)
    return valid, invalid


def make_output_path(folder: str, index: int = 0, total: int = 1) -> str:
    """用时间戳 + 序号生成不重名的中文文件名。"""
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    suffix = f"_{index + 1:02d}" if total > 1 else ""
    return str(Path(folder) / f"一键视频下载_{stamp}{suffix}.ts")
