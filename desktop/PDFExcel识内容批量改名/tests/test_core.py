import unittest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import rename_pdf_excel_core as m

class T(unittest.TestCase):
    def test_clean_name(self):
        self.assertEqual(m.clean_name('  2026/12 报表?:A  '), "2026 12 报表 A")
        self.assertEqual(m.clean_name("..."), "")
        self.assertEqual(len(m.clean_name("字" * 100)), 60)

    def test_first_nonempty(self):
        self.assertEqual(m.first_nonempty([["", ""], [None, "  合同编号 A  "]]), "合同编号 A")

    def test_unique_name(self):
        used = {"a.pdf"}
        self.assertEqual(m.unique_name("a", used, ".pdf"), "a（1）.pdf")
        self.assertEqual(m.unique_name("a", used, ".pdf"), "a（2）.pdf")

    def test_plan_and_undo(self):
        files = ["x.pdf", "y.xlsx", "z.pdf"]
        ex = {"x.pdf": "年度报告", "y.xlsx": "年度/汇总", "z.pdf": ""}
        p = m.plan(files, ex)
        self.assertEqual(len(p), 2)
        self.assertEqual(Path(p[0][1]).suffix, ".pdf")
        self.assertEqual(m.undo(p)[0][1], "y.xlsx")
        self.assertEqual(m.undo(p)[-1][1], "x.pdf")

    def test_illegal_removed(self):
        self.assertNotIn(":", m.clean_name("a:b"))

