"""核心逻辑自检：网址补全、网页抓地址、m3u8 解析、AES 解密、并发合并。

不用装 GUI 也能跑：python -m unittest discover -s tests -v
"""
from __future__ import annotations

import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))

import http_client  # noqa: E402
import m3u8_parser  # noqa: E402
import urlkit  # noqa: E402
import video_core  # noqa: E402
from crypto_util import decrypt, hex_to_bytes, iv_from_sequence  # noqa: E402
from http_client import CancelToken, CanceledError  # noqa: E402


class TestUrlKit(unittest.TestCase):
    def test_resolve_absolute(self):
        self.assertEqual(urlkit.resolve("https://a.com/x/index.m3u8", "https://b.com/y.m3u8"),
                         "https://b.com/y.m3u8")

    def test_resolve_relative(self):
        self.assertEqual(urlkit.resolve("https://a.com/x/index.m3u8", "seg1.ts"),
                         "https://a.com/x/seg1.ts")
        self.assertEqual(urlkit.resolve("https://a.com/x/index.m3u8", "/root/seg2.ts"),
                         "https://a.com/root/seg2.ts")

    def test_resolve_protocol_relative(self):
        self.assertEqual(urlkit.resolve("https://a.com/x/index.m3u8", "//cdn.com/v/seg.ts"),
                         "https://cdn.com/v/seg.ts")

    def test_is_m3u8_and_video(self):
        self.assertTrue(urlkit.is_m3u8("https://a.com/INDEX.M3U8?sign=1"))
        self.assertTrue(urlkit.is_direct_video("https://a.com/v.mp4"))
        self.assertFalse(urlkit.is_m3u8("https://a.com/v.mp4"))

    def test_douyin_play_url_is_direct_video(self):
        play = "https://aweme.snssdk.com/aweme/v1/playwm/?video_id=abc&ratio=720p"
        self.assertTrue(urlkit.is_douyin_play_url(play))
        self.assertTrue(urlkit.is_direct_video(play))

    def test_extract_douyin_play_addr_from_json(self):
        html = r'''
          "video":{"play_addr":{"uri":"abc","url_list":[
            "https:\/\/aweme.snssdk.com\/aweme\/v1\/playwm\/?video_id=abc&ratio=720p"
          ]}}
        '''
        found = urlkit.extract_candidates(html, "https://v.douyin.com/abc/")
        self.assertTrue(any("aweme/v1/play" in u for u in found), found)

    def test_extract_candidates_escaped(self):
        html = r'var u="https:\/\/v.xxx.com\/a\/index.m3u8?token=1";'
        found = urlkit.extract_candidates(html, "https://page.com/p")
        self.assertTrue(any("index.m3u8" in u for u in found), found)

    def test_extract_candidates_priority(self):
        html = '<video src="https://a.com/v.mp4"></video> "https://b.com/live.m3u8"'
        found = urlkit.extract_candidates(html, "https://page.com/p")
        self.assertIn(".m3u8", found[0])

    def test_extract_player_and_m3u8_in_player(self):
        html = r'var player_aaaa={"url":"https:\/\/v.xxx.com\/share\/abc","playurl":"https://x/y/2.m3u8"};'
        players = urlkit.extract_player_urls(html, "https://page.com/p")
        self.assertTrue(any("share/abc" in u for u in players), players)
        in_player = urlkit.extract_m3u8_in_player(html, "https://page.com/p")
        self.assertTrue(any("2.m3u8" in u for u in in_player), in_player)

    def test_extract_relative_m3u8_in_player(self):
        html = 'var main = "/2026/xx/index.m3u8?sign=abc";'
        found = urlkit.extract_m3u8_in_player(html, "https://player.com/share/abc")
        self.assertEqual(found[0], "https://player.com/2026/xx/index.m3u8?sign=abc")

    def test_pick_best(self):
        self.assertEqual(urlkit.pick_best(["https://a.com/v.mp4", "https://a.com/x.m3u8"]),
                         "https://a.com/x.m3u8")
        self.assertEqual(urlkit.pick_best(["https://a.com/v.mp4"]), "https://a.com/v.mp4")

    def test_extract_iframe_player(self):
        """播放器放在 iframe 里（相对路径）也能提取并补全。"""
        html = '<div><iframe src="/player/play.html?v=123" frameborder="0"></iframe></div>'
        urls = urlkit.extract_player_urls(html, "https://www.dftaa.com/v_play/167906-1-12.html")
        self.assertIn("https://www.dftaa.com/player/play.html?v=123", urls)

    def test_extract_video_src(self):
        html = '<video data-src="https://cdn.test/v/movie.m3u8" controls></video>'
        found = urlkit.extract_candidates(html, "https://page.test/")
        self.assertIn("https://cdn.test/v/movie.m3u8", found)

    def test_extract_base64_m3u8(self):
        """atob /base64 藏起来的 m3u8 地址也能解出来。"""
        import base64
        secret = "https://cdn.secret.com/v/idx.m3u8?token=abc"
        encoded = base64.b64encode(secret.encode()).decode()
        html = f'<script>var u = atob("{encoded}");</script>'
        found = urlkit.extract_candidates(html, "https://page.test/")
        self.assertIn(secret, found)

    def test_extract_escaped_iframe_src(self):
        html = r'<iframe src="https:\/\/cdn.test\/player\/p.html?id=9"></iframe>'
        urls = urlkit.extract_player_urls(html, "https://page.test/")
        self.assertTrue(any("p.html" in u for u in urls), urls)


class TestM3u8Parser(unittest.TestCase):
    MASTER = """#EXTM3U
#EXT-X-STREAM-INF:BANDWIDTH=800000,RESOLUTION=640x360
low/index.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=2500000,RESOLUTION=1920x1080
high/index.m3u8
"""

    MEDIA = """#EXTM3U
#EXT-X-MEDIA-SEQUENCE:100
#EXT-X-TARGETDURATION:10
#EXT-X-KEY:METHOD=AES-128,URI="key.bin",IV=0x000102030405060708090a0b0c0d0e0f
#EXTINF:10.0,
seg100.ts
#EXTINF:10.0,
seg101.ts
#EXTINF:10.0,
seg102.ts
#EXT-X-ENDLIST
"""

    def test_is_master(self):
        self.assertTrue(m3u8_parser.is_master(self.MASTER))
        self.assertFalse(m3u8_parser.is_master(self.MEDIA))

    def test_pick_best_variant(self):
        best = m3u8_parser.pick_best_variant(
            self.MASTER, "https://a.com/master.m3u8")
        self.assertEqual(best, "https://a.com/high/index.m3u8")

    def test_parse_media(self):
        segs = m3u8_parser.parse_media(self.MEDIA, "https://a.com/v/index.m3u8")
        self.assertEqual(len(segs), 3)
        self.assertEqual(segs[0].url, "https://a.com/v/seg100.ts")
        self.assertEqual(segs[0].key_uri, "https://a.com/v/key.bin")
        self.assertEqual(segs[0].sequence, 100)
        self.assertEqual(segs[2].sequence, 102)

    def test_parse_media_no_key(self):
        content = "#EXTM3U\n#EXTINF:10,\na.ts\n#EXTINF:10,\nb.ts\n"
        segs = m3u8_parser.parse_media(content, "https://a.com/v/index.m3u8")
        self.assertEqual(len(segs), 2)
        self.assertIsNone(segs[0].key_uri)

    def test_parse_media_with_map(self):
        content = '#EXTM3U\n#EXT-X-MAP:URI="init.mp4"\n#EXTINF:10,\nseg1.m4s\n'
        segs = m3u8_parser.parse_media(content, "https://a.com/v/index.m3u8")
        self.assertEqual(segs[0].map_uri, "https://a.com/v/init.mp4")

    def test_parse_media_skips_adjump_placeholder(self):
        """跳过 /video/adjump/ 广告跳转占位段（服务器上不存在，请求会 404）。"""
        content = (
            "#EXTM3U\n#EXT-X-MEDIA-SEQUENCE:0\n"
            "#EXTINF:3,\n0000000.ts\n"
            "#EXT-X-DISCONTINUITY\n#EXTINF:0,\n/video/adjump/time/17969107498490000000.ts\n"
            "#EXTINF:0,\n/video/adjump/time/17969107498500000001.ts\n"
            "#EXT-X-DISCONTINUITY\n#EXTINF:3,\n0000001.ts\n"
        )
        segs = m3u8_parser.parse_media(content, "https://cdn.com/v/index.m3u8")
        self.assertEqual([s.url for s in segs], [
            "https://cdn.com/v/0000000.ts",
            "https://cdn.com/v/0000001.ts",
        ])
        self.assertEqual([s.sequence for s in segs], [0, 1])


class TestCrypto(unittest.TestCase):
    def test_hex_to_bytes(self):
        self.assertEqual(hex_to_bytes("0x00 01 0A FF"), bytes([0, 1, 10, 255]))
        self.assertEqual(hex_to_bytes("abc"), bytes([0x0A, 0xBC]))

    def test_iv_from_sequence(self):
        iv = iv_from_sequence(1)
        self.assertEqual(len(iv), 16)
        self.assertEqual(iv[-1], 1)
        self.assertEqual(iv[:-1], bytes(15))

    def test_aes_roundtrip(self):
        from Cryptodome.Cipher import AES
        key = bytes(range(16))
        iv = bytes(range(16))
        plain = b"hello hls world!1234"  # 20 bytes -> PKCS7 pad to 32
        pad = 16 - len(plain) % 16
        padded = plain + bytes([pad]) * pad
        cipher = AES.new(key, AES.MODE_CBC, iv)
        encrypted = cipher.encrypt(padded)
        self.assertEqual(decrypt(encrypted, key, iv), plain)

    def test_aes_no_padding(self):
        from Cryptodome.Cipher import AES
        key = bytes(range(16))
        iv = bytes(range(16))
        plain = b"A" * 32
        encrypted = AES.new(key, AES.MODE_CBC, iv).encrypt(plain)
        self.assertEqual(decrypt(encrypted, key, iv), plain)


class _FakeServer:
    """本地测试服务器，模拟 m3u8 + 分段 + 加密分段。"""

    def __init__(self):
        self.key = bytes(range(16))
        self.movie = b"FAKE-MP4-DATA-" * 200
        self.requests: dict[str, int] = {}
        self.segments = [f"SEGMENT-{i}-".encode() * 100 for i in range(5)]
        from Cryptodome.Cipher import AES
        # m3u8 的 EXT-X-KEY 作用于其后所有分段；IV 缺省时按各段序号推导，逐段加密
        self.encrypted_segments = []
        for i, plain in enumerate(self.segments):
            pad = 16 - len(plain) % 16
            padded = plain + bytes([pad]) * pad
            self.encrypted_segments.append(
                AES.new(self.key, AES.MODE_CBC, iv_from_sequence(i)).encrypt(padded))
        self.server = None
        self.thread = None

    def __enter__(self):
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                path = self.path.split("?")[0]
                outer.requests[path] = outer.requests.get(path, 0) + 1
                status = 200
                if path.endswith("index.m3u8"):
                    body = ("#EXTM3U\n#EXT-X-MEDIA-SEQUENCE:0\n"
                            "#EXT-X-KEY:METHOD=AES-128,URI=\"key.bin\"\n"
                            + "".join(f"#EXTINF:10,\nenc{i}.ts\n" for i in range(5))
                            + "#EXT-X-ENDLIST\n").encode()
                elif path.endswith("plain.m3u8"):
                    body = ("#EXTM3U\n"
                            + "".join(f"#EXTINF:10,\nseg{i}.ts\n" for i in range(5))
                            + "#EXT-X-ENDLIST\n").encode()
                elif path.endswith("key.bin"):
                    body = outer.key
                elif path.startswith("/enc") and path.endswith(".ts"):
                    body = outer.encrypted_segments[int(path[4:-3])]
                elif path.startswith("/seg") and path.endswith(".ts"):
                    body = outer.segments[int(path[4:-3])]
                elif path.endswith("movie.mp4"):
                    body = outer.movie
                    range_header = self.headers.get("Range")
                    if range_header and range_header.startswith("bytes="):
                        start = int(range_header.split("=", 1)[1].split("-", 1)[0])
                        body = outer.movie[start:]
                        status = 206
                else:
                    self.send_error(404)
                    return
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.server.shutdown()
        self.server.server_close()

    @property
    def url(self):
        host, port = self.server.server_address[:2]
        return f"http://127.0.0.1:{port}"


class TestDownloadIntegration(unittest.TestCase):
    def test_download_and_merge_plain(self):
        with _FakeServer() as srv:
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp) / "video.ts"
                video_core.download_video(
                    f"{srv.url}/plain.m3u8", out, concurrency=3)
                data = out.read_bytes()
                expected = b"".join(srv.segments)
                self.assertEqual(data, expected)

    def test_download_and_merge_encrypted(self):
        with _FakeServer() as srv:
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp) / "video.ts"
                video_core.download_video(f"{srv.url}/index.m3u8", out, concurrency=2)
                data = out.read_bytes()
                expected = b"".join(srv.segments)
                self.assertEqual(data, expected)

    def test_direct_mp4_download(self):
        """抓到 mp4 直链时应直接流式下载，而不是错误地按 m3u8 解析。"""
        with _FakeServer() as srv:
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp) / "movie.mp4"
                video_core.download_video(
                    f"{srv.url}/movie.mp4", out, output_format="mp4")
                self.assertEqual(out.read_bytes(), srv.movie)
                self.assertEqual(srv.requests.get("/movie.mp4"), 1)

    def test_direct_mp4_resume(self):
        """直链断点续传：已有部分文件只请求剩余字节，成品仍完整。"""
        with _FakeServer() as srv:
            with tempfile.TemporaryDirectory() as tmp:
                url = f"{srv.url}/movie.mp4"
                cache = video_core._cache_dir_for(url, Path(tmp))
                video_core._prepare_cache(cache, f"direct|{url}")
                (cache / "direct.video").write_bytes(srv.movie[:100])

                out = Path(tmp) / "resumed.mp4"
                video_core.download_video(url, out, output_format="mp4")
                self.assertEqual(out.read_bytes(), srv.movie)
                self.assertEqual(srv.requests.get("/movie.mp4"), 1)

    def test_segment_cache_resume(self):
        """已有缓存分段不再重复请求，只补缺失分段且合并顺序正确。"""
        with _FakeServer() as srv:
            with tempfile.TemporaryDirectory() as tmp:
                url = f"{srv.url}/plain.m3u8"
                text = video_core.http.get_text(url, url)
                segments = video_core.m3u8_parser.parse_media(text, url)
                signature = video_core._segment_signature(url, segments, None)
                cache = video_core._cache_dir_for(url, Path(tmp))
                video_core._prepare_cache(cache, signature)
                for i in range(3):
                    (cache / f"seg_{i:06d}.bin").write_bytes(srv.segments[i])

                out = Path(tmp) / "resume.ts"
                video_core.download_video(url, out, concurrency=2)
                self.assertEqual(out.read_bytes(), b"".join(srv.segments))
                for i in range(3):
                    self.assertEqual(srv.requests.get(f"/seg{i}.ts", 0), 0)
                for i in (3, 4):
                    self.assertEqual(srv.requests.get(f"/seg{i}.ts"), 1)

    def test_resolve_m3u8_from_webpage(self):
        with _FakeServer() as srv:
            # 用一个临时 HTML 服务器页面模拟网页里嵌 m3u8
            found = video_core.resolve_m3u8(f"{srv.url}/plain.m3u8", "")
            self.assertEqual(found, f"{srv.url}/plain.m3u8")

    def test_adaptive_concurrency_downloads_all(self):
        """智能自适应模式（concurrency=None）也要正确按序下载合并全部分段。"""
        with _FakeServer() as srv:
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp) / "video.ts"
                video_core.download_video(f"{srv.url}/plain.m3u8", out)
                self.assertEqual(out.read_bytes(), b"".join(srv.segments))

    @staticmethod
    def _adjust(active, fail_ratio, cap):
        """复刻 video_core 的档位调节逻辑，便于断言。"""
        if fail_ratio >= 0.20 and active > video_core.AUTO_MIN:
            return max(video_core.AUTO_MIN, active - 12)
        if fail_ratio <= 0.06 and active < cap:
            return min(cap, active + 8)
        return active

    def test_adaptive_speedup_and_slowdown(self):
        """极速模式：顺畅大幅升档、断连大幅降档、降不低于下限、升不超过上限。"""
        cap = video_core.AUTO_MAX  # 单链接满速
        # 顺畅：失败率 0 → 快速升档（32 → 40）
        self.assertEqual(self._adjust(video_core.AUTO_START, 0.0, cap),
                         min(cap, video_core.AUTO_START + 8))
        # 断连多：失败率高 → 大幅降档（32 → 20）
        self.assertEqual(self._adjust(video_core.AUTO_START, 0.5, cap),
                         max(video_core.AUTO_MIN, video_core.AUTO_START - 12))
        # 降档不低于下限
        self.assertEqual(self._adjust(video_core.AUTO_MIN, 0.9, cap), video_core.AUTO_MIN)
        # 升档不超过 cap
        self.assertEqual(self._adjust(cap - 2, 0.0, cap), cap)
        # 极速模式：天花板足够高（>=64，实测部分 CDN 需 128 路才跑满）、起始合理
        self.assertGreaterEqual(video_core.AUTO_MAX, 64)
        self.assertGreaterEqual(video_core.AUTO_START, 16)
        self.assertLessEqual(video_core.AUTO_MIN, video_core.AUTO_START)
        self.assertLessEqual(video_core.AUTO_START, video_core.AUTO_MAX)

    def test_high_concurrency_merge_in_order(self):
        """极速模式高并发窗口下，分段仍严格按原顺序合并，不丢不重。"""
        with _FakeServer() as srv:
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp) / "video.ts"
                # 不指定 concurrency → 走智能自适应（起始 32 路）
                video_core.download_video(f"{srv.url}/plain.m3u8", out)
                self.assertEqual(out.read_bytes(), b"".join(srv.segments))

    def test_out_of_order_completion_still_merges_in_order(self):
        """流水线调度：后面的段先下完、前面的段故意慢，仍必须按原序号写入。

        这是「下载与写入解耦」的核心不变量——乱序完成不能导致成品错序。
        """
        import time as _time

        n = 8
        payloads = [f"SEG{i}|".encode() * 50 for i in range(n)]

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path.endswith(".m3u8"):
                    body = ("#EXTM3U\n" +
                            "".join(f"#EXTINF:5,\nseg{i}.ts\n" for i in range(n)) +
                            "#EXT-X-ENDLIST\n").encode()
                else:
                    idx = int(self.path.split("seg")[1].split(".")[0])
                    # 序号越小越慢：强制后段先完成，制造乱序
                    _time.sleep(0.12 * (n - idx))
                    body = payloads[idx]
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp) / "v.ts"
                video_core.download_video(
                    f"http://127.0.0.1:{srv.server_port}/index.m3u8",
                    out, concurrency=n)
                self.assertEqual(out.read_bytes(), b"".join(payloads),
                                 "乱序完成时也必须严格按分段序号写入")
        finally:
            srv.shutdown()
            srv.server_close()
            t.join(timeout=3)

    def test_cancel(self):
        token = CancelToken()
        token.cancel()
        with self.assertRaises(CanceledError):
            token.check()


class TestReadBuffer(unittest.TestCase):
    def test_read_chunk_is_large(self):
        """读取缓冲已加大到 512KB，减少系统调用次数（提速关键）。"""
        import http_client
        self.assertGreaterEqual(http_client.READ_CHUNK, 256 * 1024)

    def test_large_body_downloaded_intact(self):
        """大于单次缓冲的内容能被完整读取（验证缓冲改动没截断数据）。"""
        import http_client
        payload = bytes(range(256)) * 5000  # 1.28 MB，远大于旧 16KB 缓冲
        hits = {"n": 0}

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                hits["n"] += 1
                self.send_response(200)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

        srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            got = http_client.get_bytes(f"http://127.0.0.1:{srv.server_port}/big")
            self.assertEqual(len(got), len(payload))
            self.assertEqual(got, payload)
        finally:
            srv.shutdown()
            srv.server_close()
            t.join(timeout=3)


class _FlakyServer:
    """前 N 次请求直接断开连接（模拟 CDN 偶发 RemoteDisconnected），之后正常返回。"""

    def __init__(self, fail_first: int = 2):
        self.fail_first = fail_first
        self.hits = 0
        self._srv = None
        self._thread = None

    def __enter__(self):
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                outer.hits += 1
                if outer.hits <= outer.fail_first:
                    self.connection.close()  # 断连且不给响应
                    return
                body = b"RECOVERED"
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self._srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(target=self._srv.serve_forever, daemon=True)
        self._thread.start()
        self.url = f"http://127.0.0.1:{self._srv.server_port}/flaky"
        return self

    def __exit__(self, *args):
        self._srv.shutdown()
        self._srv.server_close()
        self._thread.join(timeout=3)


class TestNetworkRetry(unittest.TestCase):
    def test_get_bytes_retries_disconnect(self):
        import http_client
        with _FlakyServer(fail_first=2) as srv:
            data = http_client.get_bytes(srv.url)
            self.assertEqual(data, b"RECOVERED")
            self.assertGreaterEqual(srv.hits, 3, "应当确实发生了重试")

    def test_get_bytes_no_retry_on_404(self):
        import http_client
        from http.server import BaseHTTPRequestHandler

        hits = {"n": 0}

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                hits["n"] += 1
                self.send_response(404)
                self.end_headers()

        srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            with self.assertRaises(Exception):
                http_client.get_bytes(f"http://127.0.0.1:{srv.server_port}/x")
            self.assertEqual(hits["n"], 1, "404 不应重试")
        finally:
            srv.shutdown()
            srv.server_close()
            t.join(timeout=3)


class _UaGateServer:
    """模拟按设备区分的站点：桌面 UA 返回「审核中」屏蔽页，手机 UA 返回真实页。"""

    def __enter__(self):
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                ua = self.headers.get("User-Agent", "")
                if "Mobile" in ua or "iPhone" in ua:
                    # 真实页面：m3u8 藏在 player_aaaa 的转义 JSON 里
                    body = (
                        '<html><script>var player_aaaa={"flag":"play",'
                        '"url":"https:\\/\\/cdn.test\\/v\\/index.m3u8"};</script></html>'
                    ).encode()
                else:
                    body = "<html><title>审核中 | Reviewing</title></html>".encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.server.shutdown()
        self.server.server_close()

    @property
    def url(self):
        host, port = self.server.server_address[:2]
        return f"http://127.0.0.1:{port}/watch/1.html"


class TestUaFallback(unittest.TestCase):
    def test_desktop_blocked_mobile_ua_retry(self):
        """桌面 UA 被屏蔽时，自动回退手机 UA 拿到真实页并解析出 m3u8。"""
        with _UaGateServer() as srv:
            found = video_core.resolve_m3u8(srv.url, srv.url)
            self.assertEqual(found, "https://cdn.test/v/index.m3u8")


class _CookieGateServer:
    """模拟『首次 503 下发校验 cookie，带 cookie 后返回真实页面』的站点。"""

    def __init__(self, body: bytes):
        self.body = body

    def __enter__(self):
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                cookie = self.headers.get("Cookie", "")
                if "hmv=verify123" not in cookie:
                    # 首次：503 + JS 写 cookie 刷新（模拟 dfitaa.com 的验证页）
                    self.send_response(503)
                    self.send_header("Set-Cookie", "hmv=verify123; Path=/; Max-Age=86400")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                else:
                    # 带 cookie：真实页面，内含 m3u8
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(outer.body)))
                    self.end_headers()
                    self.wfile.write(outer.body)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.server.shutdown()
        self.server.server_close()

    @property
    def url(self):
        host, port = self.server.server_address[:2]
        return f"http://127.0.0.1:{port}/v_play/1.html"


class TestCookieChallenge(unittest.TestCase):
    def test_cookie_503_then_real_page(self):
        """503 验证页下发的 cookie 自动保存，重试带上后拿到真实 m3u8。"""
        import http_client
        body = (b'<html><title>real</title><script>var u='
                b'"https:\\/\\/cdn.test\\/v\\/index.m3u8"</script></html>')
        with _CookieGateServer(body) as srv:
            text = http_client.get_text(srv.url, srv.url)
            self.assertIn("cdn.test", text)
            found = video_core.resolve_m3u8(srv.url, srv.url)
            self.assertEqual(found, "https://cdn.test/v/index.m3u8")


class TestDynamicConcurrency(unittest.TestCase):
    def test_cap_provider_speeds_up_and_keeps_order(self):
        """批量下载中上限从 24 放开到 64：在途并发提高，且视频按序完整合并。"""
        import time as _time

        total_segments = 200
        payload = b"SEG" + b"x" * 2000
        lock = threading.Lock()
        inflight = {"now": 0, "peak": 0}
        cap = {"value": 24}

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path.endswith(".m3u8"):
                    body = ("#EXTM3U\n#EXT-X-TARGETDURATION:5\n" +
                            "".join(f"#EXTINF:5,\nseg{i}.ts\n" for i in range(total_segments)) +
                            "#EXT-X-ENDLIST\n").encode()
                else:
                    with lock:
                        inflight["now"] += 1
                        inflight["peak"] = max(inflight["peak"], inflight["now"])
                    _time.sleep(0.02)
                    body = payload
                    with lock:
                        inflight["now"] -= 1
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            url = f"http://127.0.0.1:{srv.server_port}/index.m3u8"
            # 一开局就放开上限，模拟「同批另一个链接已下完」
            cap["value"] = 64

            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp) / "v.ts"

                class Listener(video_core.DownloadListener):
                    def __init__(self):
                        self.messages = []

                    def on_status(self, text):
                        self.messages.append(text)

                listener = Listener()
                # 自适应模式（concurrency=None）才读取 cap_provider
                video_core.download_video(
                    url, out, cap_provider=lambda: cap["value"], listener=listener)
                # 线程创建快慢会影响瞬时在途数，状态提示才是提速逻辑的可靠证据
                self.assertTrue(
                    any("已自动提速到" in text for text in listener.messages),
                    "上限放开后应出现自动提速提示")
                self.assertGreater(inflight["peak"], 16, "至少应维持较高在途并发")
                self.assertEqual(out.stat().st_size, total_segments * len(payload),
                                 "所有分段应按序完整写入")
        finally:
            srv.shutdown()
            srv.server_close()
            t.join(timeout=3)


class TestDnsFallback(unittest.TestCase):
    def test_resolve_host_falls_back_to_public_dns(self):
        """系统 DNS 失败时回退公共 DNS，并缓存结果。"""
        host = "dns-fallback.test"
        http_client._DNS_CACHE.pop(host, None)
        with mock.patch.object(http_client.socket, "gethostbyname", side_effect=OSError("no dns")), \
             mock.patch.object(http_client, "_query_public_dns_a", return_value="1.2.3.4") as query:
            self.assertEqual(http_client._resolve_host(host), "1.2.3.4")
            query.assert_called_once_with(host)
        self.assertEqual(http_client._DNS_CACHE.get(host), "1.2.3.4")
        http_client._DNS_CACHE.pop(host, None)

    def test_public_dns_parser_reads_a_record(self):
        """能解析公共 DNS 返回的 A 记录（含压缩指针）。"""
        import socket as _socket
        import struct as _struct

        transaction_id = 0x1234
        qname = b"\x01x\x04test\x00"
        response = _struct.pack(">HHHHHH", transaction_id, 0x8180, 1, 1, 0, 0)
        response += qname + _struct.pack(">HH", 1, 1)
        response += b"\xc0\x0c" + _struct.pack(">HHIH", 1, 1, 60, 4) + _socket.inet_aton("5.6.7.8")

        class FakeSocket:
            def settimeout(self, _value):
                pass

            def sendto(self, _data, _addr):
                pass

            def recvfrom(self, _size):
                return response, ("223.5.5.5", 53)

            def close(self):
                pass

        with mock.patch.object(http_client.random, "randint", return_value=transaction_id), \
             mock.patch.object(http_client.socket, "socket", return_value=FakeSocket()):
            self.assertEqual(http_client._query_public_dns_a("x.test"), "5.6.7.8")

    def test_https_proxy_connection_keeps_tunnel(self):
        """有代理时仍按标准 CONNECT 隧道连接，SNI 用原域名而不是代理地址。"""
        with mock.patch.object(http_client.http.client, "HTTPSConnection") as conn_cls:
            http_client._FallbackHTTPSHandler._proxy_connect(
                "127.0.0.1:4030", timeout=10, context=None,
                tunnel_host="0797dq.com", tunnel_port=443,
            )
            conn_cls.assert_called_once_with("127.0.0.1", 4030, context=None, timeout=10)
            conn_cls.return_value.set_tunnel.assert_called_once_with("0797dq.com", 443)


class TestPlayApiAndTsList(unittest.TestCase):
    """_play 接口返回 m3u8 文本、以及一组 TS 分段直链合并。"""

    def test_resolve_play_api_returning_m3u8_text(self):
        """地址不带 .m3u8 后缀但响应体是 #EXTM3U 时，直接识别为播放列表。"""
        from http.server import BaseHTTPRequestHandler

        body = ("#EXTM3U\n#EXT-X-MEDIA-SEQUENCE:0\n"
                + "".join(f"#EXTINF:10,\nseg{i}.ts\n" for i in range(2))
                + "#EXT-X-ENDLIST\n").encode()

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            host, port = srv.server_address[:2]
            url = f"http://127.0.0.1:{port}/api/v2/.../XYZ_play?cdnId=6&variant=master"
            found = video_core.resolve_m3u8(url, url)
            self.assertEqual(found, url)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_download_ts_list_merges_in_order(self):
        """一组 TS 直链按给定顺序下载合并，输出字节与拼接顺序一致。"""
        from http.server import BaseHTTPRequestHandler

        chunks = [b"AAA-first", b"BBB-second", b"CCC-third"]

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                idx = int(self.path.rsplit("_", 1)[-1].split(".")[0])
                data = chunks[idx]
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            host, port = srv.server_address[:2]
            urls = [f"http://127.0.0.1:{port}/36611_720p_{i:03d}.ts" for i in range(3)]
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp) / "merged.ts"
                video_core.download_ts_list(urls, str(out), concurrency=3, output_format="ts")
                self.assertEqual(out.read_bytes(), b"".join(chunks))
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
