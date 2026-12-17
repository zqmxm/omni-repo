"""批量下载 worker 自检：并行、失败隔离、共享取消令牌。需要 PySide6，否则跳过。"""
from __future__ import annotations

import os
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))

try:
    import PySide6  # noqa: F401
    HAS_QT = True
except ImportError:
    HAS_QT = False

if HAS_QT:
    import main as gui
    from http_client import CancelToken


@unittest.skipUnless(HAS_QT, "未安装 PySide6，跳过批量 worker 测试")
class TestBatchWorker(unittest.TestCase):
    def test_batch_worker_parallel_and_failure_isolation(self):
        """3 个链接并行下载，其中 1 个失败不影响另外 2 个成功。"""
        jobs = [
            ("https://a.com/1.m3u8", "https://a.com/1.m3u8", "out1.ts"),
            ("https://b.com/2.m3u8", "https://b.com/2.m3u8", "out2.ts"),
            ("https://c.com/3.m3u8", "https://c.com/3.m3u8", "out3.ts"),
        ]
        started, finished = [], []
        lock = threading.Lock()

        def fake_download(url, output, referer, listener=None, token=None,
                          concurrency_cap=None, output_format="ts", cap_provider=None):
            with lock:
                started.append(url)
            if "b.com" in url:
                raise RuntimeError("模拟该链接失败")
            with lock:
                finished.append(url)

        token = CancelToken()
        worker = gui.BatchDownloadWorker(jobs, token)
        done_results: list[tuple[int, int]] = []
        worker.all_done.connect(lambda ok, fail: done_results.append((ok, fail)))
        with mock.patch.object(gui.video_core, "download_video", side_effect=fake_download):
            worker.run()  # 直接调用 run，不启动线程，测试更确定
        self.assertEqual(len(started), 3, "三个链接都应尝试下载")
        self.assertCountEqual(finished, ["https://a.com/1.m3u8", "https://c.com/3.m3u8"])
        self.assertEqual(done_results, [(2, 1)], "应报告成功 2、失败 1")

    def test_batch_worker_cancel_token_shared(self):
        """批量 worker 使用共享取消令牌，取消后令牌状态对所有链接可见。"""
        jobs = [
            ("https://a.com/1.m3u8", "https://a.com/1.m3u8", "out1.ts"),
            ("https://b.com/2.m3u8", "https://b.com/2.m3u8", "out2.ts"),
        ]
        token = CancelToken()
        worker = gui.BatchDownloadWorker(jobs, token)
        self.assertIs(worker.token, token)
        token.cancel()
        self.assertTrue(worker.token.cancelled)

    def test_batch_worker_single_link_uses_full_speed(self):
        """只有 1 个链接时不设并发上限，跑满极速（修复单链接被误限速）。"""
        caps = []
        jobs = [("https://a.com/1.m3u8", "https://a.com/1.m3u8", "out1.ts")]

        def fake_download(url, output, referer, listener=None, token=None,
                          concurrency_cap=None, output_format="ts", cap_provider=None):
            caps.append(concurrency_cap)

        worker = gui.BatchDownloadWorker(jobs, CancelToken())
        with mock.patch.object(gui.video_core, "download_video", side_effect=fake_download):
            worker.run()
        self.assertEqual(caps, [gui.SINGLE_LINK_CAP])
        self.assertGreaterEqual(gui.SINGLE_LINK_CAP, 64)

    def test_batch_worker_multi_link_caps_concurrency(self):
        """多链接并行时每条链接按并发上限分摊，避免总请求数过高。"""
        caps = []
        jobs = [
            ("https://a.com/1.m3u8", "https://a.com/1.m3u8", "out1.ts"),
            ("https://b.com/2.m3u8", "https://b.com/2.m3u8", "out2.ts"),
        ]

        def fake_download(url, output, referer, listener=None, token=None,
                          concurrency_cap=None, output_format="ts", cap_provider=None):
            caps.append(concurrency_cap)

        worker = gui.BatchDownloadWorker(jobs, CancelToken())
        with mock.patch.object(gui.video_core, "download_video", side_effect=fake_download):
            worker.run()
        self.assertEqual(caps, [gui.PER_LINK_CAP, gui.PER_LINK_CAP])

    def test_cap_provider_dynamic_speedup(self):
        """多链接时上限为 PER_LINK_CAP；某链接结束后其余链接立刻放开到 SINGLE_LINK_CAP。

        这正是用户反馈的场景：两个链接同下，第一个下完后第二个不该再卡在 24 路。
        """
        jobs = [
            ("https://a.com/1.m3u8", "https://a.com/1.m3u8", "out1.ts"),
            ("https://b.com/2.m3u8", "https://b.com/2.m3u8", "out2.ts"),
        ]
        worker = gui.BatchDownloadWorker(jobs, CancelToken())
        # 初始两条都在跑 → 24
        self.assertEqual(worker._cap(), gui.PER_LINK_CAP)
        # 第一条结束 → 剩下一条，立即放开满速
        worker._link_finished()
        self.assertEqual(worker._cap(), gui.SINGLE_LINK_CAP)
        # 再结束一条 → 仍是满速（下限保护，不会变小）
        worker._link_finished()
        self.assertEqual(worker._cap(), gui.SINGLE_LINK_CAP)

    def test_batch_worker_passes_cap_provider(self):
        """worker 必须把动态 cap_provider 传给每个下载任务。"""
        got = []
        jobs = [("https://a.com/1.m3u8", "https://a.com/1.m3u8", "out1.ts")]

        def fake_download(url, output, referer, listener=None, token=None,
                          concurrency_cap=None, output_format="ts", cap_provider=None):
            got.append(callable(cap_provider))

        worker = gui.BatchDownloadWorker(jobs, CancelToken())
        with mock.patch.object(gui.video_core, "download_video", side_effect=fake_download):
            worker.run()
        self.assertEqual(got, [True])

    def test_batch_worker_passes_output_format(self):
        """批量 worker 把所选格式（如 mp4）传给每条链接的下载器。"""
        formats = []
        jobs = [("https://a.com/1.m3u8", "https://a.com/1.m3u8", "out1.mp4")]

        def fake_download(url, output, referer, listener=None, token=None,
                          concurrency_cap=None, output_format="ts", cap_provider=None):
            formats.append(output_format)

        worker = gui.BatchDownloadWorker(jobs, CancelToken(), output_format="mp4")
        with mock.patch.object(gui.video_core, "download_video", side_effect=fake_download):
            worker.run()
        self.assertEqual(formats, ["mp4"])


class TestTsSegmentUtils(unittest.TestCase):
    """TS 分段识别/分组/排序工具（纯函数，不依赖 Qt）。"""

    def setUp(self):
        import batch_util
        self.bu = batch_util

    def test_is_ts_segment(self):
        self.assertTrue(self.bu.is_ts_segment("https://x.com/a/36611_720p_001.ts"))
        self.assertTrue(self.bu.is_ts_segment("https://x.com/a/v.ts?sign=abc"))
        self.assertFalse(self.bu.is_ts_segment("https://x.com/a/index.m3u8"))
        self.assertFalse(self.bu.is_ts_segment(None))

    def test_group_and_sort_ts_by_sequence(self):
        urls = [
            "https://x.com/v/36611_720p_010.ts",
            "https://x.com/v/36611_720p_002.ts",
            "https://x.com/v/36611_720p_001.ts",
        ]
        groups = self.bu.group_ts_urls(urls)
        self.assertEqual(len(groups), 1)
        ordered = self.bu.sort_ts_group(groups[0])
        self.assertEqual(
            [u.rsplit("/", 1)[-1] for u in ordered],
            ["36611_720p_001.ts", "36611_720p_002.ts", "36611_720p_010.ts"],
        )

    def test_pick_best_group_by_quality(self):
        low = [f"https://x.com/v/36611_480p_{i:03d}.ts" for i in range(3)]
        high = [f"https://x.com/v/36611_720p_{i:03d}.ts" for i in range(3)]
        groups = self.bu.group_ts_urls(low + high)
        best = self.bu.pick_best_ts_group(groups)
        self.assertTrue(all("720p" in u for u in best))
        self.assertEqual(len(best), 3)


if HAS_QT:
    class TestTsListRouting(unittest.TestCase):
        """worker 遇到 TS 分段任务时应调用 download_ts_list，而非 download_video。"""

        def test_worker_routes_ts_list(self):
            called = {"ts": 0, "video": 0}

            def fake_ts(urls, output, referer, listener=None, token=None,
                        concurrency_cap=None, output_format="ts", cap_provider=None):
                called["ts"] += 1

            def fake_video(url, output, referer, listener=None, token=None,
                           concurrency_cap=None, output_format="ts", cap_provider=None):
                called["video"] += 1

            ts_group = ["https://x.com/v/a_001.ts", "https://x.com/v/a_002.ts"]
            jobs = [(ts_group[0], ts_group[0], "out.mp4", ts_group)]
            worker = gui.BatchDownloadWorker(jobs, CancelToken())
            with mock.patch.object(gui.video_core, "download_ts_list", side_effect=fake_ts), \
                 mock.patch.object(gui.video_core, "download_video", side_effect=fake_video):
                worker.run()
            self.assertEqual(called, {"ts": 1, "video": 0})


if __name__ == "__main__":
    unittest.main(verbosity=2)
