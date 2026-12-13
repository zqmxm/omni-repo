"""网址工具：相对地址补全 + 从网页源码里找出 m3u8 / mp4 地址。

从 Android 版「一键视频下载」的 UrlKit.java 移植而来，纯 Python 标准库实现，
便于单元测试与 PyInstaller 打包。
"""
from __future__ import annotations

import base64
import binascii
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
# iframe/data-src 里的播放器地址（很多站把播放器放在独立 iframe 里）
_IFRAME_RE = re.compile(
    r"""<iframe[^>]+src\s*=\s*["']([^"']+)["']""", re.IGNORECASE)
# video 标签的 src / data-src / data-url
_VIDEO_SRC_RE = re.compile(
    r"""<video[^>]*?(?:src|data-src|data-url)\s*=\s*["']([^"']+)["']""",
    re.IGNORECASE | re.DOTALL,
)
# JS 里 atob("...") / base64 字符串（常见 m3u8 地址被 base64 藏起来）
_ATOB_RE = re.compile(r"""atob\s*\(\s*["']([A-Za-z0-9+/=]{16,})["']\s*\)""", re.IGNORECASE)
_B64_STR_RE = re.compile(r"""["']([A-Za-z0-9+/]{40,}={0,2})["']""")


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
    if ".m3u8" in u:  # 避免 m3u8 查询参数里带 .mp4 时被误判为直链
        return False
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
    return (
        text.replace("\\/", "/")
        .replace("&amp;", "&")
        .replace("\\u002F", "/").replace("\\u002f", "/")
        .replace("\\u003A", ":").replace("\\u003a", ":")
        .replace("\\u003D", "=").replace("\\u003d", "=")
        .replace("\\u0026", "&")
        .replace("\\x2f", "/").replace("\\x2F", "/")
    )


def _decode_b64(value: str) -> str | None:
    """把 base64 字符串解码成文本；不是有效 base64 或解不出 http 就返回 None。"""
    import base64
    if not value or len(value) % 4 != 0:
        # base64 长度必须是 4 的倍数，先补齐
        value = value[: len(value) - (len(value) % 4)]
    if len(value) < 16:
        return None
    try:
        raw = base64.b64decode(value + "===", validate=False)
        text = raw.decode("utf-8", "strict")
    except Exception:
        return None
    if "http" in text.lower() or ".m3u8" in text.lower():
        return text
    return None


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

    # iframe / video 标签的地址（相对路径补全）
    for pattern in (_IFRAME_RE, _VIDEO_SRC_RE):
        for match in pattern.findall(text):
            url = _clean_tail(resolve(page_url, _unescape(match)))
            if url and url not in seen and (is_m3u8(url) or is_direct_video(url)):
                seen.add(url)
                found.append(url)

    # base64 / atob 藏起来的地址：解码后再跑一遍直链匹配
    b64_values = list(_ATOB_RE.findall(text)) + list(_B64_STR_RE.findall(text))
    for b64 in b64_values:
        decoded = _decode_b64(b64)
        if not decoded:
            continue
        for match in _DIRECT_RE.findall(decoded):
            url = _clean_tail(match)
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
    # iframe / video 的地址也当作中转播放页跟进（相对路径补全）
    for pattern in (_IFRAME_RE, _VIDEO_SRC_RE):
        for match in pattern.findall(text):
            url = _clean_tail(resolve(page_url, _unescape(match)))
            if url and url not in seen and is_valid_http_url(url):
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


def diagnose_page(html: str | None, page_url: str) -> str:
    """当抓不到视频地址时，产出页面诊断摘要，方便定位隐藏播放地址的方式。

    包含：标题、长度、iframe/video 标签、含关键字的 script 片段、可能的接口路径。
    """
    import re as _re
    if not html:
        return f"[{page_url}] 页面内容为空"
    text = _unescape(html)
    lines: list[str] = [f"=== 诊断：{page_url} ===", f"页面长度：{len(html)} 字符"]

    title = _re.search(r"<title[^>]*>(.*?)</title>", html, _re.IGNORECASE | _re.DOTALL)
    if title:
        lines.append(f"标题：{title.group(1).strip()[:120]}")

    for label, pattern in (
        ("iframe", r"<iframe[^>]*>"),
        ("video", r"<video[^>]*>"),
    ):
        for m in _re.findall(pattern, text, _re.IGNORECASE):
            lines.append(f"{label}: {m[:300]}")

    # 含播放关键字的 script 片段（截断，避免太长）
    for kw in ("m3u8", "play", "player", "video", "url", "api"):
        for m in _re.findall(r"<script[^>]*>(.*?)</script>", text, _re.IGNORECASE | _re.DOTALL):
            if kw.lower() in m.lower():
                snippet = _re.sub(r"\s+", " ", m).strip()[:400]
                lines.append(f"script[{kw}]: {snippet}")
                break

    # 可能的接口地址
    apis = _re.findall(r"""["']([^"']*(?:api|play|ajax|vod)[^"']*)["']""", text, _re.IGNORECASE)
    seen = set()
    for a in apis:
        if a not in seen and len(a) < 200:
            seen.add(a)
            lines.append(f"接口线索: {a}")
        if len(seen) >= 15:
            break

    if len(lines) <= 2:
        lines.append("（页面里没有发现常见播放线索，可能是纯动态渲染/需登录）")
    return "\n".join(lines)
