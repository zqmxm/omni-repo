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
        # 网址框左侧显示序号，默认高度至少容纳 3 条
        self.assertEqual(window.url_edit.MIN_VISIBLE_LINES, 3)
        self.assertIsNotNone(window.url_edit._line_no)
        self.assertGreaterEqual(
            window.url_edit.sizeHint().height(),
            window.url_edit.fontMetrics().height() * 3,
        )
        self.assertIsNotNone(window.btn_start)
        self.assertIsNotNone(window.btn_cancel)
        # v1.0.18：M3U8 直链入口
        self.assertIsNotNone(window.btn_add_m3u8)
        self.assertIsNotNone(window.btn_add_share)
        m3u8 = "https://example.com/video/index.m3u8"
        self.assertTrue(window.append_m3u8_url(m3u8))
        self.assertIn(m3u8, window.url_edit.toPlainText())
        self.assertTrue(window.append_m3u8_url(m3u8))
        self.assertEqual(window.url_edit.toPlainText().count(m3u8), 1)
        share = "https://v.douyin.com/GwgwuxPzkhI/ GiP:/ :2pm 07/31 s@E.us"
        self.assertTrue(window.append_any_url(share))
        self.assertIn("https://v.douyin.com/GwgwuxPzkhI/", window.url_edit.toPlainText())
        # v1.0.19：粘贴一条后自动换行，可直接粘贴第二条
        from PySide6.QtCore import QMimeData
        from main import UrlPlainTextEdit
        box = UrlPlainTextEdit()
        mime1 = QMimeData()
        mime1.setText("https://a.example/1.m3u8")
        box.insertFromMimeData(mime1)
        self.assertEqual(box.toPlainText(), "https://a.example/1.m3u8\n")
        mime2 = QMimeData()
        mime2.setText("https://b.example/2.m3u8")
        box.insertFromMimeData(mime2)
        self.assertEqual(
            box.toPlainText(),
            "https://a.example/1.m3u8\nhttps://b.example/2.m3u8\n",
        )
        self.assertIsNotNone(window.job_table)
        self.assertEqual(window.job_table.columnCount(), 7)
        self.assertIsNotNone(window.btn_open_folder)
        self.assertIsNotNone(window.fmt_combo)
        self.assertIn("全部", window.btn_start.text())
        self.assertTrue(window.btn_start.isEnabled())
        self.assertFalse(window.btn_cancel.isEnabled())
        # v1.0.16：失败行重试按钮 + 速度格式化
        window._table_setup_row(0, "https://example.com/a.m3u8")
        window._add_retry_button(0)
        self.assertIn(0, window._retry_buttons)
        from main import _fmt_speed, _fmt_eta
        self.assertIn("MB/s", _fmt_speed(3 * 1024 * 1024))
        self.assertIn("KB/s", _fmt_speed(512 * 1024))
        self.assertEqual(_fmt_eta(0), "—")
        self.assertEqual(_fmt_eta(90), "1:30")
        self.assertTrue(Path(default_download_dir()).is_dir())
        self.assertTrue(make_output_path(default_download_dir()).endswith(".ts"))
        # 格式下拉框：默认 MP4，包含全部支持格式
        self.assertIsNotNone(window.fmt_combo)
        self.assertGreaterEqual(window.fmt_combo.count(), 5)
        self.assertEqual(window._fmt_key(), "mp4")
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

    def test_output_filename_format(self):
        """v1.0.17：文件名为「日期_时分秒_序号」格式，无前缀无毫秒。"""
        import re
        from batch_util import make_output_path
        name = Path(make_output_path("/tmp/v", 2, 3, fmt="mp4")).name
        self.assertRegex(name, r"^\d{8}_\d{6}_\d{2}\.mp4$")
        self.assertTrue(name.endswith("_03.mp4"))
        self.assertNotIn("一键视频下载", name)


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

    def test_parse_share_text_extracts_url(self):
        """v1.0.20：抖音分享口令整段粘贴时只取 http(s) 链接。"""
        from batch_util import parse_urls
        text = "https://v.douyin.com/GwgwuxPzkhI/ GiP:/ :2pm 07/31 s@E.us"
        valid, invalid = parse_urls(text)
        self.assertEqual(valid, ["https://v.douyin.com/GwgwuxPzkhI/"])
        self.assertEqual(invalid, [])

    def test_dedupe_urls(self):
        from batch_util import dedupe_urls
        urls, removed = dedupe_urls([
            "https://a.com/1.m3u8",
            "https://a.com/1.m3u8",
            "https://b.com/2.m3u8",
        ])
        self.assertEqual(urls, ["https://a.com/1.m3u8", "https://b.com/2.m3u8"])
        self.assertEqual(removed, 1)

    def test_parse_empty(self):
        from batch_util import parse_urls
        valid, invalid = parse_urls("  \n\n  ")
        self.assertEqual(valid, [])
        self.assertEqual(invalid, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
