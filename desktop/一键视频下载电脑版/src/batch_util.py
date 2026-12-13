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


def dedupe_urls(urls: list[str]) -> tuple[list[str], int]:
    """去掉完全重复的网址，返回 (去重后列表, 去掉的条数)。"""
    seen: set[str] = set()
    unique: list[str] = []
    for url in urls:
        if url in seen:
            continue
        seen.add(url)
        unique.append(url)
    return unique, len(urls) - len(unique)


def make_output_path(folder: str, index: int = 0, total: int = 1, fmt: str = "ts") -> str:
    """生成「日期_时分秒_序号」格式的文件名，后缀按所选格式。

    例：20261213_165226_01.mp4。去掉了旧版冗长的前缀和毫秒，
    保留序号区分同一批的多个链接；若目标已存在则自动递增序号，避免覆盖。

    fmt 传最终格式（mp4/mkv/...）；下载阶段内部会先写临时 .ts，
    封装完成后再落成这个扩展名，所以文件名从一开始就与最终格式一致。
    """
    from format_util import FORMATS, normalize_format

    ext = FORMATS[normalize_format(fmt)]["ext"]
    now = datetime.now()
    stamp = now.strftime("%Y%m%d_%H%M%S")
    suffix = f"_{index + 1:02d}" if total > 1 else ""
    base = f"{stamp}{suffix}"
    folder_path = Path(folder)
    candidate = folder_path / f"{base}.{ext}"
    # 同一秒内重复启动，或历史遗留同名文件：递增序号避免覆盖。
    bump = 1
    while candidate.exists():
        bump += 1
        candidate = folder_path / f"{base}_{bump:02d}.{ext}"
    return str(candidate)
