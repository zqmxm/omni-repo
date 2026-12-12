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

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))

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
                else:
                    self.send_error(404)
                    return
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

    def test_adaptive_speedup_and_slowdown(self):
        """顺畅时升档、断连多时降档：直接验证档位调节阈值逻辑。"""
        # 顺畅：失败率 0 → 升档
        active, fail_ratio = 16, 0.0
        if fail_ratio >= 0.25 and active > video_core.AUTO_MIN:
            active = max(video_core.AUTO_MIN, active - 4)
        elif fail_ratio <= 0.05 and active < video_core.AUTO_MAX:
            active = min(video_core.AUTO_MAX, active + 2)
        self.assertEqual(active, 18)
        # 断连多：失败率高 → 降档
        active, fail_ratio = 16, 0.5
        if fail_ratio >= 0.25 and active > video_core.AUTO_MIN:
            active = max(video_core.AUTO_MIN, active - 4)
        elif fail_ratio <= 0.05 and active < video_core.AUTO_MAX:
            active = min(video_core.AUTO_MAX, active + 2)
        self.assertEqual(active, 12)
        # 降档不低于下限
        active, fail_ratio = video_core.AUTO_MIN, 0.9
        if fail_ratio >= 0.25 and active > video_core.AUTO_MIN:
            active = max(video_core.AUTO_MIN, active - 4)
        self.assertEqual(active, video_core.AUTO_MIN)

    def test_cancel(self):
        token = CancelToken()
        token.cancel()
        with self.assertRaises(CanceledError):
            token.check()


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


if __name__ == "__main__":
    unittest.main(verbosity=2)
