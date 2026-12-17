"""批量下载相关的纯工具函数（不依赖 GUI，便于单测）。"""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

# 从一整行分享口令里取出真正的 http(s) 链接（抖音口令后面常跟一堆文字）。
_URL_IN_LINE_RE = re.compile(r"""https?://[^\s<>"']+""", re.IGNORECASE)


def extract_url_from_line(line: str) -> str | None:
    """从一行文本里提取第一条网址，自动去掉尾部标点噪声。"""
    match = _URL_IN_LINE_RE.search(line)
    if not match:
        return None
    url = match.group(0).rstrip(".,;:!?，。；：！？、）)]}'\"")
    return url if url.lower().startswith(("http://", "https://")) else None


def parse_urls(text: str) -> tuple[list[str], list[str]]:
    """把多行文本解析为网址列表，返回 (有效网址, 无效行)。"""
    valid: list[str] = []
    invalid: list[str] = []
    for line in text.splitlines():
        raw = line.strip()
        if not raw:
            continue
        url = extract_url_from_line(raw)
        if url:
            valid.append(url)
        else:
            invalid.append(raw)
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


# ---------- TS 分段列表（抓包工具里复制出来的一组 .ts） ----------
# 例：36611_720p_001.ts / 36611_480p_000.ts
_TS_TAIL_NUM_RE = re.compile(r"_(\d+)\.ts(?:[?#]|$)", re.IGNORECASE)
_TS_QUALITY_RE = re.compile(r"_(\d+)p(?:[_.\-/]|$)", re.IGNORECASE)


def is_ts_segment(url: str | None) -> bool:
    """判断一个地址是不是 .ts 视频分段（忽略查询串）。"""
    if not url:
        return False
    path = url.split("?", 1)[0].split("#", 1)[0]
    return path.lower().endswith(".ts")


def _ts_path(url: str) -> str:
    return url.split("?", 1)[0].split("#", 1)[0]


def ts_group_key(url: str) -> str:
    """把分段尾部的序号抹掉，作为「同一视频」的分组键。

    36611_720p_001.ts 与 36611_720p_002.ts 会得到相同的键，
    而 36611_480p_000.ts 是另一组（清晰度不同）。
    """
    return _TS_TAIL_NUM_RE.sub("__N.ts", _ts_path(url))


def ts_sequence(url: str) -> int:
    """取分段尾部序号，用于按播放顺序排序；没有序号返回 0。"""
    match = _TS_TAIL_NUM_RE.search(_ts_path(url))
    return int(match.group(1)) if match else 0


def ts_quality(url: str) -> int:
    """从文件名里读清晰度数字（720p→720）；读不到返回 0。"""
    match = _TS_QUALITY_RE.search(_ts_path(url))
    return int(match.group(1)) if match else 0


def group_ts_urls(urls: list[str]) -> list[list[str]]:
    """把所有 .ts 地址按「同一视频」分组（组内保持原始加入顺序）。"""
    groups: dict[str, list[str]] = {}
    for url in urls:
        if is_ts_segment(url):
            groups.setdefault(ts_group_key(url), []).append(url)
    return list(groups.values())


def sort_ts_group(group: list[str]) -> list[str]:
    """组内按分段序号排序，序号相同按原 URL 稳定排序。"""
    return sorted(group, key=lambda u: (ts_sequence(u), u))


def pick_best_ts_group(groups: list[list[str]]) -> list[str]:
    """从多个候选组里挑一组：优先段数多，其次清晰度高。

    抓包工具里常同时列出 480p / 720p 两组，用户全选复制时自动选更清晰、
    更完整的那组，避免把两种清晰度的分段混拼成一个损坏的视频。
    """
    if not groups:
        return []
    return max(groups, key=lambda g: (len(g), max((ts_quality(u) for u in g), default=0)))
