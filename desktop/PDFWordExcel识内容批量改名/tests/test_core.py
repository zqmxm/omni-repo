import unittest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import rename_pdf_word_excel_core as m

class T(unittest.TestCase):
    def test_clean(self):
        self.assertEqual(m.clean("  A/B:C  "), "A B C")

    def test_pick_auto(self):
        self.assertEqual(m.pick(["", "x", "2026年度合同", "a，b，c，d"]), "2026年度合同")

    def test_pick_first_cell(self):
        self.assertEqual(m.pick(["标题"], "first"), "标题")
        self.assertEqual(m.pick(["标题"], "cell", "B2内容"), "B2内容")
        self.assertEqual(m.pick([], "auto"), "")

    def test_supported(self):
        self.assertTrue(m.supported("a.PDF"))
        self.assertTrue(m.supported("b.xlsx"))
        self.assertFalse(m.supported("c.txt"))

    def test_plan(self):
        files = ["a.pdf", "b.docx", "c.txt"]
        p = m.build_plan(files, {"a.pdf": ["合同 A"], "b.docx": ["报告 B"]})
        self.assertEqual(len(p), 2)
        self.assertEqual(Path(p[0][1]).name, "合同 A.pdf")

