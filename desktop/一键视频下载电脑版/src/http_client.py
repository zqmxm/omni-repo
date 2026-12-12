"""极简 HTTP 客户端：基于标准库 urllib，零第三方依赖。

自动跟随重定向，带超时、UA、Referer；支持流式下载与中途取消。
"""
from __future__ import annotations

import ssl
import time
import urllib.error
import urllib.request
from typing import Callable

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
# 部分站点对桌面 UA 返回「审核中」等屏蔽页，只对手机 UA 返回真实页面；
# 遇到这种情况会自动用手机 UA 重试（见 video_core.resolve_m3u8）。
UA_MOBILE = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 "
    "Mobile/15E148 Safari/604.1"
)
UA_ANDROID = (
    "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
)
UA_WECHAT = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 "
    "MicroMessenger/8.0.40"
)
# 抓网页时依次尝试的身份：桌面 → 各种手机。部分站点会随机/按 IP 屏蔽某一身份，
# 多备几个身份可显著提高命中真实页面的概率（见 video_core.resolve_m3u8）。
PAGE_UAS = (None, UA_MOBILE, UA_ANDROID, UA_WECHAT)
TIMEOUT = 20
# 关闭证书校验以兼容部分自制证书的站点（只看公开视频流，不涉及账号密码）
_SSL_CTX = ssl.create_default_context()
_SSL_CTX.check_hostname = False
_SSL_CTX.verify_mode = ssl.CERT_NONE


class CanceledError(Exception):
    """用户取消下载。"""


class CancelToken:
    """线程间共享的取消标记。"""

    def __init__(self) -> None:
        self.cancelled = False

    def cancel(self) -> None:
        self.cancelled = True

    def check(self) -> None:
        if self.cancelled:
            raise CanceledError("用户取消了下载")


def _open(url: str, referer: str | None, timeout: int = TIMEOUT, ua: str | None = None):
    headers = {"User-Agent": ua or UA, "Accept": "*/*"}
    if referer:
        headers["Referer"] = referer
        headers["Origin"] = "/".join(referer.split("/")[:3])
    request = urllib.request.Request(url, headers=headers)
    return urllib.request.urlopen(request, timeout=timeout, context=_SSL_CTX)


def _get_bytes_once(
    url: str,
    referer: str | None,
    max_bytes: int,
    token: CancelToken | None,
    timeout: int,
    ua: str | None,
) -> bytes:
    """单次下载字节；网络错误由外层 get_bytes 统一重试。"""
    if token:
        token.check()
    with _open(url, referer, timeout, ua) as response:
        if response.status >= 400:
            raise OSError(f"HTTP {response.status}: {url}")
        chunks: list[bytes] = []
        total = 0
        while True:
            if token:
                token.check()
            chunk = response.read(16384)
            if not chunk:
                break
            total += len(chunk)
            if max_bytes > 0 and total > max_bytes:
                raise OSError(f"内容超过上限 {max_bytes} 字节，已中止：{url}")
            chunks.append(chunk)
        return b"".join(chunks)


def get_bytes(
    url: str,
    referer: str | None = None,
    max_bytes: int = 0,
    token: CancelToken | None = None,
    timeout: int = TIMEOUT,
    ua: str | None = None,
    retries: int = 4,
) -> bytes:
    """下载字节到内存（max_bytes > 0 时限制上限），支持取消与自动重试。

    CDN 偶发会「Remote end closed connection without response」直接断连，
    尤其在多段并发时。这里对网络类错误重试几次并做递增退避，避免整集失败；
    HTTP 4xx（如 404/403）属于确定性错误，不重试。
    """
    if token:
        token.check()
    last_exc: Exception | None = None
    for attempt in range(retries):
        if attempt:
            if token:
                token.check()
            time.sleep(min(0.4 * (2 ** (attempt - 1)), 2.0))
        try:
            return _get_bytes_once(url, referer, max_bytes, token, timeout, ua)
        except CanceledError:
            raise  # 用户取消，立即停止，不重试
        except urllib.error.HTTPError as exc:
            if 400 <= exc.code < 500:
                raise  # 客户端错误，重试无意义
            last_exc = exc
        except (OSError, TimeoutError) as exc:
            # RemoteDisconnected / ConnectionReset / timeout 等都继承 OSError
            last_exc = exc
    raise last_exc if last_exc else OSError(f"下载失败：{url}")


def get_text(
    url: str,
    referer: str | None = None,
    max_bytes: int = 8 * 1024 * 1024,
    token: CancelToken | None = None,
    ua: str | None = None,
) -> str:
    """下载网页/文本，自动尝试 UTF-8，失败时回退 GBK。"""
    data = get_bytes(url, referer, max_bytes, token, ua=ua)
    for encoding in ("utf-8", "gbk", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def download_to(
    url: str,
    referer: str | None,
    write: Callable[[bytes], None],
    token: CancelToken | None = None,
    timeout: int = TIMEOUT,
) -> int:
    """流式下载到回调（write），返回写入字节数；支持取消。"""
    if token:
        token.check()
    written = 0
    with _open(url, referer, timeout) as response:
        if response.status >= 400:
            raise OSError(f"HTTP {response.status}: {url}")
        while True:
            if token:
                token.check()
            chunk = response.read(16384)
            if not chunk:
                break
            write(chunk)
            written += len(chunk)
    return written
