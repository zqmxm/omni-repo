"""极简 HTTP 客户端：基于标准库 urllib，零第三方依赖。

自动跟随重定向，带超时、UA、Referer；支持流式下载与中途取消。
"""
from __future__ import annotations

import http.client
import http.cookiejar
import os
import random
import socket
import ssl
import struct
import time
import urllib.error
import urllib.request
from pathlib import Path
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
# 读取缓冲：加大到 512KB，减少 read() 调用次数与 bytes 拼接开销。
# 16KB 时一个 5MB 分段要循环 ~320 次，512KB 只要 ~10 次，明显提速。
READ_CHUNK = 512 * 1024
# 关闭证书校验以兼容部分自制证书的站点（只看公开视频流，不涉及账号密码）
_SSL_CTX = ssl.create_default_context()
_SSL_CTX.check_hostname = False
_SSL_CTX.verify_mode = ssl.CERT_NONE

# 公共 DNS 兜底：部分宽带/代理的本机 DNS 解析不了某些影视站，
# 但 223.5.5.5/119.29.29.29 等公共 DNS 能解析。这里先走系统 DNS，
# 失败再用 UDP 直接查公共 DNS，避免整条下载因为域名解析失败而报废。
_DNS_SERVERS = ("223.5.5.5", "119.29.29.29", "114.114.114.114", "8.8.8.8")
_DNS_CACHE: dict[str, str] = {}


def _dns_skip_name(data: bytes, offset: int) -> int:
    """跳过 DNS 报文里的域名（支持压缩指针）。"""
    while offset < len(data):
        length = data[offset]
        if length & 0xC0 == 0xC0:  # 压缩指针，占 2 字节
            return offset + 2
        if length == 0:
            return offset + 1
        offset += 1 + length
    return offset


def _query_public_dns_a(host: str) -> str | None:
    """用 UDP 向公共 DNS 查 A 记录，返回第一个 IPv4。"""
    try:
        labels = b"".join(
            bytes([len(part)]) + part.encode("idna")
            for part in host.strip(".").split(".")
        ) + b"\x00"
    except Exception:
        return None
    transaction_id = random.randint(0, 0xFFFF)
    packet = struct.pack(">HHHHHH", transaction_id, 0x0100, 1, 0, 0, 0)
    packet += labels + struct.pack(">HH", 1, 1)  # TYPE=A, CLASS=IN

    for server in _DNS_SERVERS:
        sock = None
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.settimeout(2.0)
            sock.sendto(packet, (server, 53))
            data, _ = sock.recvfrom(4096)
            if len(data) < 12 or struct.unpack(">H", data[:2])[0] != transaction_id:
                continue
            qdcount, ancount = struct.unpack(">HH", data[4:8])
            offset = 12
            for _ in range(qdcount):
                offset = _dns_skip_name(data, offset) + 4
            for _ in range(ancount):
                offset = _dns_skip_name(data, offset)
                if offset + 10 > len(data):
                    break
                rtype, rclass, _ttl, rdlength = struct.unpack(">HHIH", data[offset:offset + 10])
                offset += 10
                rdata = data[offset:offset + rdlength]
                offset += rdlength
                if rtype == 1 and rclass == 1 and len(rdata) == 4:
                    return socket.inet_ntoa(rdata)
        except Exception:
            pass
        finally:
            if sock is not None:
                try:
                    sock.close()
                except Exception:
                    pass
    return None


def _resolve_host(host: str) -> str:
    """系统 DNS 优先，失败时回退公共 DNS 并缓存结果。"""
    cached = _DNS_CACHE.get(host)
    if cached:
        return cached
    try:
        ip = socket.gethostbyname(host)
    except OSError:
        ip = _query_public_dns_a(host) or ""
    if ip:
        _DNS_CACHE[host] = ip
        return ip
    raise socket.gaierror(f"域名解析失败：{host}")


def _split_host_port(host_header: str, default_port: int) -> tuple[str, int]:
    """把 'host:port' 拆成 (host, port)，兼容 IPv6 字面量。"""
    if host_header.startswith("["):
        end = host_header.find("]")
        if end >= 0:
            host = host_header[1:end]
            port = int(host_header[end + 2:]) if host_header[end + 1:end + 2] == ":" else default_port
            return host, port
    if ":" in host_header:
        host, port_text = host_header.rsplit(":", 1)
        return host, int(port_text)
    return host_header, default_port


class _FallbackHTTPHandler(urllib.request.HTTPHandler):
    """HTTP 请求：系统 DNS 不通时用公共 DNS 结果建连。"""

    def http_open(self, req):
        return self.do_open(self._connect, req)

    @staticmethod
    def _connect(host_header: str, timeout: float | None = None):
        host, port = _split_host_port(host_header, 80)
        return http.client.HTTPConnection(_resolve_host(host), port, timeout=timeout)


class _FallbackHTTPSHandler(urllib.request.HTTPSHandler):
    """HTTPS 请求：直连时按公共 DNS 结果建连并保留原域名 SNI；有代理时走标准 CONNECT。"""

    def https_open(self, req):
        tunnel_host = getattr(req, "_tunnel_host", None)
        if tunnel_host:
            try:
                return self.do_open(
                    self._proxy_connect, req, context=self._context,
                    tunnel_host=tunnel_host, tunnel_port=getattr(req, "_tunnel_port", 443),
                )
            except urllib.error.HTTPError:
                raise  # HTTP 层错误（如站点返回 403）交给上层重试逻辑处理
            except Exception:
                # 代理连不上或不允许 CONNECT：退回直连 + 公共 DNS 兜底
                direct_req = urllib.request.Request(
                    req.full_url, data=req.data, headers=dict(req.headers),
                    method=req.get_method(),
                )
                direct_req.timeout = getattr(req, "timeout", None)
                return self.do_open(self._connect, direct_req, context=self._context)
        return self.do_open(self._connect, req, context=self._context)

    @staticmethod
    def _connect(host_header: str, timeout: float | None = None, context=None):
        host, port = _split_host_port(host_header, 443)
        ip = _resolve_host(host)
        raw = socket.create_connection((ip, port), timeout=timeout)
        tls = context.wrap_socket(raw, server_hostname=host)
        conn = http.client.HTTPSConnection(host, port, context=context, timeout=timeout)
        conn.sock = tls  # 先握手好，do_open 直接复用这个 socket
        return conn

    @staticmethod
    def _proxy_connect(
        host_header: str,
        timeout: float | None = None,
        context=None,
        tunnel_host: str | None = None,
        tunnel_port: int = 443,
    ):
        proxy_host, proxy_port = _split_host_port(host_header, 443)
        conn = http.client.HTTPSConnection(proxy_host, proxy_port, context=context, timeout=timeout)
        if tunnel_host:
            conn.set_tunnel(tunnel_host, tunnel_port)
        return conn

# 共享 CookieJar：模拟浏览器的 cookie 行为。不少影视站首次请求返回 503，
# 用 JS 写入一个校验 cookie（如 hmv）再 location.reload()，浏览器带着 cookie
# 二次请求即可拿到真实页面；软件以前不带 cookie，于是永远停在 503「正在验证」。
# CookieJar 按域名隔离，不会把 A 站的 cookie 带给 B 站。
_COOKIE_JAR = http.cookiejar.CookieJar()
_COOKIE_OPENER = urllib.request.build_opener(
    _FallbackHTTPHandler(),
    _FallbackHTTPSHandler(context=_SSL_CTX),
    urllib.request.HTTPCookieProcessor(_COOKIE_JAR),
)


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


def _harvest_cookies(exc: urllib.error.HTTPError) -> None:
    """从错误响应里手动提取 cookie（urllib 对 >=400 的响应不会自动存 cookie）。

    影视站的验证页正是用 503 + Set-Cookie 下发校验 cookie 的，
    不手动提取就会永远卡在「正在验证」。
    """
    try:
        req = urllib.request.Request(getattr(exc, "url", "") or "http://localhost/")
        _COOKIE_JAR.extract_cookies(exc, req)
    except Exception:
        pass


def _open(
    url: str,
    referer: str | None,
    timeout: int = TIMEOUT,
    ua: str | None = None,
    extra_headers: dict[str, str] | None = None,
):
    headers = {"User-Agent": ua or UA, "Accept": "*/*"}
    if referer:
        headers["Referer"] = referer
        headers["Origin"] = "/".join(referer.split("/")[:3])
    if extra_headers:
        headers.update(extra_headers)
    request = urllib.request.Request(url, headers=headers)
    # 用带 CookieJar 的 opener：自动保存站点下发的 cookie，后续请求自动带回，
    # 从而通过「JS 写 cookie 再刷新」的验证页（如 dfitaa.com 的 hmv 校验）。
    return _COOKIE_OPENER.open(request, timeout=timeout)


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
            chunk = response.read(READ_CHUNK)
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
            time.sleep(min(0.15 * (2 ** (attempt - 1)), 1.0))
        try:
            return _get_bytes_once(url, referer, max_bytes, token, timeout, ua)
        except CanceledError:
            raise  # 用户取消，立即停止，不重试
        except urllib.error.HTTPError as exc:
            if 400 <= exc.code < 500:
                raise  # 客户端错误，重试无意义
            # 503「正在验证」这类：站点在错误响应里下发了校验 cookie，
            # 提取后下次请求带上即可通过（浏览器的刷新行为）。不记入失败次数。
            if exc.code in (503, 403, 429):
                _harvest_cookies(exc)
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
    ua: str | None = None,
    retries: int = 4,
    on_restart: Callable[[], None] | None = None,
) -> int:
    """流式下载到回调（write），支持取消、网络重试与重试前重置回调。"""
    if token:
        token.check()
    last_exc: Exception | None = None
    for attempt in range(retries):
        if attempt:
            if token:
                token.check()
            time.sleep(min(0.15 * (2 ** (attempt - 1)), 1.0))
            if on_restart:
                on_restart()
        written = 0
        try:
            with _open(url, referer, timeout, ua) as response:
                if response.status >= 400:
                    raise OSError(f"HTTP {response.status}: {url}")
                while True:
                    if token:
                        token.check()
                    chunk = response.read(READ_CHUNK)
                    if not chunk:
                        break
                    write(chunk)
                    written += len(chunk)
            return written
        except CanceledError:
            raise
        except urllib.error.HTTPError as exc:
            if 400 <= exc.code < 500 and exc.code not in (503, 403, 429):
                raise
            if exc.code in (503, 403, 429):
                _harvest_cookies(exc)
            last_exc = exc
        except (OSError, TimeoutError) as exc:
            last_exc = exc
    raise last_exc if last_exc else OSError(f"下载失败：{url}")


def download_to_file(
    url: str,
    referer: str | None,
    path: str | os.PathLike[str],
    token: CancelToken | None = None,
    timeout: int = TIMEOUT,
    ua: str | None = None,
    retries: int = 4,
    on_progress: Callable[[int, int], None] | None = None,
) -> int:
    """流式下载直链视频到文件，支持 HTTP Range 断点续传。

    返回最终文件大小。若服务器忽略 Range 返回 200，会从头重写，避免拼接出损坏文件。
    """
    if token:
        token.check()
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    last_exc: Exception | None = None

    for attempt in range(retries):
        if attempt:
            if token:
                token.check()
            time.sleep(min(0.15 * (2 ** (attempt - 1)), 1.0))

        offset = target.stat().st_size if target.exists() else 0
        extra = {"Range": f"bytes={offset}-"} if offset else None
        try:
            with _open(url, referer, timeout, ua, extra_headers=extra) as response:
                if offset and response.status == 200:
                    # 服务器忽略 Range：从头重写，不能追加
                    offset = 0
                    mode = "wb"
                elif response.status in (200, 206):
                    mode = "ab" if offset else "wb"
                elif response.status == 416 and offset:
                    # 已下载完整：服务器认为 Range 越界
                    return offset
                elif response.status >= 400:
                    raise OSError(f"HTTP {response.status}: {url}")
                else:
                    mode = "ab" if offset else "wb"

                raw_total = response.headers.get("Content-Length")
                total = offset + int(raw_total) if (offset and raw_total and raw_total.isdigit()) else 0
                if not offset and raw_total and raw_total.isdigit() and response.status == 200:
                    total = int(raw_total)

                written = offset
                with open(target, mode) as handle:
                    while True:
                        if token:
                            token.check()
                        chunk = response.read(READ_CHUNK)
                        if not chunk:
                            break
                        handle.write(chunk)
                        written += len(chunk)
                        if on_progress:
                            on_progress(written, total)
                return written
        except CanceledError:
            raise
        except urllib.error.HTTPError as exc:
            if exc.code == 416 and offset:
                return offset
            if 400 <= exc.code < 500 and exc.code not in (503, 403, 429):
                raise
            if exc.code in (503, 403, 429):
                _harvest_cookies(exc)
            last_exc = exc
        except (OSError, TimeoutError) as exc:
            last_exc = exc
    raise last_exc if last_exc else OSError(f"下载失败：{url}")
