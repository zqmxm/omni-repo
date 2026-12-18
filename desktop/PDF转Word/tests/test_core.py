# -*- coding: utf-8 -*-
"""PDF转Word 纯工具函数自检。

主程序顶层会 import PyMuPDF / python-docx，CI 环境不装界面依赖；
这里用测试桩替掉那些模块，只加载并真跑三个不依赖第三方的纯函数。
"""
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
for name in ('fitz', 'docx', 'docx.enum', 'docx.enum.section', 'docx.enum.text',
             'docx.oxml', 'docx.oxml.ns', 'docx.shared', 'docx.table', 'docx.text'):
    if name not in sys.modules:
        try:
            __import__(name)
        except ImportError:
            sys.modules[name] = MagicMock(__name__=name)
import pdf2word_gui as m


class T(unittest.TestCase):
    def test_unique_output_path(self):
        with tempfile.TemporaryDirectory() as d:
            p = m.unique_output_path(d, "x/报告.pdf", ".docx")
            self.assertEqual(Path(p).name, "报告.docx")
            Path(p).write_text("x")
            self.assertEqual(Path(m.unique_output_path(d, "x/报告.pdf", ".docx")).name, "报告_1.docx")

    def test_tmp_also_counts(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "a.docx.tmp").write_text("x")
            self.assertEqual(Path(m.unique_output_path(d, "a.pdf", ".docx")).name, "a_1.docx")

    def test_safe_dpi(self):
        dpi, lowered = m.safe_dpi_for(1000, 300)
        self.assertEqual((dpi, lowered), (300, False))
        dpi, lowered = m.safe_dpi_for(m.MAX_RENDER_PIXELS * 16, 600)
        self.assertTrue(lowered)
        self.assertGreaterEqual(dpi, 72)
        self.assertLess(dpi, 600)

    def test_fit_page_size(self):
        w, h, s = m.fit_page_size(100, 200)
        self.assertAlmostEqual(s, 1.0)
        w, h, s = m.fit_page_size(100000, 200000)
        self.assertLess(s, 1.0)
        self.assertAlmostEqual(max(w, h), m.WORD_MAX_SIDE_PT)


class RegressionFixes(unittest.TestCase):
    """v1.1.2 修复项的回归测试。"""
    def test_fit_page_size_zero(self):
        # 畸形 PDF 宽度为 0 不应除零崩溃
        w, h, scale = m.fit_page_size(0, 842)
        self.assertGreater(w, 0)
        self.assertGreater(h, 0)

    def test_crash_log_has_traceback(self):
        # write_crash_log 传入三元组时应写出真实堆栈
        import os, tempfile
        try:
            raise ValueError('回归测试异常')
        except ValueError:
            t, v, tb = sys.exc_info()
        fake_home = tempfile.mkdtemp()
        os.makedirs(os.path.join(fake_home, 'Desktop'), exist_ok=True)
        with unittest.mock.patch.object(m.os.path, 'expanduser', return_value=fake_home):
            result = m.write_crash_log(v, t, tb)
        self.assertTrue(result)
        result = os.path.join(fake_home, 'Desktop', 'PDF转Word_错误日志.txt')
        self.assertTrue(result)
        with open(result, encoding='utf-8') as f:
            content = f.read()
        self.assertIn('ValueError', content)
        self.assertIn('回归测试异常', content)
        os.remove(result)
        import shutil; shutil.rmtree(fake_home, ignore_errors=True)


if __name__ == '__main__':
    unittest.main()
