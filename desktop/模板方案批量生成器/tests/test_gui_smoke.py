"""界面冒烟测试（无显示环境用 QT_QPA_PLATFORM=offscreen）。"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication

import generator
import main as app_main
from rules import make_rule_template


class GuiSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_window_initializes_and_loads_rules(self):
        win = app_main.MainWindow()
        self.assertEqual(win.windowTitle(), "模板方案批量生成器")
        with tempfile.TemporaryDirectory() as td:
            rule = make_rule_template(Path(td) / "规则.xlsx")
            win.load_rules(str(rule))
            self.assertEqual(len(win.schemes), 3)
            self.assertEqual(win.preview.rowCount(), 3)
            win.add_templates([td])
            self.assertEqual(len(win.template_paths()), 1)
            self.assertTrue(win.out_edit.text().endswith("output"))
            opts = win.options()
            self.assertIsInstance(opts, generator.Options)
        win.close()


if __name__ == "__main__":
    unittest.main()
