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

        def fake_download(url, output, referer, listener=None, token=None, concurrency_cap=None):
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

    def test_batch_worker_passes_concurrency_cap(self):
        """批量 worker 给每个链接传较小的并发上限，避免多链接总请求数过高。"""
        caps = []
        jobs = [("https://a.com/1.m3u8", "https://a.com/1.m3u8", "out1.ts")]

        def fake_download(url, output, referer, listener=None, token=None, concurrency_cap=None):
            caps.append(concurrency_cap)

        worker = gui.BatchDownloadWorker(jobs, CancelToken())
        with mock.patch.object(gui.video_core, "download_video", side_effect=fake_download):
            worker.run()
        self.assertEqual(caps, [gui.PER_LINK_CAP])


if __name__ == "__main__":
    unittest.main(verbosity=2)
