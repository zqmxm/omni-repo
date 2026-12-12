"""界面冒烟测试 + 多链接解析测试：不弹窗、不联网。"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))


class TestGuiSmoke(unittest.TestCase):
    def test_main_window_constructs(self):
        try:
            from PySide6.QtWidgets import QApplication
        except ImportError:
            self.skipTest("未安装 PySide6，跳过界面测试")
        from batch_util import make_output_path
        from main import APP_TITLE, APP_VERSION, MainWindow, default_download_dir

        app = QApplication.instance() or QApplication([])
        window = MainWindow()
        self.assertIn(APP_TITLE, window.windowTitle())
        self.assertIn(APP_VERSION, window.windowTitle())
        self.assertIsNotNone(window.url_edit)
        self.assertIsNotNone(window.btn_start)
        self.assertIsNotNone(window.btn_cancel)
        self.assertIn("全部", window.btn_start.text())
        self.assertTrue(window.btn_start.isEnabled())
        self.assertFalse(window.btn_cancel.isEnabled())
        self.assertTrue(Path(default_download_dir()).is_dir())
        self.assertTrue(make_output_path(default_download_dir()).endswith(".ts"))
        window.close()
        app.processEvents()

    def test_make_output_path_unique_per_index(self):
        from batch_util import make_output_path
        p1 = make_output_path("/tmp/videos", 0, 3)
        p2 = make_output_path("/tmp/videos", 1, 3)
        self.assertNotEqual(p1, p2)
        self.assertTrue(p1.endswith("_01.ts"))
        self.assertTrue(p2.endswith("_02.ts"))
        single = make_output_path("/tmp", 0, 1)
        self.assertNotIn("_01", Path(single).name)


class TestParseUrls(unittest.TestCase):
    def test_parse_multiple_and_skip_invalid(self):
        from batch_util import parse_urls
        text = (
            "https://a.com/1.m3u8\n"
            "\n"
            "  https://b.com/watch/2.html  \n"
            "not-a-url\n"
            "http://c.com/3.mp4\n"
        )
        valid, invalid = parse_urls(text)
        self.assertEqual(valid, [
            "https://a.com/1.m3u8",
            "https://b.com/watch/2.html",
            "http://c.com/3.mp4",
        ])
        self.assertEqual(invalid, ["not-a-url"])

    def test_parse_empty(self):
        from batch_util import parse_urls
        valid, invalid = parse_urls("  \n\n  ")
        self.assertEqual(valid, [])
        self.assertEqual(invalid, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
