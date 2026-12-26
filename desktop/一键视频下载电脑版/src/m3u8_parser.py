"""m3u8 播放列表解析器。

从 Android 版 M3u8Parser.java 移植。支持两级播放列表（master → media）、
AES-128 加密信息（EXT-X-KEY）、fMP4 初始化段（EXT-X-MAP）、MEDIA-SEQUENCE 序号。
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from urlkit import resolve

_ATTR_VALUE_RE = re.compile(r'([A-Z0-9-]+)=("[^"]*"|[^,]+)')
# 部分视频站会在播放列表里插入「广告跳转占位段」（如 /video/adjump/time/xxx.ts），
# 它们只供网页播放器做广告插播、服务器上并不存在（请求一律 404），
# 若当成正常分段下载会导致整集失败，需要跳过。
_AD_JUMP_RE = re.compile(r"(?i)(?:^|/)adjump(?:[/_-]|$)")


@dataclass(frozen=True)
class Segment:
    """一个视频分段的信息。"""

    url: str
    key_uri: str | None = None
    iv: str | None = None
    sequence: int = 0
    map_uri: str | None = None


def _unquote(value: str) -> str:
    value = (value or "").strip()
    if len(value) >= 2 and value.startswith('"') and value.endswith('"'):
        return value[1:-1]
    return value


def _attrs(line: str) -> dict[str, str]:
    """解析 #EXT-X-xxx:ATTR=value,ATTR2=value2 形式的属性。"""
    result: dict[str, str] = {}
    for key, value in _ATTR_VALUE_RE.findall(line):
        result[key.upper()] = _unquote(value)
    return result


def is_master(content: str | None) -> bool:
    """是否为一级（master）列表：含 EXT-X-STREAM-INF 或 EXT-X-MEDIA。"""
    if not content:
        return False
    return "#EXT-X-STREAM-INF" in content or "#EXT-X-MEDIA:" in content


def pick_best_variant(content: str, base_url: str) -> str | None:
    """从 master 列表里挑带宽最高的一条流，返回其 m3u8 绝对地址。"""
    lines = content.splitlines()
    best_bandwidth = -1
    best_ref: str | None = None
    for i, raw in enumerate(lines):
        line = raw.strip()
        if not line.startswith("#EXT-X-STREAM-INF"):
            continue
        attrs = _attrs(line)
        bandwidth = -1
        for key in ("BANDWIDTH", "AVERAGE-BANDWIDTH"):
            value = attrs.get(key)
            if value:
                digits = re.sub(r"[^0-9]", "", value)
                if digits:
                    bandwidth = max(bandwidth, int(digits))
        # 紧跟的第一个非空、非注释行就是对应的播放列表地址
        for j in range(i + 1, len(lines)):
            next_line = lines[j].strip()
            if not next_line or next_line.startswith("#"):
                continue
            if bandwidth > best_bandwidth:
                best_bandwidth = bandwidth
                best_ref = next_line
            break
    return resolve(base_url, best_ref) if best_ref else None


def parse_media(content: str, base_url: str) -> list[Segment]:
    """解析 media 列表，返回按顺序排列的分段列表。"""
    segments: list[Segment] = []
    if not content:
        return segments

    key_uri: str | None = None
    iv: str | None = None
    map_uri: str | None = None
    media_seq = 0
    index = 0

    for raw in content.splitlines():
        line = raw.strip()
        if not line:
            continue

        if line.startswith("#EXT-X-MEDIA-SEQUENCE"):
            try:
                media_seq = int(line.split(":", 1)[1].strip())
            except (ValueError, IndexError):
                pass
            continue

        if line.startswith("#EXT-X-KEY"):
            attrs = _attrs(line)
            method = attrs.get("METHOD")
            if method is None or method.upper() == "NONE":
                key_uri, iv = None, None
            else:
                uri = attrs.get("URI")
                key_uri = resolve(base_url, uri) if uri else None
                iv = attrs.get("IV")
            continue

        if line.startswith("#EXT-X-MAP"):
            attrs = _attrs(line)
            uri = attrs.get("URI")
            if uri:
                map_uri = resolve(base_url, uri)
            continue

        if line.startswith("#"):
            continue  # 其它标签（EXTINF、TARGETDURATION 等）忽略

        seg_url = resolve(base_url, line)
        if _AD_JUMP_RE.search(seg_url):
            continue  # 跳过广告跳转占位段，避免 404 导致整集失败
        segments.append(Segment(seg_url, key_uri, iv, media_seq + index, map_uri))
        index += 1

    return segments
