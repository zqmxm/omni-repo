# -*- coding: utf-8 -*-
"""PDF转Word 核心链路自检（CI 与本地都能跑）。

Windows CI 装了 PySide6 就直接用真库；其它环境注入最小桩，
只测不依赖窗口的转换逻辑，不启动 GUI。
"""
import io
import os
import sys
import tempfile
import types
import unittest
import zipfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

try:
    import PySide6  # noqa: F401
except ImportError:
    def _stub(module, names):
        m = types.ModuleType(module)
        for n in names:
            setattr(m, n, type(n, (), {}))
        sys.modules[module] = m
    _stub("PySide6", [])
    _stub("PySide6.QtCore", ["Qt", "QTimer"])
    _stub("PySide6.QtGui", ["QFont", "QIcon", "QTextCursor", "QFontDatabase"])
    _stub("PySide6.QtWidgets", [
        "QAbstractItemView", "QApplication", "QComboBox", "QFileDialog",
        "QFrame", "QGroupBox", "QHBoxLayout", "QLabel", "QLineEdit",
        "QListWidget", "QMainWindow", "QMessageBox", "QProgressBar",
        "QPushButton", "QTextEdit", "QVBoxLayout", "QWidget"])

import importlib.util
_spec = importlib.util.spec_from_file_location(
    "p2w", os.path.join(HERE, "pdf2word_gui.py"))
p2w = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(p2w)

import pymupdf as fitz
from docx import Document
from docx.shared import Pt
from PIL import Image


def quiet(_):
    pass


def nop(*_):
    pass


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="p2wtest_")

    def test_pdf_to_word_pages_and_anchors(self):
        pdf = os.path.join(self.td, "a.pdf")
        with fitz.open() as d:
            for i in range(2):
                pg = d.new_page(width=595, height=842)
                pg.insert_text((72, 100), "第%d页 Page %d" % (i, i), fontname="china-s")
            d.save(pdf)
        out = p2w.convert_one(pdf, self.td, dpi=72, log=quiet, progress=nop)
        with zipfile.ZipFile(out) as z:
            xml = z.read("word/document.xml").decode("utf-8", "ignore")
            media = len([i for i in z.infolist()
                         if not i.is_dir() and i.filename.startswith("word/media/")])
        self.assertEqual(xml.count("<wp:anchor"), 2)
        self.assertEqual(media, 2)
        self.assertGreaterEqual(len(Document(out).sections), 2)
        self.assertIsNone(p2w.verify_output_docx(out, 2))

    def test_edited_image_word_keeps_page_images(self):
        pdf = os.path.join(self.td, "s.pdf")
        with fitz.open() as d:
            for i in range(2):
                pg = d.new_page(width=595, height=842)
                pg.insert_text((72, 100), "PAGE %d" % i, fontsize=24)
            d.save(pdf)
        img_docx = p2w.convert_one(pdf, self.td, dpi=72, log=quiet, progress=nop)
        edited = Document(img_docx)
        edited.add_paragraph("备注：已核对")
        ep = os.path.join(self.td, "e.docx")
        edited.save(ep)
        out = os.path.join(self.td, "e.pdf")
        p2w._convert_docx_to_pdf_builtin(ep, out, quiet, nop, "e")
        with fitz.open(out) as d:
            imgs = [len(p.get_images()) for p in d]
            text = "".join(p.get_text() for p in d)
            pages = d.page_count
        self.assertGreaterEqual(pages, 2)
        self.assertEqual(imgs[0], 1)
        self.assertEqual(imgs[1], 1)
        self.assertIn("备注", text)

    def test_no_horizontal_overflow_for_english(self):
        doc = Document()
        doc.add_paragraph(
            "English words should not be split: supercalifragilisticexpialidocious " * 12)
        p = os.path.join(self.td, "en.docx")
        doc.save(p)
        out = os.path.join(self.td, "en.pdf")
        p2w._convert_docx_to_pdf_builtin(p, out, quiet, nop, "en")
        with fitz.open(out) as d:
            for pg in d:
                for b in pg.get_text("dict")["blocks"]:
                    for line in b.get("lines", []):
                        for span in line["spans"]:
                            self.assertLessEqual(
                                span["bbox"][2], pg.rect.width - 48 + 1)

    def test_body_order_preserved(self):
        doc = Document()
        doc.add_paragraph("MARKER_A")
        t = doc.add_table(rows=1, cols=1)
        t.cell(0, 0).text = "CELL"
        doc.add_paragraph("MARKER_B")
        p = os.path.join(self.td, "o.docx")
        doc.save(p)
        out = os.path.join(self.td, "o.pdf")
        p2w._convert_docx_to_pdf_builtin(p, out, quiet, nop, "o")
        with fitz.open(out) as d:
            txt = "".join(pg.get_text() for pg in d)
        ia, ic, ib = (txt.find("MARKER_A"), txt.find("CELL"),
                      txt.find("MARKER_B"))
        self.assertTrue(0 <= ia < ic < ib, (ia, ic, ib))

    def test_tall_table_no_text_loss(self):
        src = "超长内容ABCDEFG汉字" * 400
        doc = Document()
        t = doc.add_table(rows=1, cols=1)
        t.cell(0, 0).text = src
        p = os.path.join(self.td, "t.docx")
        doc.save(p)
        out = os.path.join(self.td, "t.pdf")
        p2w._convert_docx_to_pdf_builtin(p, out, quiet, nop, "t")
        with fitz.open(out) as d:
            txt = "".join(pg.get_text() for pg in d)
            pages = d.page_count
        self.assertGreater(pages, 1)
        self.assertEqual("".join(txt.split()), src)

    def test_inline_image_still_rendered(self):
        buf = io.BytesIO()
        Image.new("RGB", (120, 80), (200, 30, 30)).save(buf, format="PNG")
        buf.seek(0)
        doc = Document()
        doc.add_picture(buf, width=Pt(120))
        p = os.path.join(self.td, "i.docx")
        doc.save(p)
        out = os.path.join(self.td, "i.pdf")
        p2w._convert_docx_to_pdf_builtin(p, out, quiet, nop, "i")
        with fitz.open(out) as d:
            self.assertTrue(any(len(pg.get_images()) >= 1 for pg in d))

    def test_helpers(self):
        self.assertEqual(p2w._cjk_text_width("a" * 50, 11), 550.0)
        self.assertEqual(tuple(round(v, 1) for v in p2w.fit_page_size(3000, 2000)),
                         (1584.0, 1056.0, 0.5))
        self.assertEqual(p2w._page_size_for_index(Document(), 99), (None, None))
        self.assertEqual(
            sorted(["word/media/image10.png", "word/media/image2.png"],
                   key=p2w._image_order_key)[0], "word/media/image2.png")

    def test_cli_mixed_directions(self):
        pdf = os.path.join(self.td, "cli.pdf")
        with fitz.open() as d:
            d.new_page(width=595, height=842)
            d.save(pdf)
        doc = Document()
        doc.add_paragraph("中文内容")
        dp = os.path.join(self.td, "cli.docx")
        doc.save(dp)
        out = os.path.join(self.td, "out")
        os.makedirs(out)
        rc = p2w.cli_main([pdf, dp, "--dpi", "72", "--out", out])
        files = os.listdir(out)
        self.assertEqual(rc, 0)
        self.assertTrue(any(f.endswith(".docx") for f in files))
        self.assertTrue(any(f.endswith(".pdf") for f in files))


    def test_word_to_pdf_is_image_only(self):
        """v1.0.5：普通 Word 转出来的 PDF 必须是图片版，无文字层。"""
        doc = Document()
        doc.add_paragraph("甲方乙方合同条款 " * 30)
        doc.add_paragraph("English terms image only. " * 8)
        p = os.path.join(self.td, "w.docx")
        doc.save(p)
        out_dir = os.path.join(self.td, "o1")
        os.makedirs(out_dir)
        out = p2w.convert_word_to_pdf(p, out_dir, image_dpi=120,
                                      log=quiet, progress=nop)
        with fitz.open(out) as d:
            texts = [pg.get_text().strip() for pg in d]
            imgs = [len(pg.get_images(full=True)) for pg in d]
            pages = d.page_count
        self.assertGreater(pages, 0)
        self.assertTrue(all(n >= 1 for n in imgs), imgs)
        self.assertTrue(all(t == "" for t in texts), texts)
        self.assertIsNone(p2w.verify_image_pdf(out, pages))
        leftovers = [f for f in os.listdir(out_dir) if f.startswith(".p2w_layout_")]
        self.assertEqual(leftovers, [])

    def test_edited_image_word_all_pages_are_images(self):
        """图片版 Word 加了文字后，所有页（含文字页）都必须是图片。"""
        pdf = os.path.join(self.td, "s2.pdf")
        with fitz.open() as d:
            for i in range(2):
                pg = d.new_page(width=595, height=842)
                pg.insert_text((72, 100), "PAGE %d" % i, fontsize=24)
            d.save(pdf)
        img_docx = p2w.convert_one(pdf, self.td, dpi=120, log=quiet, progress=nop)
        edited = Document(img_docx)
        edited.add_paragraph("备注：已核对")
        ep = os.path.join(self.td, "e2.docx")
        edited.save(ep)
        out_dir = os.path.join(self.td, "o2")
        os.makedirs(out_dir)
        out = p2w.convert_word_to_pdf(ep, out_dir, image_dpi=120,
                                      log=quiet, progress=nop)
        with fitz.open(out) as d:
            texts = [pg.get_text().strip() for pg in d]
            imgs = [len(pg.get_images(full=True)) for pg in d]
            pages = d.page_count
        self.assertGreaterEqual(pages, 3)
        self.assertTrue(all(n >= 1 for n in imgs), imgs)
        self.assertTrue(all(t == "" for t in texts), texts)

    def test_verify_image_pdf_rejects_text_pdf(self):
        """含文字层的 PDF 必须被校验拒绝并删除，不能当图片版交付。"""
        p = os.path.join(self.td, "text.pdf")
        with fitz.open() as d:
            pg = d.new_page(width=595, height=842)
            pg.insert_text((72, 100), "可编辑文字", fontname="china-s", fontsize=20)
            d.save(p)
        with self.assertRaises(ValueError):
            p2w.verify_image_pdf(p, 1)
        self.assertFalse(os.path.exists(p))


    def test_default_window_fits_small_screens(self):
        """v1.0.6：默认窗口必须完整落在笔记本可用区域内，点得到底部按钮。"""
        for aw, ah in ((1366, 728), (1280, 680), (1024, 560), (1920, 1040)):
            x, y, w, h = p2w.default_window_rect(0, 0, aw, ah)
            self.assertGreaterEqual(x, 0)
            self.assertGreaterEqual(y, 0)
            self.assertLessEqual(x + w, aw)
            self.assertLessEqual(y + h, ah)
            self.assertLess(h, ah)
            self.assertGreaterEqual(w, p2w.WIN_MIN_W)
            self.assertGreaterEqual(h, p2w.WIN_MIN_H)
        # 带偏移的副屏
        x, y, w, h = p2w.default_window_rect(1920, 0, 1366, 728)
        self.assertGreaterEqual(x, 1920)
        self.assertLessEqual(x + w, 1920 + 1366)
        # 极小可用区也不能越界
        x, y, w, h = p2w.default_window_rect(100, 50, 700, 500)
        self.assertGreaterEqual(x, 100)
        self.assertGreaterEqual(y, 50)
        self.assertLessEqual(x + w, 800)
        self.assertLessEqual(y + h, 550)


if __name__ == "__main__":
    unittest.main(verbosity=2)
