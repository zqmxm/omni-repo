"""界面冒烟测试：只验证界面能构造、按钮存在，不弹窗、不联网。"""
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
        from main import APP_TITLE, APP_VERSION, MainWindow, default_download_dir, make_output_path

        app = QApplication.instance() or QApplication([])
        window = MainWindow()
        self.assertIn(APP_TITLE, window.windowTitle())
        self.assertIn(APP_VERSION, window.windowTitle())
        self.assertIsNotNone(window.url_edit)
        self.assertIsNotNone(window.btn_start)
        self.assertIsNotNone(window.btn_cancel)
        self.assertTrue(window.btn_start.isEnabled())
        self.assertFalse(window.btn_cancel.isEnabled())
        self.assertTrue(Path(default_download_dir()).is_dir())
        self.assertTrue(make_output_path(default_download_dir()).endswith(".ts"))
        window.close()
        app.processEvents()


if __name__ == "__main__":
    unittest.main(verbosity=2)
