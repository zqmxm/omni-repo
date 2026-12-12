"""一键视频下载的核心编排逻辑，与界面解耦。

从 Android 版 VideoDownloader.java 移植。流程：
粘贴的网址 → 自动找 m3u8（含中转页多跳解析）→ 解析分段 → 并发下载（必要时
AES-128 解密）→ 按原顺序合并成一个完整视频文件。全程无需人工干预。

输出为 MPEG-TS 容器（.ts）。m3u8 的分段本身就是 TS/fMP4，按顺序拼接即得到完整
视频；若列表带 EXT-X-MAP（fMP4），则先写初始化段再写各分段。
"""
from __future__ import annotations

import os
import threading
from concurrent.futures import ThreadPoolExecutor, Future
from pathlib import Path
from typing import Callable

import http_client as http
import m3u8_parser
import urlkit
from crypto_util import decrypt, hex_to_bytes, iv_from_sequence
from http_client import CancelToken, CanceledError
from m3u8_parser import Segment

CONCURRENCY = 6          # 显式指定时的固定并发数（测试/高级调用用）
AUTO_START = 16          # 智能并发起始路数
AUTO_MAX = 24            # 智能并发上限
AUTO_MIN = 4             # 智能并发下限（检测到频繁断连时降到此处保稳）


class _Health:
    """线程安全的下载健康度统计，供自适应并发判断快慢/降档。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.retries = 0   # 累计重试次数（分段重试 + get_bytes 网络重试）
        self.successes = 0  # 累计成功下载的分段数

    def add_retry(self, n: int = 1) -> None:
        with self._lock:
            self.retries += n

    def add_success(self) -> None:
        with self._lock:
            self.successes += 1

    def snapshot(self) -> tuple[int, int]:
        with self._lock:
            return self.retries, self.successes


class DownloadListener:
    """进度回调基类，界面层继承它来更新 UI。"""

    def on_status(self, text: str) -> None:
        pass

    def on_progress(self, done: int, total: int, bytes_written: int) -> None:
        pass

    def on_done(self, path: str, bytes_written: int) -> None:
        pass


def resolve_m3u8(
    start_url: str,
    referer: str,
    listener: DownloadListener | None = None,
    token: CancelToken | None = None,
) -> str | None:
    """从粘贴的地址一路解析出真正的 m3u8 / 直链视频地址。

    支持：① 直接就是 m3u8 → 原样返回；② 网页源码里直接有 m3u8/mp4；
    ③ 网页里只有中转播放地址 → 跟进中转页继续解析。最多跟进 3 层防死循环。
    """
    visited: set[str] = set()
    queue = [start_url]
    for depth in range(3):
        if not queue:
            break
        current = queue.pop(0)
        if current in visited:
            continue
        visited.add(current)
        if token:
            token.check()

        if urlkit.is_m3u8(current) or urlkit.is_direct_video(current):
            return current

        if listener:
            listener.on_status(
                "正在打开网页并查找视频地址…" if depth == 0
                else f"发现中转播放页，正在继续解析（第 {depth} 跳）…"
            )

        # 部分站点（如按设备区分的影视站）对桌面 UA 返回「审核中」屏蔽页，
        # 只对手机 UA 返回真实页面。先按桌面 UA 抓，找不到视频地址时自动用
        # 手机 UA 重试，取第一次真正拿到候选地址的页面继续解析。
        player_urls: list[str] = []
        # 用多个身份轮换尝试；某个身份若偶发拿到屏蔽页，其它身份仍可能拿到真实页。
        for ua in http.PAGE_UAS:
            try:
                page = http.get_text(current, referer, token=token, ua=ua)
            except Exception:
                if token:
                    token.check()
                continue  # 换 UA 再试一次

            direct = urlkit.extract_candidates(page, current)
            hit = urlkit.pick_best(direct)
            if hit:
                return hit

            in_player = urlkit.extract_m3u8_in_player(page, current)
            if in_player:
                return in_player[0]

            player_urls = urlkit.extract_player_urls(page, current)
            if player_urls:
                break  # 拿到中转地址就跳出 UA 循环，进入下一跳

        for player_url in player_urls:
            if player_url not in visited:
                queue.append(player_url)
    return None


def _fetch_chunk(
    seg: Segment,
    key_cache: dict[str, bytes],
    key_lock: threading.Lock,
    referer: str,
    token: CancelToken,
    health: _Health | None = None,
) -> bytes:
    """单个分段的下载 + 解密任务，整段失败时再重试几轮兜底。"""
    token.check()
    # http.get_bytes 内部已对网络错误重试；这里再包一层，应对解密/key 等整段失败。
    last_exc: Exception | None = None
    for attempt in range(3):
        if attempt:
            token.check()
            if health:
                health.add_retry()
            import time as _time
            _time.sleep(min(0.5 * (2 ** (attempt - 1)), 2.0))
        try:
            chunk = http.get_bytes(seg.url, referer, 64 * 1024 * 1024, token)
            if not seg.key_uri:
                if health:
                    health.add_success()
                return chunk

            key = key_cache.get(seg.key_uri)
            if key is None:
                with key_lock:
                    key = key_cache.get(seg.key_uri)
                    if key is None:
                        key = http.get_bytes(seg.key_uri, referer, 4096, token)
                        key_cache[seg.key_uri] = key

            if seg.iv:
                iv = hex_to_bytes(seg.iv)
                if iv is None or len(iv) != 16:
                    iv = iv_from_sequence(seg.sequence)
            else:
                iv = iv_from_sequence(seg.sequence)
            result = decrypt(chunk, key, iv)
            if health:
                health.add_success()
            return result
        except CanceledError:
            raise
        except Exception as exc:  # noqa: BLE001 - 整段兜底，任何失败都重试
            last_exc = exc
    raise last_exc if last_exc else OSError(f"分段下载失败：{seg.url}")


def download_video(
    input_url: str,
    output_file: str | os.PathLike[str],
    referer: str | None = None,
    listener: DownloadListener | None = None,
    token: CancelToken | None = None,
    concurrency: int | None = None,
    concurrency_cap: int = AUTO_MAX,
) -> str:
    """执行下载，返回最终合并输出文件的绝对路径。

    concurrency=None 时启用智能自适应并发（GUI 默认走此模式）；
    显式传整数则使用固定并发（测试/高级调用）。
    concurrency_cap 限制智能并发的上限，批量同时下载多个链接时传较小值，
    避免总请求数过多把服务器打爆。
    """
    token = token or CancelToken()
    out = Path(output_file).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    page_url = input_url.strip()

    m3u8_url = resolve_m3u8(page_url, referer or page_url, listener, token)
    if not m3u8_url:
        raise RuntimeError(
            "没能从这个网址里自动找到 m3u8 或视频地址。\n"
            "请尝试直接复制 m3u8 地址粘贴进来；部分网站需要登录或禁用了自动抓取。"
        )
    if listener:
        listener.on_status("找到视频地址，开始解析分段")

    main_text = http.get_text(m3u8_url, referer, 4 * 1024 * 1024, token)
    media_url = m3u8_url
    media_text = main_text
    if m3u8_parser.is_master(main_text):
        if listener:
            listener.on_status("检测到多清晰度，正在选择最高画质")
        best = m3u8_parser.pick_best_variant(main_text, m3u8_url)
        if not best:
            raise RuntimeError("播放列表里找不到可用清晰度")
        media_url = best
        media_text = http.get_text(media_url, referer, 4 * 1024 * 1024, token)

    segments = m3u8_parser.parse_media(media_text, media_url)
    if not segments:
        raise OSError("播放列表里没有可用的视频分段")
    total = len(segments)

    # 智能并发：线程池开到上限，但用「在途窗口」控制实际同时下载数。
    # 起始 16 路快速跑；每完成一批就看健康度，顺畅则升档、断连多则降档，
    # 自动在当前网络/服务器上找到又快又稳的并发点。
    health = _Health()
    cap = max(AUTO_MIN, min(concurrency_cap, AUTO_MAX))
    active = min(AUTO_START, cap) if concurrency is None else concurrency
    adaptive = concurrency is None
    if listener:
        mode = f"智能并发（自动调速，最高 {cap} 路）" if adaptive else f"{concurrency} 路并发"
        listener.on_status(f"共 {total} 个分段，开始 {mode}下载并合并")

    # fMP4 初始化段（EXT-X-MAP）：整个视频只写一次，且必须在所有分段之前
    init_uri = next((seg.map_uri for seg in segments if seg.map_uri), None)

    key_cache: dict[str, bytes] = {}
    key_lock = threading.Lock()
    bytes_written = 0
    done = 0
    last_retries = 0
    last_successes = 0
    batch = 12  # 每完成 12 段评估一次并发档位

    with open(out, "wb") as output:
        if init_uri:
            init = http.get_bytes(init_uri, referer, 32 * 1024 * 1024, token)
            output.write(init)
            bytes_written += len(init)

        with ThreadPoolExecutor(max_workers=min(max(active, cap), AUTO_MAX) if adaptive else active) as pool:
            # 滑动窗口：在途任务数 <= active，写入严格按原顺序
            window: list[Future[bytes]] = []
            submitted = 0

            def submit_next() -> None:
                nonlocal submitted
                window.append(pool.submit(
                    _fetch_chunk, segments[submitted], key_cache, key_lock,
                    referer or page_url, token, health,
                ))
                submitted += 1

            while submitted < total and len(window) < active:
                submit_next()

            while window:
                token.check()
                chunk = window.pop(0).result()  # 按序取结果，异常会在此抛出
                output.write(chunk)
                bytes_written += len(chunk)
                done += 1
                if listener:
                    listener.on_progress(done, total, bytes_written)

                # 每完成一批，按健康度调整下一个窗口的实际并发数
                if adaptive and done - last_successes >= batch and submitted < total:
                    retries, succs = health.snapshot()
                    new_retries = retries - last_retries
                    new_done = succs - last_successes
                    fail_ratio = (new_retries / new_done) if new_done else 0
                    old = active
                    if fail_ratio >= 0.25 and active > AUTO_MIN:
                        active = max(AUTO_MIN, active - 4)       # 断连多，快速降档保稳
                    elif fail_ratio <= 0.05 and active < cap:
                        active = min(cap, active + 2)            # 很顺畅，逐步升档提速
                    if active != old and listener:
                        listener.on_status(
                            f"网络稳定，已自动提速到 {active} 路并发" if active > old
                            else f"检测到网络波动，已自动调整为 {active} 路并发"
                        )
                    last_retries = retries
                    last_successes = succs

                # 补足在途窗口到当前 active（自适应时可能已变化）
                while submitted < total and len(window) < active:
                    submit_next()

    if listener:
        listener.on_done(str(out.resolve()), bytes_written)
    return str(out.resolve())
