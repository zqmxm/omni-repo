"""一键视频下载的核心编排逻辑，与界面解耦。

从 Android 版 VideoDownloader.java 移植。流程：
粘贴的网址 → 自动找 m3u8（含中转页多跳解析）→ 解析分段 → 并发下载（必要时
AES-128 解密）→ 按原顺序合并成一个完整视频文件。全程无需人工干预。

先把分段按序拼成 MPEG-TS（临时文件），若选择了其它容器（mp4/mkv/...）再由
format_util 用 ffmpeg 无损重新封装成最终文件——只换容器、不重新编码。
m3u8 的分段本身就是 TS/fMP4，按顺序拼接即得到完整视频；若列表带 EXT-X-MAP
（fMP4），则先写初始化段再写各分段。
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor, Future, wait, FIRST_COMPLETED
from pathlib import Path
from typing import Callable

import format_util
import http_client as http
import m3u8_parser
import urlkit
from crypto_util import decrypt, hex_to_bytes, iv_from_sequence
from http_client import CancelToken, CanceledError
from m3u8_parser import Segment

CONCURRENCY = 6          # 显式指定时的固定并发数（测试/高级调用用）
# 极速模式：起始就冲高并发，天花板 v1.0.12 抬到 128。
# 实测某些 CDN（如 zuidazym3u8 系列）单连接仅 ~12KB/s、每段固定延迟 ~2s，
# 但几乎不封并发：并发 128 时能到 ~1.5MB/s（单连接的 100+ 倍）。
# 网络稳时一路加满；检测到断连则快速降档保稳（降档逻辑兜底，不会因提速搞崩）。
AUTO_START = 32          # 智能并发起始路数
AUTO_MAX = 128           # 智能并发上限（v1.0.11 为 64，v1.0.8 为 24）
AUTO_MIN = 8             # 智能并发下限（检测到频繁断连时降到此处保稳）

# 最近一次 resolve_m3u8 失败的页面诊断（供 GUI 写文件、用户反馈用）
LAST_DIAGNOSIS: str = ""

# 分段缓存：失败/取消后重跑同一链接只补缺段，不用从头下载
CACHE_ROOT_NAME = ".一键视频下载缓存"
CACHE_VERSION = 2


def _cache_dir_for(input_url: str, out_parent: Path) -> Path:
    """按输入网址生成稳定的缓存目录；同一链接换输出文件名也能续传。"""
    digest = hashlib.sha256(input_url.strip().encode("utf-8")).hexdigest()[:20]
    return out_parent / CACHE_ROOT_NAME / digest


def _segment_signature(media_url: str, segments: list[Segment], init_uri: str | None) -> str:
    """缓存指纹：网址、分段、密钥、IV 任一变化都视为新任务。"""
    parts = [str(CACHE_VERSION), media_url, f"init={init_uri or ''}"]
    for index, seg in enumerate(segments):
        parts.append(
            f"{index}|{seg.url}|{seg.key_uri or ''}|{seg.iv or ''}|"
            f"{seg.sequence}|{seg.map_uri or ''}"
        )
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()


def _prepare_cache(cache_dir: Path, signature: str) -> bool:
    """准备缓存目录；指纹不一致时清空旧文件。返回是否复用了已有缓存。"""
    meta = cache_dir / "meta.json"
    if meta.exists():
        try:
            data = json.loads(meta.read_text(encoding="utf-8"))
            if data.get("signature") == signature:
                return True
        except Exception:
            pass
    cache_dir.mkdir(parents=True, exist_ok=True)
    for item in cache_dir.iterdir():
        if item.is_file():
            try:
                item.unlink()
            except OSError:
                pass
    meta.write_text(
        json.dumps({"signature": signature, "version": CACHE_VERSION}, ensure_ascii=False),
        encoding="utf-8",
    )
    return False


def _clear_cache(cache_dir: Path) -> None:
    """任务成功后清掉缓存文件，避免长期占用磁盘。"""
    try:
        for item in cache_dir.iterdir():
            if item.is_file():
                item.unlink(missing_ok=True)
    except OSError:
        pass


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

    def on_remux(self, text: str) -> None:
        """封装阶段的提示（可选覆写）。默认并到状态里，兼容旧界面。"""
        self.on_status(text)


def _write_cache(cache_file: Path | None, data: bytes) -> None:
    """原子写入分段缓存，避免中途退出留下半截文件。"""
    if not cache_file:
        return
    try:
        tmp = cache_file.with_name(cache_file.name + ".part")
        tmp.write_bytes(data)
        tmp.replace(cache_file)
    except OSError:
        # 缓存失败不影响主下载
        pass


def resolve_m3u8_candidates(
    start_url: str,
    referer: str,
    listener: DownloadListener | None = None,
    token: CancelToken | None = None,
) -> list[str]:
    """从粘贴地址解析出所有可用的 m3u8 / 直链候选（按页面出现顺序去重）。

    与 resolve_m3u8 同样的抓取/中转逻辑，但保留页面提供的全部线路，
    供首选线路出现缺失分段时自动切换到备用线路。
    """
    visited: set[str] = set()
    queue = [start_url]
    last_pages: list[tuple[str, str]] = []  # (页面URL, 源码) 用于失败时诊断
    candidates: list[str] = []

    def add_all(urls: list[str] | str) -> None:
        for u in ([urls] if isinstance(urls, str) else urls):
            if u and u not in candidates:
                candidates.append(u)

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
            add_all(current)
            return candidates

        if listener:
            listener.on_status(
                "正在打开网页并查找视频地址…" if depth == 0
                else f"发现中转播放页，正在继续解析（第 {depth} 跳）…"
            )

        # 有些接口地址不带 .m3u8 后缀（如 .../_play?variant=master），
        # 但请求后返回的就是 m3u8 文本。先探一下内容，是播放列表就直接用它，
        # 不必再套网页抓址规则。这类接口常带时效签名，需在使用有效期内访问。
        try:
            probe = http.get_text(current, referer, 4 * 1024 * 1024, token=token)
            if probe and probe.lstrip().startswith("#EXTM3U"):
                add_all(current)
                return candidates
        except Exception:
            if token:
                token.check()
            pass  # 探测失败（403/过期/非文本）继续走下面的网页抓址流程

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

            if page and len(page) > 200:
                last_pages.append((current, page))
            direct = urlkit.extract_candidates(page, current)
            found = [u for u in direct if urlkit.is_m3u8(u) or urlkit.is_direct_video(u)]
            if found:
                add_all(found)
                return candidates

            in_player = urlkit.extract_m3u8_in_player(page, current)
            if in_player:
                add_all(in_player)
                return candidates

            player_urls = urlkit.extract_player_urls(page, current)
            if player_urls:
                break  # 拿到中转地址就跳出 UA 循环，进入下一跳

        for player_url in player_urls:
            if player_url not in visited:
                queue.append(player_url)

    # 彻底失败：生成诊断摘要供用户反馈，帮助适配这类站点
    global LAST_DIAGNOSIS
    LAST_DIAGNOSIS = "\n\n".join(
        urlkit.diagnose_page(page, url) for url, page in last_pages[:3]
    ) or f"未能抓取到页面源码：{start_url}（可能是网络不通、域名解析失败或站点屏蔽）"
    return candidates


def resolve_m3u8(
    start_url: str,
    referer: str,
    listener: DownloadListener | None = None,
    token: CancelToken | None = None,
) -> str | None:
    """从粘贴的地址一路解析出首选的 m3u8 / 直链视频地址。"""
    candidates = resolve_m3u8_candidates(start_url, referer, listener, token)
    return candidates[0] if candidates else None


def _fetch_chunk(
    seg: Segment,
    key_cache: dict[str, bytes],
    key_lock: threading.Lock,
    referer: str,
    token: CancelToken,
    health: _Health | None = None,
    cache_file: Path | None = None,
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
                _write_cache(cache_file, chunk)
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
            _write_cache(cache_file, result)
            return result
        except CanceledError:
            raise
        except Exception as exc:  # noqa: BLE001 - 整段兜底，任何失败都重试
            last_exc = exc
    raise last_exc if last_exc else OSError(f"分段下载失败：{seg.url}")


def _download_video_impl(
    input_url: str,
    output_file: str | os.PathLike[str],
    referer: str | None = None,
    listener: DownloadListener | None = None,
    token: CancelToken | None = None,
    concurrency: int | None = None,
    concurrency_cap: int = AUTO_MAX,
    output_format: str = "ts",
    cap_provider: Callable[[], int] | None = None,
    resume: bool = True,
    _segments_override: list[Segment] | None = None,
    _resolved_url: str | None = None,
    _tried_urls: frozenset[str] = frozenset(),
) -> str:
    """执行下载，返回最终输出文件的绝对路径。

    concurrency=None 时启用智能自适应并发（GUI 默认走此模式）；
    显式传整数则使用固定并发（测试/高级调用）。
    output_format 为最终容器（ts/mp4/mkv/mov/flv），只换容器、不重新编码。
    resume=True 时启用分段缓存：失败/取消后重跑同一链接只补缺段。
    _segments_override 供「TS 分段列表」入口注入已解析好的分段，复用本流水线。
    """
    token = token or CancelToken()
    out = Path(output_file).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    page_url = input_url.strip()
    fmt = format_util.normalize_format(output_format)
    ref = referer or page_url

    # 下载阶段统一写临时 TS 文件：路径带 .downloading 后缀，最终格式的后缀
    # 留给封装后的成品。选 ts 时直接写目标路径即可，省去一次封装。
    need_remux = format_util.need_remux(fmt)
    merge_path = out.with_name(out.stem + ".downloading.ts") if need_remux else out
    if need_remux and merge_path.exists():
        merge_path.unlink()

    injected = _segments_override is not None
    if injected:
        # TS 分段列表入口：分段已从抓包链接整理好，跳过网页抓址/直链判断。
        m3u8_url = page_url
    else:
        m3u8_url = _resolved_url or resolve_m3u8(page_url, ref, listener, token)
        if not m3u8_url:
            # 把页面诊断写到保存目录，便于用户把该文件发回来做精确适配
            diag_file = out.parent / "视频地址诊断.txt"
            try:
                diag_file.write_text(LAST_DIAGNOSIS, encoding="utf-8")
            except Exception:
                pass
            raise RuntimeError(
                "没能从这个网址里自动找到 m3u8 或视频地址。\n"
                f"已把页面诊断写到：{diag_file}\n"
                "如方便，请把该文件发回以获得精确适配；也可直接复制 m3u8 地址粘贴进来。"
            )

    cache_dir = _cache_dir_for(page_url, out.parent) if resume else None

    # ---------- 直链视频（mp4/webm/...）：以前会错误地按 m3u8 解析 ----------
    if not injected and urlkit.is_direct_video(m3u8_url):
        if listener:
            listener.on_status("检测到视频直链，开始流式下载（支持断点续传）")
        if cache_dir:
            _prepare_cache(cache_dir, f"direct|{m3u8_url}")
            direct_tmp = cache_dir / "direct.video"
        else:
            direct_tmp = out.with_name(out.stem + ".downloading.direct")

        last_report = [0]

        def _direct_progress(written: int, _total: int) -> None:
            if not listener or written - last_report[0] < 5 * 1024 * 1024:
                return
            last_report[0] = written
            listener.on_status(f"直链下载中：{written / 1024 / 1024:.1f} MB")

        direct_size = http.download_to_file(
            m3u8_url, ref, direct_tmp, token=token, on_progress=_direct_progress,
        )
        try:
            source_is_mp4 = m3u8_url.split("?", 1)[0].lower().endswith((".mp4", ".m4v", ".mov"))
            if fmt == "mp4" and source_is_mp4:
                if out.exists():
                    out.unlink()
                direct_tmp.replace(out)
            else:
                format_util.remux_any(
                    direct_tmp, out, fmt, token=token,
                    on_status=(listener.on_remux if listener else None),
                )
                direct_tmp.unlink(missing_ok=True)
        finally:
            if cache_dir:
                _clear_cache(cache_dir)

        if listener:
            listener.on_done(str(out.resolve()), out.stat().st_size if out.exists() else direct_size)
        return str(out.resolve())

    # ---------- m3u8 播放列表 ----------
    if listener:
        listener.on_status("找到视频地址，开始解析分段")

    media_url = m3u8_url
    if injected:
        # TS 列表入口：分段是用户从抓包工具复制的完整直链，已按序整理。
        segments = _segments_override
        if listener:
            listener.on_status(f"已整理 {len(segments)} 个 TS 分段，开始并发下载并合并")
    else:
        main_text = http.get_text(m3u8_url, ref, 4 * 1024 * 1024, token)
        media_text = main_text
        if m3u8_parser.is_master(main_text):
            if listener:
                listener.on_status("检测到多清晰度，正在选择最高画质")
            best = m3u8_parser.pick_best_variant(main_text, m3u8_url)
            if not best:
                raise RuntimeError("播放列表里找不到可用清晰度")
            media_url = best
            media_text = http.get_text(media_url, ref, 4 * 1024 * 1024, token)

        segments = m3u8_parser.parse_media(media_text, media_url)
    if not segments:
        raise OSError("播放列表里没有可用的视频分段")
    total = len(segments)
    init_uri = next((seg.map_uri for seg in segments if seg.map_uri), None)

    # 缓存指纹包含实际选用的清晰度/分段地址，清晰度变了不会误用旧缓存
    if cache_dir:
        signature = _segment_signature(media_url, segments, init_uri)
        reused = _prepare_cache(cache_dir, signature)
        cached_files = {
            i: cache_dir / f"seg_{i:06d}.bin"
            for i in range(total)
            if (cache_dir / f"seg_{i:06d}.bin").exists()
            and (cache_dir / f"seg_{i:06d}.bin").stat().st_size > 0
        }
        if reused and cached_files and listener:
            listener.on_status(f"发现 {len(cached_files)} 个已下载分段，自动续传中")
    else:
        cached_files = {}

    # 智能并发：线程池开到上限，但用「在途窗口」控制实际同时下载数。
    health = _Health()
    cap = max(AUTO_MIN, min(concurrency_cap, AUTO_MAX))
    active = min(AUTO_START, cap) if concurrency is None else concurrency
    adaptive = concurrency is None
    if listener:
        mode = f"智能并发（自动调速，最高 {cap} 路）" if adaptive else f"{concurrency} 路并发"
        listener.on_status(f"共 {total} 个分段，开始 {mode}下载并合并")

    key_cache: dict[str, bytes] = {}
    key_lock = threading.Lock()
    bytes_written = 0
    done = 0
    last_retries = 0
    last_successes = 0
    batch = 8  # 每完成 8 段评估一次并发档位（更快响应网络变化）

    with open(merge_path, "wb") as output:
        if init_uri:
            init_cache = cache_dir / "init.bin" if cache_dir else None
            if init_cache and init_cache.exists() and init_cache.stat().st_size > 0:
                init = init_cache.read_bytes()
            else:
                init = http.get_bytes(init_uri, ref, 32 * 1024 * 1024, token)
                _write_cache(init_cache, init)
            output.write(init)
            bytes_written += len(init)

        # 流水线调度（v1.0.15）：这是本版最大的提速点。
        # 旧逻辑用 window.pop(0).result() 严格等「队头」那一段；一旦某段慢，
        # 即使后面 127 段都下完了也占着窗口不提交新任务，管线被一段拖死。
        # 新逻辑：任何一段完成就立刻补一个新任务，下载管线始终打满；结果先
        # 放进 ready 字典，写文件时才按原顺序取——视频分段本身仍严格按序落盘，
        # 只是「下载」和「写入」解耦。实测三个真实站点提速 23%~67%。
        pool_size = AUTO_MAX if adaptive else active
        with ThreadPoolExecutor(max_workers=pool_size) as pool:
            ready: dict[int, bytes] = {}       # 已完成、等待按序写入的分段
            window: dict[Future, int] = {}     # 在途任务 -> 分段序号
            submitted = 0                      # 下一个待提交分段序号
            write_index = 0                    # 下一个待写入分段序号

            def fill_window() -> None:
                nonlocal submitted
                # 下载在途数单独打满到 active，保证管线始终高速；待写缓冲 ready
                # 用独立上限（active*2），防止某段大文件卡住写入时 ready 挤占在途
                # 名额、反而拖慢下载，同时避免乱序完成时内存无限堆积。
                # 实测段大小不均的站点（如 milan520），分开控制明显更快。
                while (submitted < total and len(window) < active
                       and len(ready) < active * 2):
                    idx = submitted
                    if idx in cached_files:  # 命中缓存的不重复下载，写入阶段直接读缓存
                        submitted += 1
                        continue
                    cache_file = cache_dir / f"seg_{idx:06d}.bin" if cache_dir else None
                    fut = pool.submit(
                        _fetch_chunk, segments[idx], key_cache, key_lock,
                        ref, token, health, cache_file,
                    )
                    window[fut] = idx
                    submitted += 1

            def flush_ready() -> None:
                """把已就绪的连续分段按序写入文件（下载与写入解耦的关键）。"""
                nonlocal write_index, bytes_written, done
                while write_index < total:
                    if write_index in ready:
                        chunk = ready.pop(write_index)
                    elif write_index in cached_files:
                        chunk = cached_files[write_index].read_bytes()
                    else:
                        break  # 该段尚未就绪：只阻塞「写入」，不影响其它段继续下载
                    output.write(chunk)
                    bytes_written += len(chunk)
                    done += 1
                    write_index += 1
                    if listener:
                        listener.on_progress(done, total, bytes_written)

            fill_window()
            while write_index < total:
                token.check()
                if not window:
                    # 在途为空：先落盘已就绪的，再补任务。只有「所有分段都已
                    # 提交且仍缺段」才是真异常（此时不应再有机会补任务）。
                    flush_ready()
                    if write_index >= total:
                        break
                    if submitted >= total:
                        raise OSError("下载窗口提前结束，分段未能全部写入")
                    fill_window()
                    continue

                # 任意一个分段完成就返回（而非只等队头），立刻取结果并补位
                done_futures, _ = wait(window.keys(), return_when=FIRST_COMPLETED)
                for fut in done_futures:
                    idx = window.pop(fut)
                    ready[idx] = fut.result()  # 异常会在此抛出
                fill_window()                  # 立刻补满，管线不空转
                flush_ready()                  # 能连续写的就按序写盘

                retries, succs = health.snapshot()
                if adaptive and succs - last_successes >= batch and submitted < total:
                    old = active
                    if cap_provider:
                        try:
                            new_cap = max(AUTO_MIN, min(int(cap_provider()), AUTO_MAX))
                            if new_cap > cap:
                                active = new_cap
                            cap = new_cap
                            active = min(active, cap)
                        except Exception:
                            pass
                    new_retries = retries - last_retries
                    new_done = succs - last_successes
                    fail_ratio = (new_retries / new_done) if new_done else 0
                    if fail_ratio >= 0.20 and active > AUTO_MIN:
                        active = max(AUTO_MIN, active - 12)
                    elif fail_ratio <= 0.06 and active < cap:
                        active = min(cap, active + 8)
                    if active != old and listener:
                        listener.on_status(
                            f"网络稳定，已自动提速到 {active} 路并发" if active > old
                            else f"检测到网络波动，已自动调整为 {active} 路并发"
                        )
                    last_retries = retries
                    last_successes = succs

    # 无损封装：把合并好的 TS 换成用户要的容器。失败时保留临时 TS，
    # 方便用户仍拿到完整视频（日志里会提示可以改选 TS 格式）。
    if need_remux:
        try:
            format_util.remux(
                merge_path, out, fmt, token=token,
                on_status=(listener.on_remux if listener else None),
            )
        except CanceledError:
            merge_path.unlink(missing_ok=True)
            raise
        except Exception:
            fallback = out.with_name(out.stem + ".ts")
            if merge_path.exists():
                merge_path.replace(fallback)
            if listener:
                listener.on_status(
                    f"封装为 {fmt.upper()} 失败，已为你保留 TS 原文件：{fallback.name}"
                )
                listener.on_done(str(fallback.resolve()), fallback.stat().st_size)
            if cache_dir:
                _clear_cache(cache_dir)
            return str(fallback.resolve())
        else:
            merge_path.unlink(missing_ok=True)
            final_size = out.stat().st_size if out.exists() else bytes_written

    if cache_dir:
        _clear_cache(cache_dir)
    if listener:
        listener.on_done(str(out.resolve()), final_size if need_remux else bytes_written)
    return str(out.resolve())


def download_video(
    input_url: str,
    output_file: str | os.PathLike[str],
    referer: str | None = None,
    listener: DownloadListener | None = None,
    token: CancelToken | None = None,
    concurrency: int | None = None,
    concurrency_cap: int = AUTO_MAX,
    output_format: str = "ts",
    cap_provider: Callable[[], int] | None = None,
    resume: bool = True,
    _segments_override: list[Segment] | None = None,
    _resolved_url: str | None = None,
    _tried_urls: frozenset[str] = frozenset(),
) -> str:
    """执行下载；首选线路缺段/损坏时自动切换到同页面的备用线路重下。"""
    token = token or CancelToken()
    page_url = input_url.strip()
    ref = referer or page_url

    if _resolved_url is None and _segments_override is None:
        try:
            candidates = resolve_m3u8_candidates(page_url, ref, listener, token)
        except Exception:
            candidates = []
        if candidates:
            _resolved_url = candidates[0]
            _tried_urls = frozenset({candidates[0]})
    else:
        candidates = []

    try:
        return _download_video_impl(
            input_url, output_file, referer=referer, listener=listener, token=token,
            concurrency=concurrency, concurrency_cap=concurrency_cap,
            output_format=output_format, cap_provider=cap_provider, resume=resume,
            _segments_override=_segments_override,
            _resolved_url=_resolved_url, _tried_urls=_tried_urls,
        )
    except CanceledError:
        raise
    except Exception as exc:
        if _segments_override is not None:
            raise
        tried = set(_tried_urls)
        if _resolved_url:
            tried.add(_resolved_url)
        if not candidates:
            try:
                candidates = resolve_m3u8_candidates(page_url, ref, listener, token)
            except Exception:
                candidates = []
        alt = next((u for u in candidates if u not in tried), None)
        if not alt:
            raise
        out = Path(output_file).expanduser()
        merge_path = out.with_name(out.stem + ".downloading.ts")
        merge_path.unlink(missing_ok=True)
        cache_dir = _cache_dir_for(page_url, out.parent)
        if cache_dir.exists():
            _clear_cache(cache_dir)
        if listener:
            listener.on_status(f"当前线路下载失败（{exc}），自动切换备用线路重试…")
        return download_video(
            input_url, output_file, referer=referer, listener=listener, token=token,
            concurrency=concurrency, concurrency_cap=concurrency_cap,
            output_format=output_format, cap_provider=cap_provider, resume=resume,
            _segments_override=None, _resolved_url=alt,
            _tried_urls=frozenset(tried | {alt}),
        )


def build_ts_segments(urls: list[str]) -> list[Segment]:
    """把一组 TS 分段直链构造成 Segment 列表（无加密，序号即播放顺序）。

    每组 URL 应已由 batch_util.group_ts_urls 归为同一视频，并按 ts_sequence 排好序。
    """
    return [Segment(url=u, sequence=i) for i, u in enumerate(urls)]


def download_ts_list(
    urls: list[str],
    output_file: str | os.PathLike[str],
    referer: str | None = None,
    listener: DownloadListener | None = None,
    token: CancelToken | None = None,
    concurrency: int | None = None,
    concurrency_cap: int = AUTO_MAX,
    output_format: str = "ts",
    cap_provider: Callable[[], int] | None = None,
    resume: bool = True,
) -> str:
    """下载一组 TS 分段直链，按序合并并封装成一个完整视频。

    用于抓包工具里复制出来的分段列表（如 36611_720p_001.ts ...）。
    复用 download_video 的完整并发/缓存/封装流水线；每个分段是带独立签名的
    完整直链，按调用方给出的顺序下载，因此不枚举、不推导相邻序号。
    """
    if not urls:
        raise OSError("TS 分段列表为空")

    # 加密预检：标准 MPEG-TS 每 188 字节一个 0x47 同步字节。
    # 若首段开头不是同步字节，多半是 AES-128 加密分段（密钥在 m3u8 的
    # EXT-X-KEY 里）。此时仅靠 ts 直链拼不出可播放视频，提前给出明确指引，
    # 避免产出用户打不开的损坏文件。本地 http（测试服务器）跳过此预检。
    if urls[0].lower().startswith("https://"):
        try:
            with http._open(urls[0], referer or urls[0], 25, None) as _resp:
                head = _resp.read(564)
            looks_plain_ts = len(head) >= 564 and head[0] == 0x47 and head[188] == 0x47 and head[376] == 0x47
            if not looks_plain_ts and head[:1] != b"\x47":
                raise OSError(
                    "这些 .ts 分段是加密的（AES-128），密钥在 m3u8 播放列表里，\n"
                    "仅复制分段链接无法解密。请改为粘贴能返回 m3u8 的地址（含鉴权的播放接口链接），\n"
                    "软件会自动读取密钥并解密合并。"
                )
        except OSError:
            raise
        except Exception:
            pass  # 预检失败（如首段临时不可达）不阻断，交给正式下载流程处理

    segments = build_ts_segments(urls)
    # 用一个稳定的任务标识作为缓存键（同一组链接重跑可续传）。
    task_key = "tslist|" + hashlib.sha256("\n".join(urls).encode("utf-8")).hexdigest()[:24]
    return download_video(
        task_key, output_file, referer=referer or urls[0],
        listener=listener, token=token, concurrency=concurrency,
        concurrency_cap=concurrency_cap, output_format=output_format,
        cap_provider=cap_provider, resume=resume,
        _segments_override=segments,
    )
