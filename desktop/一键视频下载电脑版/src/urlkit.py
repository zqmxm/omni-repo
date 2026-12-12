"""网址工具：相对地址补全 + 从网页源码里找出 m3u8 / mp4 地址。

从 Android 版「一键视频下载」的 UrlKit.java 移植而来，纯 Python 标准库实现，
便于单元测试与 PyInstaller 打包。
"""
from __future__ import annotations

import re
from urllib.parse import urljoin, urlparse

# 匹配 http(s) 开头直到空白 / 引号 / 尖括号 / 反斜杠，且包含 m3u8 或常见视频后缀
_DIRECT_RE = re.compile(
    r"""https?://[^\s"'<>,;\\\)]+(?:\.m3u8|\.mp4|\.webm|\.mkv|\.flv)[^\s"'<>,;\\\)]*""",
    re.IGNORECASE,
)
_PROTO_REL_RE = re.compile(
    r"""(?<!:)//[^\s"'<>,;\\\)]+(?:\.m3u8|\.mp4|\.webm|\.mkv|\.flv)[^\s"'<>,;\\\)]*""",
    re.IGNORECASE,
)
_PLAYER_RE = re.compile(
    r"""["']?(?:play_?url|video_?url|m3u8_?url|url|link)["']?\s*[:=]\s*["'](https?://[^"']+)["']""",
    re.IGNORECASE,
)
_QUOTED_M3U8_RE = re.compile(r"""["']([^"']*\.m3u8[^"']*)["']""", re.IGNORECASE)


def resolve(base: str, ref: str | None) -> str:
    """把 m3u8 里常见的相对地址补全成绝对地址。"""
    if not ref or not ref.strip():
        return base
    ref = ref.strip()
    if re.match(r"(?i)^https?://", ref):
        return ref
    if ref.startswith("//"):
        scheme = urlparse(base).scheme or "https"
        return f"{scheme}:{ref}"
    try:
        return urljoin(base, ref)
    except Exception:
        if ref.startswith("/") and re.match(r"(?i)^https?://", base):
            parsed = urlparse(base)
            return f"{parsed.scheme}://{parsed.netloc}{ref}"
        return ref


def is_m3u8(url: str | None) -> bool:
    """判断一个地址是不是 m3u8 播放列表。"""
    return bool(url) and ".m3u8" in url.lower()


def is_direct_video(url: str | None) -> bool:
    """判断一个地址是不是常见直链视频。"""
    if not url:
        return False
    u = url.lower()
    return any(ext in u for ext in (".mp4", ".webm", ".mkv", ".flv"))


def is_valid_http_url(text: str | None) -> bool:
    """判断字符串是否为合法的 http(s) 地址。"""
    if not text:
        return False
    try:
        parsed = urlparse(text.strip())
        return parsed.scheme.lower() in ("http", "https") and bool(parsed.netloc)
    except Exception:
        return False


def _unescape(text: str) -> str:
    """还原网页/JS 里常见的转义写法。"""
    return text.replace("\\/", "/").replace("&amp;", "&").replace("\\u002F", "/")


def _clean_tail(url: str) -> str:
    """去掉地址尾部常见的标点噪声。"""
    url = url.strip()
    while url and url[-1] in "\\)]},":
        url = url[:-1]
    if url.endswith("?"):
        url = url[:-1]
    return url


def extract_candidates(html: str | None, page_url: str) -> list[str]:
    """从网页 HTML / JS 源码里找出候选视频地址（m3u8 优先，去重）。"""
    found: list[str] = []
    if not html:
        return found
    text = _unescape(html)
    seen: set[str] = set()

    for match in _DIRECT_RE.findall(text):
        url = _clean_tail(match)
        if url and url not in seen:
            seen.add(url)
            found.append(url)
    for match in _PROTO_REL_RE.findall(text):
        url = _clean_tail(resolve(page_url, match))
        if url and url not in seen:
            seen.add(url)
            found.append(url)

    m3u8 = [u for u in found if is_m3u8(u)]
    others = [u for u in found if not is_m3u8(u)]
    return m3u8 + others


def extract_player_urls(html: str | None, page_url: str) -> list[str]:
    """从网页 JS 里提取「中转播放地址」（player_aaaa / playurl 等字段）。"""
    found: list[str] = []
    if not html:
        return found
    text = _unescape(html)
    seen: set[str] = set()
    for match in _PLAYER_RE.findall(text):
        url = _clean_tail(match)
        if url and url not in seen:
            seen.add(url)
            found.append(url)
    return found


def extract_m3u8_in_player(html: str | None, page_url: str) -> list[str]:
    """从中转播放页源码里提取 m3u8 地址，支持相对路径。"""
    found: list[str] = []
    if not html:
        return found
    text = _unescape(html)
    seen: set[str] = set()
    for match in _QUOTED_M3U8_RE.findall(text):
        url = _clean_tail(match)
        if not url:
            continue
        url = resolve(page_url, url)
        if url not in seen:
            seen.add(url)
            found.append(url)
    return found


def pick_best(candidates: list[str] | None) -> str | None:
    """从候选地址里挑出第一个 m3u8，没有就返回第一个直链。"""
    if not candidates:
        return None
    for url in candidates:
        if is_m3u8(url):
            return url
    for url in candidates:
        if is_direct_video(url):
            return url
    return candidates[0] if candidates else None
