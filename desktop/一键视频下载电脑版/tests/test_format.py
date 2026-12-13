"""输出格式自检：格式归一、扩展名、ffmpeg 定位、真实无损封装、端到端下载封装。

需要 ffmpeg：优先用内置 tools/ffmpeg.exe，其次 imageio-ffmpeg；都没有则跳过
依赖真实封装的用例（纯逻辑用例仍会跑）。全程本地，不联网。
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))

import format_util  # noqa: E402


def _ffmpeg() -> str | None:
    return format_util.find_ffmpeg()


def _make_test_ts(ffmpeg: str, path: Path) -> None:
    """用 ffmpeg 造一段 1 秒的合法 MPEG-TS（带 H.264 视频 + AAC 音频）。"""
    subprocess.run(
        [ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
         "-f", "lavfi", "-i", "testsrc=duration=1:size=160x120:rate=15",
         "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
         "-f", "mpegts", str(path)],
        check=True,
    )


class TestFormatLogic(unittest.TestCase):
    def test_normalize_format(self):
        self.assertEqual(format_util.normalize_format("MP4"), "mp4")
        self.assertEqual(format_util.normalize_format(".mkv"), "mkv")
        self.assertEqual(format_util.normalize_format("  mov "), "mov")
        self.assertEqual(format_util.normalize_format("avi"), "ts")  # 不支持 -> ts
        self.assertEqual(format_util.normalize_format(None), "ts")

    def test_need_remux(self):
        self.assertFalse(format_util.need_remux("ts"))
        for fmt in ("mp4", "mkv", "mov", "flv"):
            self.assertTrue(format_util.need_remux(fmt), f"{fmt} 应需要封装")

    def test_all_formats_have_required_keys(self):
        for key, meta in format_util.FORMATS.items():
            self.assertIn("label", meta)
            self.assertIn("ext", meta)
            self.assertIn("muxer", meta)
            self.assertTrue(key.startswith(meta["ext"][:1]) or meta["ext"] == "mkv")

    def test_output_path_extension(self):
        from batch_util import make_output_path
        self.assertTrue(make_output_path("/tmp/v", 0, 1, fmt="mp4").endswith(".mp4"))
        self.assertTrue(make_output_path("/tmp/v", 1, 3, fmt="mkv").endswith("_02.mkv"))
        self.assertTrue(make_output_path("/tmp/v", fmt="avi").endswith(".ts"))  # 未知回退 ts


@unittest.skipUnless(_ffmpeg(), "未找到 ffmpeg，跳过真实封装用例")
class TestRemuxReal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ffmpeg = _ffmpeg()
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        cls.ts = cls.dir / "src.ts"
        _make_test_ts(cls.ffmpeg, cls.ts)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def _decode_ok(self, path: Path) -> bool:
        r = subprocess.run(
            [self.ffmpeg, "-v", "error", "-i", str(path), "-f", "null", "-"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        return r.returncode == 0

    def test_remux_all_formats_decodable(self):
        for fmt in ("mp4", "mkv", "mov", "flv"):
            with self.subTest(fmt=fmt):
                dst = self.dir / f"out.{fmt}"
                format_util.remux(self.ts, dst, fmt)
                self.assertTrue(dst.exists() and dst.stat().st_size > 0)
                self.assertTrue(self._decode_ok(dst), f"{fmt} 应能被解码")
                self.assertFalse(list(self.dir.glob("*.remuxing.*")), "不应残留临时文件")

    def test_remux_mp4_has_ftyp_box(self):
        dst = self.dir / "standard.mp4"
        format_util.remux(self.ts, dst, "mp4")
        self.assertEqual(dst.read_bytes()[4:8], b"ftyp", "标准 mp4 应以 ftyp box 开头")

    def test_remux_any_from_mp4(self):
        """直链 mp4 换容器走通用 remux，不应加 TS 专用的 aac_adtstoasc。"""
        src = self.dir / "direct_source.mp4"
        format_util.remux(self.ts, src, "mp4")
        dst = self.dir / "from_direct.mkv"
        format_util.remux_any(src, dst, "mkv")
        self.assertTrue(dst.exists() and dst.stat().st_size > 0)
        self.assertTrue(self._decode_ok(dst))

    def test_remux_non_aac_falls_back(self):
        """非 AAC 音轨（mp2）时，去掉 aac_adtstoasc 兜底仍应封装成功。"""
        mp2ts = self.dir / "mp2.ts"
        subprocess.run(
            [self.ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
             "-f", "lavfi", "-i", "testsrc=duration=1:size=160x120:rate=15",
             "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
             "-c:v", "mpeg2video", "-c:a", "mp2", "-f", "mpegts", str(mp2ts)],
            check=True,
        )
        dst = self.dir / "mp2_out.mp4"
        format_util.remux(mp2ts, dst, "mp4")
        self.assertTrue(self._decode_ok(dst))


@unittest.skipUnless(_ffmpeg(), "未找到 ffmpeg，跳过端到端用例")
class TestDownloadToMp4(unittest.TestCase):
    def test_download_then_remux_to_mp4(self):
        """本地服务器提供真实 TS 分段，走完整下载链路，产出可播放 mp4。"""
        import video_core

        ffmpeg = _ffmpeg()
        with tempfile.TemporaryDirectory() as tmp:
            tmpdir = Path(tmp)
            # 造 3 段合法 TS
            segs = []
            for i in range(3):
                p = tmpdir / f"seg{i}.ts"
                subprocess.run(
                    [ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                     "-f", "lavfi", "-i", f"testsrc=duration=1:size=160x120:rate=15",
                     "-f", "lavfi", "-i", f"sine=frequency={400 + i * 100}:duration=1",
                     "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                     "-f", "mpegts", str(p)],
                    check=True,
                )
                segs.append(p.read_bytes())
            playlist = ("#EXTM3U\n#EXT-X-TARGETDURATION:1\n"
                        + "".join(f"#EXTINF:1,\nseg{i}.ts\n" for i in range(3))
                        + "#EXT-X-ENDLIST\n").encode()

            seg_holder = {"segs": segs, "playlist": playlist}

            class Handler(BaseHTTPRequestHandler):
                def log_message(self, *a):
                    pass

                def do_GET(self):
                    if self.path.endswith("index.m3u8"):
                        body = seg_holder["playlist"]
                    elif self.path.endswith(".ts"):
                        body = seg_holder["segs"][int(self.path.split("seg")[-1].split(".")[0])]
                    else:
                        self.send_error(404)
                        return
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)

            srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                out = tmpdir / "movie.mp4"
                video_core.download_video(
                    f"http://127.0.0.1:{srv.server_port}/index.m3u8",
                    out, concurrency=3, output_format="mp4",
                )
                self.assertTrue(out.exists(), "应产出 mp4")
                self.assertEqual(out.read_bytes()[4:8], b"ftyp")
                r = subprocess.run(
                    [ffmpeg, "-v", "error", "-i", str(out), "-f", "null", "-"],
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                )
                self.assertEqual(r.returncode, 0, "产出的 mp4 应可解码")
                self.assertFalse(list(tmpdir.glob("*.downloading.ts")), "不应残留临时文件")
            finally:
                srv.shutdown()
                srv.server_close()
                t.join(timeout=3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
