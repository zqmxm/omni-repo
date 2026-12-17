import unittest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import rename_pdf_word_core as m

class T(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(m.normalize(" A/B\nC "), "A B C")

    def test_noise_penalty(self):
        self.assertLess(m.title_score("第 3 页"), 0)
        self.assertGreater(m.title_score("2026年度总结报告"), 5)

    def test_best_title(self):
        ps = ["这是一段很长的正文，主要说明合同的履行情况与双方责任义务。",
              "2026年度总结报告", "第 1 页"]
        self.assertEqual(m.best_title(ps), "2026年度总结报告")

    def test_best_title_empty(self):
        self.assertEqual(m.best_title(["", "x"]), "")

    def test_dedup(self):
        files = ["a.pdf", "b.docx"]
        p = m.dedup(files, {"a.pdf": "同名", "b.docx": "同名"})
        self.assertEqual(Path(p[0][1]).name, "同名.pdf")
        self.assertEqual(Path(p[1][1]).name, "同名.docx")
        p2 = m.dedup(["a.pdf", "b.pdf"], {"a.pdf": "同名", "b.pdf": "同名"})
        self.assertEqual(Path(p2[1][1]).name, "同名（1）.pdf")

